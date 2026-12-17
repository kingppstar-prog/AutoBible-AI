from pathlib import Path
from datetime import datetime
import shutil

ROOT = Path(__file__).resolve().parent
BACKUP_ROOT = ROOT.parent / "backups"
STAMP = datetime.now().strftime("%Y%m%d-%H%M%S")
BACKUP = BACKUP_ROOT / f"semantic-engine-{STAMP}"
BACKUP.mkdir(parents=True, exist_ok=True)

FILES = [
    "semantic_index.py",
    "semantic_context.py",
    "test_semantic_engine.py",
]

for name in FILES:
    path = ROOT / name
    if path.exists():
        shutil.copy2(path, BACKUP / name)

print("BACKUP:", BACKUP)

(ROOT / "semantic_index.py").write_text(r'''
"""Local semantic-vector index for AutoBible AI.

The index is model-independent. A real embedding provider can be connected
later without changing the Bible database or presentation layer.
"""

import hashlib
import math
import sqlite3
import struct
from datetime import datetime, timezone

from database import connection


TABLE_SQL = """
CREATE TABLE IF NOT EXISTS semantic_verse_index (
    translation TEXT NOT NULL,
    book_number INTEGER NOT NULL,
    chapter INTEGER NOT NULL,
    verse INTEGER NOT NULL,
    model_id TEXT NOT NULL,
    dimensions INTEGER NOT NULL,
    text_hash TEXT NOT NULL,
    embedding BLOB NOT NULL,
    indexed_at TEXT NOT NULL,
    PRIMARY KEY (
        translation, book_number, chapter, verse, model_id
    )
)
"""

INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_semantic_model
ON semantic_verse_index(model_id, translation)
"""


def ensure_semantic_schema():
    with connection() as conn:
        conn.execute(TABLE_SQL)
        conn.execute(INDEX_SQL)


def text_hash(text):
    return hashlib.sha256(
        (text or "").encode("utf-8")
    ).hexdigest()


def pack_vector(vector):
    values = [float(value) for value in vector]
    if not values:
        raise ValueError("Embedding vector cannot be empty.")
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Embedding contains a non-finite value.")
    return struct.pack("<" + "f" * len(values), *values)


def unpack_vector(blob, dimensions):
    if not dimensions or dimensions < 1:
        raise ValueError("Invalid embedding dimensions.")
    expected = dimensions * 4
    if len(blob) != expected:
        raise ValueError("Stored embedding has an invalid size.")
    return list(struct.unpack("<" + "f" * dimensions, blob))


def normalize_vector(vector):
    values = [float(value) for value in vector]
    magnitude = math.sqrt(sum(value * value for value in values))
    if magnitude == 0:
        return values
    return [value / magnitude for value in values]


def cosine_similarity(left, right):
    if len(left) != len(right) or not left:
        return 0.0
    a = normalize_vector(left)
    b = normalize_vector(right)
    return sum(x * y for x, y in zip(a, b))


def _validate_provider(provider):
    if provider is None:
        raise ValueError("An embedding provider is required.")
    if not getattr(provider, "model_id", None):
        raise ValueError("Provider must define model_id.")
    if not callable(getattr(provider, "encode", None)):
        raise ValueError("Provider must implement encode(texts).")


def index_translation(provider, translation=None, batch_size=64):
    """Create/update vectors for installed Bible verses.

    Provider contract:
        provider.model_id: stable model identifier
        provider.encode(list_of_texts): list of equal-length vectors
    """
    _validate_provider(provider)
    ensure_semantic_schema()

    if batch_size < 1:
        raise ValueError("batch_size must be positive.")

    with connection() as conn:
        if translation:
            rows = conn.execute(
                """
                SELECT v.translation, v.book_number, v.chapter,
                       v.verse, v.text
                FROM verses v
                JOIN translations t ON t.code = v.translation
                WHERE t.installed = 1 AND v.translation = ?
                ORDER BY v.book_number, v.chapter, v.verse
                """,
                (translation,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT v.translation, v.book_number, v.chapter,
                       v.verse, v.text
                FROM verses v
                JOIN translations t ON t.code = v.translation
                WHERE t.installed = 1
                ORDER BY v.translation, v.book_number, v.chapter, v.verse
                """
            ).fetchall()

    indexed = 0
    skipped = 0

    for offset in range(0, len(rows), batch_size):
        batch = rows[offset:offset + batch_size]
        texts = [row["text"] or "" for row in batch]
        vectors = provider.encode(texts)

        if len(vectors) != len(batch):
            raise ValueError("Provider returned the wrong number of vectors.")

        with connection() as conn:
            for row, vector in zip(batch, vectors):
                vector = normalize_vector(vector)
                if not vector or not any(vector):
                    skipped += 1
                    continue

                blob = pack_vector(vector)
                conn.execute(
                    """
                    INSERT INTO semantic_verse_index (
                        translation, book_number, chapter, verse,
                        model_id, dimensions, text_hash, embedding,
                        indexed_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (
                        translation, book_number, chapter, verse, model_id
                    )
                    DO UPDATE SET
                        dimensions = excluded.dimensions,
                        text_hash = excluded.text_hash,
                        embedding = excluded.embedding,
                        indexed_at = excluded.indexed_at
                    """,
                    (
                        row["translation"],
                        row["book_number"],
                        row["chapter"],
                        row["verse"],
                        provider.model_id,
                        len(vector),
                        text_hash(row["text"]),
                        blob,
                        datetime.now(timezone.utc).isoformat(),
                    ),
                )
                indexed += 1

    return {
        "model_id": provider.model_id,
        "indexed": indexed,
        "skipped": skipped,
        "scanned": len(rows),
    }


def index_status(model_id=None):
    ensure_semantic_schema()
    with connection() as conn:
        if model_id:
            rows = conn.execute(
                """
                SELECT translation, COUNT(*) AS count
                FROM semantic_verse_index
                WHERE model_id = ?
                GROUP BY translation
                ORDER BY translation
                """,
                (model_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT translation, COUNT(*) AS count
                FROM semantic_verse_index
                GROUP BY translation
                ORDER BY translation
                """
            ).fetchall()

    return {row["translation"]: row["count"] for row in rows}


def remove_model_index(model_id):
    ensure_semantic_schema()
    with connection() as conn:
        cursor = conn.execute(
            "DELETE FROM semantic_verse_index WHERE model_id = ?",
            (model_id,),
        )
        return cursor.rowcount
'''.lstrip(), encoding="utf-8")

(ROOT / "semantic_context.py").write_text(r'''
"""Semantic retrieval over the locally indexed Bible translations."""

from database import connection
from semantic_index import (
    ensure_semantic_schema,
    unpack_vector,
    normalize_vector,
    cosine_similarity,
)


def semantic_search(
    query,
    provider,
    selected_translation="KJV",
    limit=10,
    minimum_similarity=0.25,
):
    """Search all indexed installed translations.

    Results are grouped by Bible reference. Text is returned only from the
    selected translation; another translation is never substituted.
    """
    if not query or not query.strip():
        return []

    if provider is None or not callable(getattr(provider, "encode", None)):
        return []

    model_id = getattr(provider, "model_id", None)
    if not model_id:
        return []

    ensure_semantic_schema()

    query_vectors = provider.encode([query.strip()])
    if not query_vectors or not query_vectors[0]:
        return []

    query_vector = normalize_vector(query_vectors[0])

    with connection() as conn:
        rows = conn.execute(
            """
            SELECT
                s.translation, s.book_number, s.chapter, s.verse,
                s.dimensions, s.embedding,
                v.text
            FROM semantic_verse_index s
            JOIN translations t ON t.code = s.translation
            JOIN verses v
              ON v.translation = s.translation
             AND v.book_number = s.book_number
             AND v.chapter = s.chapter
             AND v.verse = s.verse
            WHERE s.model_id = ?
              AND t.installed = 1
            """,
            (model_id,),
        ).fetchall()

        selected_rows = conn.execute(
            """
            SELECT book_number, chapter, verse, text
            FROM verses
            WHERE translation = ?
            """,
            (selected_translation,),
        ).fetchall()

    selected_text = {
        (row["book_number"], row["chapter"], row["verse"]): row["text"]
        for row in selected_rows
    }

    grouped = {}

    for row in rows:
        try:
            vector = unpack_vector(row["embedding"], row["dimensions"])
            score = cosine_similarity(query_vector, vector)
        except (ValueError, TypeError, OverflowError):
            continue

        if score < minimum_similarity:
            continue

        key = (row["book_number"], row["chapter"], row["verse"])
        item = grouped.setdefault(
            key,
            {
                "book_number": row["book_number"],
                "chapter": row["chapter"],
                "verse": row["verse"],
                "score": score,
                "matched_translations": [],
            },
        )

        item["score"] = max(item["score"], score)
        if row["translation"] not in item["matched_translations"]:
            item["matched_translations"].append(row["translation"])

    results = []
    for key, item in grouped.items():
        item["matched_translations"].sort()
        item["display_translation"] = selected_translation
        item["display_text"] = selected_text.get(key)
        item["display_translation_available"] = key in selected_text
        results.append(item)

    results.sort(key=lambda item: item["score"], reverse=True)
    return results[:max(1, int(limit))]
'''.lstrip(), encoding="utf-8")

(ROOT / "test_semantic_engine.py").write_text(r'''
import math

from semantic_index import (
    ensure_semantic_schema,
    pack_vector,
    unpack_vector,
    normalize_vector,
    cosine_similarity,
    index_status,
)
from semantic_context import semantic_search


class TestProvider:
    """Deterministic test provider; NOT a semantic language model."""

    model_id = "autobible-test-vector-v1"
    dimensions = 64

    def encode(self, texts):
        import hashlib

        output = []
        for text in texts:
            vector = [0.0] * self.dimensions
            words = (text or "").lower().split()
            for word in words:
                digest = hashlib.sha256(word.encode("utf-8")).digest()
                slot = int.from_bytes(digest[:4], "little") % self.dimensions
                vector[slot] += 1.0
            output.append(normalize_vector(vector))
        return output


def run():
    provider = TestProvider()

    ensure_semantic_schema()
    print("PASS: Semantic index schema initializes")

    original = [0.25, 0.5, 0.75]
    restored = unpack_vector(pack_vector(original), 3)
    assert len(restored) == 3
    assert all(abs(a - b) < 0.00001 for a, b in zip(original, restored))
    print("PASS: Embedding vectors can be stored and restored")

    normalized = normalize_vector([3.0, 4.0])
    assert abs(math.sqrt(sum(x * x for x in normalized)) - 1.0) < 0.00001
    print("PASS: Vector normalization")

    assert cosine_similarity([1, 0], [1, 0]) > 0.999
    assert cosine_similarity([1, 0], [0, 1]) < 0.001
    print("PASS: Similarity scoring")

    status = index_status(provider.model_id)
    assert isinstance(status, dict)
    print("PASS: Semantic index status")

    empty = semantic_search("", provider)
    assert empty == []
    print("PASS: Empty query handled safely")

    no_data = semantic_search(
        "David faced Goliath",
        provider,
        selected_translation="SEMANTIC_TEST_NOT_INSTALLED",
    )
    assert no_data == []
    print("PASS: Empty index handled safely")

    print("NOTE: TestProvider is a test fixture, not a real semantic model.")
    print("ALL SEMANTIC INFRASTRUCTURE TESTS PASSED")


if __name__ == "__main__":
    run()
'''.lstrip(), encoding="utf-8")

print("SEMANTIC INDEX AND RETRIEVAL MODULES CREATED")

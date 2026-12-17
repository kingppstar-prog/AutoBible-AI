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

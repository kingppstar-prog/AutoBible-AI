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


"""Fast offline Bible text search using SQLite FTS5."""

import re
from database import connection

STOP_WORDS = {
    "the", "and", "that", "this", "with", "from",
    "when", "where", "what", "which", "were", "was",
    "are", "for", "you", "your", "his", "her",
    "they", "them", "their", "have", "has", "had",
    "who", "how", "why", "into", "unto", "upon",
    "said", "says", "say", "about", "there", "then",
    "because", "while", "after", "before", "unto"
}

def _terms(query):
    words = re.findall(r"[a-zA-Z0-9']+", query.lower())
    return [
        word for word in words
        if len(word) > 1 and word not in STOP_WORDS
    ]

def search_bible_text(
    query,
    translation="KJV",
    limit=10,
    book_number=None
):
    if not query or not query.strip():
        return []

    translation = translation.upper()
    limit = max(1, min(int(limit), 100))
    terms = list(dict.fromkeys(_terms(query)))

    if not terms:
        return []

    match_query = " OR ".join(
        '"' + term.replace('"', '""') + '"'
        for term in terms
    )

    with connection() as db:
        try:
            sql = """
                SELECT v.*,
                       bm25(verse_search) AS search_rank
                FROM verse_search
                JOIN verses v ON v.id=verse_search.rowid
                WHERE verse_search MATCH ?
                  AND verse_search.translation=?
            """
            params = [match_query, translation]

            if book_number is not None:
                sql += " AND verse_search.book_number=?"
                params.append(int(book_number))

            sql += """
                ORDER BY search_rank ASC,
                         v.book_number,
                         v.chapter,
                         v.verse
                LIMIT ?
            """
            params.append(limit)

            rows = db.execute(sql, params).fetchall()
            results = [dict(row) for row in rows]

            for result in results:
                result.pop("search_rank", None)

            return results

        except Exception:
            # Fallback for devices whose SQLite lacks FTS5.
            conditions = " AND ".join(
                "LOWER(text) LIKE ?" for _ in terms
            )
            params = [translation]
            params.extend("%" + term + "%" for term in terms)

            sql = """
                SELECT * FROM verses
                WHERE translation=?
                  AND """ + conditions

            if book_number is not None:
                sql += " AND book_number=?"
                params.append(int(book_number))

            sql += """
                ORDER BY book_number, chapter, verse
                LIMIT ?
            """
            params.append(limit)

            return [
                dict(row)
                for row in db.execute(sql, params).fetchall()
            ]

def search_status():
    with connection() as db:
        setting = db.execute("""
            SELECT setting_value
            FROM app_settings
            WHERE setting_key='context_search_engine'
        """).fetchone()

        try:
            indexed = db.execute(
                "SELECT COUNT(*) FROM verse_search"
            ).fetchone()[0]
        except Exception:
            indexed = 0

        total = db.execute(
            "SELECT COUNT(*) FROM verses"
        ).fetchone()[0]

        return {
            "engine": setting[0] if setting else "unknown",
            "indexed_verses": indexed,
            "total_verses": total,
            "index_ready": total == indexed
        }

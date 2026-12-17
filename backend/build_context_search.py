from pathlib import Path

database = Path("database.py")
source = database.read_text()

start = source.find("def initialize():")
end = source.find("\ndef get_stats():", start)

if start < 0 or end < 0:
    raise SystemExit("Could not safely locate database.initialize().")

replacement = '''
def initialize():
    with connection() as db:
        db.executescript(SCHEMA)

        try:
            db.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS verse_search
                USING fts5(
                    translation UNINDEXED,
                    book_number UNINDEXED,
                    chapter UNINDEXED,
                    verse UNINDEXED,
                    text,
                    tokenize='unicode61'
                )
            """)

            db.executescript("""
                CREATE TRIGGER IF NOT EXISTS verses_search_insert
                AFTER INSERT ON verses
                BEGIN
                    INSERT INTO verse_search(
                        rowid, translation, book_number,
                        chapter, verse, text
                    )
                    VALUES (
                        NEW.id, NEW.translation, NEW.book_number,
                        NEW.chapter, NEW.verse, NEW.text
                    );
                END;

                CREATE TRIGGER IF NOT EXISTS verses_search_delete
                AFTER DELETE ON verses
                BEGIN
                    DELETE FROM verse_search WHERE rowid=OLD.id;
                END;

                CREATE TRIGGER IF NOT EXISTS verses_search_update
                AFTER UPDATE ON verses
                BEGIN
                    DELETE FROM verse_search WHERE rowid=OLD.id;

                    INSERT INTO verse_search(
                        rowid, translation, book_number,
                        chapter, verse, text
                    )
                    VALUES (
                        NEW.id, NEW.translation, NEW.book_number,
                        NEW.chapter, NEW.verse, NEW.text
                    );
                END;
            """)

            indexed = db.execute(
                "SELECT COUNT(*) FROM verse_search"
            ).fetchone()[0]

            if indexed == 0:
                db.execute("""
                    INSERT INTO verse_search(
                        rowid, translation, book_number,
                        chapter, verse, text
                    )
                    SELECT id, translation, book_number,
                           chapter, verse, text
                    FROM verses
                """)

            db.execute("""
                INSERT INTO app_settings(setting_key, setting_value)
                VALUES ('context_search_engine', 'fts5')
                ON CONFLICT(setting_key)
                DO UPDATE SET setting_value='fts5'
            """)

        except Exception:
            # Keep the application usable if FTS5 is unavailable.
            db.execute("""
                INSERT INTO app_settings(setting_key, setting_value)
                VALUES ('context_search_engine', 'like_fallback')
                ON CONFLICT(setting_key)
                DO UPDATE SET setting_value='like_fallback'
            """)

'''

database.write_text(source[:start] + replacement + source[end:])

Path("context_search.py").write_text(r'''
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
''')

Path("test_context_search.py").write_text(r'''
from database import initialize, get_stats
from context_search import search_bible_text, search_status

initialize()

status = search_status()
stats = get_stats()

assert status["engine"] in ("fts5", "like_fallback")
assert status["indexed_verses"] == status["total_verses"]

print("SEARCH ENGINE:", status["engine"])
print("INDEXED VERSES:", status["indexed_verses"])
print("DATABASE VERSES:", stats["verses"])
print("INDEX STATUS:", "PASS" if status["index_ready"] else "FAIL")

if status["engine"] == "fts5":
    print("FTS5 INDEX INITIALIZATION: PASS")
else:
    print("FTS5 unavailable; safe fallback enabled.")

print("CONTEXT SEARCH INITIALIZATION PASSED")
''')

print("Fast local Bible search files created.")

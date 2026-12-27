import sqlite3
from contextlib import contextmanager
from config import DATABASE_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS translations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'en',
    installed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS books (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    translation TEXT NOT NULL,
    book_number INTEGER NOT NULL,
    name TEXT NOT NULL,
    testament TEXT NOT NULL,
    chapters INTEGER NOT NULL,
    UNIQUE(translation, book_number)
);

CREATE TABLE IF NOT EXISTS verses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    translation TEXT NOT NULL,
    book_number INTEGER NOT NULL,
    book_name TEXT NOT NULL,
    chapter INTEGER NOT NULL,
    verse INTEGER NOT NULL,
    text TEXT NOT NULL,
    UNIQUE(translation, book_number, chapter, verse)
);

CREATE INDEX IF NOT EXISTS idx_verses_reference
ON verses(translation, book_number, chapter, verse);

CREATE INDEX IF NOT EXISTS idx_verses_text
ON verses(translation, text);

CREATE TABLE IF NOT EXISTS presentation_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    translation TEXT NOT NULL,
    book_name TEXT NOT NULL,
    chapter INTEGER NOT NULL,
    verse INTEGER NOT NULL,
    verse_text TEXT NOT NULL,
    displayed_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS app_settings (
    setting_key TEXT PRIMARY KEY,
    setting_value TEXT NOT NULL,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS translation_catalog (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'en',
    description TEXT DEFAULT '',
    license_status TEXT NOT NULL DEFAULT 'pending',
    package_url TEXT DEFAULT '',
    package_sha256 TEXT DEFAULT '',
    package_size INTEGER DEFAULT 0,
    catalog_enabled INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS translation_downloads (
    code TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'not_installed',
    downloaded_at TEXT,
    package_version TEXT DEFAULT '',
    last_error TEXT DEFAULT ''
);
"""

@contextmanager
def connection():
    conn = sqlite3.connect(str(DATABASE_PATH), timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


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
            total_verses = db.execute(
                "SELECT COUNT(*) FROM verses"
            ).fetchone()[0]
            missing_index_rows = db.execute("""
                SELECT COUNT(*)
                FROM verses v
                LEFT JOIN verse_search f ON f.rowid=v.id
                WHERE f.rowid IS NULL
            """).fetchone()[0]

            # Repair stale/partially populated full-text indexes without
            # touching the authoritative verses table.
            if indexed != total_verses or missing_index_rows:
                db.execute("DELETE FROM verse_search")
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


def get_stats():
    with connection() as db:
        return {
            "translations": db.execute(
                "SELECT COUNT(*) FROM translations WHERE installed=1"
            ).fetchone()[0],
            "books": db.execute(
                "SELECT COUNT(*) FROM books"
            ).fetchone()[0],
            "verses": db.execute(
                "SELECT COUNT(*) FROM verses"
            ).fetchone()[0],
        }

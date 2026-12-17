import json
import threading
from collections import OrderedDict
from copy import deepcopy
from database import connection

_CACHE_LOCK = threading.RLock()
_BIBLE_CACHE = OrderedDict()
_CACHE_LIMIT = 2048

def _clear_bible_cache():
    with _CACHE_LOCK:
        _BIBLE_CACHE.clear()

def _cached_bible_query(key, loader):
    with _CACHE_LOCK:
        if key in _BIBLE_CACHE:
            _BIBLE_CACHE.move_to_end(key)
            return deepcopy(_BIBLE_CACHE[key])
    result = loader()
    with _CACHE_LOCK:
        _BIBLE_CACHE[key] = deepcopy(result)
        _BIBLE_CACHE.move_to_end(key)
        while len(_BIBLE_CACHE) > _CACHE_LIMIT:
            _BIBLE_CACHE.popitem(last=False)
    return deepcopy(result)



def import_verses(translation, verses, translation_name=None):
    """Import Bible data as partial until a complete package is verified."""
    translation = translation.strip().upper()
    if not translation:
        raise ValueError("Translation code is required")

    records = list(verses)
    if not records:
        raise ValueError("No verses were supplied")

    imported = 0

    with connection() as db:
        db.execute("""
            INSERT INTO translations (code, name, language, installed)
            VALUES (?, ?, 'en', 0)
            ON CONFLICT(code) DO UPDATE SET
                name=excluded.name,
                installed=0
        """, (translation, translation_name or translation))

        for item in records:
            book_number = int(item["book_number"])
            book_name = str(item["book_name"]).strip()
            chapter = int(item["chapter"])
            verse = int(item["verse"])
            text = str(item["text"]).strip()

            if not book_name or not text:
                raise ValueError("Book name and verse text are required")
            if min(book_number, chapter, verse) < 1:
                raise ValueError("Invalid Bible reference")

            db.execute("""
                INSERT INTO verses (
                    translation, book_number, book_name,
                    chapter, verse, text
                )
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(translation, book_number, chapter, verse)
                DO UPDATE SET
                    book_name=excluded.book_name,
                    text=excluded.text
            """, (
                translation, book_number, book_name,
                chapter, verse, text
            ))
            imported += 1

        db.execute("""
            INSERT INTO books (
                translation, book_number, name, testament, chapters
            )
            SELECT ?, book_number, book_name,
                   CASE WHEN book_number <= 39
                   THEN 'Old Testament' ELSE 'New Testament' END,
                   MAX(chapter)
            FROM verses
            WHERE translation=?
            GROUP BY book_number, book_name
            ON CONFLICT(translation, book_number)
            DO UPDATE SET
                name=excluded.name,
                chapters=excluded.chapters
        """, (translation, translation))

        db.execute("""
            UPDATE translation_downloads
            SET status='partial',
                downloaded_at=NULL,
                last_error='Package has not passed completeness validation'
            WHERE code=?
        """, (translation,))

    _clear_bible_cache()
    return imported

def import_jsonl(file_path, translation, translation_name=None):
    def records():
        with open(file_path, "r", encoding="utf-8") as file:
            for line in file:
                if line.strip():
                    yield json.loads(line)

    return import_verses(translation, records(), translation_name)


def validate_translation_manifest(translation, manifest):
    """Validate all 66 books and every chapter against a package manifest."""
    translation = translation.strip().upper()

    if not isinstance(manifest, dict):
        raise ValueError("Invalid package manifest")
    if str(manifest.get("translation", "")).upper() != translation:
        raise ValueError("Manifest translation does not match")

    books = manifest.get("books")
    if not isinstance(books, list) or len(books) != 66:
        raise ValueError("Manifest must describe all 66 Bible books")

    expected = {}
    expected_books = {}

    for book in books:
        number = int(book["book_number"])
        name = str(book["book_name"]).strip()
        chapters = book.get("chapters")

        if number < 1 or number > 66 or not name:
            raise ValueError("Invalid book in manifest")
        if number in expected_books or not isinstance(chapters, list):
            raise ValueError("Duplicate or invalid book in manifest")

        expected_books[number] = name

        for chapter in chapters:
            chapter_number = int(chapter["chapter"])
            verse_count = int(chapter["verse_count"])
            key = (number, chapter_number)

            if chapter_number < 1 or verse_count < 1 or key in expected:
                raise ValueError("Invalid or duplicate chapter in manifest")

            expected[key] = verse_count

    if set(expected_books) != set(range(1, 67)):
        raise ValueError("Manifest does not contain all 66 book numbers")
    if len(expected) != 1189:
        raise ValueError("Manifest must describe all 1,189 chapters")

    with connection() as db:
        actual_books = db.execute("""
            SELECT book_number, name
            FROM books WHERE translation=?
        """, (translation,)).fetchall()

        if len(actual_books) != 66:
            raise ValueError("Imported Bible does not contain 66 books")

        for row in actual_books:
            if expected_books.get(row["book_number"]) != row["name"]:
                raise ValueError("Imported book names do not match manifest")

        actual_rows = db.execute("""
            SELECT book_number, chapter,
                   COUNT(*) AS verse_count,
                   MIN(verse) AS first_verse,
                   MAX(verse) AS last_verse
            FROM verses
            WHERE translation=?
            GROUP BY book_number, chapter
        """, (translation,)).fetchall()

        actual = {
            (row["book_number"], row["chapter"]): row
            for row in actual_rows
        }

        if set(actual) != set(expected):
            raise ValueError("Imported chapters do not match manifest")

        for key, expected_count in expected.items():
            row = actual[key]
            if (
                row["verse_count"] != expected_count
                or row["first_verse"] != 1
                or row["last_verse"] != expected_count
            ):
                raise ValueError(
                    f"Incomplete chapter: book {key[0]}, chapter {key[1]}"
                )

        total = sum(expected.values())
        actual_total = db.execute("""
            SELECT COUNT(*) FROM verses WHERE translation=?
        """, (translation,)).fetchone()[0]

        if total != actual_total:
            raise ValueError("Total verse count does not match manifest")

    return {
        "books": 66,
        "chapters": 1189,
        "verses": total,
    }


def mark_translation_installed(translation, manifest):
    """Only mark installed after full manifest validation."""
    translation = translation.strip().upper()
    stats = validate_translation_manifest(translation, manifest)

    with connection() as db:
        db.execute("""
            UPDATE translations
            SET installed=1
            WHERE code=?
        """, (translation,))

        db.execute("""
            INSERT INTO translation_downloads
                (code, status, downloaded_at, package_version, last_error)
            VALUES (?, 'installed', CURRENT_TIMESTAMP, ?, '')
            ON CONFLICT(code) DO UPDATE SET
                status='installed',
                downloaded_at=CURRENT_TIMESTAMP,
                package_version=excluded.package_version,
                last_error=''
        """, (translation, str(manifest.get("version", ""))))

    return {"success": True, "translation": translation, **stats}


def install_translation_jsonl(
    file_path, translation, manifest_path, expected_sha256,
    translation_name=None
):
    """Install a licensed JSONL package after checksum and manifest checks."""
    import hashlib
    import json
    import re

    translation = translation.strip().upper()
    expected_sha256 = str(expected_sha256).strip().lower()

    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise ValueError("A valid trusted SHA-256 checksum is required")

    with connection() as db:
        row = db.execute("""
            SELECT license_status FROM translation_catalog WHERE code=?
        """, (translation,)).fetchone()

    if not row or str(row["license_status"]).lower() not in (
        "approved", "public_domain_verified"
    ):
        raise ValueError("Translation licence has not been approved")

    digest = hashlib.sha256()
    with open(file_path, "rb") as package:
        for chunk in iter(lambda: package.read(1024 * 1024), b""):
            digest.update(chunk)

    if digest.hexdigest() != expected_sha256:
        raise ValueError("Package SHA-256 checksum does not match")

    with open(manifest_path, "r", encoding="utf-8") as file:
        manifest = json.load(file)

    import_jsonl(file_path, translation, translation_name)
    return mark_translation_installed(translation, manifest)


def get_verse(book_number, chapter, verse, translation="KJV"):
    translation = translation.strip().upper()
    key = ("verse", translation, book_number, chapter, verse)

    def load():
        with connection() as db:
            row = db.execute("""
                SELECT * FROM verses
                WHERE translation=? AND book_number=?
                AND chapter=? AND verse=?
            """, (translation, book_number, chapter, verse)).fetchone()
            return dict(row) if row else None

    return _cached_bible_query(key, load)


def get_chapter(book_number, chapter, translation="KJV"):
    translation = translation.strip().upper()
    key = ("chapter", translation, book_number, chapter)

    def load():
        with connection() as db:
            rows = db.execute("""
                SELECT * FROM verses
                WHERE translation=? AND book_number=? AND chapter=?
                ORDER BY verse
            """, (translation, book_number, chapter)).fetchall()
            return [dict(row) for row in rows]

    return _cached_bible_query(key, load)


def get_books(translation="KJV"):
    with connection() as db:
        rows = db.execute("""
            SELECT * FROM books
            WHERE translation=?
            ORDER BY book_number
        """, (translation.upper(),)).fetchall()

        return [dict(row) for row in rows]

def search_verses(query, translation="KJV", limit=50):
    query = query.strip()
    if not query:
        return []

    with connection() as db:
        rows = db.execute("""
            SELECT * FROM verses
            WHERE translation=? AND text LIKE ?
            ORDER BY book_number, chapter, verse
            LIMIT ?
        """, (translation.upper(), f"%{query}%", min(limit, 100))).fetchall()

        return [dict(row) for row in rows]

def get_passage(book_number, chapter, start_verse=1,
                end_verse=9999, translation="KJV"):
    with connection() as db:
        rows = db.execute("""
            SELECT * FROM verses
            WHERE translation=? AND book_number=?
            AND chapter=? AND verse BETWEEN ? AND ?
            ORDER BY verse
        """, (
            translation.upper(), book_number,
            chapter, start_verse, end_verse
        )).fetchall()

        return [dict(row) for row in rows]

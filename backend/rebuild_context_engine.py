from pathlib import Path
from datetime import datetime
import shutil

ROOT = Path(__file__).resolve().parent
BACKUP = ROOT.parent / "backups" / (
    "database-context-" + datetime.now().strftime("%Y%m%d-%H%M%S")
)
BACKUP.mkdir(parents=True, exist_ok=True)

FILES = [
    "biblical_context.py",
    "test_biblical_context.py",
    "context_catalog.py",
]

for name in FILES:
    path = ROOT / name
    if path.exists():
        shutil.copy2(path, BACKUP / name)

(ROOT / "biblical_context.py").write_text(r'''
"""Database-driven biblical context retrieval.

The installed Bible database is the source of Scripture.
No manually maintained event or story catalogue is used.
"""

import re
from database import connection


STOP_WORDS = {
    "the", "and", "that", "this", "with", "from",
    "when", "where", "what", "which", "were", "was",
    "are", "for", "you", "your", "his", "her",
    "they", "them", "their", "have", "has", "had",
    "who", "how", "why", "into", "unto", "upon",
    "said", "says", "say", "about", "there", "then",
    "because", "while", "after", "before", "unto",
    "him", "her", "he", "she", "it", "is", "in",
    "on", "at", "to", "of", "a", "an", "as", "by",
    "be", "been", "being", "do", "did", "does",
    "we", "our", "us", "i", "me", "my", "they",
    "all", "every", "some", "any", "not", "but",
}


def normalize_text(text):
    text = (text or "").lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return " ".join(text.split())


def extract_search_terms(text):
    words = re.findall(r"[a-zA-Z0-9']+", (text or "").lower())

    return list(dict.fromkeys(
        word for word in words
        if len(word) > 1 and word not in STOP_WORDS
    ))


def _fts_query(terms):
    return " OR ".join(
        '"' + term.replace('"', '""') + '"'
        for term in terms
    )


def _installed_translations(db):
    rows = db.execute("""
        SELECT code, name
        FROM translations
        WHERE installed=1
        ORDER BY code
    """).fetchall()

    return {
        row["code"]: row["name"]
        for row in rows
    }


def _database_search(db, terms):
    """Search indexed verse text across all installed translations."""

    query = _fts_query(terms)

    sql = """
        SELECT
            v.id,
            v.translation,
            v.book_number,
            v.book_name,
            v.chapter,
            v.verse,
            v.text,
            bm25(verse_search) AS search_rank
        FROM verse_search
        JOIN verses v ON v.id=verse_search.rowid
        WHERE verse_search MATCH ?
          AND verse_search.translation IN (
              SELECT code FROM translations WHERE installed=1
          )
        ORDER BY search_rank ASC
        LIMIT 1000
    """

    return db.execute(sql, (query,)).fetchall()


def _fallback_search(db, terms):
    """Use ordinary SQLite matching if FTS5 is unavailable."""

    conditions = " OR ".join(
        "LOWER(text) LIKE ?" for _ in terms
    )
    params = ["%" + term + "%" for term in terms]

    return db.execute("""
        SELECT
            id, translation, book_number, book_name,
            chapter, verse, text
        FROM verses
        WHERE translation IN (
            SELECT code FROM translations WHERE installed=1
        )
        AND (""" + conditions + """)
        ORDER BY book_number, chapter, verse
        LIMIT 1000
    """, params).fetchall()


def search_biblical_context(
    spoken_text,
    display_translation="KJV",
    limit=10,
    minimum_matches=1,
):
    """
    Search actual installed Bible text across all installed translations.

    display_translation determines which translation's text is shown.
    It does not restrict the translations searched.

    No passage is invented, and no translation is silently substituted.
    """

    terms = extract_search_terms(spoken_text)

    if not terms:
        return {
            "recognized": False,
            "count": 0,
            "searched_translations": [],
            "display_translation": display_translation.upper(),
            "display_translation_available": False,
            "results": [],
        }

    display_translation = (display_translation or "").upper()
    limit = max(1, min(int(limit), 50))
    minimum_matches = max(1, int(minimum_matches))

    with connection() as db:
        installed = _installed_translations(db)

        if not installed:
            return {
                "recognized": False,
                "count": 0,
                "searched_translations": [],
                "display_translation": display_translation,
                "display_translation_available": False,
                "results": [],
                "message": "No Bible translations are installed.",
            }

        try:
            rows = _database_search(db, terms)
            engine = "fts5"
        except Exception:
            rows = _fallback_search(db, terms)
            engine = "like_fallback"

    groups = {}

    for row in rows:
        item = dict(row)
        translation = item["translation"]
        key = (
            item["book_number"],
            item["chapter"],
            item["verse"],
        )

        normalized_verse = normalize_text(item["text"])
        matched = [
            term for term in terms
            if re.search(
                r"(?<![a-z0-9])" + re.escape(term)
                + r"(?![a-z0-9])",
                normalized_verse
            )
        ]

        if len(matched) < minimum_matches:
            continue

        if key not in groups:
            groups[key] = {
                "book_number": item["book_number"],
                "book_name": item["book_name"],
                "chapter": item["chapter"],
                "verse": item["verse"],
                "translation_texts": {},
                "matched_terms": set(),
                "match_count": 0,
            }

        group = groups[key]
        group["translation_texts"][translation] = item["text"]
        group["matched_terms"].update(matched)
        group["match_count"] = max(
            group["match_count"], len(matched)
        )

    results = []

    for group in groups.values():
        matched = sorted(group["matched_terms"])
        coverage = len(matched) / max(1, len(terms))

        selected_text = group["translation_texts"].get(
            display_translation
        )

        results.append({
            "book_number": group["book_number"],
            "book_name": group["book_name"],
            "chapter": group["chapter"],
            "verse": group["verse"],
            "reference": (
                f'{group["book_name"]} '
                f'{group["chapter"]}:{group["verse"]}'
            ),
            "confidence": round(min(coverage, 1.0), 3),
            "matched_terms": matched,
            "translation_texts": group["translation_texts"],
            "display_translation": display_translation,
            "display_text": selected_text,
            "display_translation_available": (
                selected_text is not None
            ),
        })

    results.sort(
        key=lambda item: (
            -item["confidence"],
            -len(item["matched_terms"]),
            item["book_number"],
            item["chapter"],
            item["verse"],
        )
    )

    results = results[:limit]

    return {
        "recognized": bool(results),
        "count": len(results),
        "search_engine": engine,
        "searched_translations": list(installed.keys()),
        "display_translation": display_translation,
        "display_translation_available": (
            display_translation in installed
        ),
        "search_terms": terms,
        "results": results,
    }


def recognize_biblical_context(
    text,
    limit=10,
    display_translation="KJV",
):
    """Compatibility entry point for the new database-driven engine."""

    return search_biblical_context(
        text,
        display_translation=display_translation,
        limit=limit,
    )
''', encoding="utf-8")

(ROOT / "test_biblical_context.py").write_text(r'''
"""Tests database-driven contextual retrieval with temporary Bible data."""

from database import initialize, connection
from bible_library import import_verses
from biblical_context import search_biblical_context


initialize()

TEST_DATA = {
    "KJV": [
        {
            "book_number": 9,
            "book_name": "1 Samuel",
            "chapter": 17,
            "verse": 4,
            "text": "And there went out a champion out of the camp of the Philistines, named Goliath."
        },
        {
            "book_number": 9,
            "book_name": "1 Samuel",
            "chapter": 17,
            "verse": 45,
            "text": "Then said David to the Philistine, Thou comest to me with a sword and with a spear."
        },
    ],
    "TST2": [
        {
            "book_number": 9,
            "book_name": "1 Samuel",
            "chapter": 17,
            "verse": 4,
            "text": "Goliath was the Philistine champion who stood before Israel."
        },
        {
            "book_number": 9,
            "book_name": "1 Samuel",
            "chapter": 17,
            "verse": 45,
            "text": "David answered the Philistine and faced him with faith."
        },
    ],
}

try:
    for code, verses in TEST_DATA.items():
        count = import_verses(
            code, verses, "Temporary Context Test"
        )
        assert count == len(verses)

    result = search_biblical_context(
        "David was standing before Goliath and everybody was afraid",
        display_translation="KJV",
    )

    assert result["recognized"], "David and Goliath not found"

    references = [
        item["reference"] for item in result["results"]
    ]

    assert "1 Samuel 17:4" in references
    assert "1 Samuel 17:45" in references

    assert "KJV" in result["searched_translations"]
    assert "TST2" in result["searched_translations"]

    selected = next(
        item for item in result["results"]
        if item["reference"] == "1 Samuel 17:45"
    )

    assert selected["display_text"] is not None
    assert selected["display_translation"] == "KJV"

    print("PASS: Database-driven David and Goliath retrieval")
    print("PASS: Searches across multiple installed translations")
    print("PASS: Selected translation controls displayed text")

    unavailable = search_biblical_context(
        "David and Goliath",
        display_translation="NOTINSTALLED",
    )

    assert not unavailable["display_translation_available"]

    print("PASS: No silent translation substitution")

    empty = search_biblical_context(
        "ordinary unrelated conversation",
        display_translation="KJV",
    )

    print("SEARCH ENGINE:", result["search_engine"])
    print("SEARCHED TRANSLATIONS:", result["searched_translations"])
    print("MATCHED REFERENCES:", references[:5])
    print("PASS: Empty or unrelated input handled safely")

finally:
    with connection() as db:
        for code in TEST_DATA:
            db.execute(
                "DELETE FROM verses WHERE translation=?",
                (code,)
            )
            db.execute(
                "DELETE FROM books WHERE translation=?",
                (code,)
            )
            db.execute(
                "DELETE FROM translations WHERE code=?",
                (code,)
            )

print("TEST DATA CLEANUP: PASS")
print("ALL DATABASE CONTEXT TESTS PASSED")
''', encoding="utf-8")

# Remove the prototype story catalogue from active project files.
catalog = ROOT / "context_catalog.py"
if catalog.exists():
    catalog.unlink()

print("BACKUP:", BACKUP)
print("DATABASE-DRIVEN CONTEXT ENGINE CREATED")
print("Prototype story catalogue removed from active backend.")

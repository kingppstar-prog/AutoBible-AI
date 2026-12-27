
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



def _installed_translations(db, include_partial=False):
    if include_partial:
        rows = db.execute("""
            SELECT t.code, t.name
            FROM translations t
            WHERE EXISTS (
                SELECT 1 FROM verses v WHERE v.translation=t.code
            )
            ORDER BY t.code
        """).fetchall()
    else:
        rows = db.execute("""
            SELECT t.code, t.name
            FROM translations t
            WHERE t.installed=1
              AND EXISTS (
                  SELECT 1 FROM verses v WHERE v.translation=t.code
              )
            ORDER BY t.code
        """).fetchall()

    return {row["code"]: row["name"] for row in rows}


def _database_search(db, terms, include_partial=False):
    query = _fts_query(terms)

    sql = """
        SELECT v.id, v.translation, v.book_number, v.book_name,
               v.chapter, v.verse, v.text,
               bm25(verse_search) AS search_rank
        FROM verse_search
        JOIN verses v ON v.id=verse_search.rowid
        WHERE verse_search MATCH ?
          AND verse_search.translation IN (
              SELECT t.code FROM translations t
              WHERE (t.installed=1 OR (?=1 AND t.installed=0))
                AND EXISTS (
                    SELECT 1 FROM verses v2
                    WHERE v2.translation=t.code
                )
          )
        ORDER BY search_rank ASC
    """
    return db.execute(sql, (query, int(include_partial))).fetchall()


def _fallback_search(db, terms, include_partial=False):
    conditions = " OR ".join(
        "LOWER(text) LIKE ?" for _ in terms
    )
    params = [int(include_partial)]
    params.extend("%" + term + "%" for term in terms)

    return db.execute("""
        SELECT id, translation, book_number, book_name,
               chapter, verse, text
        FROM verses
        WHERE translation IN (
            SELECT t.code FROM translations t
            WHERE (t.installed=1 OR (?=1 AND t.installed=0))
              AND EXISTS (
                  SELECT 1 FROM verses v2
                  WHERE v2.translation=t.code
              )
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
    include_partial=False,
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
        installed = _installed_translations(db, include_partial)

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
            rows = _database_search(db, terms, include_partial)
            engine = "fts5"
            # A stale or incompatible FTS index can return no rows without
            # raising an error. Retry against the verses table in that case.
            if not rows:
                rows = _fallback_search(db, terms, include_partial)
                engine = "like_fallback"
        except Exception:
            rows = _fallback_search(db, terms, include_partial)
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
                "search_rank": item.get("search_rank"),
            }

        group = groups[key]
        group["translation_texts"][translation] = item["text"]
        group["matched_terms"].update(matched)
        group["match_count"] = max(
            group["match_count"], len(matched)
        )

        rank = item.get("search_rank")
        if rank is not None:
            previous_rank = group.get("search_rank")
            if previous_rank is None or rank < previous_rank:
                group["search_rank"] = rank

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
            (
                item.get("search_rank")
                if item.get("search_rank") is not None
                else float("inf")
            ),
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

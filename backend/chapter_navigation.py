"""Shared chapter loading and contextual verse navigation."""
import re
import threading

from bible_library import get_chapter, get_passage
from reference_parser import parse_reference
from presentation_state import set_preview

_LOCK = threading.RLock()
_STATE = {
    "translation": "KJV",
    "book_number": None,
    "book_name": None,
    "chapter": None,
    "verses": [],
    "selected_start": None,
    "selected_end": None,
    "range_start": None,
    "range_end": None,
}

NUMBERS = {
    "one": 1, "first": 1, "two": 2, "second": 2,
    "three": 3, "third": 3, "four": 4, "fourth": 4,
    "five": 5, "fifth": 5, "six": 6, "sixth": 6,
    "seven": 7, "seventh": 7, "eight": 8, "eighth": 8,
    "nine": 9, "ninth": 9, "ten": 10, "tenth": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "twenty": 20, "twenty-one": 21, "twenty-two": 22,
    "twenty-three": 23, "twenty-four": 24,
    "twenty-five": 25, "twenty-six": 26,
    "twenty-seven": 27, "twenty-eight": 28,
    "twenty-nine": 29, "thirty": 30,
    "thirty-one": 31, "forty": 40, "fifty": 50,
}


def _number(value):
    value = str(value).strip().lower()
    return int(value) if value.isdigit() else NUMBERS.get(value)



# FAST_IN_MEMORY_SELECTION

def _select(start, end=None):
    """Select a verse directly from the already-loaded chapter."""
    selected = [
        verse for verse in _STATE["verses"]
        if int(verse["verse"]) == int(start)
    ]

    if not selected:
        raise ValueError("Selected verse is unavailable.")

    if end is not None:
        _STATE["range_end"] = end

    if _STATE.get("range_start") is None:
        _STATE["range_start"] = start

    range_end = _STATE.get("range_end") or start

    _STATE["selected_start"] = start
    _STATE["selected_end"] = range_end

    set_preview(selected, _STATE["translation"])

    return {
        "success": True,
        "translation": _STATE["translation"],
        "book_number": _STATE["book_number"],
        "book_name": _STATE["book_name"],
        "chapter": _STATE["chapter"],
        "chapter_verses": list(_STATE["verses"]),
        "selected_start": start,
        "selected_end": range_end,
        "range_start": _STATE.get("range_start", start),
        "range_end": range_end,
        "selected_verses": selected,
    }


def load_reference(reference, translation="KJV"):
    parsed = parse_reference(reference) if isinstance(reference, str) else reference
    if not parsed:
        return {"success": False, "error": "Could not recognize scripture reference."}

    try:
        book = int(parsed["book_number"])
        chapter = int(parsed["chapter"])
        start = int(parsed.get("verse") or 1)
        end = int(parsed.get("end_verse") or start)
    except (KeyError, TypeError, ValueError):
        return {"success": False, "error": "Invalid scripture reference."}

    if parsed.get("end_chapter") not in (None, chapter):
        return {"success": False, "error": "Cross-chapter ranges are not supported yet."}
    if start < 1 or end < start:
        return {"success": False, "error": "Invalid verse range."}

    translation = str(translation or "KJV").upper()
    chapter_data = get_chapter(book, chapter, translation)
    if not chapter_data:
        return {"success": False, "error": "Chapter not found in this translation."}

    maximum = max(int(v["verse"]) for v in chapter_data)
    if end > maximum:
        return {"success": False, "error": "Requested verse is outside this chapter."}

    with _LOCK:
        _STATE.update({
            "translation": translation,
            "book_number": book,
            "book_name": chapter_data[0].get("book_name", ""),
            "chapter": chapter,
            "verses": chapter_data,
            "range_start": start,
            "range_end": end,
        })
        return _select(start, end)



def get_current_chapter():
    """Return chapter navigation state without modifying Preview."""
    with _LOCK:
        if not _STATE["verses"]:
            return {"success": True, "loaded": False}

        current = _STATE["selected_start"]
        selected = [
            verse for verse in _STATE["verses"]
            if int(verse["verse"]) == int(current)
        ]

        return {
            "success": True,
            "loaded": True,
            "translation": _STATE["translation"],
            "book_number": _STATE["book_number"],
            "book_name": _STATE["book_name"],
            "chapter": _STATE["chapter"],
            "chapter_verses": list(_STATE["verses"]),
            "selected_start": current,
            "selected_end": _STATE.get("range_end") or current,
            "range_start": _STATE.get("range_start") or current,
            "range_end": _STATE.get("range_end") or current,
            "selected_verses": selected,
        }

def select_verses(start, end=None):
    with _LOCK:
        if not _STATE["verses"]:
            return {"success": False, "error": "No chapter is loaded."}
        try:
            start = int(start)
            end = int(end if end is not None else start)
        except (TypeError, ValueError):
            return {"success": False, "error": "Verse numbers must be integers."}

        maximum = max(int(v["verse"]) for v in _STATE["verses"])
        if start < 1 or end < start or end > maximum:
            return {"success": False, "error": "Invalid verse selection."}
        _STATE["range_start"] = start
        _STATE["range_end"] = end
        return _select(start, end)


def navigate(direction):
    with _LOCK:
        if not _STATE["verses"]:
            return {"success": False, "error": "No chapter is loaded."}

        direction = str(direction).lower()
        if direction in ("next", "forward"):
            target = _STATE["selected_start"] + 1
        elif direction in ("previous", "prev", "back"):
            target = _STATE["selected_start"] - 1
        else:
            return {"success": False, "error": "Use next or previous."}

        maximum = max(int(v["verse"]) for v in _STATE["verses"])
        if target < 1 or target > maximum:
            return {"success": False, "error": "No more verses in that direction."}
        return _select(target)


def prepare_transcript(text, translation="KJV"):
    """Recognize only short, standalone verse-navigation commands."""
    normalized = re.sub(r"[^a-z0-9\\s-]", " ", str(text or "").lower())
    normalized = re.sub(r"\\s+", " ", normalized).strip()

    with _LOCK:
        if not _STATE["verses"]:
            return None
        if str(translation).upper() != _STATE["translation"]:
            return None

        current = _STATE["selected_start"]
        target = None

        if normalized in ("next", "next verse", "the next verse",
                          "go to the next verse", "move to the next verse"):
            target = current + 1
        elif normalized in ("previous", "previous verse", "the previous verse",
                            "go to the previous verse", "back one verse"):
            target = _STATE["selected_start"] - 1
        else:
            match = re.fullmatch(
                r"(?:please )?(?:(?:go )?back to |go to |return to |"
                r"move to |jump to )?(?:the )?(?:verse )?"
                r"([a-z0-9-]+)", normalized
            )
            if match:
                target = _number(match.group(1))

        if target is None or target < 1:
            return None

        maximum = max(int(v["verse"]) for v in _STATE["verses"])
        if target > maximum:
            return None

        return "{} {}:{}".format(
            _STATE["book_name"], _STATE["chapter"], target
        )


def sync_candidate(result):
    candidate = (result or {}).get("primary_candidate")
    if not candidate:
        return None
    reference = candidate.get("raw_reference") or {
        "book_number": candidate.get("book_number"),
        "chapter": candidate.get("chapter"),
        "verse": candidate.get("verse"),
    }
    loaded = load_reference(
        reference, result.get("selected_translation", "KJV")
    )
    if loaded.get("success"):
        candidate["passage"] = loaded["selected_verses"]
    return loaded


def is_projected_scripture_reading(text):
    """Detect when speech substantially matches the Scripture on the audience screen."""
    import re
    from collections import Counter
    from presentation_state import get_state
    from reference_parser import extract_references

    raw = str(text or "").strip()
    if not raw:
        return False

    normalized = re.sub(r"[^a-z0-9\s-]", " ", raw.lower())
    normalized = re.sub(r"\s+", " ", normalized).strip()

    # Explicit navigation commands must never be suppressed.
    commands = {
        "next", "next verse", "the next verse",
        "previous", "previous verse", "the previous verse",
        "back one verse", "go to the next verse",
        "go to the previous verse",
    }
    if normalized in commands or re.fullmatch(
        r"(?:(?:please )?(?:go )?back to |(?:please )?(?:go to |return to |move to |jump to )?)"
        r"(?:the )?(?:verse )?[a-z0-9-]+",
        normalized,
    ):
        return False

    # A newly spoken, named Bible reference must still be detected.
    try:
        if extract_references(raw):
            return False
    except Exception:
        pass

    spoken = re.findall(r"[a-z0-9]+", normalized)
    if len(spoken) < 5:
        return False

    audience = get_state().get("audience")
    if not audience:
        return False

    spoken_counts = Counter(spoken)
    spoken_total = sum(spoken_counts.values())

    for verse in audience.get("verses", []):
        verse_text = str(verse.get("text", ""))
        displayed = re.findall(r"[a-z0-9]+", verse_text.lower())
        displayed_counts = Counter(displayed)

        matched = sum(
            min(count, displayed_counts[word])
            for word, count in spoken_counts.items()
        )

        if matched / spoken_total >= 0.80:
            return True

    return False

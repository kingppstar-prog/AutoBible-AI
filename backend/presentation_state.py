import threading
from database import connection

_LOCK = threading.RLock()

_state = {
    "preview": None,
    "audience": None,
    "updated": False
}

def set_preview(verses, translation="KJV"):
    global _state

    if not verses:
        raise ValueError("Cannot preview an empty passage")

    with _LOCK:
        _state["preview"] = {
            "verses": verses,
            "translation": translation.upper()
        }
        _state["updated"] = True
        return get_state()

def display_preview():
    global _state

    with _LOCK:
        preview = _state["preview"]

        if not preview:
            raise ValueError("There is no passage in Preview")

        _state["audience"] = {
            "verses": list(preview["verses"]),
            "translation": preview["translation"]
        }
        _state["updated"] = True

        with connection() as db:
            for verse in preview["verses"]:
                db.execute("""
                    INSERT INTO presentation_history (
                        translation, book_name, chapter,
                        verse, verse_text
                    ) VALUES (?, ?, ?, ?, ?)
                """, (
                    preview["translation"],
                    verse["book_name"],
                    verse["chapter"],
                    verse["verse"],
                    verse["text"]
                ))

        return get_state()

def clear_audience():
    with _LOCK:
        _state["audience"] = None
        _state["updated"] = True
        return get_state()

def clear_preview():
    with _LOCK:
        _state["preview"] = None
        _state["updated"] = True
        return get_state()

def get_state():
    with _LOCK:
        return {
            "preview": _state["preview"],
            "audience": _state["audience"],
            "updated": _state["updated"]
        }

def get_history(limit=50):
    with connection() as db:
        rows = db.execute("""
            SELECT * FROM presentation_history
            ORDER BY id DESC LIMIT ?
        """, (min(max(int(limit), 1), 200),)).fetchall()

        return [dict(row) for row in rows]

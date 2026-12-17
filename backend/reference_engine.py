from reference_parser import parse_reference
from bible_library import get_verse, get_passage

def resolve_reference(reference, translation="KJV"):
    parsed = (
        parse_reference(reference)
        if isinstance(reference, str)
        else reference
    )

    if not parsed:
        return {
            "success": False,
            "error": "Could not recognize scripture reference"
        }

    book_number = parsed["book_number"]
    chapter = parsed["chapter"]
    verse = parsed["verse"]

    # A chapter-only reference defaults to its first verse.
    if verse is None:
        verse = 1

    end_chapter = parsed.get("end_chapter")
    end_verse = parsed.get("end_verse")

    if end_chapter and end_chapter != chapter:
        return {
            "success": False,
            "error": "Cross-chapter passages are not supported yet",
        }

    verses = get_passage(
        book_number,
        chapter,
        verse,
        end_verse if end_verse is not None else verse,
        translation,
    )

    if not verses:
        return {
            "success": False,
            "error": "Passage not found. Check that this translation is installed.",
            "reference": parsed
        }

    return {
        "success": True,
        "reference": parsed,
        "translation": translation.upper(),
        "verses": verses
    }

def resolve_and_preview(reference, translation="KJV"):
    from presentation_state import set_preview

    result = resolve_reference(reference, translation)

    if result["success"]:
        set_preview(result["verses"], translation)

    return result

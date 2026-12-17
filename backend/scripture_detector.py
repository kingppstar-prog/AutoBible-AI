from reference_parser import extract_references
from reference_engine import resolve_reference

def detect_scriptures(text, translation="KJV"):
    references = extract_references(text)
    results = []

    for reference in references:
        resolved = resolve_reference(reference, translation)

        results.append({
            "reference": reference,
            "success": resolved["success"],
            "passage": resolved.get("verses", []),
            "error": resolved.get("error")
        })

    return {
        "recognized": len(references) > 0,
        "count": len(references),
        "results": results
    }

def detect_best_scripture(text, translation="KJV"):
    result = detect_scriptures(text, translation)

    for item in result["results"]:
        if item["success"]:
            return item

    return None

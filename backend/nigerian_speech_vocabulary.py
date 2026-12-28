"""Offline Nigerian English and Pidgin vocabulary hints."""

import json
from pathlib import Path

VOCABULARY_FILE = Path(__file__).with_name(
    "nigerian_speech_vocabulary.json"
)

def get_speech_prompt():
    """Build a concise recognition prompt from the editable vocabulary."""
    try:
        data = json.loads(VOCABULARY_FILE.read_text(encoding="utf-8"))
        categories = data.get("categories", {})
        terms = []

        if isinstance(categories, dict):
            for values in categories.values():
                if isinstance(values, list):
                    terms.extend(
                        str(value).strip()
                        for value in values
                        if str(value).strip()
                    )

        unique_terms = list(dict.fromkeys(terms))
        return (
            "Nigerian English and Nigerian Pidgin speech. "
            "Recognise Nigerian church expressions, names, "
            "Bible books and biblical places. Vocabulary: "
            + ", ".join(unique_terms[:100])
        )
    except (OSError, ValueError, TypeError):
        return (
            "Nigerian English, Nigerian Pidgin, church expressions "
            "and Bible terminology."
        )

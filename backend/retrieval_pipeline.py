"""Unified scripture retrieval for AutoBible AI.

Priority:
1. Explicit spoken or written Bible references.
2. Database-driven keyword/context retrieval.
3. Optional local semantic retrieval.

Results are grouped by reference and displayed only in the selected
translation. No automatic translation substitution is allowed.
"""

import inspect

from reference_parser import extract_references
from biblical_context import search_biblical_context
from semantic_context import semantic_search


_SCRIPTURE_INTENT_PATTERNS = (
    r"\b(?:turn to|open to|go to|read from|look at)\s+(?:the\s+)?(?:book of\s+)?",
    r"\b(?:what|which)\s+(?:does|do)\s+(?:the\s+)?(?:bible|scripture|word of god)\s+(?:say|teach|tell)\b",
    r"\b(?:the\s+)?(?:bible|scripture|word of god)\s+(?:says|teaches|tells us|mentions)\b",
    r"\b(?:bible|scripture)\s+(?:passage|verse|reference)\s+(?:about|on|for)\b",
    r"\b(?:passage|scripture|verse)\s+(?:about|on|for)\b",
    r"\b(?:according to|as written in)\s+(?:the\s+)?(?:bible|scripture)\b",
    r"\b(?:chapter and verse|bible reference|scripture reference)\b",
    r"\b(?:david and goliath|good samaritan|prodigal son|noah['’]?s ark|feeding of the five thousand|crossing of the red sea|ten commandments)\b",
)


def has_scripture_search_intent(text):
    """Require a Scripture-specific cue for broad topical retrieval.

    Explicit book/chapter/verse references are always eligible. General sermon
    words such as 'faith', 'Jesus' or 'hope' alone are not search commands.
    """
    value = str(text or "").strip()
    if not value:
        return False
    try:
        if extract_references(value):
            return True
    except Exception:
        pass

    import re
    return any(re.search(pattern, value, re.IGNORECASE)
               for pattern in _SCRIPTURE_INTENT_PATTERNS)


def is_scripture_search_request(path, text):
    """Return true for explicit Explore searches or Scripture-intent speech."""
    if str(path or "").split("?", 1)[0].rstrip("/") == "/api/context/suggest":
        return bool(str(text or "").strip())
    return has_scripture_search_intent(text)


def _supported_call(function, query, extra=None):
    """Call a retrieval function with only supported keyword arguments."""
    extra = extra or {}

    try:
        signature = inspect.signature(function)
        parameters = signature.parameters
        accepts_kwargs = any(
            item.kind == inspect.Parameter.VAR_KEYWORD
            for item in parameters.values()
        )

        kwargs = {
            key: value
            for key, value in extra.items()
            if accepts_kwargs or key in parameters
        }
        return function(query, **kwargs)
    except (TypeError, ValueError):
        return function(query)


def _reference_key(item):
    try:
        book = int(item["book_number"])
        chapter = int(item["chapter"])
        raw_verse = item.get("verse")
        verse = int(raw_verse) if raw_verse is not None else 0
        return book, chapter, verse
    except (KeyError, TypeError, ValueError):
        return None


def _number(value, default=0.0):
    try:
        result = float(value)
        if result != result or result in (float("inf"), float("-inf")):
            return default
        return result
    except (TypeError, ValueError):
        return default


def _normalized_score(value):
    return max(0.0, min(1.0, _number(value)))


def _new_result(key, selected_translation):
    return {
        "book_number": key[0],
        "chapter": key[1],
        "verse": key[2],
        "score": 0.0,
        "keyword_score": 0.0,
        "semantic_score": 0.0,
        "direct_reference": False,
        "sources": [],
        "matched_translations": [],
        "display_translation": selected_translation,
        "display_text": None,
        "display_translation_available": False,
        "raw_reference": None,
    }


def _merge_translation_names(target, names):
    for name in names or []:
        if name and name not in target:
            target.append(name)


def _merge_text(result, item, selected_translation):
    """Accept display text only when it belongs to the selected version."""
    translation = item.get("display_translation")

    if (
        translation == selected_translation
        and item.get("display_translation_available", True)
        and item.get("display_text") is not None
    ):
        result["display_text"] = item["display_text"]
        result["display_translation_available"] = True


def retrieve_scriptures(
    transcript,
    selected_translation="KJV",
    provider=None,
    limit=10,
    minimum_semantic_similarity=0.25,
    include_keyword=True,
    include_semantic=True,
    include_verse_recognition=True,
    include_event_recognition=True,
):
    """Run all available scripture recognition methods.

    Explicit references are always prioritized. Keyword retrieval remains
    available when no semantic model is installed.
    """
    if not isinstance(transcript, str) or not transcript.strip():
        return {
            "success": True,
            "query": "",
            "selected_translation": selected_translation,
            "results": [],
            "methods_used": [],
            "semantic_available": provider is not None,
            "verse_recognition_enabled": include_verse_recognition,
            "event_recognition_enabled": include_event_recognition,
            "primary_candidate": None,
            "multiple_results": [],
            "selection_status": "no_candidate",
            "ambiguous": False,
            "score_gap": None,
        }

    query = transcript.strip()
    grouped = {}
    methods = []

    # 1. Direct reference recognition.
    try:
        references = (
            extract_references(query) or []
            if include_verse_recognition else []
        )
    except Exception:
        references = []

    for reference in references:
        key = _reference_key(reference)
        if key is None:
            continue

        result = grouped.setdefault(
            key, _new_result(key, selected_translation)
        )
        result["direct_reference"] = True
        result["score"] = 1.0
        result["raw_reference"] = reference
        if "direct_reference" not in result["sources"]:
            result["sources"].append("direct_reference")

    if references:
        methods.append("direct_reference")

    # 2. Database-driven keyword/context retrieval.
    # Keyword search is the core offline Scripture-search engine. It must
    # remain available even when optional event/semantic recognition is off.
    if include_keyword:
        try:
            keyword_response = _supported_call(
                search_biblical_context,
                query,
                {
                    "display_translation": selected_translation,
                    "limit": max(10, int(limit) * 5),
                },
            ) or []

            # Context engine returns a response dictionary.
            # Extract its actual results before ranking them.
            if isinstance(keyword_response, dict):
                keyword_results = keyword_response.get("results", []) or []
            else:
                keyword_results = keyword_response


            if keyword_results:
                methods.append("keyword")

            for item in keyword_results:
                key = _reference_key(item)
                if key is None:
                    continue

                result = grouped.setdefault(
                    key, _new_result(key, selected_translation)
                )

                score = _normalized_score(item.get("score", item.get("confidence", 0)))
                result["keyword_score"] = max(
                    result["keyword_score"], score
                )
                result["sources"].append("keyword")
                _merge_translation_names(
                    result["matched_translations"],
                    item.get("matched_translations"),
                )
                _merge_text(result, item, selected_translation)

        except Exception as exc:
            keyword_error = str(exc)
        else:
            keyword_error = None
    else:
        keyword_error = None

    # 3. Optional semantic retrieval.
    semantic_error = None
    if include_semantic and include_event_recognition and provider is not None:
        try:
            semantic_results = semantic_search(
                query,
                provider,
                selected_translation=selected_translation,
                limit=max(10, int(limit) * 5),
                minimum_similarity=minimum_semantic_similarity,
            ) or []

            if semantic_results:
                methods.append("semantic")

            for item in semantic_results:
                key = _reference_key(item)
                if key is None:
                    continue

                result = grouped.setdefault(
                    key, _new_result(key, selected_translation)
                )

                score = _normalized_score(item.get("score"))
                result["semantic_score"] = max(
                    result["semantic_score"], score
                )
                result["sources"].append("semantic")
                _merge_translation_names(
                    result["matched_translations"],
                    item.get("matched_translations"),
                )
                _merge_text(result, item, selected_translation)

        except Exception as exc:
            semantic_error = str(exc)

    # 4. Calculate combined scores.
    for result in grouped.values():
        result["sources"] = list(dict.fromkeys(result["sources"]))
        result["matched_translations"].sort()

        combined = (
            0.40 * result["keyword_score"]
            + 0.60 * result["semantic_score"]
        )

        if result["direct_reference"]:
            result["score"] = 1.0
        else:
            result["score"] = combined

        result["score"] = round(result["score"], 5)
        result["keyword_score"] = round(result["keyword_score"], 5)
        result["semantic_score"] = round(result["semantic_score"], 5)

    # 5. Resolve suggestions in the operator's selected translation.
    from reference_engine import resolve_reference

    for result in grouped.values():
        reference = result.get("raw_reference") or {
            "book_number": result["book_number"],
            "chapter": result["chapter"],
            "verse": result["verse"],
        }

        try:
            resolved = resolve_reference(reference, selected_translation)
        except Exception as exc:
            resolved = {"success": False, "error": str(exc)}

        result["passage_available"] = bool(resolved.get("success"))
        result["passage"] = (
            resolved.get("verses", [])
            if resolved.get("success") else []
        )
        result["passage_translation"] = (
            selected_translation if resolved.get("success") else None
        )

        if not resolved.get("success"):
            result["passage_error"] = resolved.get(
                "error", "Passage unavailable in selected translation."
            )

    # 6. Rank candidates. Availability is required for primary selection.
    results = list(grouped.values())
    results.sort(
        key=lambda item: (
            item["direct_reference"],
            item["score"],
            len(item["sources"]),
            item["passage_available"],
            -item["book_number"],
            -item["chapter"],
            -item["verse"],
        ),
        reverse=True,
    )

    results = results[:max(1, int(limit))]

    eligible = [
        item for item in results
        if item.get("passage_available")
        and item.get("passage")
    ]

    primary_candidate = None
    multiple_results = list(results)
    selection_status = "no_candidate"
    ambiguity = False
    score_gap = None

    if eligible:
        best = eligible[0]
        second = eligible[1] if len(eligible) > 1 else None

        if second is not None:
            score_gap = round(
                max(0.0, best["score"] - second["score"]), 5
            )

        # A small score difference is not enough to choose automatically.
        # Direct-reference ties are therefore always treated as ambiguous.
        ambiguity_threshold = 0.04

        if second is not None and score_gap <= ambiguity_threshold:
            ambiguity = True
            selection_status = "ambiguous"
            best["selection_reason"] = "Top candidates are too close to choose safely."
            second["selection_reason"] = "Top candidates are too close to choose safely."
        else:
            primary_candidate = best
            selection_status = "ready"
            best["selection_reason"] = (
                "Highest-ranked available candidate with a clear lead."
            )
            multiple_results = [
                item for item in results if item is not best
            ]

    response = {
        "success": True,
        "query": query,
        "selected_translation": selected_translation,
        "results": results,
        "primary_candidate": primary_candidate,
        "multiple_results": multiple_results,
        "selection_status": selection_status,
        "ambiguous": ambiguity,
        "score_gap": score_gap,
        "methods_used": list(dict.fromkeys(methods)),
        "semantic_available": provider is not None,
        "verse_recognition_enabled": include_verse_recognition,
        "event_recognition_enabled": include_event_recognition,
    }

    if keyword_error:
        response["keyword_warning"] = keyword_error
    if semantic_error:
        response["semantic_warning"] = semantic_error

    return response


def retrieval_status(provider=None):
    """Report available retrieval components without loading the model."""
    return {
        "direct_reference_parser": True,
        "keyword_context_engine": True,
        "semantic_provider_supplied": provider is not None,
        "semantic_engine": "available" if provider else "not_loaded",
    }

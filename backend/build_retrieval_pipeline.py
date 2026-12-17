from pathlib import Path
from datetime import datetime
import shutil

ROOT = Path(__file__).resolve().parent
BACKUP = ROOT.parent / "backups" / (
    "retrieval-pipeline-" + datetime.now().strftime("%Y%m%d-%H%M%S")
)
BACKUP.mkdir(parents=True, exist_ok=True)

FILES = [
    "retrieval_pipeline.py",
    "test_retrieval_pipeline.py",
]

for name in FILES:
    path = ROOT / name
    if path.exists():
        shutil.copy2(path, BACKUP / name)

print("BACKUP:", BACKUP)

(ROOT / "retrieval_pipeline.py").write_text(r'''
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
        verse = int(item["verse"])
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
        }

    query = transcript.strip()
    grouped = {}
    methods = []

    # 1. Direct reference recognition.
    try:
        references = extract_references(query) or []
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
    if include_keyword:
        try:
            keyword_results = _supported_call(
                search_biblical_context,
                query,
                {
                    "selected_translation": selected_translation,
                    "translation": selected_translation,
                    "limit": max(10, int(limit) * 5),
                },
            ) or []

            if keyword_results:
                methods.append("keyword")

            for item in keyword_results:
                key = _reference_key(item)
                if key is None:
                    continue

                result = grouped.setdefault(
                    key, _new_result(key, selected_translation)
                )

                score = _normalized_score(item.get("score"))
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
    if include_semantic and provider is not None:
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

    # 4. Combined ranking. Direct references always lead.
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
        result["keyword_score"] = round(
            result["keyword_score"], 5
        )
        result["semantic_score"] = round(
            result["semantic_score"], 5
        )

    results = list(grouped.values())
    results.sort(
        key=lambda item: (
            item["direct_reference"],
            item["score"],
            len(item["sources"]),
        ),
        reverse=True,
    )

    results = results[:max(1, int(limit))]

    response = {
        "success": True,
        "query": query,
        "selected_translation": selected_translation,
        "results": results,
        "methods_used": list(dict.fromkeys(methods)),
        "semantic_available": provider is not None,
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
'''.lstrip(), encoding="utf-8")

(ROOT / "test_retrieval_pipeline.py").write_text(r'''
import retrieval_pipeline as pipeline


class FakeProvider:
    model_id = "retrieval-pipeline-test"


def fake_references(query):
    if "John three sixteen" in query:
        return [{
            "book_number": 43,
            "chapter": 3,
            "verse": 16,
            "start": 0,
            "end": len("John three sixteen"),
        }]
    return []


def fake_keyword(query, selected_translation="KJV", limit=10):
    return [
        {
            "book_number": 43,
            "chapter": 3,
            "verse": 16,
            "score": 0.75,
            "matched_translations": ["KJV", "WEB"],
            "display_translation": selected_translation,
            "display_text": "Selected translation test text",
            "display_translation_available": True,
        },
        {
            "book_number": 19,
            "chapter": 23,
            "verse": 1,
            "score": 0.60,
            "matched_translations": ["KJV"],
            "display_translation": selected_translation,
            "display_text": "The Lord is my shepherd",
            "display_translation_available": True,
        },
    ]


def fake_semantic(
    query,
    provider,
    selected_translation="KJV",
    limit=10,
    minimum_similarity=0.25,
):
    return [
        {
            "book_number": 43,
            "chapter": 3,
            "verse": 16,
            "score": 0.92,
            "matched_translations": ["KJV", "WEB"],
            "display_translation": selected_translation,
            "display_text": "Selected translation test text",
            "display_translation_available": True,
        },
        {
            "book_number": 40,
            "chapter": 14,
            "verse": 21,
            "score": 0.88,
            "matched_translations": ["WEB"],
            "display_translation": "WEB",
            "display_text": "WRONG TRANSLATION TEXT",
            "display_translation_available": True,
        },
    ]


def run():
    original = (
        pipeline.extract_references,
        pipeline.search_biblical_context,
        pipeline.semantic_search,
    )

    try:
        pipeline.extract_references = fake_references
        pipeline.search_biblical_context = fake_keyword
        pipeline.semantic_search = fake_semantic

        result = pipeline.retrieve_scriptures(
            "John three sixteen and a description of a Bible passage",
            selected_translation="KJV",
            provider=FakeProvider(),
        )

        assert result["success"] is True
        assert len(result["results"]) == 3
        print("PASS: Multiple retrieval sources combined")

        first = result["results"][0]
        assert first["direct_reference"] is True
        assert first["score"] == 1.0
        assert "direct_reference" in first["sources"]
        print("PASS: Explicit references receive highest priority")

        john = next(
            item for item in result["results"]
            if (item["book_number"], item["chapter"], item["verse"])
            == (43, 3, 16)
        )
        assert "keyword" in john["sources"]
        assert "semantic" in john["sources"]
        assert john["semantic_score"] == 0.92
        print("PASS: Duplicate references merged across engines")

        matthew = next(
            item for item in result["results"]
            if item["book_number"] == 40
        )
        assert matthew["display_text"] is None
        assert matthew["display_translation_available"] is False
        print("PASS: No translation substitution")

        no_model = pipeline.retrieve_scriptures(
            "A description of a Bible story",
            selected_translation="KJV",
            provider=None,
        )
        assert no_model["success"] is True
        assert no_model["semantic_available"] is False
        print("PASS: Pipeline supports operation without semantic model")

        empty = pipeline.retrieve_scriptures("   ")
        assert empty["results"] == []
        print("PASS: Empty input handled safely")

        status = pipeline.retrieval_status()
        assert status["direct_reference_parser"] is True
        assert status["keyword_context_engine"] is True
        print("PASS: Retrieval status")

    finally:
        (
            pipeline.extract_references,
            pipeline.search_biblical_context,
            pipeline.semantic_search,
        ) = original

    print("ALL RETRIEVAL PIPELINE TESTS PASSED")


if __name__ == "__main__":
    run()
'''.lstrip(), encoding="utf-8")

print("UNIFIED RETRIEVAL PIPELINE CREATED")

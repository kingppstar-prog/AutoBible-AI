"""Gemini fallback for Bible-reference discovery.

Local retrieval always runs first. Gemini may suggest references,
but the actual passage must be resolved from the local Bible database.
"""

import json
import re
import urllib.request
import urllib.error


def retrieve_with_gemini_fallback(query, translation="KJV"):
    from extended_services import _ai_provider_config
    from retrieval_pipeline import retrieve_scriptures

    ai_config = _ai_provider_config()
    key = ai_config["api_key"]
    base = ai_config["base_url"]
    model = ai_config["model"]

    if not key or not base or not model:
        return None

    endpoint = base.rstrip("/")
    if not endpoint.endswith("/chat/completions"):
        endpoint += "/chat/completions"

    prompt = (
        "Identify Bible passages that best match the pastor's words. "
        "Return ONLY valid JSON in this format: "
        '{"references":[{"reference":"Matthew 10:36",'
        '"confidence":0.95}]} '
        "Return at most three references. "
        "Only return references you can identify confidently. "
        "Do not invent chapter or verse numbers. "
        "Do not return Bible verse text. "
        "If uncertain, return an empty references array. "
        "The pastor said: " + query
    )

    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You identify Bible references accurately. "
                    "Never fabricate references. Output JSON only."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0,
        "max_completion_tokens": 300,
    }

    request = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
            "User-Agent": "AutoBible-AI/1.0",
        },
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=20) as response:
        data = json.loads(response.read().decode("utf-8"))

    content = data["choices"][0]["message"]["content"]

    if not isinstance(content, str):
        return None

    content = content.strip()
    content = re.sub(r"^```(?:json)?\s*", "", content)
    content = re.sub(r"\s*```$", "", content)

    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        return None

    references = parsed.get("references", [])

    if not isinstance(references, list):
        return None

    for item in references[:3]:
        if not isinstance(item, dict):
            continue

        reference = item.get("reference")
        confidence = item.get("confidence", 0)

        try:
            confidence = float(confidence)
        except (TypeError, ValueError):
            continue

        if (
            not isinstance(reference, str)
            or not reference.strip()
            or confidence < 0.85
        ):
            continue

        # Resolve Gemini's suggested reference locally.
        verified = retrieve_scriptures(
            reference,
            selected_translation=translation,
            provider=None,
            limit=3,
            include_keyword=False,
            include_semantic=False,
            include_verse_recognition=True,
            include_event_recognition=False,
        )

        candidate = verified.get("primary_candidate")

        if (
            candidate
            and candidate.get("passage_available")
            and candidate.get("passage")
            and candidate.get("passage_translation") == translation
        ):
            verified["methods_used"] = list(dict.fromkeys(
                verified.get("methods_used", []) + ["gemini_fallback"]
            ))
            verified["gemini_reference"] = reference
            verified["gemini_confidence"] = confidence
            return verified

    return None

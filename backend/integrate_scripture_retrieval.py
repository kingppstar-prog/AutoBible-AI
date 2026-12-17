from pathlib import Path
from datetime import datetime
import shutil

ROOT = Path(__file__).resolve().parent
BACKUP = ROOT.parent / "backups" / (
    "scripture-integration-" + datetime.now().strftime("%Y%m%d-%H%M%S")
)
BACKUP.mkdir(parents=True, exist_ok=True)

for name in ("retrieval_pipeline.py", "api_routes.py"):
    path = ROOT / name
    if not path.exists():
        raise SystemExit("Required file missing: " + name)
    shutil.copy2(path, BACKUP / name)

print("BACKUP:", BACKUP)

pipeline_path = ROOT / "retrieval_pipeline.py"
source = pipeline_path.read_text(encoding="utf-8")

# Correct the context engine's actual parameter name.
source = source.replace(
    '"selected_translation": selected_translation,\n'
    '                    "translation": selected_translation,\n'
    '                    "limit": max(10, int(limit) * 5),',
    '"display_translation": selected_translation,\n'
    '                    "limit": max(10, int(limit) * 5),'
)

# Resolve all ranked references into actual verses from the selected version.
marker = '    results = list(grouped.values())\n'
if marker not in source:
    raise SystemExit("Could not locate retrieval result assembly.")

resolution = '''
    # Resolve every suggestion into actual verses in the selected version.
    # This never substitutes another translation.
    from reference_engine import resolve_reference

    for result in grouped.values():
        reference = result.get("raw_reference") or {
            "book_number": result["book_number"],
            "chapter": result["chapter"],
            "verse": result["verse"],
        }

        try:
            resolved = resolve_reference(
                reference,
                selected_translation,
            )
        except Exception as exc:
            resolved = {
                "success": False,
                "error": str(exc),
            }

        result["passage_available"] = bool(resolved.get("success"))
        result["passage"] = (
            resolved.get("verses", [])
            if resolved.get("success")
            else []
        )
        result["passage_translation"] = (
            selected_translation
            if resolved.get("success")
            else None
        )
        if not resolved.get("success"):
            result["passage_error"] = resolved.get(
                "error", "Passage unavailable in selected translation."
            )

'''
source = source.replace(marker, resolution + marker, 1)

pipeline_path.write_text(source, encoding="utf-8")

# Integrate the unified pipeline into the existing API handler.
api_path = ROOT / "api_routes.py"
api = api_path.read_text(encoding="utf-8")

detect_start = api.find('            if path == "/api/detect":')
preview_start = api.find('            if path == "/api/preview":', detect_start)

if detect_start < 0 or preview_start < 0:
    raise SystemExit(
        "Could not safely locate /api/detect and /api/preview. "
        "API file was not modified."
    )

new_routes = '''            if path == "/api/detect" or path == "/api/context/suggest":
                from retrieval_pipeline import retrieve_scriptures
                from minilm_provider import MiniLMProvider

                text = data.get("text", "")
                translation = str(
                    data.get("translation", "KJV")
                ).upper()

                if not isinstance(text, str):
                    raise ValidationError("Text must be a string")

                if len(text) > 10000:
                    raise ValidationError("Text is too long")

                provider = MiniLMProvider()
                provider_status = provider.status()

                # Do not attempt model inference unless both model files exist.
                if not provider_status["available"]:
                    provider = None

                result = retrieve_scriptures(
                    text,
                    selected_translation=translation,
                    provider=provider,
                    limit=min(max(int(data.get("limit", 10)), 1), 20),
                )

                result["recognized"] = bool(result["results"])
                result["count"] = len(result["results"])
                result["model_status"] = (
                    "ready" if provider is not None else "not_installed"
                )

                return self.send_json(result)

'''

api = api[:detect_start] + new_routes + api[preview_start:]
api_path.write_text(api, encoding="utf-8")

print("UNIFIED PIPELINE CONNECTED TO API")
print("NEW ENDPOINT: POST /api/context/suggest")
print("UPDATED ENDPOINT: POST /api/detect")


"""Backend-managed presentation background library."""

import json
import mimetypes
from pathlib import Path
from config import DATA_DIR

BACKGROUND_DIR = DATA_DIR / "backgrounds"
SELECTION_FILE = DATA_DIR / "background-selection.json"
ALLOWED = {".jpg", ".jpeg", ".png", ".webp"}


def initialize():
    BACKGROUND_DIR.mkdir(parents=True, exist_ok=True)


def list_backgrounds():
    initialize()
    items = []

    for file in sorted(BACKGROUND_DIR.iterdir()):
        if not file.is_file() or file.suffix.lower() not in ALLOWED:
            continue

        items.append({
            "id": "backend-" + file.name,
            "name": file.stem.replace("_", " ").replace("-", " ").title(),
            "type": "photo",
            "url": "/api/backgrounds/image/" + file.name
        })

    selected = get_selected()

    return {
        "success": True,
        "backgrounds": items,
        "selected": selected,
        "count": len(items)
    }


def get_image(filename):
    initialize()

    if not filename or Path(filename).name != filename:
        return None

    file = BACKGROUND_DIR / filename

    if not file.is_file() or file.suffix.lower() not in ALLOWED:
        return None

    content_type = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
    return file.read_bytes(), content_type


def get_selected():
    try:
        return json.loads(SELECTION_FILE.read_text()).get("selected")
    except (OSError, ValueError, AttributeError):
        return None


def select_background(background_id):
    initialize()

    if background_id is None:
        background_id = ""

    if not isinstance(background_id, str):
        raise ValueError("Invalid background selection.")

    if background_id:
        filename = background_id.removeprefix("backend-")
        if Path(filename).name != filename:
            raise ValueError("Invalid background selection.")

        file = BACKGROUND_DIR / filename
        if not file.is_file() or file.suffix.lower() not in ALLOWED:
            raise ValueError("Background image not found.")

    SELECTION_FILE.write_text(json.dumps({"selected": background_id}))

    return {
        "success": True,
        "selected": background_id
    }

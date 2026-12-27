"""Backend-managed presentation background library.

Bundled photographs are read-only application assets. User-uploaded
photographs live in DATA_DIR and take precedence when filenames overlap.
"""

import json
import mimetypes
from pathlib import Path
from config import DATA_DIR, APP_ROOT, PROJECT_DIR

BACKGROUND_DIR = DATA_DIR / "backgrounds"
SELECTION_FILE = DATA_DIR / "background-selection.json"
BUNDLED_BACKGROUND_DIRS = (
    APP_ROOT / "data" / "backgrounds",
    PROJECT_DIR / "data" / "backgrounds",
)
ALLOWED = {".jpg", ".jpeg", ".png", ".webp"}


def initialize():
    BACKGROUND_DIR.mkdir(parents=True, exist_ok=True)


def _background_files():
    """Return one file per name, preferring writable user files."""
    initialize()
    files = {}
    for directory in (*BUNDLED_BACKGROUND_DIRS, BACKGROUND_DIR):
        try:
            for file in directory.iterdir():
                if file.is_file() and file.suffix.lower() in ALLOWED:
                    files[file.name.lower()] = file
        except OSError:
            continue
    return files


def list_backgrounds():
    items = []
    for filename, file in sorted(_background_files().items()):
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
    if not filename or Path(filename).name != filename:
        return None

    file = _background_files().get(filename.lower())
    if file is None:
        return None

    content_type = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
    return file.read_bytes(), content_type


def get_selected():
    try:
        return json.loads(SELECTION_FILE.read_text(encoding="utf-8")).get("selected")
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

        if filename.lower() not in _background_files():
            raise ValueError("Background image not found.")

    temporary = SELECTION_FILE.with_suffix(".tmp")
    temporary.write_text(
        json.dumps({"selected": background_id}),
        encoding="utf-8"
    )
    temporary.replace(SELECTION_FILE)

    return {
        "success": True,
        "selected": background_id
    }

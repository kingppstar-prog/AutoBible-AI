"""AutoBible AI — cross-platform application configuration."""

from pathlib import Path
import os
import sys

PROJECT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = Path(__file__).resolve().parent

# In a PyInstaller build, bundled assets live in the application bundle.
APP_ROOT = Path(
    getattr(sys, "_MEIPASS", PROJECT_DIR)
).resolve()

IS_PACKAGED = bool(getattr(sys, "frozen", False))

# Development keeps data inside the project.
# Installed applications use the operating system's user-data directory.
if IS_PACKAGED:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home()))
        DATA_DIR = base / "AutoBibleAI"

    elif sys.platform == "darwin":
        DATA_DIR = (
            Path.home()
            / "Library"
            / "Application Support"
            / "AutoBibleAI"
        )

    else:
        base = Path(os.environ.get(
            "XDG_DATA_HOME",
            Path.home() / ".local" / "share"
        ))
        DATA_DIR = base / "AutoBibleAI"
else:
    DATA_DIR = PROJECT_DIR / "data"

MODEL_DIR = APP_ROOT / "models"
PACKAGE_DIR = DATA_DIR / "translations"
CACHE_DIR = DATA_DIR / "cache"

DATABASE_PATH = DATA_DIR / "autobible.db"
INSTALLATION_ID_PATH = DATA_DIR / "installation_id"

HOST = os.getenv("AUTOBIBLE_HOST", "127.0.0.1")
PORT = int(os.getenv("AUTOBIBLE_PORT", "8000"))

APP_NAME = "AutoBible AI"
APP_VERSION = "1.0.14"

DEFAULT_TRANSLATION = "KJV"
MAX_SEARCH_RESULTS = 100

TRANSLATION_LIBRARY_URL = os.getenv(
    "AUTOBIBLE_LIBRARY_URL", ""
).rstrip("/")

for directory in (DATA_DIR, MODEL_DIR, PACKAGE_DIR, CACHE_DIR):
    directory.mkdir(parents=True, exist_ok=True)

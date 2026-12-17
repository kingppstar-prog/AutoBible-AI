"""Cross-platform paths for AutoBible AI desktop installations."""

import os
import sys
from pathlib import Path

APP_NAME = "AutoBible AI"


def application_root():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent

    return Path(__file__).resolve().parent.parent


def user_data_root():
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home()))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get(
            "XDG_DATA_HOME",
            Path.home() / ".local" / "share"
        ))

    path = base / "AutoBibleAI"
    path.mkdir(parents=True, exist_ok=True)
    return path


APP_ROOT = application_root()
DATA_ROOT = user_data_root()
DATABASE_PATH = DATA_ROOT / "autobible.db"
MODEL_ROOT = APP_ROOT / "models"
FRONTEND_ROOT = APP_ROOT / "frontend"

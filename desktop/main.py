"""AutoBible AI — integrated native desktop application."""

import ctypes
import shutil
import sys
from pathlib import Path

import webview

ROOT = Path(
    getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1])
).resolve()

BACKEND_DIR = ROOT / "backend"
FRONTEND = ROOT / "frontend" / "index.html"

sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import database
import translation_manager

from config import DATABASE_PATH, APP_ROOT
from native_bridge import native_bridge


def prepare_user_database():
    """Install the bundled Bible database on first launch."""

    seed = APP_ROOT / "data" / "autobible.db"

    if DATABASE_PATH.exists():
        return

    if not seed.is_file():
        raise FileNotFoundError(
            f"Bundled Bible database missing: {seed}"
        )

    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(seed, DATABASE_PATH)


def initialize_backend():
    """Initialize the backend inside this application process."""

    prepare_user_database()
    database.initialize()
    translation_manager.initialize_translation_system()


def run_acceptance_test():
    """Test the packaged application's assets and backend bridge."""

    print("AUTOBIBLE AI PACKAGED ACCEPTANCE TEST")

    faster = ROOT / "models" / "whisper" / "faster"
    minilm = ROOT / "models" / "semantic" / "all-MiniLM-L6-v2"

    required_assets = [
        FRONTEND,
        ROOT / "data" / "autobible.db",
        ROOT / "models" / "vosk" / "am" / "final.mdl",
        ROOT / "models" / "whisper" / "base.pt",
        faster / "config.json",
        faster / "model.bin",
        faster / "tokenizer.json",
        minilm / "onnx" / "model.onnx",
        minilm / "tokenizer.json",
    ]

    if not any((faster / name).is_file()
               for name in ("vocabulary.txt", "vocabulary.json")):
        raise RuntimeError("Packaged Faster-Whisper vocabulary is missing.")

    for asset in required_assets:
        if not asset.exists():
            raise RuntimeError(
                f"Required packaged asset missing: {asset}"
            )
        print(f"PASS ASSET: {asset.name}")

    initialize_backend()

    routes = [
        "/api/health",
        "/api/books",
        "/api/translations",
        "/api/settings",
        "/api/presentation",
        "/api/backgrounds",
    ]

    for route in routes:
        result = native_bridge.request(route)

        if not isinstance(result, dict):
            raise RuntimeError(
                f"{route}: Invalid bridge response"
            )

        if result.get("success") is False:
            raise RuntimeError(
                f"{route}: {result.get('error', 'Backend request failed')}"
            )

        print(f"PASS BRIDGE: {route}")

    print("ALL PACKAGED ACCEPTANCE TESTS PASSED.")
    return 0


def show_startup_error(error):
    """Display fatal startup errors without writing customer log files."""

    message = (
        "AutoBible AI could not start.\n\n"
        f"{error}\n\n"
        "Please restart the application."
    )

    if sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(
            None,
            message,
            "AutoBible AI — Startup Error",
            0x10
        )
    else:
        print(message, file=sys.stderr)


def main():
    try:
        if "--self-test" in sys.argv:
            return run_acceptance_test()

        if not FRONTEND.is_file():
            raise FileNotFoundError(
                f"Frontend not found: {FRONTEND}"
            )

        initialize_backend()

        # Verify actual backend functionality before showing the UI.
        if not native_bridge.ready():
            raise RuntimeError(
                "Native Python backend failed its health check."
            )

        webview.create_window(
            "AutoBible AI",
            FRONTEND.as_uri(),
            js_api=native_bridge,
            width=1440,
            height=900,
            min_size=(1000, 650),
            background_color="#080d20",
        )

        webview.start()
        return 0

    except Exception as exc:
        show_startup_error(exc)

        if "--self-test" in sys.argv:
            return 1

        raise


if __name__ == "__main__":
    sys.exit(main())

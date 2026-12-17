"""AutoBible AI — integrated desktop and backend launcher."""

import sys
import threading
import time
import socket
from pathlib import Path
from urllib.request import urlopen

import webview

# PyInstaller extracts bundled resources into _MEIPASS.
# In development, use the project root.
ROOT = Path(
    getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1])
).resolve()
BACKEND_DIR = ROOT / "backend"
FRONTEND = ROOT / "frontend" / "index.html"

HOST = "127.0.0.1"
PORT = 8000

sys.path.insert(0, str(BACKEND_DIR))

import database
import translation_manager

import shutil
from config import DATABASE_PATH, APP_ROOT

def prepare_user_database():
    """Copy the bundled Bible database on first launch."""
    seed = APP_ROOT / "data" / "autobible.db"

    if DATABASE_PATH.exists():
        return

    if not seed.is_file():
        raise FileNotFoundError(f"Bundled Bible database missing: {seed}")

    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(seed, DATABASE_PATH)

from api_routes import APIHandler
from http.server import ThreadingHTTPServer


class DesktopAPIHandler(APIHandler):
    """Allow the packaged file-based frontend to call the local API."""

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header(
            "Access-Control-Allow-Methods", "GET, POST, OPTIONS"
        )
        self.send_header(
            "Access-Control-Allow-Headers", "Content-Type, Authorization"
        )
        self.send_header("Access-Control-Allow-Private-Network", "true")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()



server = None


def start_backend():
    global server

    prepare_user_database()
    database.initialize()
    translation_manager.initialize_translation_system()

    server = ThreadingHTTPServer((HOST, PORT), DesktopAPIHandler)

    thread = threading.Thread(
        target=server.serve_forever,
        daemon=True
    )
    thread.start()

    deadline = time.time() + 20

    while time.time() < deadline:
        try:
            with socket.create_connection((HOST, PORT), timeout=1):
                return
        except OSError:
            time.sleep(0.2)

    raise RuntimeError("AutoBible AI backend failed to start.")


def stop_backend():
    global server

    if server:
        server.shutdown()
        server.server_close()
        server = None


def main():
    if not FRONTEND.is_file():
        raise FileNotFoundError(f"Frontend not found: {FRONTEND}")

    try:
        start_backend()

        window = webview.create_window(
            "AutoBible AI",
            FRONTEND.as_uri(),
            width=1440,
            height=900,
            min_size=(1000, 650),
            background_color="#080d20",
        )

        webview.start()
    finally:
        stop_backend()


if __name__ == "__main__":
    main()

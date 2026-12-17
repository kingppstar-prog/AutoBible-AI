from pathlib import Path
"""AutoBible AI backend entry point."""

from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlsplit
import sys

import database
import translation_manager
from api_routes import APIHandler
from config import HOST, PORT, APP_NAME, APP_VERSION, PROJECT_DIR




class CombinedHandler(SimpleHTTPRequestHandler):
    """Serve the frontend and API from one local server."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            *args,
            directory=str(PROJECT_DIR / "frontend"),
            **kwargs
        )

    send_json = APIHandler.send_json
    read_json = APIHandler.read_json

    # AUTOBIBLE_FORCE_HTTP_200
    def send_head(self):
        """Serve fresh frontend files without conditional 304 responses."""
        from urllib.parse import unquote
        from email.utils import formatdate
        import os

        path = self.translate_path(self.path)
        path = Path(path)

        if path.is_dir():
            index = path / "index.html"
            if index.is_file():
                path = index
            else:
                return super().send_head()

        if not path.is_file():
            return super().send_head()

        try:
            file = path.open("rb")
        except OSError:
            self.send_error(404, "File not found")
            return None

        stat = path.stat()
        self.send_response(200)
        self.send_header("Content-Type", self.guess_type(str(path)))
        self.send_header("Content-Length", str(stat.st_size))
        self.send_header("Last-Modified", formatdate(stat.st_mtime, usegmt=True))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        self.end_headers()
        return file

    def do_GET(self):
        if urlsplit(self.path).path.startswith("/api/"):
            return APIHandler.do_GET(self)
        return super().do_GET()

    def do_POST(self):
        return APIHandler.do_POST(self)

    def do_OPTIONS(self):
        if urlsplit(self.path).path.startswith("/api/"):
            return APIHandler.do_OPTIONS(self)

        self.send_response(204)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def copyfile(self, source, outputfile):
        """Handle browsers that interrupt static-file downloads."""
        try:
            super().copyfile(source, outputfile)
        except (BrokenPipeError, ConnectionResetError):
            print("[AutoBible] Browser interrupted file transfer.")

    def handle_error(self, request, client_address):
        """Avoid traceback noise for normal client disconnections."""
        error = sys.exc_info()[1]

        if isinstance(error, (BrokenPipeError, ConnectionResetError)):
            print("[AutoBible] Client disconnected:", client_address)
            return

        super().handle_error(request, client_address)

    def log_message(self, fmt, *args):
        print("[AutoBible]", fmt % args)


def initialize():
    from extended_services import install as install_extended_services
    install_extended_services(APIHandler)

    database.initialize()
    result = translation_manager.initialize_translation_system()

    print(f"{APP_NAME} backend initialized.")
    print("Translation catalogue entries:", result["catalogue_entries"])
    print("Bible packages must pass validation before installation.")

def run():
    initialize()

    server = ThreadingHTTPServer((HOST, PORT), CombinedHandler)

    print(f"{APP_NAME} {APP_VERSION}")
    print(f"Backend running at http://{HOST}:{PORT}")
    print("Press CTRL+C to stop.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping AutoBible AI...")
    finally:
        server.server_close()


if __name__ == "__main__":
    run()

#!/usr/bin/env python3
"""AutoBible AI same-origin frontend and backend proxy."""

from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from http.client import HTTPConnection
from urllib.parse import urlsplit
from pathlib import Path
import os

ROOT = Path(__file__).resolve().parent
FRONTEND = ROOT / "frontend"
BACKEND_HOST = "127.0.0.1"
BACKEND_PORT = 8000

class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(FRONTEND), **kwargs)

    def log_message(self, fmt, *args):
        print("[Frontend]", fmt % args)

    def proxy_api(self):
        target = self.path
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length) if length else None

        headers = {}
        for key in ("Content-Type", "Accept", "Authorization"):
            value = self.headers.get(key)
            if value:
                headers[key] = value

        connection = HTTPConnection(
            BACKEND_HOST, BACKEND_PORT, timeout=30
        )

        try:
            connection.request(
                self.command, target, body=body, headers=headers
            )
            response = connection.getresponse()
            data = response.read()

            self.send_response(response.status)

            for key in ("Content-Type", "Cache-Control"):
                value = response.getheader(key)
                if value:
                    self.send_header(key, value)

            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()

            if data:
                self.wfile.write(data)

        except Exception as exc:
            message = (
                '{"success":false,"error":"Backend proxy error: '
                + str(exc).replace('"', "'")
                + '"}'
            ).encode()

            try:
                self.send_response(502)
                self.send_header(
                    "Content-Type", "application/json; charset=utf-8"
                )
                self.send_header("Content-Length", str(len(message)))
                self.end_headers()
                self.wfile.write(message)
            except (BrokenPipeError, ConnectionResetError):
                pass
        finally:
            connection.close()

    def do_GET(self):
        if urlsplit(self.path).path.startswith("/api/"):
            return self.proxy_api()
        return super().do_GET()

    def do_POST(self):
        if urlsplit(self.path).path.startswith("/api/"):
            return self.proxy_api()
        self.send_error(404)

    def do_OPTIONS(self):
        if urlsplit(self.path).path.startswith("/api/"):
            return self.proxy_api()
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self.end_headers()

if __name__ == "__main__":
    os.chdir(ROOT)
    print("AutoBible AI frontend proxy on http://127.0.0.1:8160")
    ThreadingHTTPServer(("0.0.0.0", 8160), Handler).serve_forever()

"""Direct in-process JavaScript-to-Python bridge for AutoBible AI."""

import base64
import io
import json
from email.message import Message

from api_routes import APIHandler


class _ResponseCapture(APIHandler):
    """Run existing API routes without opening an HTTP connection."""

    def send_response(self, code, message=None):
        self.status_code = int(code)

    def send_header(self, keyword, value):
        self.response_headers[keyword.lower()] = str(value)

    def end_headers(self):
        pass

    def log_message(self, format, *args):
        pass


class NativeBridge:
    """Expose existing backend routes directly to PyWebView."""

    def request(self, path, method="GET", body=None):
        try:
            method = str(method).upper()

            if method not in ("GET", "POST"):
                return {
                    "success": False,
                    "error": "Unsupported request method."
                }

            if not isinstance(path, str) or not path.startswith("/api/"):
                return {
                    "success": False,
                    "error": "Invalid API route."
                }

            encoded_body = b""

            if method == "POST":
                encoded_body = json.dumps(
                    body if body is not None else {},
                    ensure_ascii=False
                ).encode("utf-8")

            handler = object.__new__(_ResponseCapture)

            handler.path = path
            handler.command = method
            handler.request_version = "BRIDGE/1.0"
            handler.headers = Message()
            handler.headers["Content-Length"] = str(len(encoded_body))
            handler.headers["Content-Type"] = "application/json"
            handler.rfile = io.BytesIO(encoded_body)
            handler.wfile = io.BytesIO()
            handler.response_headers = {}
            handler.status_code = 200
            handler.close_connection = True

            if method == "GET":
                handler.do_GET()
            else:
                handler.do_POST()

            raw = handler.wfile.getvalue()
            content_type = handler.response_headers.get(
                "content-type", "application/json"
            )

            if "application/json" in content_type:
                try:
                    result = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, ValueError):
                    return {
                        "success": False,
                        "error": "Backend returned invalid JSON."
                    }

                if handler.status_code >= 400:
                    result.setdefault(
                        "success", False
                    )
                    result.setdefault(
                        "status", handler.status_code
                    )

                return result

            return {
                "success": handler.status_code < 400,
                "_binary": True,
                "content_type": content_type,
                "data": base64.b64encode(raw).decode("ascii"),
                "status": handler.status_code
            }

        except Exception as exc:
            return {
                "success": False,
                "error": str(exc)
            }

    def health(self):
        return self.request("/api/health")

    def ready(self):
        result = self.health()
        return bool(
            isinstance(result, dict)
            and result.get("success") is True
        )


native_bridge = NativeBridge()

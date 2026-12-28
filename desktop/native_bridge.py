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




def _secondary_monitor_bounds():
    """Return the first extended Windows display rectangle, if one exists."""
    import sys
    if sys.platform != "win32":
        return None

    try:
        import ctypes
        from ctypes import wintypes

        class MONITORINFO(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD),
                ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD),
            ]

        monitors = []
        callback_type = ctypes.WINFUNCTYPE(
            wintypes.BOOL, wintypes.HANDLE, wintypes.HANDLE,
            ctypes.POINTER(wintypes.RECT), wintypes.LPARAM
        )

        def collect(handle, _dc, _rect, _data):
            info = MONITORINFO()
            info.cbSize = ctypes.sizeof(MONITORINFO)
            if ctypes.windll.user32.GetMonitorInfoW(handle, ctypes.byref(info)):
                rect = info.rcMonitor
                monitors.append({
                    "x": rect.left,
                    "y": rect.top,
                    "width": rect.right - rect.left,
                    "height": rect.bottom - rect.top,
                    "primary": bool(info.dwFlags & 1),
                })
            return True

        callback = callback_type(collect)
        ctypes.windll.user32.EnumDisplayMonitors(None, None, callback, 0)
        primary = next((item for item in monitors if item["primary"]), None)
        secondary = next(
            (
                item for item in monitors
                if not item["primary"]
                and item["width"] > 0
                and item["height"] > 0
                and (
                    primary is None
                    or (
                        item["x"], item["y"], item["width"], item["height"]
                    ) != (
                        primary["x"], primary["y"],
                        primary["width"], primary["height"]
                    )
                )
            ),
            None,
        )
        if secondary:
            return secondary
    except Exception:
        return None
    return None


class NativeBridge:
    """Expose backend routes and native projector-window control to PyWebView."""

    def __init__(self):
        self.projector_url = None
        self.projector_window = None
        self.projector_ready = False
        self.pending_projector_payload = None

    def get_display_status(self):
        """Report whether a distinct extended Windows display is available."""
        monitor = _secondary_monitor_bounds()
        return {
            "success": True,
            "available": monitor is not None,
            "monitor": monitor,
        }

    def close_projector(self):
        """Close the congregation output when its external display disappears."""
        window = self.projector_window
        self.projector_window = None
        self.projector_ready = False
        self.pending_projector_payload = None

        if window is None:
            return {"success": True, "closed": False}

        try:
            window.destroy()
            return {"success": True, "closed": True}
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def open_projector(self):
        if not self.projector_url:
            return {"success": False, "error": "Projector URL has not been configured."}
        try:
            if self.projector_window is not None:
                try:
                    self.projector_window.show()
                    self.projector_window.restore()
                    self.projector_window.focus()
                    return {"success": True, "reused": True}
                except Exception:
                    self.projector_window = None

            import webview
            monitor = _secondary_monitor_bounds()
            options = {
                "js_api": self,
                "width": monitor["width"] if monitor else 1280,
                "height": monitor["height"] if monitor else 720,
                "min_size": (640, 360),
                "resizable": True,
                "background_color": "#000000",
            }
            if monitor:
                options.update({
                    "x": monitor["x"],
                    "y": monitor["y"],
                    "fullscreen": True,
                })
            self.projector_ready = False
            self.pending_projector_payload = None
            self.projector_window = webview.create_window(
                "AutoBible AI — Live Program Output",
                self.projector_url,
                **options,
            )
            return {
                "success": True,
                "reused": False,
                "monitor": monitor,
                "fullscreen": bool(monitor),
            }
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def _deliver_projector_payload(self, payload):
        if self.projector_window is None:
            return {"success": False, "error": "Projector window is not open."}
        if not self.projector_ready:
            self.pending_projector_payload = payload
            return {"success": True, "queued": True}
        script = (
            "if (typeof window.AutoBibleReceiveProjectorUpdate === 'function') "
            "window.AutoBibleReceiveProjectorUpdate("
            + json.dumps(payload, ensure_ascii=False)
            + ");"
        )
        self.projector_window.evaluate_js(script)
        return {"success": True}

    def projector_ready_signal(self):
        """Called by the projector page only after its receive handler is installed."""
        self.projector_ready = True
        payload = self.pending_projector_payload
        self.pending_projector_payload = None
        if payload is not None:
            return self._deliver_projector_payload(payload)
        return {"success": True, "ready": True}

    def update_projector(self, payload):
        """Queue or deliver a Program frame over the native PyWebView bridge."""
        try:
            return self._deliver_projector_payload(payload)
        except Exception as exc:
            self.projector_ready = False
            self.pending_projector_payload = payload
            return {"success": False, "error": str(exc)}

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

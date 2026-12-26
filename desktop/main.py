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
    """Initialize the backend and all optional API services in-process."""

    from api_routes import APIHandler
    from extended_services import install as install_extended_services

    install_extended_services(APIHandler)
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


def run_frontend_bridge_smoke_test(timeout_seconds=45):
    """Run the actual production frontend inside PyWebView and test JS -> Python -> backend."""
    import json
    import tempfile
    import threading
    import time

    log_path = Path(tempfile.gettempdir()) / "AutoBibleAI-bridge-smoke-test.log"
    report = {"ok": False, "stages": []}

    def log(message):
        with log_path.open("a", encoding="utf-8") as stream:
            stream.write(str(message) + "\n")
        print(message, flush=True)

    try:
        if log_path.exists():
            log_path.unlink()
    except OSError:
        pass

    if not FRONTEND.is_file():
        log(f"FAIL: frontend missing: {FRONTEND}")
        return 1

    initialize_backend()
    log("PASS: backend initialization completed")

    health = native_bridge.request("/api/health", "GET", None)
    if not isinstance(health, dict) or health.get("success") is not True:
        log(f"FAIL: Python backend health route: {health!r}")
        return 1
    log("PASS: Python backend health route")

    completed = threading.Event()
    state = {"result": None, "window": None}

    class SmokeBridge:
        """Expose the production request method plus a test-only completion callback."""
        def request(self, path, method="GET", body=None):
            return native_bridge.request(path, method, body)

        def report_smoke_result(self, result):
            state["result"] = result if isinstance(result, dict) else {
                "ok": False, "error": "Frontend returned an invalid smoke-test report."
            }
            completed.set()
            win = state.get("window")
            if win is not None:
                timer = threading.Timer(0.35, win.destroy)
                timer.daemon = True
                timer.start()
            return True

    smoke_api = SmokeBridge()
    window = webview.create_window(
        "AutoBible AI — Internal Bridge Test",
        FRONTEND.as_uri(),
        js_api=smoke_api,
        width=520,
        height=360,
        hidden=True,
        background_color="#080d20",
    )
    state["window"] = window

    probe = r"""(async function () {
      const result = {ok: false, stages: []};
      try {
        if (!window.AutoBibleAPI) throw new Error("Stage 1 failed: frontend API client did not load.");
        result.stages.push("frontend-api-loaded");

        if (!window.AutoBibleNativeBridge || typeof window.AutoBibleNativeBridge.request !== "function") {
          throw new Error("Stage 2 failed: explicit native bridge adapter did not load.");
        }
        result.stages.push("native-adapter-loaded");

        const health = await window.AutoBibleAPI.health();
        if (!health || health.success !== true) throw new Error("Stage 3 failed: GET /api/health did not return success: " + JSON.stringify(health));
        result.healthVersion = health.version || "unknown";
        result.stages.push("javascript-get-health-passed");

        const books = await window.AutoBibleAPI.books("KJV");
        if (!books || books.success !== true || !Array.isArray(books.books) || books.books.length < 1) {
          throw new Error("Stage 4 failed: GET /api/books did not return Bible data: " + JSON.stringify(books).slice(0, 500));
        }
        result.bookCount = books.books.length;
        result.stages.push("javascript-get-database-passed");

        const challenge = "autobible-bridge-smoke-" + Date.now();
        const post = await window.AutoBibleAPI.post("/api/bridge/diagnostic", {challenge: challenge});
        if (!post || post.success !== true || post.method !== "POST" || post.challenge !== challenge) {
          throw new Error("Stage 5 failed: JavaScript POST did not round-trip through Python: " + JSON.stringify(post));
        }
        result.stages.push("javascript-post-roundtrip-passed");
        result.ok = true;
      } catch (error) {
        result.ok = false;
        result.error = error && (error.stack || error.message) ? (error.stack || error.message) : String(error);
      }

      try {
        await window.pywebview.api.report_smoke_result(result);
      } catch (reportError) {
        console.error("Could not report native bridge smoke result:", reportError);
      }
    })();"""

    def on_loaded():
        try:
            window.evaluate_js(probe)
        except Exception as exc:
            smoke_api.report_smoke_result({
                "ok": False,
                "error": "Could not execute diagnostic JavaScript after page load: " + repr(exc),
                "stages": ["webview-loaded"]
            })

    window.events.loaded += on_loaded

    def watchdog():
        if not completed.wait(timeout_seconds):
            state["result"] = {
                "ok": False,
                "error": f"Timed out after {timeout_seconds}s waiting for frontend bridge test completion.",
                "stages": ["backend-initialized", "webview-created"]
            }
            completed.set()
            try:
                window.destroy()
            except Exception:
                pass

    watcher = threading.Thread(target=watchdog, daemon=True)
    watcher.start()

    log("Starting hidden PyWebView window with the real frontend...")
    try:
        webview.start(debug=False)
    except Exception as exc:
        state["result"] = {"ok": False, "error": "PyWebView startup failed: " + repr(exc)}
        completed.set()

    result = state.get("result") or {
        "ok": False,
        "error": "PyWebView closed before the frontend reported a result."
    }
    report.update(result)

    for stage in report.get("stages", []):
        log("PASS: " + str(stage))

    if report.get("ok") is True:
        log(f"PASS: actual frontend-to-Python bridge; KJV books returned: {report.get('bookCount')}")
        log("ALL REAL PYWEBVIEW FRONTEND BRIDGE TESTS PASSED.")
        return 0

    log("FAIL: " + str(report.get("error", "Unknown frontend bridge failure")))
    log("DIAGNOSTIC REPORT: " + json.dumps(report, ensure_ascii=False))
    return 1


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

        if "--bridge-smoke-test" in sys.argv:
            return run_frontend_bridge_smoke_test()

        if not FRONTEND.is_file():
            raise FileNotFoundError(
                f"Frontend not found: {FRONTEND}"
            )

        initialize_backend()
        native_bridge.projector_url = FRONTEND.as_uri() + "?autobibleProjector=1"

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
        if "--bridge-smoke-test" in sys.argv:
            import tempfile
            log_path = Path(tempfile.gettempdir()) / "AutoBibleAI-bridge-smoke-test.log"
            try:
                log_path.write_text("FATAL: " + repr(exc), encoding="utf-8")
            except OSError:
                pass
            print("FATAL BRIDGE SMOKE TEST ERROR:", repr(exc), file=sys.stderr)
            return 1

        show_startup_error(exc)

        if "--self-test" in sys.argv:
            return 1

        raise


if __name__ == "__main__":
    sys.exit(main())

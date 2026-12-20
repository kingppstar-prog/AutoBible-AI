"""Pre-build acceptance gate. Any required failure blocks packaging."""
import os
import subprocess
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.chdir(ROOT)

def run(label, command):
    print(f"\n========== {label} ==========", flush=True)
    result = subprocess.run(command, cwd=ROOT)
    if result.returncode:
        raise RuntimeError(f"{label} FAILED with exit code {result.returncode}")

def main():
    try:
        run("PYTHON COMPILE CHECK", [
            sys.executable, "-m", "compileall", "-q",
            "backend", "desktop",
        ])

        run("COMPLETE BACKEND TEST SUITE", [
            sys.executable, "-m", "pytest", "-q", "backend",
        ])

        js_files = sorted((ROOT / "frontend" / "js").glob("*.js"))
        if not js_files:
            raise RuntimeError("No frontend JavaScript files found.")

        node = shutil_which("node")
        if not node:
            raise RuntimeError("Node.js is required for frontend syntax tests.")

        for file in js_files:
            run(f"FRONTEND SYNTAX: {file.name}", [node, "--check", str(file)])

        run("EXPLICIT FRONTEND NATIVE BRIDGE CONTRACT", [
            node, str(ROOT / "desktop" / "windows" / "test_frontend_native_bridge.js")
        ])

        print("\n========== NATIVE BRIDGE TESTS ==========", flush=True)
        sys.path.insert(0, str(ROOT))
        sys.path.insert(0, str(ROOT / "backend"))
        from desktop.native_bridge import NativeBridge

        bridge = NativeBridge()
        for route in (
            "/api/health",
            "/api/books?translation=KJV",
            "/api/translations",
            "/api/settings",
            "/api/presentation",
            "/api/backgrounds",
        ):
            result = bridge.request(route, "GET")
            if not isinstance(result, dict):
                raise RuntimeError(f"Native bridge returned an invalid response: {route}: {result!r}")
            if result.get("success") is False:
                raise RuntimeError(f"Native bridge failed {route}: {result}")
            if route == "/api/health" and result.get("success") is not True:
                raise RuntimeError(f"Health route did not explicitly report success: {result}")
            if route.startswith("/api/books") and not result.get("books"):
                raise RuntimeError("Bible database returned no KJV books through the native bridge.")
            print(f"PASS: {route}", flush=True)

        post = bridge.request(
            "/api/bridge/diagnostic",
            "POST",
            {"challenge": "prebuild-acceptance-post"},
        )
        if not isinstance(post, dict) or post.get("success") is not True or post.get("challenge") != "prebuild-acceptance-post":
            raise RuntimeError(f"Native bridge POST round-trip failed: {post!r}")
        print("PASS: native bridge POST round-trip", flush=True)

        if not bridge.ready():
            raise RuntimeError("Native bridge reports backend not ready.")

        if os.name == "nt":
            run("REAL PYWEBVIEW FRONTEND-TO-BACKEND SMOKE TEST", [
                sys.executable, "desktop/main.py", "--bridge-smoke-test",
            ])

        print("\nALL PRE-BUILD ACCEPTANCE TESTS PASSED.", flush=True)
        return 0

    except Exception:
        traceback.print_exc()
        print("\nFATAL: ACCEPTANCE GATE FAILED. BUILD MUST STOP.", flush=True)
        return 1

def shutil_which(name):
    import shutil
    return shutil.which(name)

if __name__ == "__main__":
    sys.exit(main())

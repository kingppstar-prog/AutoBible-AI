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

        print("\n========== NATIVE BRIDGE TESTS ==========", flush=True)
        sys.path.insert(0, str(ROOT))
        sys.path.insert(0, str(ROOT / "backend"))
        from desktop.native_bridge import NativeBridge

        bridge = NativeBridge()
        for route in (
            "/api/health",
            "/api/books",
            "/api/translations",
            "/api/settings",
            "/api/presentation",
            "/api/backgrounds",
        ):
            result = bridge.request(route, "GET")
            if result is None:
                raise RuntimeError(f"Native bridge returned no response: {route}")
            if isinstance(result, dict) and result.get("success") is False:
                raise RuntimeError(f"Native bridge failed {route}: {result}")
            print(f"PASS: {route}", flush=True)

        if not bridge.ready():
            raise RuntimeError("Native bridge reports backend not ready.")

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

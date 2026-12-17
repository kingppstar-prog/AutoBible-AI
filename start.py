"""AutoBible AI launcher."""

import os
import sys
import platform
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend" / "main.py"

if platform.system() == "Windows":
    PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
else:
    PYTHON = ROOT / ".venv" / "bin" / "python"

if not PYTHON.exists():
    print("AutoBible AI is not installed yet.")
    print("Run: python install.py")
    sys.exit(1)

if not BACKEND.exists():
    print("Backend startup file is missing:", BACKEND)
    sys.exit(1)

os.chdir(ROOT)
subprocess.run([str(PYTHON), str(BACKEND)])

from pathlib import Path
from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).resolve().parents[1]

datas = []
binaries = []
hiddenimports = []

def add_tree(source, destination, allowed=None, excluded=None):
    source = Path(source)
    if not source.exists():
        raise RuntimeError(f"Required application directory missing: {source}")

    excluded = excluded or set()

    for item in source.rglob("*"):
        if not item.is_file():
            continue

        relative = item.relative_to(source)
        parts = set(relative.parts)
        name = item.name.lower()

        if parts & {"__pycache__", ".git", ".venv", "venv"}:
            continue
        if name.startswith(".env") and name != ".env.example":
            continue
        if any(x in name for x in excluded):
            continue
        if allowed and item.suffix.lower() not in allowed:
            continue

        target = Path(destination) / relative.parent
        datas.append((str(item), str(target)))

# Complete frontend
add_tree(ROOT / "frontend", "frontend")

# Backend runtime source and resources
add_tree(
    ROOT / "backend",
    "backend",
    excluded={
        ".backup", ".bak", "recovery-safety",
        "design_restore", "diagnostic"
    }
)

# Remove backend development-only scripts
datas = [
    entry for entry in datas
    if not (
        entry[0].replace("\\", "/").split("/")[ -1 ].startswith("test_")
        or entry[0].replace("\\", "/").split("/")[ -1 ].endswith("_test.py")
        or "/repair_" in entry[0].replace("\\", "/")
        or "/fix_" in entry[0].replace("\\", "/")
        or "/patch_" in entry[0].replace("\\", "/")
    )
]

# Required Bible database and content packages
for folder, target in [
    ("data/bible_packages", "data/bible_packages"),
    ("data/backgrounds", "data/backgrounds"),
]:
    add_tree(ROOT / folder, target)

database = ROOT / "data" / "autobible.db"
if not database.is_file():
    raise RuntimeError("Bible database is missing.")
datas.append((str(database), "data"))

# All downloaded AI models are bundled
add_tree(ROOT / "models", "models")

# Collect dependencies required by the application
packages = [
    "webview",
    "webview.platforms",
    "sounddevice", "soundcard",
    "vosk",
    "onnxruntime",
    "tokenizers",
    "numpy",
    "faster_whisper",
    "whisper",
    "torch",
    "ctranslate2",
    "av",
    "huggingface_hub",
    "sherpa_onnx",
    "boto3",
]

for package in packages:
    package_datas, package_binaries, package_hidden = collect_all(package)
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hidden

a = Analysis(
    [str(ROOT / "desktop" / "main.py")],
    pathex=[str(ROOT), str(ROOT / "backend")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="AutoBibleAI",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    icon=str(ROOT / "desktop" / "windows" / "autobible_ai.ico"),
    console=False,
)

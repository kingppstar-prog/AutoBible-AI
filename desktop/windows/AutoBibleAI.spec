# AutoBible AI — PyInstaller Windows build specification

from pathlib import Path
from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).resolve().parents[1]

datas = [
    (str(ROOT / "frontend"), "frontend"),
    (str(ROOT / "backend"), "backend"),
    (str(ROOT / "models"), "models"),
    (str(ROOT / "data" / "translations"), "data/translations"),
    (str(ROOT / "data" / "autobible.db"), "data"),
]

binaries = []
hiddenimports = []

for package in [
    "webview",
    "webview.platforms",
    "sounddevice",
    "vosk",
    "onnxruntime",
    "tokenizers",
]:
    try:
        package_datas, package_binaries, package_hidden = collect_all(package)
        datas += package_datas
        binaries += package_binaries
        hiddenimports += package_hidden
    except Exception as exc:
        raise RuntimeError(
            f"Could not collect required package {package}: {exc}"
        ) from exc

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
    console=False,
)

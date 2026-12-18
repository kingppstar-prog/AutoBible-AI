"""AutoBible AI cross-platform installer."""

import os
import sys
import platform
import subprocess
import venv
import urllib.request
import zipfile
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
MODELS = ROOT / "models"
DATA = ROOT / "data"
VENV = ROOT / ".venv"

VOSK_URL = (
    "https://alphacephei.com/vosk/models/"
    "vosk-model-small-en-us-0.15.zip"
)

HF = (
    "https://huggingface.co/sentence-transformers/"
    "all-MiniLM-L6-v2/resolve/main/"
)

PACKAGES = [
    "numpy",
    "onnxruntime",
    "tokenizers",
    "sounddevice",\n    "soundcard>=0.4.2,<1",
    "vosk==0.3.45",
]


def run(command):
    subprocess.run(command, check=True)


def python_in_venv():
    if platform.system() == "Windows":
        return VENV / "Scripts" / "python.exe"
    return VENV / "bin" / "python"


def enter_venv():
    if sys.prefix != sys.base_prefix:
        return

    if sys.version_info < (3, 11):
        raise RuntimeError(
            "Python 3.11 or newer is required."
        )

    if not VENV.exists():
        print("Creating isolated Python environment...")
        venv.EnvBuilder(with_pip=True).create(VENV)

    interpreter = python_in_venv()

    print("Starting installer inside its virtual environment...")
    run([str(interpreter), str(Path(__file__).resolve())])
    sys.exit(0)


def download(url, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)

    if destination.exists() and destination.stat().st_size > 1000:
        print("Already downloaded:", destination.name)
        return

    temporary = destination.with_suffix(destination.suffix + ".part")

    print("\nDownloading:", destination.name)

    request = urllib.request.Request(
        url,
        headers={"User-Agent": "AutoBible-AI-Installer/1.0"},
    )

    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            with temporary.open("wb") as output:
                shutil.copyfileobj(response, output)

        if temporary.stat().st_size < 1000:
            raise RuntimeError("Downloaded file is unexpectedly small.")

        temporary.replace(destination)

    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def install_packages():
    print("\nInstalling Python dependencies...")

    run([
        sys.executable, "-m", "pip",
        "install", "--upgrade", "pip"
    ])

    for package in PACKAGES:
        print("\nInstalling", package)

        try:
            run([
                sys.executable, "-m", "pip",
                "install", package
            ])
        except subprocess.CalledProcessError as exc:
            if package.startswith("vosk"):
                print(
                    "\nWARNING: Vosk installation failed on this "
                    "Python/OS/architecture combination."
                )
                print("Speech recognition will not be available yet.")
            else:
                raise RuntimeError(
                    "Required dependency failed: " + package
                ) from exc

    return check_import("vosk")


def check_import(module):
    try:
        __import__(module)
        return True
    except Exception:
        return False


def safe_extract(zip_path, destination):
    destination = destination.resolve()

    with zipfile.ZipFile(zip_path) as archive:
        for member in archive.infolist():
            target = (destination / member.filename).resolve()

            if target != destination and destination not in target.parents:
                raise RuntimeError("Unsafe path in downloaded archive.")

        archive.extractall(destination)


def install_vosk_model(vosk_available):
    if not vosk_available:
        print("Skipping Vosk model because its package is unavailable.")
        return False

    target = MODELS / "vosk"
    expected = target / "am" / "final.mdl"

    if expected.exists():
        print("Vosk model already installed.")
        return True

    archive = MODELS / "vosk-model.zip"
    temporary = MODELS / "vosk-extract"

    download(VOSK_URL, archive)

    shutil.rmtree(temporary, ignore_errors=True)
    temporary.mkdir(parents=True, exist_ok=True)

    print("Extracting Vosk model...")
    safe_extract(archive, temporary)

    candidates = [
        item for item in temporary.iterdir()
        if item.is_dir()
        and (item / "am" / "final.mdl").exists()
    ]

    if not candidates:
        raise RuntimeError("Vosk model archive has an unexpected structure.")

    shutil.rmtree(target, ignore_errors=True)
    shutil.move(str(candidates[0]), str(target))

    shutil.rmtree(temporary, ignore_errors=True)
    archive.unlink(missing_ok=True)

    return expected.exists()


def install_minilm():
    target = MODELS / "semantic" / "all-MiniLM-L6-v2"

    model = target / "onnx" / "model.onnx"
    tokenizer = target / "tokenizer.json"

    download(HF + "onnx/model.onnx", model)
    download(HF + "tokenizer.json", tokenizer)

    if not model.exists() or not tokenizer.exists():
        raise RuntimeError("MiniLM model installation is incomplete.")

    print("MiniLM model installed.")
    return True


def verify(vosk_ok, vosk_model_ok, minilm_ok):
    print("\n========== INSTALLATION REPORT ==========")
    print("Operating system:", platform.system())
    print("Architecture:", platform.machine())
    print("Python:", platform.python_version())
    print("Virtual environment:", sys.prefix)

    for module in ("numpy", "onnxruntime", "tokenizers", "sounddevice"):
        print(
            module + ":",
            "OK" if check_import(module) else "MISSING"
        )

    print("Vosk package:", "OK" if vosk_ok else "MISSING")
    print("Vosk model:", "OK" if vosk_model_ok else "MISSING")
    print("MiniLM model:", "OK" if minilm_ok else "MISSING")
    print("Bible database:", "EXISTS" if (DATA / "autobible.db").exists()
          else "NOT CREATED YET")

    try:
        import sounddevice as sd
        devices = [
            device["name"]
            for device in sd.query_devices()
            if device["max_input_channels"] > 0
        ]
        print("Microphone inputs:", devices or "No input devices detected")
    except Exception as exc:
        print("Microphone check:", str(exc))

    if not (vosk_ok and vosk_model_ok and minilm_ok):
        print("\nINSTALLATION INCOMPLETE: see warnings above.")
        return False

    print("\nCORE INSTALLATION CHECKS PASSED.")
    return True


def main():
    print("===================================")
    print("       AUTOBIBLE AI INSTALLER")
    print("===================================")

    enter_venv()

    if not BACKEND.is_dir():
        raise RuntimeError("Backend folder is missing.")

    MODELS.mkdir(parents=True, exist_ok=True)
    DATA.mkdir(parents=True, exist_ok=True)

    vosk_ok = install_packages()
    vosk_model_ok = install_vosk_model(vosk_ok)
    minilm_ok = install_minilm()

    complete = verify(vosk_ok, vosk_model_ok, minilm_ok)

    print("\nStart command:")

    if platform.system() == "Windows":
        print(".venv\\Scripts\\python.exe backend\\main.py")
    else:
        print(".venv/bin/python backend/main.py")

    if not complete:
        sys.exit(1)


if __name__ == "__main__":
    main()

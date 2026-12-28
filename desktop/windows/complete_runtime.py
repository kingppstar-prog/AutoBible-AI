"""Strict installation and real-inference verification for AutoBible AI."""
import json
import shutil
import sys
import hashlib
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "models"

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def install_speech_models():
    print("\n[1/4] Installing Faster-Whisper model...", flush=True)
    from huggingface_hub import snapshot_download

    faster = MODELS / "whisper" / "faster"
    faster.mkdir(parents=True, exist_ok=True)

    snapshot_download(
        repo_id="Systran/faster-whisper-base",
        local_dir=str(faster),
    )

    required = ["config.json", "model.bin", "tokenizer.json"]
    missing = [name for name in required if not (faster / name).is_file()]
    vocabulary = any((faster / name).is_file()
                     for name in ("vocabulary.txt", "vocabulary.json"))
    if not vocabulary:
        missing.append("vocabulary.txt or vocabulary.json")
    require(not missing, f"Faster-Whisper model files missing: {missing}")

    print("[2/4] Installing OpenAI Whisper base model...", flush=True)
    import whisper

    whisper_dir = MODELS / "whisper"
    whisper_dir.mkdir(parents=True, exist_ok=True)
    expected = whisper_dir / "base.pt"

    if not expected.is_file() or expected.stat().st_size < 10_000_000:
        url = whisper._MODELS["base"]
        downloaded = Path(whisper._download(url, str(whisper_dir), in_memory=False))
        if downloaded != expected:
            shutil.copy2(downloaded, expected)

    require(expected.is_file() and expected.stat().st_size > 10_000_000,
            "OpenAI Whisper base.pt is missing or incomplete.")

    print("[3/4] Verifying Vosk and MiniLM model files...", flush=True)
    require((MODELS / "vosk" / "am" / "final.mdl").is_file(),
            "Vosk acoustic model is missing.")
    require((MODELS / "semantic" / "all-MiniLM-L6-v2" /
             "onnx" / "model.onnx").is_file(),
            "MiniLM ONNX model is missing.")
    require((MODELS / "semantic" / "all-MiniLM-L6-v2" /
             "tokenizer.json").is_file(),
            "MiniLM tokenizer is missing.")


def download_natlas_model():
    """Download and SHA256-verify the N-ATLaS ONNX runtime model."""
    import hashlib
    import urllib.request

    folder = MODELS / "whisper" / "n-atlas-onnx-int8"
    folder.mkdir(parents=True, exist_ok=True)

    files = {
        "encoder.int8.onnx": "49089da32c8e08669bfc6d2f25c9551978277ecc545edeb108f7e2b5eadf5c87",
        "decoder.int8.onnx": "fdb9cfc9bdb78bc95b243190902a93c757fb8a815652bd30085c9452d749eef0",
        "tokens.txt": "b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126",
    }

    base_url = (
        "https://huggingface.co/oselumese/"
        "ncair_nigerian_accented_english/resolve/main/"
    )

    for name, expected_hash in files.items():
        destination = folder / name

        if destination.is_file():
            digest = hashlib.sha256(destination.read_bytes()).hexdigest()
            if digest == expected_hash:
                print(f"VERIFIED existing N-ATLaS file: {name}")
                continue
            destination.unlink()

        url = base_url + name
        request = urllib.request.Request(
            url,
            headers={"User-Agent": "AutoBibleAI-Windows-Builder/1.0"},
        )

        print(f"Downloading N-ATLaS: {name}")

        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                with destination.open("wb") as output:
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        output.write(chunk)
        except Exception:
            destination.unlink(missing_ok=True)
            raise

        actual_hash = hashlib.sha256(destination.read_bytes()).hexdigest()

        if actual_hash != expected_hash:
            destination.unlink(missing_ok=True)
            raise RuntimeError(
                f"N-ATLaS SHA256 mismatch for {name}. "
                f"Expected {expected_hash}, received {actual_hash}"
            )

        print(f"VERIFIED downloaded N-ATLaS file: {name}")

    print("PASS: All N-ATLaS model files are present and verified.")


def test_natlas():
    print("\nTesting N-ATLaS Nigerian-accented English real inference...", flush=True)
    import numpy as np
    import sherpa_onnx

    folder = MODELS / "whisper" / "n-atlas-onnx-int8"
    expected_hashes = {
        "encoder.int8.onnx": "49089da32c8e08669bfc6d2f25c9551978277ecc545edeb108f7e2b5eadf5c87",
        "decoder.int8.onnx": "fdb9cfc9bdb78bc95b243190902a93c757fb8a815652bd30085c9452d749eef0",
        "tokens.txt": "b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126",
    }

    for name, expected in expected_hashes.items():
        path = folder / name
        require(path.is_file(), f"N-ATLaS file missing: {name}")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        require(digest == expected, f"N-ATLaS SHA256 verification failed: {name}")

    recognizer = sherpa_onnx.OfflineRecognizer.from_whisper(
        encoder=str(folder / "encoder.int8.onnx"),
        decoder=str(folder / "decoder.int8.onnx"),
        tokens=str(folder / "tokens.txt"),
        language="en",
        task="transcribe",
        num_threads=2,
        provider="cpu",
    )

    stream = recognizer.create_stream()
    stream.accept_waveform(16000, np.zeros(48000, dtype=np.float32))
    recognizer.decode_stream(stream)

    result = stream.result
    require(hasattr(result, "text"), "N-ATLaS returned an invalid result.")
    require(isinstance(result.text, str), "N-ATLaS transcription is not text.")
    print("PASS: N-ATLaS model loaded, verified and completed CPU inference.")


def test_vosk():
    print("\n[4/4] Real Vosk model-load and recognition test...", flush=True)
    import numpy as np
    import vosk

    model = vosk.Model(str(MODELS / "vosk"))
    recognizer = vosk.KaldiRecognizer(model, 16000)
    audio = np.zeros(48000, dtype=np.int16).tobytes()
    recognizer.AcceptWaveform(audio)
    result = json.loads(recognizer.FinalResult())
    require(isinstance(result, dict), "Vosk returned an invalid result.")
    print("PASS: Vosk loaded and processed audio.")

def test_faster_whisper():
    print("\nTesting Faster-Whisper real inference...", flush=True)
    import numpy as np
    from faster_whisper import WhisperModel

    model = WhisperModel(
        str(MODELS / "whisper" / "faster"),
        device="cpu",
        compute_type="int8",
    )
    segments, info = model.transcribe(
        np.zeros(48000, dtype=np.float32),
        language="en",
        beam_size=1,
        vad_filter=False,
    )
    list(segments)
    require(info is not None, "Faster-Whisper returned no transcription metadata.")
    print("PASS: Faster-Whisper loaded and completed inference.")

def test_whisper():
    print("\nTesting OpenAI Whisper real inference...", flush=True)
    import numpy as np
    import whisper

    model = whisper.load_model(
        str(MODELS / "whisper" / "base.pt"),
        device="cpu",
    )
    result = model.transcribe(
        np.zeros(48000, dtype=np.float32),
        language="en",
        fp16=False,
        verbose=False,
    )
    require(isinstance(result, dict) and "text" in result,
            "OpenAI Whisper returned an invalid result.")
    print("PASS: OpenAI Whisper loaded and completed inference.")

def test_minilm():
    print("\nTesting MiniLM real ONNX inference...", flush=True)
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer

    folder = MODELS / "semantic" / "all-MiniLM-L6-v2"
    tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
    pad_id = tokenizer.token_to_id("[PAD]")
    require(pad_id is not None, "MiniLM tokenizer has no [PAD] token.")
    tokenizer.enable_padding(pad_id=pad_id)
    tokenizer.enable_truncation(max_length=256)

    encoded = tokenizer.encode_batch([
        "Jesus teaches forgiveness.",
        "The Bible contains scripture.",
    ])

    names = {x.name for x in ort.InferenceSession(
        str(folder / "onnx" / "model.onnx"),
        providers=["CPUExecutionProvider"],
    ).get_inputs()}

    session = ort.InferenceSession(
        str(folder / "onnx" / "model.onnx"),
        providers=["CPUExecutionProvider"],
    )

    feeds = {}
    for name in names:
        if name == "input_ids":
            feeds[name] = np.asarray([x.ids for x in encoded], dtype=np.int64)
        elif name == "attention_mask":
            feeds[name] = np.asarray(
                [x.attention_mask for x in encoded], dtype=np.int64
            )
        elif name == "token_type_ids":
            feeds[name] = np.asarray(
                [x.type_ids for x in encoded], dtype=np.int64
            )
        else:
            raise RuntimeError(f"Unexpected required MiniLM input: {name}")

    outputs = session.run(None, feeds)
    require(bool(outputs), "MiniLM returned no ONNX outputs.")

    vector = np.asarray(outputs[0])
    require(np.isfinite(vector).all(), "MiniLM produced non-finite values.")
    require(vector.shape[-1] == 384,
            f"MiniLM output dimension is not 384: {vector.shape}")

    print(f"PASS: MiniLM real inference completed; output shape {vector.shape}.")

def main():
    try:
        install_speech_models()
        download_natlas_model()
        test_natlas()
        test_vosk()
        test_faster_whisper()
        test_whisper()
        test_minilm()
        print("\nALL REQUIRED AI MODEL AND INFERENCE TESTS PASSED.")
    except Exception:
        traceback.print_exc()
        print("\nFATAL: REQUIRED AI RUNTIME TEST FAILED.")
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())

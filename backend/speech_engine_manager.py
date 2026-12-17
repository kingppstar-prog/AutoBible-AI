"""Multi-engine offline speech recognition manager."""
from pathlib import Path
import threading
import time
import numpy as np

from config import MODEL_DIR


class SpeechEngineManager:
    def __init__(self):
        self.lock = threading.RLock()
        self.active_name = None
        self.active_engine = None
        self.models = {}
        self.errors = {}
        self.busy = False

    def _paths(self):
        return {
            "Faster-Whisper": MODEL_DIR / "whisper" / "faster",
            "Whisper": MODEL_DIR / "whisper" / "base.pt",
            "Vosk": MODEL_DIR / "vosk",
        }

    def _load_faster(self):
        from faster_whisper import WhisperModel
        path = self._paths()["Faster-Whisper"]
        if not path.exists():
            raise FileNotFoundError(f"Faster-Whisper model missing: {path}")
        return WhisperModel(str(path), device="cpu", compute_type="int8")

    def _load_whisper(self):
        import whisper
        path = self._paths()["Whisper"]
        if not path.is_file():
            raise FileNotFoundError(f"Whisper model missing: {path}")
        return whisper.load_model(str(path), device="cpu")

    def _load_vosk(self):
        from speech_engine import SpeechEngine
        engine = SpeechEngine()
        if not engine.load(self._paths()["Vosk"]):
            raise RuntimeError(engine.error or "Vosk failed to load")
        return engine

    def _load(self, name):
        loaders = {
            "Faster-Whisper": self._load_faster,
            "Whisper": self._load_whisper,
            "Vosk": self._load_vosk,
        }
        try:
            model = loaders[name]()
            self.models[name] = model
            self.errors.pop(name, None)
            return model
        except Exception as exc:
            self.errors[name] = str(exc)
            raise

    def _activate(self, preferred=None):
        order = ["Faster-Whisper", "Whisper", "Vosk"]
        if preferred in order:
            order.remove(preferred)
            order.insert(0, preferred)

        for name in order:
            try:
                model = self.models.get(name) or self._load(name)
                self.active_name = name
                self.active_engine = model
                return name, model
            except Exception:
                continue

        raise RuntimeError("No speech engine is ready: " + str(self.errors))

    def create_stream(self, sample_rate=16000):
        with self.lock:
            try:
                name, engine = self._activate()
                stream = {
                    "engine": name,
                    "sample_rate": sample_rate,
                    "buffer": bytearray(),
                    "last_transcription": "",
                    "recognizer": None,
                }

                if name == "Vosk":
                    result = engine.create_stream(sample_rate)
                    if not result.get("success"):
                        raise RuntimeError(result.get("error"))
                    stream["recognizer"] = result["recognizer"]

                return {"success": True, "recognizer": stream}
            except Exception as exc:
                return {"success": False, "error": str(exc)}

    def _transcribe_whisper(self, name, audio, sample_rate):
        audio = np.frombuffer(audio, dtype=np.int16).astype(np.float32)
        audio /= 32768.0

        if name == "Faster-Whisper":
            segments, _ = self.active_engine.transcribe(
                audio,
                language="en",
                beam_size=5,
                vad_filter=False,
            )
            return " ".join(segment.text.strip() for segment in segments).strip()

        result = self.active_engine.transcribe(
            audio,
            language="en",
            fp16=False,
        )
        return result.get("text", "").strip()

    def _switch(self, stream):
        current = stream["engine"]
        order = ["Faster-Whisper", "Whisper", "Vosk"]
        start = order.index(current) + 1

        for name in order[start:]:
            try:
                model = self.models.get(name) or self._load(name)
                stream["engine"] = name
                stream["buffer"] = bytearray()
                self.active_name = name
                self.active_engine = model

                if name == "Vosk":
                    result = model.create_stream(stream["sample_rate"])
                    stream["recognizer"] = result["recognizer"]

                return True
            except Exception as exc:
                self.errors[name] = str(exc)

        return False

    def process_audio_chunk(self, stream, audio_bytes):
        with self.lock:
            name = stream["engine"]

            if name == "Vosk":
                result = self.active_engine.process_audio_chunk(
                    stream["recognizer"], audio_bytes
                )
                if not result.get("success"):
                    if self._switch(stream):
                        return {
                            "success": True,
                            "complete": False,
                            "text": "",
                            "switched_engine": stream["engine"],
                        }
                return result

            stream["buffer"].extend(audio_bytes)

            # Process short, bounded audio windows.
            required = int(stream["sample_rate"] * 2 * 2)
            if len(stream["buffer"]) < required:
                return {
                    "success": True,
                    "complete": False,
                    "text": "",
                }

            audio = bytes(stream["buffer"])
            stream["buffer"].clear()

            try:
                self.busy = True
                text = self._transcribe_whisper(
                    name, audio, stream["sample_rate"]
                )
                return {
                    "success": True,
                    "complete": bool(text),
                    "text": text,
                }
            except Exception as exc:
                self.errors[name] = str(exc)
                if self._switch(stream):
                    return {
                        "success": True,
                        "complete": False,
                        "text": "",
                        "switched_engine": stream["engine"],
                    }
                return {"success": False, "error": str(exc)}
            finally:
                self.busy = False

    def finish_stream(self, stream):
        with self.lock:
            name = stream["engine"]

            if name == "Vosk":
                return self.active_engine.finish_stream(
                    stream["recognizer"]
                )

            audio = bytes(stream["buffer"])
            stream["buffer"].clear()

            if not audio:
                return {"success": True, "text": ""}

            try:
                text = self._transcribe_whisper(
                    name, audio, stream["sample_rate"]
                )
                return {"success": True, "text": text}
            except Exception as exc:
                self.errors[name] = str(exc)
                return {"success": False, "text": "", "error": str(exc)}

    def status(self):
        paths = self._paths()
        installed = {
            "Faster-Whisper": paths["Faster-Whisper"].exists(),
            "Whisper": paths["Whisper"].is_file(),
            "Vosk": paths["Vosk"].is_dir(),
        }

        return {
            "active_engine": self.active_name,
            "busy": self.busy,
            "engines": {
                name: {
                    "installed": installed[name],
                    "status": (
                        "ACTIVE" if name == self.active_name
                        else "READY" if name in self.models
                        else "UNAVAILABLE" if not installed[name]
                        else "READY_TO_LOAD"
                    ),
                    "error": self.errors.get(name),
                }
                for name in installed
            },
            "offline": True,
        }


speech_engine = SpeechEngineManager()

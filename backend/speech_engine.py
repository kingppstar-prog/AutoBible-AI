"""Optional offline Vosk speech recognition with streaming support."""

from pathlib import Path
import json

from config import MODEL_DIR


class SpeechEngine:
    def __init__(self):
        self.model = None
        self.recognizer = None
        self.recognizer_class = None
        self.error = None
        self.loaded = False

    def load(self, model_path=None):
        path = Path(model_path) if model_path else MODEL_DIR / "vosk"

        if not path.exists():
            self.error = f"Vosk model directory not found: {path}"
            return False

        try:
            from vosk import Model, KaldiRecognizer

            self.model = Model(str(path))
            self.recognizer_class = KaldiRecognizer
            self.loaded = True
            self.error = None
            return True

        except ImportError:
            self.error = "Vosk is not installed"
            return False
        except Exception as exc:
            self.error = str(exc)
            return False

    def status(self):
        return {
            "loaded": self.loaded,
            "provider": "Vosk",
            "streaming_supported": self.loaded,
            "error": self.error,
        }

    def create_stream(self, sample_rate=16000):
        if not self.loaded:
            return {
                "success": False,
                "error": self.error or "Speech engine is not loaded",
            }

        try:
            recognizer = self.recognizer_class(
                self.model, float(sample_rate)
            )
            return {
                "success": True,
                "recognizer": recognizer,
            }
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def process_audio_chunk(self, recognizer, audio_bytes):
        """Process one audio chunk and return partial or final speech text."""
        try:
            completed = recognizer.AcceptWaveform(audio_bytes)

            if completed:
                result = json.loads(recognizer.Result())
                return {
                    "success": True,
                    "complete": True,
                    "text": result.get("text", "").strip(),
                    "provider": "Vosk",
                }

            result = json.loads(recognizer.PartialResult())
            return {
                "success": True,
                "complete": False,
                "text": result.get("partial", "").strip(),
                "provider": "Vosk",
            }

        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def finish_stream(self, recognizer):
        """Retrieve any remaining speech when a stream stops."""
        try:
            result = json.loads(recognizer.FinalResult())
            return {
                "success": True,
                "complete": True,
                "text": result.get("text", "").strip(),
                "provider": "Vosk",
            }
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def transcribe_audio(self, audio_bytes, sample_rate=16000):
        """Preserve support for one-shot audio transcription."""
        stream = self.create_stream(sample_rate)

        if not stream["success"]:
            return stream

        recognizer = stream["recognizer"]

        try:
            recognizer.AcceptWaveform(audio_bytes)
            result = json.loads(recognizer.FinalResult())

            return {
                "success": True,
                "text": result.get("text", "").strip(),
                "provider": "Vosk",
            }
        except Exception as exc:
            return {"success": False, "error": str(exc)}


speech_engine = SpeechEngine()

import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

# Isolate chapter navigation for a deterministic pipeline simulation.
chapter = types.ModuleType("chapter_navigation")
chapter.prepare_transcript = lambda text, translation: None
chapter.is_projected_scripture_reading = lambda text: False
chapter.sync_candidate = lambda result: None
sys.modules["chapter_navigation"] = chapter

from live_speech_pipeline import LiveSpeechPipeline


class FakeRecognizer:
    pass


class FakeSpeechEngine:
    def __init__(self):
        self.processed = 0

    def create_stream(self, sample_rate):
        return {"success": True, "recognizer": FakeRecognizer()}

    def process_audio_chunk(self, recognizer, audio):
        self.processed += 1
        return {
            "success": True,
            "complete": True,
            "text": "Open your Bibles to John chapter three verse sixteen."
        }

    def finish_stream(self, recognizer):
        return {"success": True, "text": ""}

    def status(self):
        return {"loaded": True, "provider": "SIMULATED"}


class FakeCapture:
    def __init__(self):
        self.running = False
        self.callback = None
        self.stopped = False

    def start(self, source, on_audio, sample_rate):
        self.running = True
        self.callback = on_audio
        return {"success": True}

    def stop(self):
        self.running = False
        self.stopped = True
        return {"success": True}


engine = FakeSpeechEngine()
capture = FakeCapture()
transcripts = []
projections = []
audience_updates = []

def retrieve(text, **kwargs):
    return {
        "success": True,
        "recognized": True,
        "primary_candidate": {
            "book": "John",
            "chapter": 3,
            "verse": 16,
            "reference": "John 3:16",
            "passage": "For God so loved the world...",
        },
        "results": [
            {
                "book": "John",
                "chapter": 3,
                "verse": 16,
                "reference": "John 3:16",
                "passage": "For God so loved the world...",
            }
        ],
    }

def projection(result):
    projections.append(result)
    # Simulate automatic projection being OFF.
    audience_updates.append(False)
    return {
        "status": "preview_only",
        "preview_updated": True,
        "audience_updated": False,
    }

pipeline = LiveSpeechPipeline(
    speech_engine=engine,
    audio_capture=capture,
    retrieve=retrieve,
    settings_loader=lambda: {
        "verse_recognition": True,
        "event_recognition": True,
        "automatic_projection": False,
    },
    projection_handler=projection,
    translation_loader=lambda: "KJV",
    transcript_handler=transcripts.append,
)

checks = []

def check(name, condition):
    checks.append((name, bool(condition)))
    print(("PASS" if condition else "FAIL"), name)

started = pipeline.start()
check("Pipeline starts", started.get("success"))

chunk = pipeline.process_audio_chunk(b"SIMULATED_AUDIO")
check("Audio chunk processed", chunk.get("success"))
check("Transcription completed", chunk.get("complete"))
check("Transcript delivered", bool(transcripts))
check("Scripture retrieval executed", bool(projections))
check(
    "John 3:16 identified",
    projections and
    projections[-1]["primary_candidate"]["reference"] == "John 3:16"
)
check(
    "Preview-only projection",
    projections and
    chunk["detection"]["result"]["projection"]["status"] == "preview_only"
)
check(
    "Audience remains untouched",
    audience_updates and not any(audience_updates)
)

before = len(projections)
duplicate = pipeline.process_transcript(
    "Open your Bibles to John chapter three verse sixteen."
)
check("Duplicate transcript suppressed", duplicate.get("status") == "duplicate")
check("Duplicate did not trigger another projection", len(projections) == before)

stopped = pipeline.stop()
check("Pipeline stops", stopped.get("running") is False)
check("Audio capture released", capture.stopped)

print()
passed = sum(value for _, value in checks)
print(f"SIMULATION RESULT: {passed}/{len(checks)} PASSED")

if passed != len(checks):
    raise SystemExit(1)

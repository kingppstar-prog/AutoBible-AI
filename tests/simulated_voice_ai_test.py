import json
import sys
from datetime import datetime

sys.path.insert(0, "backend")

from live_speech_pipeline import LiveSpeechPipeline


class SimulatedRecognizer:
    def __init__(self):
        self.transcript = ""


class SimulatedSpeechEngine:
    """Simulates completed speech recognition without a microphone."""

    def create_stream(self, sample_rate=16000):
        return {
            "success": True,
            "recognizer": SimulatedRecognizer()
        }

    def process_audio_chunk(self, recognizer, audio_bytes):
        recognizer.transcript = audio_bytes.decode("utf-8")

        return {
            "success": True,
            "complete": True,
            "text": recognizer.transcript,
            "provider": "Simulated Voice"
        }


class SimulatedAudioCapture:
    def start(self, source="default", on_audio=None, sample_rate=16000):
        return {"success": True, "running": True}

    def stop(self):
        return {"success": True, "running": False}


def safe_preview(result):
    candidate = result.get("primary_candidate")

    return {
        "success": True,
        "status": "simulation_preview_only" if candidate else "no_projection",
        "preview_updated": bool(candidate),
        "audience_updated": False
    }


def main():
    from app_preferences import get_settings
    from translation_manager import get_preference

    tests = [
        ("Direct reference",
         "Open your Bibles to John chapter three verse sixteen."),

        ("Chapter only",
         "Let us read Psalm twenty three."),

        ("Chapter and verse",
         "Turn to Genesis chapter sixteen verse ten."),

        ("Scripture quotation",
         "For God so loved the world that he gave his only begotten Son."),

        ("Biblical story",
         "Remember the story of David and Goliath."),

        ("Sermon theme",
         "Tonight I want to speak about forgiveness."),

        ("Biblical teaching",
         "Jesus teaches us to love our enemies."),

        ("Natural speech",
         "Today we are going to discuss faith, patience and trusting God.")
    ]

    print("=" * 65)
    print("AUTOBIBLE AI — SIMULATED VOICE + AI TEST")
    print("=" * 65)

    print("\nThis test does not record or save audio.")
    print("Audience projection is disabled for this simulation.")

    for number, (category, spoken_words) in enumerate(tests, 1):

        print("\n" + "=" * 65)
        print(f"TEST {number}: {category}")
        print("=" * 65)

        print("Simulated speech:", spoken_words)

        pipeline = LiveSpeechPipeline(
            speech_engine=SimulatedSpeechEngine(),
            audio_capture=SimulatedAudioCapture(),
            settings_loader=get_settings,
            translation_loader=lambda: get_preference("ai"),
            transcript_handler=lambda text: None,
            projection_handler=safe_preview
        )

        started = pipeline.start()

        if not started.get("success"):
            print("PIPELINE START FAILED:", started.get("error"))
            continue

        result = pipeline.process_audio_chunk(
            spoken_words.encode("utf-8")
        )

        if not result.get("success"):
            print("PIPELINE ERROR:", result.get("error"))
            continue

        detection = result.get("detection") or {}
        processed = detection.get("result") or {}

        candidate = processed.get("primary_candidate")

        print("Transcription engine: Simulated Voice")
        print("Pipeline status:", detection.get("status"))
        print("Recognized:", processed.get("recognized"))
        print("Ambiguous:", processed.get("ambiguous"))
        print("MiniLM available:", processed.get("semantic_available"))
        print("Gemini fallback used:",
              processed.get("gemini_fallback_used", False))

        if processed.get("gemini_fallback_warning"):
            print("Gemini warning:",
                  processed["gemini_fallback_warning"])

        if candidate:
            print("\nSELECTED SCRIPTURE:")
            print("Book:", candidate.get("book_name"))
            print("Chapter:", candidate.get("chapter"))
            print("Verse:", candidate.get("verse"))
            print("Translation:",
                  candidate.get("passage_translation"))
            print("Passage available:",
                  candidate.get("passage_available"))

            for verse in candidate.get("passage", []):
                print("Bible text:", verse.get("text"))

        else:
            print("\nNo confident Scripture selection.")

        projection = processed.get("projection", {})
        print("\nPreview simulation:", projection)

        print("Top candidates:")

        for item in processed.get("results", [])[:3]:
            print(
                " - Book:", item.get("book_number"),
                "Chapter:", item.get("chapter"),
                "Verse:", item.get("verse"),
                "Score:", item.get("score")
            )

    print("\n" + "=" * 65)
    print("SIMULATED VOICE + AI TEST COMPLETED")
    print("=" * 65)


if __name__ == "__main__":
    main()

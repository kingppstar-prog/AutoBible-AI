"""Shared live speech pipeline instance for the HTTP API."""

from live_speech_pipeline import LiveSpeechPipeline
import audio_monitor
import event_manager
from automatic_projection import apply_automatic_projection


def publish_projection(result):
    projection = apply_automatic_projection(result)

    if projection.get("preview_updated"):
        event_manager.publish(
            "preview.updated",
            {
                "automatic": True,
                "translation": result.get("selected_translation"),
            },
        )

    if projection.get("audience_updated"):
        event_manager.publish("audience.updated")

    return projection


pipeline = LiveSpeechPipeline(
    projection_handler=publish_projection,
    transcript_handler=audio_monitor.update_transcript,
)


def start(source="default"):
    return pipeline.start(source=source)


def stop():
    return pipeline.stop()


def status():
    return pipeline.status()

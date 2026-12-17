from pathlib import Path
from datetime import datetime
import shutil
import py_compile
import sys

api = Path("api_routes.py")
runtime = Path("live_speech_runtime.py")

source = api.read_text(encoding="utf-8")

# Verify all expected existing code before changing anything.
required = {
    "audio import": "import audio_monitor\n",
    "GET audio status": '''            if path == "/api/audio/status":
                return self.send_json(audio_monitor.status())
''',
    "POST audio start": '''            if path == "/api/audio/start":
                result = audio_monitor.start(
                    data.get("source", "default")
                )
                event_manager.publish("audio.started")
                return self.send_json(result)
''',
    "POST audio stop": '''            if path == "/api/audio/stop":
                result = audio_monitor.stop()
                event_manager.publish("audio.stopped")
                return self.send_json(result)
''',
}

for label, snippet in required.items():
    if source.count(snippet) != 1:
        sys.exit(
            f"STOP: Expected exactly one matching {label} block; "
            f"found {source.count(snippet)}. No API changes made."
        )

backup_dir = Path("../backups") / (
    "live-audio-api-" + datetime.now().strftime("%Y%m%d-%H%M%S")
)
backup_dir.mkdir(parents=True)

shutil.copy2(api, backup_dir / api.name)
if runtime.exists():
    shutil.copy2(runtime, backup_dir / runtime.name)

new_source = source.replace(
    "import audio_monitor\n",
    "import audio_monitor\nimport live_speech_runtime\n",
    1,
)

new_source = new_source.replace(
    required["GET audio status"],
    '''            if path == "/api/audio/status":
                result = audio_monitor.status()
                result["pipeline"] = live_speech_runtime.status()
                return self.send_json(result)
''',
    1,
)

new_source = new_source.replace(
    required["POST audio start"],
    '''            if path == "/api/audio/start":
                result = live_speech_runtime.start(
                    data.get("source", "default")
                )

                if not result.get("success"):
                    audio_monitor.set_error(
                        result.get("error", "Audio startup failed")
                    )
                    return self.send_json(result, 503)

                audio_monitor.start(data.get("source", "default"))
                event_manager.publish("audio.started")
                return self.send_json(result)
''',
    1,
)

new_source = new_source.replace(
    required["POST audio stop"],
    '''            if path == "/api/audio/stop":
                result = live_speech_runtime.stop()
                audio_monitor.stop()
                event_manager.publish("audio.stopped")
                return self.send_json(result)
''',
    1,
)

runtime_source = '''"""Shared live speech pipeline instance for the HTTP API."""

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
'''

try:
    runtime.write_text(runtime_source, encoding="utf-8")
    api.write_text(new_source, encoding="utf-8")

    py_compile.compile(str(runtime), doraise=True)
    py_compile.compile(str(api), doraise=True)

except Exception:
    shutil.copy2(backup_dir / api.name, api)
    if (backup_dir / runtime.name).exists():
        shutil.copy2(backup_dir / runtime.name, runtime)
    elif runtime.exists():
        runtime.unlink()
    raise

print("BACKUP:", backup_dir)
print("PASS: Live runtime created.")
print("PASS: API imports updated.")
print("PASS: GET audio status connected.")
print("PASS: POST audio start connected.")
print("PASS: POST audio stop connected.")
print("PASS: Projection events connected.")
print("PASS: Existing settings routes preserved.")
print("PASS: API and runtime compile successfully.")

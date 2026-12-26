"""Track actual audio capture and processing activity."""

import threading
import time

_LOCK = threading.RLock()

_state = {
    "monitoring": False,
    "capture_active": False,
    "waiting_for_audio": False,
    "audio_received": False,
    "source": None,
    "source_type": None,
    "started_at": None,
    "last_audio_at": None,
    "chunks_received": 0,
    "signal_level": 0,
    "last_transcript": "",
    "last_error": None,
}


def start(source="default", source_type=None):
    with _LOCK:
        _state.update({
            "monitoring": True,
            "capture_active": True,
            "waiting_for_audio": True,
            "audio_received": False,
            "source": source,
            "source_type": source_type,
            "started_at": time.time(),
            "last_audio_at": None,
            "chunks_received": 0,
            "signal_level": 0,
            "last_error": None,
        })
        return status()


def stop():
    with _LOCK:
        _state["monitoring"] = False
        _state["capture_active"] = False
        _state["waiting_for_audio"] = False
        _state["signal_level"] = 0
        _state["started_at"] = None
        return status()


def update_audio_chunk(audio_bytes=None, sample_rate=None):
    level = 0
    if audio_bytes:
        try:
            import numpy as np
            samples = np.frombuffer(audio_bytes, dtype="<i2").astype(np.float32)
            if samples.size:
                rms = float(np.sqrt(np.mean(np.square(samples))))
                level = max(0, min(100, int(round(rms / 32768.0 * 420))))
        except Exception:
            level = 0

    with _LOCK:
        _state["audio_received"] = True
        _state["waiting_for_audio"] = False
        _state["last_audio_at"] = time.time()
        _state["chunks_received"] += 1
        _state["signal_level"] = level
        return status()


def update_transcript(text):
    text = str(text or "").strip()
    with _LOCK:
        _state["last_transcript"] = text
        result = dict(_state)

    if text:
        try:
            import event_manager
            event_manager.publish("transcript.updated", {
                "text": text,
                "transcript": text
            })
        except Exception as exc:
            set_error(f"Transcript event publish failed: {exc}")
    return result

def set_error(message):
    with _LOCK:
        _state["last_error"] = str(message)
        _state["capture_active"] = False
        _state["monitoring"] = False
        return status()


def status():
    with _LOCK:
        return dict(_state)

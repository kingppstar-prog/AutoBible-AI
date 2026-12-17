"""Tracks audio monitoring state without requiring an audio driver."""

import threading
import time

_LOCK = threading.RLock()

_state = {
    "monitoring": False,
    "source": None,
    "started_at": None,
    "last_transcript": "",
    "last_error": None
}

def start(source="default"):
    with _LOCK:
        _state.update({
            "monitoring": True,
            "source": source,
            "started_at": time.time(),
            "last_error": None
        })
        return status()

def stop():
    with _LOCK:
        _state["monitoring"] = False
        _state["started_at"] = None
        return status()

def update_transcript(text):
    with _LOCK:
        _state["last_transcript"] = str(text)
        return status()

def set_error(message):
    with _LOCK:
        _state["last_error"] = str(message)
        return status()

def status():
    with _LOCK:
        return dict(_state)

import threading
import time
from collections import deque

_LOCK = threading.RLock()
_EVENTS = deque(maxlen=500)
_NEXT_ID = 1

def publish(event_type, data=None):
    global _NEXT_ID

    with _LOCK:
        event = {
            "id": _NEXT_ID,
            "type": str(event_type),
            "data": data or {},
            "timestamp": time.time()
        }

        _NEXT_ID += 1
        _EVENTS.append(event)

        return event

def get_events(after_id=0, limit=100):
    with _LOCK:
        selected = [
            event for event in _EVENTS
            if event["id"] > int(after_id)
        ]

        return selected[:min(max(int(limit), 1), 200)]

def latest_event_id():
    with _LOCK:
        return _NEXT_ID - 1

def clear_events():
    global _NEXT_ID

    with _LOCK:
        _EVENTS.clear()
        _NEXT_ID = 1

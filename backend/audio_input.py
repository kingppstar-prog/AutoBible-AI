"""Discover microphone and system-audio input devices."""


def list_devices():
    devices = []
    errors = []

    try:
        import sounddevice as sd

        for index, device in enumerate(sd.query_devices()):
            channels = int(device.get("max_input_channels", 0))

            if channels > 0:
                devices.append({
                    "id": f"mic:{index}",
                    "name": f"Microphone / USB input — {device['name']}",
                    "channels": channels,
                    "sample_rate": device.get("default_samplerate", 16000),
                    "kind": "microphone",
                    "type": "microphone",
                    "available": True,
                })

    except Exception as exc:
        errors.append(f"Microphone discovery: {exc}")

    try:
        import soundcard as sc

        for microphone in sc.all_microphones(include_loopback=True):
            if getattr(microphone, "isloopback", False):
                devices.append({
                    "id": f"loopback:{microphone.id}",
                    "name": f"System audio (WASAPI loopback) — {microphone.name}",
                    "channels": 2,
                    "sample_rate": 48000,
                    "kind": "loopback",
                    "type": "system_audio",
                    "available": True,
                })

    except Exception as exc:
        errors.append(f"System audio discovery: {exc}")

    return {
        "available": bool(devices),
        "devices": devices,
        "microphones": [
            d for d in devices if d["kind"] == "microphone"
        ],
        "loopback_devices": [
            d for d in devices if d["kind"] == "loopback"
        ],
        "message": "; ".join(errors) if errors else None,
    }

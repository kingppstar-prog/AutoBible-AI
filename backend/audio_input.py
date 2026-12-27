"""Discover usable microphone inputs without exposing duplicate driver aliases by default."""

import re


def _normalise_name(value):
    value = str(value or "").lower()
    value = re.sub(r"\\([^)]*\\)", " ", value)
    value = re.sub(r"\\b(input|microphone|mic|audio|device|default)\\b", " ", value)
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def list_devices(include_advanced=False):
    microphones, advanced, loopbacks, errors = [], [], [], []
    seen = set()
    try:
        import sounddevice as sd
        default_input = None
        try:
            default_input = sd.default.device[0]
        except Exception:
            pass
        raw_devices = list(sd.query_devices())
        for index, device in enumerate(raw_devices):
            channels = int(device.get("max_input_channels", 0) or 0)
            if channels <= 0:
                continue
            name = str(device.get("name") or f"Audio input {index + 1}").strip()
            lower = name.lower()
            item = {
                "id": f"mic:{index}",
                "name": name,
                "channels": channels,
                "sample_rate": device.get("default_samplerate", 16000),
                "kind": "microphone",
                "type": "microphone",
                "available": True,
                "is_default": index == default_input,
            }
            virtual = any(word in lower for word in ("manycam", "virtual", "wave", "cable", "voicemeeter"))
            non_mic = any(word in lower for word in ("stereo mix", "what u hear", "loopback", "line in", "line-in"))
            driver_alias = any(word in lower for word in ("microsoft sound mapper", "primary sound capture driver"))
            key = _normalise_name(name)
            if virtual or non_mic or driver_alias:
                advanced.append(item)
                continue
            if key and key in seen:
                advanced.append(item)
                continue
            if key:
                seen.add(key)
            microphones.append(item)
    except Exception as exc:
        errors.append(f"Microphone discovery: {exc}")

    try:
        import soundcard as sc
        for microphone in sc.all_microphones(include_loopback=True):
            if getattr(microphone, "isloopback", False):
                loopbacks.append({
                    "id": f"loopback:{microphone.id}",
                    "name": f"System audio — {microphone.name}",
                    "channels": 2,
                    "sample_rate": 48000,
                    "kind": "loopback",
                    "type": "system_audio",
                    "available": True,
                })
    except Exception as exc:
        errors.append(f"System audio discovery: {exc}")

    # Preserve the user's ability to opt into virtual/line inputs through the API,
    # while the normal selector remains concise and microphone-focused.
    visible = microphones + (advanced + loopbacks if include_advanced else [])
    return {
        "available": bool(microphones or (include_advanced and (advanced or loopbacks))),
        "devices": visible,
        "microphones": microphones,
        "advanced_devices": advanced,
        "loopback_devices": loopbacks,
        "message": "; ".join(errors) if errors else None,
    }

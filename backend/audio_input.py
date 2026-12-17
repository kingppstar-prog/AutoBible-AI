"""Optional audio-device discovery. Core backend does not require audio packages."""

def list_devices():
    try:
        import sounddevice as sd

        devices = sd.query_devices()
        result = []

        for index, device in enumerate(devices):
            if device["max_input_channels"] > 0:
                result.append({
                    "id": index,
                    "name": device["name"],
                    "channels": device["max_input_channels"],
                    "sample_rate": device["default_samplerate"]
                })

        return {
            "available": True,
            "devices": result
        }

    except ImportError:
        return {
            "available": False,
            "devices": [],
            "message": "Optional sounddevice package is not installed"
        }
    except Exception as exc:
        return {
            "available": False,
            "devices": [],
            "message": str(exc)
        }

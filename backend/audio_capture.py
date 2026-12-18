"""Capture a selected microphone or system-audio loopback source."""

import queue
import threading
import time


class AudioCapture:

    def __init__(self, audio_module=None):
        self.audio_module = audio_module
        self.stream = None
        self.worker = None
        self.running = False
        self.queue = queue.Queue(maxsize=32)
        self.callback = None
        self.error = None
        self.dropped_chunks = 0
        self.chunks_captured = 0
        self.last_audio_at = None
        self.sample_rate = 16000
        self.device = None
        self.source = None
        self.source_type = None
        self.capture_backend = None
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._loopback_recorder = None

    def _load_audio_module(self):
        if self.audio_module is not None:
            return self.audio_module

        import sounddevice
        self.audio_module = sounddevice
        return sounddevice

    def _resolve_device(self, source):
        if source is None or source == "default":
            raise ValueError(
                "Select a specific microphone or system-audio device."
            )

        if isinstance(source, str) and source.startswith("mic:"):
            return "mic", int(source.split(":", 1)[1])

        if isinstance(source, str) and source.startswith("loopback:"):
            return "loopback", source.split(":", 1)[1]

        # Retain numeric source support for existing callers/tests.
        try:
            return "mic", int(source)
        except (TypeError, ValueError):
            raise ValueError("Unknown audio source. Refresh the device list.")

    @staticmethod
    def _convert_loopback_audio(data, source_rate, target_rate):
        import numpy as np

        samples = np.asarray(data, dtype=np.float32)

        if samples.ndim > 1:
            samples = samples.mean(axis=1)

        if len(samples) == 0:
            return b""

        if source_rate != target_rate:
            new_length = max(
                1,
                int(len(samples) * target_rate / source_rate)
            )

            old_x = np.linspace(
                0.0, 1.0, num=len(samples), endpoint=False
            )

            new_x = np.linspace(
                0.0, 1.0, num=new_length, endpoint=False
            )

            samples = np.interp(new_x, old_x, samples)

        samples = np.clip(samples, -1.0, 1.0)

        return (samples * 32767).astype(np.int16).tobytes()

    def _audio_callback(self, indata, frames, timing, status):
        if status:
            self.error = str(status)

        try:
            self.queue.put_nowait(bytes(indata))
        except queue.Full:
            self.dropped_chunks += 1

    def _worker_loop(self):
        while not self._stop_event.is_set():
            try:
                chunk = self.queue.get(timeout=0.25)
            except queue.Empty:
                continue

            if chunk is None:
                break

            try:
                if self.callback:
                    self.callback(chunk, self.sample_rate)

                self.chunks_captured += 1
                self.last_audio_at = time.time()

            except Exception as exc:
                self.error = str(exc)

    def _loopback_loop(self, microphone):
        try:
            with microphone.recorder(
                samplerate=48000,
                channels=2
            ) as recorder:

                self._loopback_recorder = recorder

                while not self._stop_event.is_set():
                    audio = recorder.record(numframes=12000)

                    if audio is None or len(audio) == 0:
                        continue

                    chunk = self._convert_loopback_audio(
                        audio, 48000, self.sample_rate
                    )

                    if chunk and self.callback:
                        self.callback(chunk, self.sample_rate)
                        self.chunks_captured += 1
                        self.last_audio_at = time.time()

        except Exception as exc:
            if not self._stop_event.is_set():
                self.error = str(exc)
                self.running = False

    def start(
        self,
        source="default",
        on_audio=None,
        sample_rate=16000
    ):
        with self._lock:

            if self.running:
                return {
                    "success": False,
                    "error": "Audio capture is already running."
                }

            try:
                kind, device_id = self._resolve_device(source)

                self.callback = on_audio
                self.sample_rate = int(sample_rate)
                self.error = None
                self.dropped_chunks = 0
                self.chunks_captured = 0
                self.last_audio_at = None
                self.source = str(source)
                self.source_type = kind
                self.device = device_id

                self._stop_event.clear()

                if kind == "mic":
                    audio = self._load_audio_module()

                    info = audio.query_devices(device_id)

                    if int(info.get("max_input_channels", 0)) < 1:
                        raise ValueError(
                            "Selected device has no microphone input."
                        )

                    self.capture_backend = "sounddevice"
                    self.queue = queue.Queue(maxsize=32)

                    self.worker = threading.Thread(
                        target=self._worker_loop,
                        daemon=True
                    )
                    self.worker.start()

                    self.stream = audio.InputStream(
                        device=device_id,
                        samplerate=self.sample_rate,
                        channels=1,
                        dtype="int16",
                        blocksize=4000,
                        callback=self._audio_callback,
                    )

                    self.stream.start()

                else:
                    import soundcard as sc

                    microphone = sc.get_microphone(
                        id=device_id,
                        include_loopback=True
                    )

                    if not getattr(microphone, "isloopback", False):
                        raise ValueError(
                            "Selected device is not a system-audio loopback source."
                        )

                    self.capture_backend = "soundcard-wasapi-loopback"

                    self.worker = threading.Thread(
                        target=self._loopback_loop,
                        args=(microphone,),
                        daemon=True
                    )
                    self.worker.start()

                self.running = True

                return {
                    "success": True,
                    "running": True,
                    "source": self.source,
                    "source_type": self.source_type,
                    "capture_backend": self.capture_backend,
                    "sample_rate": self.sample_rate,
                }

            except Exception as exc:
                self.error = str(exc)
                self.running = False
                self._stop_event.set()

                if self.stream is not None:
                    try:
                        self.stream.close()
                    except Exception:
                        pass

                self.stream = None

                return {
                    "success": False,
                    "running": False,
                    "error": self.error,
                }

    def stop(self):
        with self._lock:
            self._stop_event.set()

            stream = self.stream
            self.stream = None

            if stream is not None:
                try:
                    stream.stop()
                except Exception:
                    pass

                try:
                    stream.close()
                except Exception:
                    pass

            try:
                self.queue.put_nowait(None)
            except queue.Full:
                pass

            worker = self.worker
            self.worker = None

            if (
                worker
                and worker.is_alive()
                and worker is not threading.current_thread()
            ):
                worker.join(timeout=3)

            self.running = False
            self._loopback_recorder = None

            return self.status()

    def status(self):
        with self._lock:
            return {
                "running": self.running,
                "source": self.source,
                "source_type": self.source_type,
                "capture_backend": self.capture_backend,
                "sample_rate": self.sample_rate,
                "chunks_captured": self.chunks_captured,
                "last_audio_at": self.last_audio_at,
                "dropped_chunks": self.dropped_chunks,
                "error": self.error,
            }


audio_capture = AudioCapture()

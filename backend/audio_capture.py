"""Optional continuous microphone capture using sounddevice."""

import queue
import threading


class AudioCapture:
    def __init__(self, audio_module=None):
        self.audio_module = audio_module
        self.stream = None
        self.worker = None
        self.running = False
        self.audio_queue = queue.Queue(maxsize=32)
        self.callback = None
        self.error = None
        self.dropped_chunks = 0
        self.sample_rate = 16000
        self.device = None
        self._lock = threading.RLock()

    def _load_audio_module(self):
        if self.audio_module is not None:
            return self.audio_module

        import sounddevice
        self.audio_module = sounddevice
        return sounddevice

    def _resolve_device(self, source):
        if source is None or source == "default":
            return None

        try:
            return int(source)
        except (TypeError, ValueError):
            raise ValueError(
                "Select an audio device using its numeric device ID."
            )

    def _audio_callback(self, indata, frames, timing, status):
        if not self.running:
            return

        try:
            chunk = bytes(indata)
            self.audio_queue.put_nowait(chunk)
        except queue.Full:
            self.dropped_chunks += 1
        except Exception as exc:
            self.error = str(exc)

    def _worker_loop(self):
        while True:
            try:
                chunk = self.audio_queue.get(timeout=0.5)
            except queue.Empty:
                if not self.running:
                    break
                continue

            if chunk is None:
                break

            try:
                if self.callback:
                    self.callback(chunk, self.sample_rate)
            except Exception as exc:
                self.error = str(exc)

    def start(self, source="default", on_audio=None, sample_rate=16000):
        with self._lock:
            if self.running:
                return {
                    "success": False,
                    "error": "Microphone capture is already running.",
                }

            try:
                audio = self._load_audio_module()
                device = self._resolve_device(source)

                self.sample_rate = int(sample_rate)
                self.device = device
                self.callback = on_audio
                self.error = None
                self.dropped_chunks = 0

                while not self.audio_queue.empty():
                    try:
                        self.audio_queue.get_nowait()
                    except queue.Empty:
                        break

                self.running = True
                self.worker = threading.Thread(
                    target=self._worker_loop,
                    daemon=True,
                    name="AutoBibleAudioWorker",
                )
                self.worker.start()

                self.stream = audio.InputStream(
                    device=device,
                    samplerate=self.sample_rate,
                    channels=1,
                    dtype="int16",
                    blocksize=4000,
                    callback=self._audio_callback,
                )
                self.stream.start()

                return {
                    "success": True,
                    "running": True,
                    "device": device,
                    "sample_rate": self.sample_rate,
                    "message": "Microphone capture started.",
                }

            except Exception as exc:
                self.error = str(exc)
                self.running = False

                if self.stream:
                    try:
                        self.stream.close()
                    except Exception:
                        pass

                self.stream = None

                if self.worker and self.worker.is_alive():
                    self.audio_queue.put(None)
                    self.worker.join(timeout=2)

                self.worker = None

                return {
                    "success": False,
                    "running": False,
                    "error": self.error,
                }

    def stop(self):
        with self._lock:
            if not self.running:
                return {
                    "success": True,
                    "running": False,
                    "message": "Microphone capture is already stopped.",
                }

            self.running = False

            if self.stream:
                try:
                    self.stream.stop()
                    self.stream.close()
                except Exception as exc:
                    self.error = str(exc)

            self.stream = None

            try:
                self.audio_queue.put_nowait(None)
            except queue.Full:
                try:
                    self.audio_queue.get_nowait()
                    self.audio_queue.put_nowait(None)
                except queue.Empty:
                    pass

            if self.worker and self.worker.is_alive():
                self.worker.join(timeout=3)

            worker_stopped = (
                self.worker is None or not self.worker.is_alive()
            )
            self.worker = None

            return {
                "success": worker_stopped,
                "running": False,
                "dropped_chunks": self.dropped_chunks,
                "error": self.error,
            }

    def status(self):
        return {
            "running": self.running,
            "sample_rate": self.sample_rate,
            "device": self.device,
            "dropped_chunks": self.dropped_chunks,
            "error": self.error,
        }


audio_capture = AudioCapture()

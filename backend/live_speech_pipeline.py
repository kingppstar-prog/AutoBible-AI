"""Connect microphone capture, streaming transcription and scripture retrieval."""

import threading
import re


class LiveSpeechPipeline:
    def __init__(
        self,
        speech_engine=None,
        audio_capture=None,
        retrieve=None,
        settings_loader=None,
        projection_handler=None,
        translation_loader=None,
        transcript_handler=None,
    ):
        if speech_engine is None:
            from speech_engine_manager import speech_engine as default_engine
            speech_engine = default_engine

        if audio_capture is None:
            from audio_capture import audio_capture as default_capture
            audio_capture = default_capture

        if retrieve is None:
            from retrieval_pipeline import retrieve_scriptures
            retrieve = retrieve_scriptures

        if settings_loader is None:
            from app_preferences import get_settings
            settings_loader = get_settings

        if projection_handler is None:
            from automatic_projection import apply_automatic_projection
            projection_handler = apply_automatic_projection

        if translation_loader is None:
            from translation_manager import get_preference
            translation_loader = lambda: get_preference("ai")

        if transcript_handler is None:
            from audio_monitor import update_transcript
            transcript_handler = update_transcript

        self.speech_engine = speech_engine
        self.audio_capture = audio_capture
        self.retrieve = retrieve
        self.settings_loader = settings_loader
        self.projection_handler = projection_handler
        self.translation_loader = translation_loader
        self.transcript_handler = transcript_handler

        self.recognizer = None
        self.running = False
        self.last_transcript = ""
        self.last_result = None
        self.last_error = None
        self._lock = threading.RLock()

    @staticmethod
    def _normalize(text):
        return re.sub(r"\s+", " ", str(text).strip().lower())

    def start(self, source="default", sample_rate=16000):
        with self._lock:
            if self.running:
                return {
                    "success": False,
                    "error": "Live speech pipeline is already running.",
                }

            stream = self.speech_engine.create_stream(sample_rate)

            if not stream.get("success"):
                self.last_error = stream.get("error")
                return {
                    "success": False,
                    "error": self.last_error,
                }

            self.recognizer = stream["recognizer"]
            self.last_transcript = ""
            self.last_result = None
            self.last_error = None
            # Mark the pipeline active before opening the device. Some audio
            # drivers deliver the first callback immediately from stream.start().
            self.running = True

            capture_result = self.audio_capture.start(
                source=source,
                on_audio=self.process_audio_chunk,
                sample_rate=sample_rate,
            )

            if not capture_result.get("success"):
                self.running = False
                self.recognizer = None
                self.last_error = capture_result.get("error")
                return {
                    "success": False,
                    "error": self.last_error,
                }

            return {
                "success": True,
                "running": True,
                "sample_rate": sample_rate,
                "source": source,
            }

    def process_audio_chunk(self, audio_bytes, sample_rate=16000):
        try:
            from audio_monitor import update_audio_chunk
            update_audio_chunk(audio_bytes, sample_rate)
        except Exception:
            pass

        with self._lock:
            if not self.running or self.recognizer is None:
                return {
                    "success": False,
                    "error": "Live speech pipeline is not running.",
                }

            result = self.speech_engine.process_audio_chunk(
                self.recognizer,
                audio_bytes,
            )

            if not result.get("success"):
                self.last_error = result.get("error")
                return result

            text = result.get("text", "").strip()

            if text:
                self.transcript_handler(text)

            if not result.get("complete") or not text:
                return {
                    "success": True,
                    "complete": False,
                    "text": text,
                    "detection": None,
                }

            detection = self.process_transcript(text)

            return {
                "success": True,
                "complete": True,
                "text": text,
                "detection": detection,
            }

    def process_transcript(self, text):
        normalized = self._normalize(text)

        if not normalized:
            return {
                "success": True,
                "status": "empty",
                "results": [],
            }

        with self._lock:
            if normalized == self.last_transcript:
                return {
                    "success": True,
                    "status": "duplicate",
                    "results": [],
                }

            self.last_transcript = normalized

        settings = self.settings_loader()

        verse_enabled = settings.get("verse_recognition", True)
        event_enabled = settings.get("event_recognition", True)

        if not verse_enabled and not event_enabled:
            return {
                "success": True,
                "status": "recognition_disabled",
                "results": [],
            }

        try:
            translation = self.translation_loader()

            import chapter_navigation
            contextual_reference = chapter_navigation.prepare_transcript(
                text, translation
            )
            retrieval_text = contextual_reference or text

            # Continuation commands take priority over reading detection.
            if (
                contextual_reference is None
                and chapter_navigation.is_projected_scripture_reading(text)
            ):
                reading_result = {
                    "success": True,
                    "recognized": False,
                    "count": 0,
                    "results": [],
                    "status": "reading_projected_scripture",
                    "message": "Pastor is reading the Scripture currently on screen.",
                }
                with self._lock:
                    self.last_result = reading_result
                    self.last_error = None
                return {
                    "success": True,
                    "status": "reading_projected_scripture",
                    "result": reading_result,
                }

            # Load MiniLM only when its model is installed and available.
            from minilm_provider import MiniLMProvider

            provider = MiniLMProvider()
            provider_status = provider.status()

            if not provider_status.get("available"):
                provider = None

            from retrieval_pipeline import has_scripture_search_intent
            search_intent = has_scripture_search_intent(retrieval_text)

            result = self.retrieve(
                retrieval_text,
                selected_translation=translation,
                provider=provider,
                include_keyword=event_enabled and search_intent,
                include_semantic=provider is not None and search_intent,
                include_verse_recognition=verse_enabled,
                include_event_recognition=event_enabled and search_intent,
            )
            result["scripture_search_intent"] = search_intent

            result["semantic_available"] = provider is not None

            # Gemini is a fallback, not the first search engine.
            # Local retrieval always gets the first opportunity.
            if not result.get("primary_candidate"):
                try:
                    from gemini_scripture_fallback import (
                        retrieve_with_gemini_fallback
                    )

                    fallback = retrieve_with_gemini_fallback(
                        retrieval_text,
                        translation,
                    )

                    if fallback and fallback.get("primary_candidate"):
                        fallback["gemini_fallback_used"] = True
                        fallback["original_local_result"] = result
                        result = fallback

                except Exception as fallback_error:
                    result["gemini_fallback_warning"] = str(
                        fallback_error
                    )

            result["recognized"] = bool(result.get("results"))
            result["count"] = len(result.get("results", []))
            result["contextual_reference"] = contextual_reference
            chapter_navigation.sync_candidate(result)

            projection = self.projection_handler(result)
            result["projection"] = projection

            with self._lock:
                self.last_result = result
                self.last_error = None

            return {
                "success": True,
                "status": "processed",
                "result": result,
            }

        except Exception as exc:
            self.last_error = str(exc)
            return {
                "success": False,
                "status": "error",
                "error": self.last_error,
            }

    def stop(self):
        with self._lock:
            if not self.running:
                return {
                    "success": True,
                    "running": False,
                }

            self.running = False
            recognizer = self.recognizer
            self.recognizer = None

        capture_result = self.audio_capture.stop()

        final_result = None

        if recognizer is not None:
            try:
                final_result = self.speech_engine.finish_stream(recognizer)

                if final_result.get("success"):
                    final_text = final_result.get("text", "").strip()

                    if final_text:
                        self.transcript_handler(final_text)
                        final_detection = self.process_transcript(final_text)
                        final_result["detection"] = final_detection

            except Exception as exc:
                self.last_error = str(exc)

        return {
            "success": capture_result.get("success", False),
            "running": False,
            "final_transcription": final_result,
            "error": self.last_error or capture_result.get("error"),
        }

    def status(self):
        with self._lock:
            return {
                "running": self.running,
                "last_transcript": self.last_transcript,
                "last_error": self.last_error,
                "last_result": self.last_result,
            }

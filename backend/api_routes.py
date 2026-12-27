"""HTTP API handler for AutoBible AI."""

import json
from http.server import BaseHTTPRequestHandler

import database
import translation_manager
import bible_library
import reference_engine
import scripture_detector
import presentation_state
import event_manager
import audio_input
import audio_monitor
import live_speech_runtime
import app_preferences
from speech_engine_manager import speech_engine
from schemas import parse_json_body, ValidationError
from config import APP_NAME, APP_VERSION


class APIHandler(BaseHTTPRequestHandler):

    def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")

        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header(
            "Access-Control-Allow-Headers",
            "Content-Type, Authorization"
        )
        self.send_header(
            "Access-Control-Allow-Methods", "GET, POST, OPTIONS"
        )
        try:
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            print("[AutoBible API] Client disconnected before response completed.")
            return None

    def read_json(self):
        length = int(self.headers.get("Content-Length", "0"))

        if length > 1024 * 1024:
            raise ValidationError("Request body is too large")

        return parse_json_body(self.rfile.read(length))

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header(
            "Access-Control-Allow-Methods", "GET, POST, OPTIONS"
        )
        self.send_header(
            "Access-Control-Allow-Headers",
            "Content-Type, Authorization"
        )
        self.send_header("Access-Control-Max-Age", "86400")

        if self.headers.get("Access-Control-Request-Private-Network") == "true":
            self.send_header("Access-Control-Allow-Private-Network", "true")

        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        path = self.path.split("?", 1)[0].rstrip("/")

        if path == "/api/settings/all":
            import json
            from pathlib import Path
            settings_file = Path(__file__).resolve().parent.parent / "data" / "settings-all.json"
            try:
                settings = json.loads(settings_file.read_text())
            except (OSError, ValueError):
                settings = {}
            return self.send_json({"success": True, "settings": settings})

        try:
            if path == "/api/backgrounds":
                import background_manager
                return self.send_json(background_manager.list_backgrounds())

            if path.startswith("/api/backgrounds/image/"):
                import background_manager
                from urllib.parse import unquote
                filename = unquote(path.rsplit("/", 1)[-1])
                result = background_manager.get_image(filename)
                if result is None:
                    return self.send_json({"success": False, "error": "Background not found"}, 404)

                content, content_type = result
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(content)))
                self.send_header("Cache-Control", "public, max-age=3600")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(content)
                return

            if path == "/api/health":
                return self.send_json({
                    "success": True,
                    "app": APP_NAME,
                    "version": APP_VERSION
                })

            if path == "/api/status":
                return self.send_json({
                    "success": True,
                    "database": database.get_stats(),
                    "speech": speech_engine.status(),
                    "audio": audio_monitor.status(),
                    "audio_devices": audio_input.list_devices()
                })
            if path == "/api/settings":
                return self.send_json(app_preferences.get_settings())

            if path == "/api/translations":
                return self.send_json({
                    "success": True,
                    "translations": translation_manager.list_translations()
                })

            if path == "/api/bible/structure":
                from urllib.parse import parse_qs
                params = parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
                translation = params.get("translation", ["KJV"])[0].upper()

                with database.connection() as db:
                    rows = db.execute("""
                        SELECT book_number, book_name, chapter,
                               COUNT(*) AS verse_count
                        FROM verses
                        WHERE translation = ?
                        GROUP BY book_number, book_name, chapter
                        ORDER BY book_number, chapter
                    """, (translation,)).fetchall()

                return self.send_json({
                    "success": True,
                    "translation": translation,
                    "chapters": [dict(row) for row in rows]
                })

            if path == "/api/books":
                from urllib.parse import parse_qs, urlparse
                params = parse_qs(urlparse(self.path).query)
                translation = params.get("translation", ["KJV"])[0]

                return self.send_json({
                    "success": True,
                    "books": bible_library.get_books(translation)
                })


            if path == "/api/bible/export":
                from urllib.parse import parse_qs, urlparse
                params = parse_qs(urlparse(self.path).query)
                translation = params.get("translation", ["KJV"])[0].upper()

                with database.connection() as db:
                    rows = db.execute("""
                        SELECT translation, book_number, book_name,
                               chapter, verse, text
                        FROM verses
                        WHERE translation = ?
                        ORDER BY book_number, chapter, verse
                    """, (translation,)).fetchall()

                verses = [dict(row) for row in rows]
                return self.send_json({
                    "success": True,
                    "translation": translation,
                    "count": len(verses),
                    "verses": verses
                })

            if path == "/api/presentation":
                return self.send_json(presentation_state.get_state())

            if path == "/api/chapter":
                from urllib.parse import parse_qs, urlparse
                import chapter_navigation
                params = parse_qs(urlparse(self.path).query)
                book = params.get("book_number", [None])[0]
                chapter = params.get("chapter", [None])[0]
                if book is not None and chapter is not None:
                    result = chapter_navigation.load_reference({
                        "book_number": int(book),
                        "chapter": int(chapter),
                        "verse": int(params.get("verse", ["1"])[0]),
                        "end_verse": int(params.get("end_verse", ["1"])[0]),
                    }, params.get("translation", ["KJV"])[0])
                    return self.send_json(result)
                return self.send_json(chapter_navigation.get_current_chapter())

            if path == "/api/history":
                return self.send_json({
                    "success": True,
                    "history": presentation_state.get_history()
                })

            if path == "/api/events":
                from urllib.parse import parse_qs, urlparse

                params = parse_qs(urlparse(self.path).query)

                try:
                    after_id = int(params.get("after_id", ["0"])[0])
                    limit = int(params.get("limit", ["100"])[0])
                except (TypeError, ValueError):
                    return self.send_json({
                        "success": False,
                        "error": "after_id and limit must be integers"
                    }, 400)

                if after_id < 0 or limit < 1 or limit > 200:
                    return self.send_json({
                        "success": False,
                        "error": "after_id must be non-negative and limit must be between 1 and 200"
                    }, 400)

                events = event_manager.get_events(
                    after_id=after_id,
                    limit=limit
                )
                latest_id = event_manager.latest_event_id()

                next_after_id = max(
                    [after_id] + [int(event["id"]) for event in events]
                )

                return self.send_json({
                    "success": True,
                    "events": events,
                    "latest_event_id": latest_id,
                    "next_after_id": next_after_id
                })

            if path == "/api/audio/devices":
                return self.send_json(audio_input.list_devices())

            if path == "/api/audio/meter":
                meter = audio_monitor.status()
                return self.send_json({
                    "signal_level": meter.get("signal_level", 0),
                    "audio_received": meter.get("audio_received", False),
                    "last_audio_at": meter.get("last_audio_at"),
                })

            if path == "/api/audio/status":
                result = audio_monitor.status()
                result["pipeline"] = live_speech_runtime.status()
                result["engines"] = speech_engine.status().get("engines", {})
                try:
                    from minilm_provider import MiniLMProvider
                    result["engines"]["MiniLM"] = MiniLMProvider().status()
                except Exception as exc:
                    result["engines"]["MiniLM"] = {
                        "available": False, "error": str(exc)
                    }
                try:
                    stats = database.get_stats()
                    database_ready = bool(stats.get("verses", 0))
                    result["engines"]["Bible database"] = {
                        "available": database_ready,
                        "ready": database_ready,
                        "details": stats,
                        "error": None if database_ready else "No Bible verses are installed.",
                    }
                except Exception as exc:
                    result["engines"]["Bible database"] = {
                        "available": False, "error": str(exc)
                    }
                try:
                    result["capture"] = live_speech_runtime.pipeline.audio_capture.status()
                except Exception as exc:
                    result["capture"] = {"running": False, "error": str(exc)}
                return self.send_json(result)

            return self.send_json({
                "success": False,
                "error": "Endpoint not found"
            }, 404)

        except Exception as exc:
            import traceback
            print("[AutoBible API] INTERNAL SERVER ERROR:")
            traceback.print_exc()
            try:
                return self.send_json({
                    "success": False,
                    "error": str(exc)
                }, 500)
            except (BrokenPipeError, ConnectionResetError):
                return None

    def do_POST(self):
        path = self.path.split("?", 1)[0].rstrip("/")

        try:
            data = self.read_json()

            # Non-mutating endpoint used by the packaged PyWebView bridge smoke test.
            if path == "/api/bridge/diagnostic":
                challenge = data.get("challenge") if isinstance(data, dict) else None
                if not isinstance(challenge, str) or not challenge or len(challenge) > 128:
                    return self.send_json({
                        "success": False,
                        "error": "A valid diagnostic challenge is required."
                    }, 400)
                return self.send_json({
                    "success": True,
                    "method": "POST",
                    "challenge": challenge
                })

            # Save and restore all frontend settings.
            if path == "/api/settings/all":
                import json
                from pathlib import Path

                settings = data.get("settings", {})
                if not isinstance(settings, dict):
                    return self.send_json({
                        "success": False,
                        "error": "Settings must be an object."
                    }, 400)

                settings_file = (
                    Path(__file__).resolve().parent.parent
                    / "data" / "settings-all.json"
                )
                settings_file.parent.mkdir(parents=True, exist_ok=True)
                temporary = settings_file.with_suffix(".tmp")
                temporary.write_text(json.dumps(settings, indent=2))
                temporary.replace(settings_file)

                return self.send_json({
                    "success": True,
                    "message": "All settings saved.",
                    "count": len(settings)
                })

            # Save selected photographic background.
            if path == "/api/backgrounds/select":
                import background_manager
                try:
                    result = background_manager.select_background(
                        data.get("background_id")
                    )
                    return self.send_json(result)
                except (ValueError, OSError) as exc:
                    return self.send_json({
                        "success": False,
                        "error": str(exc)
                    }, 400)

            # Upload a photograph to the backend library.
            if path == "/api/backgrounds/upload":
                import base64
                import uuid
                import background_manager

                name = str(data.get("name") or "Uploaded background")
                data_url = data.get("dataUrl") or ""

                if not isinstance(data_url, str) or "," not in data_url:
                    return self.send_json({
                        "success": False,
                        "error": "Invalid image data."
                    }, 400)

                header, encoded = data_url.split(",", 1)
                mime = header.split(";")[0].replace("data:", "").lower()
                extensions = {
                    "image/jpeg": ".jpg",
                    "image/png": ".png",
                    "image/webp": ".webp"
                }

                if mime not in extensions:
                    return self.send_json({
                        "success": False,
                        "error": "Only JPG, PNG and WebP images are supported."
                    }, 400)

                try:
                    raw = base64.b64decode(encoded, validate=True)
                except Exception:
                    return self.send_json({
                        "success": False,
                        "error": "Invalid image data."
                    }, 400)

                if not raw or len(raw) > 12 * 1024 * 1024:
                    return self.send_json({
                        "success": False,
                        "error": "Image must be smaller than 12 MB."
                    }, 400)

                background_manager.initialize()
                filename = "uploaded-" + uuid.uuid4().hex[:14] + extensions[mime]
                destination = background_manager.BACKGROUND_DIR / filename
                destination.write_bytes(raw)

                background_id = "backend-" + filename
                background_manager.select_background(background_id)

                item = {
                    "id": background_id,
                    "name": name,
                    "type": "photo",
                    "url": "/api/backgrounds/image/" + filename
                }

                return self.send_json({
                    "success": True,
                    "background": item
                })

            if path == "/api/settings":
                allowed = {
                    "automatic_projection",
                    "verse_recognition",
                    "event_recognition",
                }
                values = {
                    key: value for key, value in data.items()
                    if key in allowed
                }

                if not values or len(values) != len(data):
                    raise ValidationError(
                        "Provide valid settings: automatic_projection, "
                        "verse_recognition, event_recognition."
                    )

                if any(not isinstance(value, bool) for value in values.values()):
                    raise ValidationError("Setting values must be true or false.")

                return self.send_json(app_preferences.set_settings(values))

            if path == "/api/chapter/select":
                import chapter_navigation
                result = chapter_navigation.select_verses(
                    data.get("start_verse", data.get("verse")),
                    data.get("end_verse"),
                )
                if result.get("success"):
                    event_manager.publish("preview.updated", {"chapter_navigation": True})
                return self.send_json(result)

            if path == "/api/chapter/navigate":
                import chapter_navigation
                result = chapter_navigation.navigate(data.get("direction"))
                if result.get("success"):
                    event_manager.publish("preview.updated", {"chapter_navigation": True})
                return self.send_json(result)

            if path == "/api/reference":
                reference = data.get("reference", "")
                translation = data.get("translation", "KJV")

                result = reference_engine.resolve_reference(
                    reference, translation
                )
                return self.send_json(result)

            if path == "/api/detect" or path == "/api/context/suggest":
                from retrieval_pipeline import retrieve_scriptures
                import chapter_navigation
                from minilm_provider import MiniLMProvider

                text = data.get("text", "")
                translation = str(
                    data.get("translation", "KJV")
                ).upper()

                if not isinstance(text, str):
                    raise ValidationError("Text must be a string")

                if len(text) > 10000:
                    raise ValidationError("Text is too long")

                provider = MiniLMProvider()
                provider_status = provider.status()

                # Do not attempt model inference unless both model files exist.
                if not provider_status["available"]:
                    provider = None

                contextual_reference = chapter_navigation.prepare_transcript(
                    text, translation
                )
                retrieval_text = contextual_reference or text

                # Do not repeatedly detect the verse while the pastor reads
                # Scripture already displayed to the audience.
                if (
                    contextual_reference is None
                    and chapter_navigation.is_projected_scripture_reading(text)
                ):
                    return self.send_json({
                        "success": True,
                        "recognized": False,
                        "count": 0,
                        "results": [],
                        "status": "reading_projected_scripture",
                        "message": "Pastor is reading the Scripture currently on screen.",
                    })

                from retrieval_pipeline import is_scripture_search_request
                # Explore is an explicit search action; microphone detection
                # still requires a Scripture-specific cue.
                search_intent = is_scripture_search_request(
                    path, retrieval_text
                )
                result = retrieve_scriptures(
                    retrieval_text,
                    selected_translation=translation,
                    provider=provider,
                    limit=min(max(int(data.get("limit", 10)), 1), 20),
                    include_verse_recognition=
                        app_preferences.get_settings()["verse_recognition"],
                    include_event_recognition=(
                        app_preferences.get_settings()["event_recognition"]
                        and search_intent
                    ),
                    include_keyword=search_intent,
                    include_semantic=provider is not None and search_intent,
                )
                result["scripture_search_intent"] = search_intent

                result["recognized"] = bool(result["results"])
                result["count"] = len(result["results"])
                result["contextual_reference"] = contextual_reference
                chapter_navigation.sync_candidate(result)

                result["model_status"] = (
                    "ready" if provider is not None else "not_installed"
                )

                from automatic_projection import apply_automatic_projection
                projection = apply_automatic_projection(result)
                result["projection"] = projection

                if projection["preview_updated"]:
                    event_manager.publish("preview.updated", {
                        "automatic": True,
                        "translation": translation,
                    })

                if projection["audience_updated"]:
                    event_manager.publish("audience.updated")

                return self.send_json(result)

            if path == "/api/present":
                verses = data.get("verses") or []
                translation = data.get("translation", "KJV")

                if verses:
                    presentation_state.set_preview(verses, translation)

                result = presentation_state.display_preview()
                event_manager.publish("audience.updated")
                return self.send_json(result)

            if path == "/api/preview":
                import chapter_navigation

                result = chapter_navigation.load_reference(
                    data.get("reference", ""),
                    data.get("translation", "KJV"),
                )

                if result.get("success"):
                    # chapter_navigation returns the selected passage
                    # as selected_verses, not verses.
                    verses = (
                        result.get("selected_verses")
                        or result.get("verses")
                        or []
                    )

                    if not verses:
                        result["success"] = False
                        result["error"] = (
                            "The reference loaded, but no selected verses "
                            "were returned. Preview was not changed."
                        )
                    else:
                        presentation_state.set_preview(
                            verses,
                            result.get(
                                "translation",
                                data.get("translation", "KJV"),
                            ),
                        )
                        event_manager.publish(
                            "preview.updated",
                            {"reference": data.get("reference")},
                        )

                return self.send_json(result)

            if path == "/api/display":
                result = presentation_state.display_preview()
                event_manager.publish("audience.updated")
                return self.send_json(result)

            if path == "/api/audience/clear":
                result = presentation_state.clear_audience()
                event_manager.publish("audience.cleared")
                return self.send_json(result)

            if path == "/api/preview/clear":
                return self.send_json(
                    presentation_state.clear_preview()
                )

            if path == "/api/audio/start":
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

            if path == "/api/audio/stop":
                result = live_speech_runtime.stop()
                audio_monitor.stop()
                event_manager.publish("audio.stopped")
                return self.send_json(result)

            return self.send_json({
                "success": False,
                "error": "Endpoint not found"
            }, 404)

        except ValidationError as exc:
            return self.send_json({
                "success": False,
                "error": str(exc)
            }, 400)

        except ValueError as exc:
            return self.send_json({
                "success": False,
                "error": str(exc)
            }, 400)

        except Exception as exc:
            return self.send_json({
                "success": False,
                "error": str(exc)
            }, 500)

    def log_message(self, format, *args):
        print("[AutoBible API]", format % args)

# AutoBible AI API Reference

Generated from the actual backend source.

## Server architecture

- HTTP server: Python ThreadingHTTPServer
- Request handler: APIHandler
- Request/response format: JSON
- CORS: configured by APIHandler.send_json
- API implementation: api_routes.py

## Discovered routes

| Method | Path | Handler |
|---|---|---|
| `POST` | `/api/audience/clear` | `do_POST` |
| `GET` | `/api/audio/devices` | `do_GET` |
| `POST` | `/api/audio/start` | `do_POST` |
| `GET` | `/api/audio/status` | `do_GET` |
| `POST` | `/api/audio/stop` | `do_POST` |
| `GET` | `/api/books` | `do_GET` |
| `POST` | `/api/context/suggest` | `do_POST` |
| `POST` | `/api/detect` | `do_POST` |
| `POST` | `/api/display` | `do_POST` |
| `GET` | `/api/health` | `do_GET` |
| `GET` | `/api/history` | `do_GET` |
| `GET` | `/api/presentation` | `do_GET` |
| `POST` | `/api/preview` | `do_POST` |
| `POST` | `/api/preview/clear` | `do_POST` |
| `POST` | `/api/reference` | `do_POST` |
| `GET` | `/api/settings` | `do_GET` |
| `POST` | `/api/settings` | `do_POST` |
| `GET` | `/api/status` | `do_GET` |
| `GET` | `/api/translations` | `do_GET` |

## Actual handler implementation

The following source is included to preserve the actual request,
response, validation, and error-handling behavior.

### `do_GET`

```python
def do_GET(self):
        path = self.path.split("?", 1)[0].rstrip("/")

        try:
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

            if path == "/api/books":
                from urllib.parse import parse_qs, urlparse
                params = parse_qs(urlparse(self.path).query)
                translation = params.get("translation", ["KJV"])[0]

                return self.send_json({
                    "success": True,
                    "books": bible_library.get_books(translation)
                })

            if path == "/api/presentation":
                return self.send_json(presentation_state.get_state())

            if path == "/api/history":
                return self.send_json({
                    "success": True,
                    "history": presentation_state.get_history()
                })

            if path == "/api/audio/devices":
                return self.send_json(audio_input.list_devices())

            if path == "/api/audio/status":
                result = audio_monitor.status()
                result["pipeline"] = live_speech_runtime.status()
                return self.send_json(result)

            return self.send_json({
                "success": False,
                "error": "Endpoint not found"
            }, 404)

        except Exception as exc:
            return self.send_json({
                "success": False,
                "error": str(exc)
            }, 500)
```

### `do_POST`

```python
def do_POST(self):
        path = self.path.split("?", 1)[0].rstrip("/")

        try:
            data = self.read_json()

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

            if path == "/api/reference":
                reference = data.get("reference", "")
                translation = data.get("translation", "KJV")

                result = reference_engine.resolve_reference(
                    reference, translation
                )
                return self.send_json(result)

            if path == "/api/detect" or path == "/api/context/suggest":
                from retrieval_pipeline import retrieve_scriptures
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

                result = retrieve_scriptures(
                    text,
                    selected_translation=translation,
                    provider=provider,
                    limit=min(max(int(data.get("limit", 10)), 1), 20),
                    include_verse_recognition=
                        app_preferences.get_settings()["verse_recognition"],
                    include_event_recognition=
                        app_preferences.get_settings()["event_recognition"],
                )

                result["recognized"] = bool(result["results"])
                result["count"] = len(result["results"])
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

            if path == "/api/preview":
                result = reference_engine.resolve_and_preview(
                    data.get("reference", ""),
                    data.get("translation", "KJV")
                )

                if result["success"]:
                    event_manager.publish("preview.updated", {
                        "reference": data.get("reference")
                    })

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
```

### `do_OPTIONS`

```python
def do_OPTIONS(self):
        self.send_json({"success": True})
```

### `send_json`

```python
def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")

        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()
        self.wfile.write(body)
```

### `read_json`

```python
def read_json(self):
        length = int(self.headers.get("Content-Length", "0"))

        if length > 1024 * 1024:
            raise ValidationError("Request body is too large")

        return parse_json_body(self.rfile.read(length))
```

## Important

This is a source-derived API reference, not an OpenAPI specification.
The frontend must follow the actual handler behavior.

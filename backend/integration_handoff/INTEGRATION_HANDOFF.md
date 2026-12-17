# AutoBible AI — Frontend Integration Handoff

## 1. Backend architecture

The backend uses Python's built-in ThreadingHTTPServer.
It does not use FastAPI or an ASGI application.

The request handler is `APIHandler` in `api_routes.py`.

The application startup is handled by `main.py`.

## 2. API contract

See `api-contract.json` for the discovered route inventory and
backend event inventory.

See `API_REFERENCE.md` for the actual HTTP handler source.

## 3. Live event architecture

The backend event manager stores events in memory.

- Maximum retained events: 500.
- Events have an ID, type, data and timestamp.
- The event manager exposes Python functions for publishing
  and retrieving events.
- No WebSocket server was found.
- No frontend event-delivery HTTP endpoint has been verified.

Therefore, the frontend must not assume WebSocket or SSE support.
A frontend event transport will need to be implemented before
live event subscription can be connected.

## 4. Integration rules

1. Never silently substitute a different Bible translation.
2. Only offer translations that are actually installed.
3. Keep AI and Manual translation preferences separate.
4. Recognition updates Preview, not Audience Display.
5. Automatic Projection is OFF by default.
6. Ambiguous or unavailable passages must not be projected.
7. Verse and Biblical Event Recognition are independent settings.
8. AI Mode and Manual Mode share the local Bible library.
9. Keep the audience display separate from operator controls.
10. Handle offline operation and API errors gracefully.

## 5. Startup

From the backend directory:

```bash
python main.py
```

The configured host and port are read from `config.py`.

## 6. Current limitations

- No complete Bible translation package is installed.
- Vosk and its speech model are not installed in this Termux environment.
- Real microphone and projector operation remain unverified.
- Semantic infrastructure tests use a test provider.
- Event delivery to a frontend has not yet been implemented.

## 7. Source of truth

The current Python backend is authoritative.
Do not invent API endpoints, request fields, response fields,
or event payloads.

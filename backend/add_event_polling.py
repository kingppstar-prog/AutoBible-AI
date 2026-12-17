from pathlib import Path
from datetime import datetime
import shutil
import sys

api = Path("api_routes.py")
source = api.read_text(encoding="utf-8")

needle = '''            if path == "/api/history":
                return self.send_json({
                    "success": True,
                    "history": presentation_state.get_history()
                })

'''
replacement = needle + '''            if path == "/api/events":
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

'''

if 'if path == "/api/events":' in source:
    print("Event polling endpoint already exists. No source changes made.")
elif needle not in source:
    print("ERROR: Expected history route was not found. No changes made.")
    sys.exit(1)
else:
    backup_dir = Path("../backups") / (
        "event-polling-" + datetime.now().strftime("%Y%m%d-%H%M%S")
    )
    backup_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(api, backup_dir / "api_routes.py")
    api.write_text(source.replace(needle, replacement, 1), encoding="utf-8")
    print("PATCHED api_routes.py")
    print("Backup:", backup_dir)

test = Path("test_event_api.py")
test.write_text(r'''import unittest

import event_manager
from api_routes import APIHandler


class EventPollingAPITests(unittest.TestCase):
    def call_endpoint(self, path):
        handler = object.__new__(APIHandler)
        handler.path = path
        captured = {}
        handler.send_json = lambda data, status=200: captured.update(
            data=data, status=status
        )
        handler.do_GET()
        return captured

    def setUp(self):
        event_manager.clear_events()

    def test_returns_events_and_cursor(self):
        first = event_manager.publish("test.first", {"value": 1})
        second = event_manager.publish("test.second", {"value": 2})

        result = self.call_endpoint("/api/events?after_id=0&limit=100")
        body = result["data"]

        self.assertEqual(result["status"], 200)
        self.assertTrue(body["success"])
        self.assertEqual([e["id"] for e in body["events"]],
                         [first["id"], second["id"]])
        self.assertEqual(body["next_after_id"], second["id"])
        self.assertEqual(body["latest_event_id"], second["id"])

    def test_cursor_excludes_old_events(self):
        first = event_manager.publish("test.first", {})
        second = event_manager.publish("test.second", {})

        result = self.call_endpoint(
            f"/api/events?after_id={first['id']}"
        )
        self.assertEqual(result["status"], 200)
        self.assertEqual(
            [e["id"] for e in result["data"]["events"]],
            [second["id"]]
        )

    def test_rejects_invalid_parameters(self):
        for path in (
            "/api/events?after_id=abc",
            "/api/events?after_id=-1",
            "/api/events?limit=0",
            "/api/events?limit=201",
        ):
            with self.subTest(path=path):
                result = self.call_endpoint(path)
                self.assertEqual(result["status"], 400)
                self.assertFalse(result["data"]["success"])

    def test_empty_queue(self):
        result = self.call_endpoint("/api/events")
        self.assertEqual(result["status"], 200)
        self.assertEqual(result["data"]["events"], [])
        self.assertEqual(result["data"]["next_after_id"], 0)


if __name__ == "__main__":
    unittest.main()
''', encoding="utf-8")

print("Created test_event_api.py")

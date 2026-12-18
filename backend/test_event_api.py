import unittest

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

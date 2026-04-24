import json
import unittest

from server.event_bus import format_sse, serialize_snapshot_event
from server.models import DashboardSnapshot, Task


class EventBusTests(unittest.TestCase):
    def test_format_sse_includes_event_and_json_data(self):
        payload = format_sse("tasks", {"count": 2})

        self.assertIn("event: tasks", payload)
        self.assertIn("data: {\"count\": 2}", payload)
        self.assertTrue(payload.endswith("\n\n"))

    def test_serialize_snapshot_event_wraps_snapshot_payload(self):
        snapshot = DashboardSnapshot(tasks=[Task(task_id="t1", root_session_id="s1", title="Task 1")])

        raw = serialize_snapshot_event(snapshot)
        lines = [line for line in raw.splitlines() if line.startswith("data: ")]
        data = json.loads(lines[0][6:])

        self.assertEqual(data["type"], "tasks")
        self.assertIn("snapshot", data)
        self.assertEqual(data["snapshot"]["tasks"][0]["task_id"], "t1")


if __name__ == "__main__":
    unittest.main()

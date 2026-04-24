import json
import unittest

from fastapi.testclient import TestClient

from server.app import create_app
from server.models import DashboardSnapshot, Task, TaskMetrics


class ReleaseApiExtensionsTests(unittest.TestCase):
    def test_metrics_summary_endpoint_returns_global_snapshot_summary(self):
        metrics = TaskMetrics(task_id="t1")
        metrics.primary.active_units = 1
        metrics.primary.input_tokens = 70
        metrics.primary.output_tokens = 50
        metrics.secondary.active_units = 2
        metrics.secondary.input_tokens = 50
        metrics.secondary.output_tokens = 30
        snapshot = DashboardSnapshot(
            tasks=[Task(task_id="t1", root_session_id="root", title="Task", status="running")],
            metrics=[metrics],
        )
        client = TestClient(create_app(snapshot_provider=lambda: snapshot))

        response = client.get("/api/metrics/summary")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["task_count"], 1)
        self.assertEqual(data["running_task_count"], 1)
        self.assertEqual(data["primary_active_units"], 1)
        self.assertEqual(data["secondary_active_units"], 2)
        self.assertEqual(data["total_tokens"], 200)

    def test_events_endpoint_streams_sse_snapshot(self):
        snapshot = DashboardSnapshot(tasks=[Task(task_id="t1", root_session_id="root", title="Task")])
        client = TestClient(create_app(snapshot_provider=lambda: snapshot))

        with client.stream("GET", "/events") as response:
            body = next(response.iter_text())

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"].split(";")[0], "text/event-stream")
        self.assertIn("event: tasks", body)
        payload_line = next(line for line in body.splitlines() if line.startswith("data: "))
        payload = json.loads(payload_line[6:])
        self.assertEqual(payload["type"], "tasks")
        self.assertEqual(payload["snapshot"]["tasks"][0]["task_id"], "t1")


if __name__ == "__main__":
    unittest.main()

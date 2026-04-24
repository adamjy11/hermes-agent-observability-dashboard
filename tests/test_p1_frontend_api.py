import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from server.app import create_app
from server.models import DashboardSnapshot, Task


class FrontendApiContractTests(unittest.TestCase):
    def test_tasks_endpoint_includes_connection_metadata(self):
        def provider():
            return DashboardSnapshot(
                tasks=[
                    Task(
                        task_id="task-1",
                        root_session_id="root-1",
                        display_title="任务一",
                        status="running",
                        updated_at=1_700_000_000,
                    )
                ]
            )

        client = TestClient(create_app(snapshot_provider=provider))

        with patch("server.app.time.time", return_value=1_700_000_001):
            response = client.get("/api/tasks")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("connection", payload)
        self.assertEqual(payload["connection"]["status"], "connected")
        self.assertEqual(payload["connection"]["level"], "ok")
        self.assertEqual(payload["connection"]["latest_update_at"], 1_700_000_000)


if __name__ == "__main__":
    unittest.main()

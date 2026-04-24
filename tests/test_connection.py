import unittest
from unittest.mock import patch

from server.app import assess_connection_status
from server.models import DashboardSnapshot, Task


class ConnectionStatusTests(unittest.TestCase):
    def test_connection_ok_when_provider_returns_current_data(self):
        snapshot = DashboardSnapshot(tasks=[Task(task_id="t", root_session_id="t", updated_at=100)])

        status = assess_connection_status(lambda: snapshot, stale_after_seconds=10, now=105)

        self.assertEqual(status["level"], "ok")
        self.assertEqual(status["status"], "connected")
        self.assertEqual(status["message"], "实时数据正常")

    def test_connection_degraded_when_snapshot_is_stale(self):
        snapshot = DashboardSnapshot(tasks=[Task(task_id="t", root_session_id="t", updated_at=80)])

        status = assess_connection_status(lambda: snapshot, stale_after_seconds=10, now=100)

        self.assertEqual(status["level"], "degraded")
        self.assertEqual(status["status"], "stale")
        self.assertIn("数据超过", status["message"])

    def test_connection_disconnected_when_provider_raises(self):
        def broken():
            raise RuntimeError("db missing")

        status = assess_connection_status(broken, stale_after_seconds=10, now=100)

        self.assertEqual(status["level"], "disconnected")
        self.assertEqual(status["status"], "error")
        self.assertIn("db missing", status["message"])

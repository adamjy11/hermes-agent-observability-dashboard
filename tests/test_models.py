import unittest

from server.models import Event, Task, TaskMetrics


class ModelsTests(unittest.TestCase):
    def test_task_defaults_are_safe(self):
        task = Task(task_id="t", root_session_id="s")

        self.assertEqual(task.status, "unknown")
        self.assertEqual(task.progress_percent, 0)
        self.assertEqual(task.progress_source, "unknown")
        self.assertEqual(task.display_title, "未命名任务")
        self.assertFalse(task.is_current)

    def test_metrics_exposes_total_tokens(self):
        metrics = TaskMetrics(task_id="t")
        metrics.primary.input_tokens = 10
        metrics.primary.output_tokens = 5

        self.assertEqual(metrics.primary.total_tokens, 15)

    def test_event_does_not_require_raw_content(self):
        event = Event(event_id="e", task_id="t", session_id="s", role="primary", type="message", summary="hello", timestamp=1)

        self.assertEqual(event.raw_source, "state_db")


if __name__ == "__main__":
    unittest.main()

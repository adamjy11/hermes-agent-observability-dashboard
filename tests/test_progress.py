import unittest

from server.models import AgentWork, Task
from server.progress import calculate_progress


class ProgressTests(unittest.TestCase):
    def test_completed_task_is_100_explicit(self):
        task = Task(task_id="t1", root_session_id="s1", title="Done", status="completed", ended_at=10)

        percent, source = calculate_progress(task, [], event_count=0)

        self.assertEqual(percent, 100)
        self.assertEqual(source, "explicit")

    def test_empty_unknown_task_is_unknown(self):
        task = Task(task_id="t1", root_session_id="s1", title="Empty", status="unknown")

        percent, source = calculate_progress(task, [], event_count=0)

        self.assertEqual(percent, 0)
        self.assertEqual(source, "unknown")

    def test_child_session_moves_progress_to_40_event_based(self):
        task = Task(task_id="t1", root_session_id="s1", title="Running", status="running")
        works = [
            AgentWork(work_id="s1", task_id="t1", session_id="s1", role="primary", model="gpt-5.4"),
            AgentWork(work_id="s2", task_id="t1", session_id="s2", role="secondary", model="MiniMax-M2.7"),
        ]

        percent, source = calculate_progress(task, works, event_count=2)

        self.assertGreaterEqual(percent, 40)
        self.assertEqual(source, "event_based")


if __name__ == "__main__":
    unittest.main()

import unittest

from server.aggregator import aggregate_tasks
from server.models import AgentWork, MessageRecord, SessionRecord, Task
from server.privacy import summarize_content
from server.progress import calculate_progress


class P1BackendTests(unittest.TestCase):
    def test_timeline_classifies_roles_and_filters_empty_noise_events(self):
        sessions = [SessionRecord(id="root", model="gpt-5.4", started_at=1)]
        messages = [
            MessageRecord(id="m1", session_id="root", role="user", content="做 P1", timestamp=2),
            MessageRecord(id="m2", session_id="root", role="assistant", content='{"snapshot":"- document","element_count":99}', timestamp=3),
            MessageRecord(id="m3", session_id="root", role="assistant", tool_name="browser_snapshot", timestamp=4),
            MessageRecord(id="m4", session_id="root", role="tool", tool_name="browser_snapshot", content='{"snapshot":"- document"}', timestamp=5),
        ]

        snapshot = aggregate_tasks(sessions, messages)

        self.assertEqual([e.type for e in snapshot.events], ["user_message", "tool_start", "tool_result"])
        self.assertTrue(all(e.summary for e in snapshot.events))
        self.assertEqual([e.raw_source for e in snapshot.events], ["state_db", "state_db", "state_db"])

    def test_progress_uses_running_activity_without_overstating_completion(self):
        task = Task(task_id="t", root_session_id="root", status="running")
        works = [
            AgentWork(work_id="root", task_id="t", session_id="root", role="primary", model="gpt-5.4", status="running", message_count=4, tool_call_count=1),
            AgentWork(work_id="child", task_id="t", session_id="child", role="secondary", model="MiniMax-M2.7", status="completed", message_count=2, tool_call_count=2),
        ]

        percent, source = calculate_progress(task, works, event_count=7)

        self.assertGreaterEqual(percent, 70)
        self.assertLess(percent, 100)
        self.assertEqual(source, "event_based")

    def test_noise_filter_drops_browser_payload_success_wrappers(self):
        summary = summarize_content('{"success":true,"snapshot":"- document","element_count":12}', max_length=200)

        self.assertEqual(summary, "")

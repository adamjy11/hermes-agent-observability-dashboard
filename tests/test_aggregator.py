import unittest

from server.aggregator import aggregate_tasks
from server.models import MessageRecord, SessionRecord


class AggregatorTests(unittest.TestCase):
    def test_keeps_parallel_tasks_isolated(self):
        sessions = [
            SessionRecord(id="root-a", model="gpt-5.4", parent_session_id=None, title="Task A", input_tokens=100, output_tokens=50, message_count=2, tool_call_count=1, started_at=1),
            SessionRecord(id="child-a", model="MiniMax-M2.7", parent_session_id="root-a", input_tokens=30, output_tokens=20, message_count=1, tool_call_count=1, started_at=2),
            SessionRecord(id="root-b", model="gpt-5.4", parent_session_id=None, title="Task B", input_tokens=200, output_tokens=100, message_count=3, tool_call_count=0, started_at=3),
            SessionRecord(id="child-b", model="MiniMax-M2.7", parent_session_id="root-b", input_tokens=10, output_tokens=10, message_count=1, tool_call_count=0, started_at=4),
        ]

        snapshot = aggregate_tasks(sessions, [])

        by_id = {task.task_id: task for task in snapshot.tasks}
        metrics = {metric.task_id: metric for metric in snapshot.metrics}
        self.assertEqual(set(by_id), {"root-a", "root-b"})
        self.assertEqual(metrics["root-a"].primary.total_tokens, 150)
        self.assertEqual(metrics["root-a"].secondary.total_tokens, 50)
        self.assertEqual(metrics["root-b"].primary.total_tokens, 300)
        self.assertEqual(metrics["root-b"].secondary.total_tokens, 20)

    def test_maps_primary_and_secondary_roles(self):
        sessions = [
            SessionRecord(id="root", model="gpt-5.4", parent_session_id=None, input_tokens=10, output_tokens=5),
            SessionRecord(id="child", model="MiniMax-M2.7", parent_session_id="root", input_tokens=3, output_tokens=2),
        ]

        snapshot = aggregate_tasks(sessions, [])

        roles = {work.session_id: work.role for work in snapshot.work_units}
        self.assertEqual(roles["root"], "primary")
        self.assertEqual(roles["child"], "secondary")

    def test_marks_latest_running_task_as_current_and_keeps_chinese_display_title(self):
        sessions = [
            SessionRecord(id="older", model="gpt-5.4", parent_session_id=None, title="旧任务", started_at=1),
            SessionRecord(id="current", model="gpt-5.4", parent_session_id=None, title="代码开发进度同步", started_at=5),
            SessionRecord(id="finished", model="gpt-5.4", parent_session_id=None, title="完成任务", started_at=9, ended_at=10),
        ]

        snapshot = aggregate_tasks(sessions, [])
        tasks = {task.task_id: task for task in snapshot.tasks}

        self.assertTrue(tasks["current"].is_current)
        self.assertFalse(tasks["older"].is_current)
        self.assertFalse(tasks["finished"].is_current)
        self.assertEqual(tasks["current"].display_title, "代码开发进度同步")

    def test_uses_user_message_as_chinese_display_title_when_session_title_missing(self):
        sessions = [SessionRecord(id="root", model="gpt-5.4", parent_session_id=None, title=None, started_at=1)]
        messages = [
            MessageRecord(id="m1", session_id="root", role="system", content="[SYSTEM: internal instruction]", timestamp=1),
            MessageRecord(id="m2", session_id="root", role="user", content="以后每一个任务我都希望可以用中文标清楚是什么任务", timestamp=2),
        ]

        snapshot = aggregate_tasks(sessions, messages)

        self.assertEqual(snapshot.tasks[0].display_title, "以后每一个任务我都希望可以用中文标清楚是什么任务")

    def test_skips_system_like_messages_when_building_display_title(self):
        sessions = [SessionRecord(id="root", model="gpt-5.4", parent_session_id=None, title=None, started_at=1)]
        messages = [
            MessageRecord(id="m1", session_id="root", role="system", content="[SYSTEM: should not be task name]", timestamp=1),
            MessageRecord(id="m2", session_id="root", role="user", content='[SYSTEM: The user has invoked the "apple/imessage" skill]', timestamp=2),
            MessageRecord(id="m3", session_id="root", role="user", content="[System note: previous turn was interrupted]", timestamp=3),
            MessageRecord(id="m4", session_id="root", role="assistant", content="assistant reply", timestamp=4),
        ]

        snapshot = aggregate_tasks(sessions, messages)

        self.assertEqual(snapshot.tasks[0].display_title, "未命名任务")

    def test_skips_system_like_session_title_when_building_display_title(self):
        sessions = [
            SessionRecord(
                id="root",
                model="MiniMax-M2.7",
                parent_session_id=None,
                title='[SYSTEM: The user has invoked the "apple/imessage" skill]',
                started_at=1,
            )
        ]
        messages = [
            MessageRecord(id="m1", session_id="root", role="user", content="每天早上发日报到飞书", timestamp=2),
        ]

        snapshot = aggregate_tasks(sessions, messages)

        self.assertEqual(snapshot.tasks[0].display_title, "每天早上发日报到飞书")

    def test_shortens_instruction_style_english_titles_to_chinese_labels(self):
        sessions = [
            SessionRecord(id="root", model="gpt-5.4", parent_session_id=None, title="Use delegate_task exactly once with toolsets ['terminal'] to run a child task that gets today's date, then answer in one sentence.", started_at=1),
        ]

        snapshot = aggregate_tasks(sessions, [])

        self.assertEqual(snapshot.tasks[0].display_title, "委派子任务获取日期")

    def test_normalizes_clarifying_title_to_chinese_label(self):
        sessions = [
            SessionRecord(id="root", model="gpt-5.4", parent_session_id=None, title="Clarifying Page Parameter Context", started_at=1),
        ]

        snapshot = aggregate_tasks(sessions, [])

        self.assertEqual(snapshot.tasks[0].display_title, "澄清页面参数上下文")

    def test_falls_back_to_placeholder_when_title_and_messages_missing(self):
        sessions = [SessionRecord(id="root", model="gpt-5.4", parent_session_id=None, title=None, started_at=1)]

        snapshot = aggregate_tasks(sessions, [])

        self.assertEqual(snapshot.tasks[0].display_title, "未命名任务")

    def test_infers_current_activity_from_recent_tool_pattern(self):
        sessions = [
            SessionRecord(
                id="root",
                model="gpt-5.4",
                parent_session_id=None,
                title="修复测试",
                message_count=3,
                tool_call_count=2,
                started_at=1,
            )
        ]
        messages = [
            MessageRecord(id="m1", session_id="root", role="user", content="修复 failing tests", timestamp=1),
            MessageRecord(id="m2", session_id="root", role="assistant", tool_name="functions.exec_command", timestamp=2),
            MessageRecord(id="m3", session_id="root", role="assistant", tool_name="functions.apply_patch", timestamp=3),
        ]

        snapshot = aggregate_tasks(sessions, messages)

        self.assertEqual(snapshot.work_units[0].current_activity, "正在调用工具：执行终端命令、修改代码")

    def test_current_activity_uses_sanitized_assistant_summary(self):
        sessions = [
            SessionRecord(id="root", model="gpt-5.4", parent_session_id=None, message_count=2, started_at=1),
        ]
        messages = [
            MessageRecord(id="m1", session_id="root", role="user", content="解释实现", timestamp=1),
            MessageRecord(
                id="m2",
                session_id="root",
                role="assistant",
                content="<think>private reasoning</think>我会检查 api_key=secret 后给出结论",
                timestamp=2,
            ),
        ]

        snapshot = aggregate_tasks(sessions, messages)
        activity = snapshot.work_units[0].current_activity

        self.assertIn("正在整理回复：我会检查 api_key=[REDACTED] 后给出结论", activity)
        self.assertNotIn("private reasoning", activity)
        self.assertNotIn("secret", activity)

    def test_infers_primary_and_secondary_activity_independently(self):
        sessions = [
            SessionRecord(id="root", model="gpt-5.4", parent_session_id=None, message_count=1, started_at=1),
            SessionRecord(id="child", model="MiniMax-M2.7", parent_session_id="root", tool_call_count=1, started_at=2),
        ]
        messages = [
            MessageRecord(id="m1", session_id="root", role="user", content="分析 Dashboard 活动状态", timestamp=1),
            MessageRecord(id="m2", session_id="child", role="assistant", tool_name="functions.exec_command", timestamp=2),
        ]

        snapshot = aggregate_tasks(sessions, messages)
        activities = {work.role: work.current_activity for work in snapshot.work_units}

        self.assertEqual(activities["primary"], "正在处理用户请求：分析 Dashboard 活动状态")
        self.assertEqual(activities["secondary"], "正在调用工具：执行终端命令")

    def test_event_summary_skips_system_like_message_content(self):
        sessions = [SessionRecord(id="root", model="gpt-5.4", parent_session_id=None, title="任务", started_at=1)]
        messages = [
            MessageRecord(id="m1", session_id="root", role="assistant", content="[SYSTEM: hidden chain of thought]", timestamp=1),
        ]

        snapshot = aggregate_tasks(sessions, messages)

        self.assertEqual(snapshot.events, [])

    def test_event_summary_skips_session_meta_noise(self):
        sessions = [SessionRecord(id="root", model="gpt-5.4", parent_session_id=None, title="任务", started_at=1)]
        messages = [
            MessageRecord(id="m1", session_id="root", role="assistant", content="session_meta", timestamp=1),
        ]

        snapshot = aggregate_tasks(sessions, messages)

        self.assertEqual(snapshot.events, [])

    def test_marks_child_work_idle_when_root_task_is_completed(self):
        sessions = [
            SessionRecord(id="root", model="gpt-5.4", parent_session_id=None, title="完成任务", started_at=1, ended_at=10),
            SessionRecord(id="child", model="MiniMax-M2.7", parent_session_id="root", tool_call_count=2, message_count=3, started_at=2),
        ]
        messages = [
            MessageRecord(id="m1", session_id="child", role="assistant", content="这里是补充结论", timestamp=3),
        ]

        snapshot = aggregate_tasks(sessions, messages)
        task = snapshot.tasks[0]
        metrics = snapshot.metrics[0]
        works = {work.session_id: work for work in snapshot.work_units}

        self.assertEqual(task.status, "completed")
        self.assertEqual(works["root"].status, "completed")
        self.assertEqual(works["child"].status, "completed")
        self.assertEqual(works["child"].current_activity, "最近回复：这里是补充结论")
        self.assertEqual(metrics.secondary.active_units, 0)


if __name__ == "__main__":
    unittest.main()

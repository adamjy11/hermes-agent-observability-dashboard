import unittest

from fastapi.testclient import TestClient

from server.app import create_app
from server.models import AgentWork, DashboardSnapshot, Event, Task, TaskMetrics


class ApiTests(unittest.TestCase):
    def test_health(self):
        app = create_app(snapshot_provider=lambda: DashboardSnapshot())
        client = TestClient(app)

        response = client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_tasks_returns_snapshot_tasks(self):
        snapshot = DashboardSnapshot(
            tasks=[Task(task_id="t", root_session_id="s", title="Task", display_title="中文任务名", is_current=True)],
            metrics=[TaskMetrics(task_id="t")],
        )
        app = create_app(snapshot_provider=lambda: snapshot)
        client = TestClient(app)

        response = client.get("/api/tasks")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["tasks"][0]["task_id"], "t")
        self.assertEqual(response.json()["tasks"][0]["display_title"], "中文任务名")
        self.assertTrue(response.json()["tasks"][0]["is_current"])

    def test_task_detail_returns_stream_summaries_and_recent_events(self):
        metrics = TaskMetrics(task_id="t")
        metrics.primary.input_tokens = 10
        metrics.primary.output_tokens = 5
        metrics.secondary.input_tokens = 3
        snapshot = DashboardSnapshot(
            tasks=[Task(task_id="t", root_session_id="s", title="Task", display_title="中文任务名", progress_percent=40, progress_source="event_based")],
            work_units=[
                AgentWork(work_id="s", task_id="t", session_id="s", role="primary", model="gpt-5.4", status="running", current_activity="messages: 2", message_count=2, started_at=1),
                AgentWork(work_id="c", task_id="t", session_id="c", role="secondary", model="MiniMax-M2.7", status="completed", current_activity="tool calls: 1", tool_call_count=1, started_at=2, ended_at=3),
            ],
            metrics=[metrics],
            events=[
                Event(event_id="old", task_id="t", session_id="s", role="primary", type="message", summary="旧事件", timestamp=1),
                Event(event_id="new", task_id="t", session_id="c", role="secondary", type="tool_start", summary="新事件", timestamp=3),
            ],
        )
        app = create_app(snapshot_provider=lambda: snapshot)
        client = TestClient(app)

        response = client.get("/api/tasks/t")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["task"]["display_title"], "中文任务名")
        self.assertEqual(data["metrics"]["primary"]["total_tokens"], 15)
        self.assertEqual(data["streams"]["primary"]["models"], ["gpt-5.4"])
        self.assertEqual(data["streams"]["primary"]["status"], "running")
        self.assertEqual(data["streams"]["primary"]["last_update_at"], 1)
        self.assertEqual(data["streams"]["primary"]["started_at"], 1)
        self.assertEqual(data["streams"]["primary"]["token_share_percent"], 83)
        self.assertEqual(data["streams"]["secondary"]["latest_event_summary"], "新事件")
        self.assertEqual(data["streams"]["secondary"]["started_at"], 2)
        self.assertEqual(data["streams"]["secondary"]["ended_at"], 3)
        self.assertEqual(data["streams"]["secondary"]["token_share_percent"], 17)
        self.assertEqual([event["event_id"] for event in data["events"]], ["old", "new"])

    def test_stream_summary_prefers_running_work_activity(self):
        snapshot = DashboardSnapshot(
            tasks=[Task(task_id="t", root_session_id="s", title="Task")],
            work_units=[
                AgentWork(work_id="old", task_id="t", session_id="old", role="secondary", model="MiniMax-M2.7", status="completed", current_activity="最近调用工具：执行终端命令", started_at=1, updated_at=5),
                AgentWork(work_id="active", task_id="t", session_id="active", role="secondary", model="MiniMax-M2.7", status="running", current_activity="正在整理回复：汇总扫描结果", started_at=2, updated_at=2),
            ],
            metrics=[TaskMetrics(task_id="t")],
        )
        app = create_app(snapshot_provider=lambda: snapshot)
        client = TestClient(app)

        response = client.get("/api/tasks/t")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["streams"]["secondary"]["current_activity"], "正在整理回复：汇总扫描结果")
        self.assertEqual(data["streams"]["secondary"]["status"], "running")

    def test_completed_task_detail_keeps_secondary_stream_idle(self):
        metrics = TaskMetrics(task_id="t")
        metrics.secondary.work_units = 1
        snapshot = DashboardSnapshot(
            tasks=[Task(task_id="t", root_session_id="root", title="Task", status="completed", ended_at=10)],
            work_units=[
                AgentWork(work_id="root", task_id="t", session_id="root", role="primary", model="gpt-5.4", status="completed", current_activity="最近回复：完成", started_at=1, updated_at=10, ended_at=10),
                AgentWork(work_id="child", task_id="t", session_id="child", role="secondary", model="MiniMax-M2.7", status="completed", current_activity="最近回复：这里是补充结论", message_count=3, tool_call_count=2, started_at=2, updated_at=2),
            ],
            metrics=[metrics],
        )
        app = create_app(snapshot_provider=lambda: snapshot)
        client = TestClient(app)

        response = client.get("/api/tasks/t")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["task"]["status"], "completed")
        self.assertEqual(data["streams"]["secondary"]["active_units"], 0)
        self.assertEqual(data["streams"]["secondary"]["status"], "idle")
        self.assertEqual(data["streams"]["secondary"]["current_activity"], "最近回复：这里是补充结论")

    def test_task_detail_missing_task_returns_404(self):
        app = create_app(snapshot_provider=lambda: DashboardSnapshot())
        client = TestClient(app)

        response = client.get("/api/tasks/missing")

        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from server.aggregator import aggregate_tasks
from server.app import create_app
from server.evaluation import build_evaluation_summary
from server.feedback_store import FeedbackStore
from server.heuristics import Heuristics, load_heuristics
from server.models import DashboardSnapshot, Event, MessageRecord, SessionRecord, Task, TaskMetrics
from server.recalibration import run_recalibration


class FeedbackStoreTests(unittest.TestCase):
    def test_feedback_store_appends_and_lists_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = FeedbackStore(Path(tmp) / "feedback.jsonl")
            saved = store.append({
                "category": "title_correction",
                "task_id": "root",
                "original_text": "Clarifying Page Parameter Context",
                "corrected_text": "澄清页面参数上下文",
            })

            rows = store.list_entries()

            self.assertEqual(saved["category"], "title_correction")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["corrected_text"], "澄清页面参数上下文")
            self.assertIn("feedback_id", rows[0])
            self.assertIn("created_at", rows[0])


class FeedbackApiTests(unittest.TestCase):
    def test_feedback_api_accepts_entry_and_returns_recent_feedback(self):
        snapshot = DashboardSnapshot(tasks=[Task(task_id="root", root_session_id="root", title="Task")], metrics=[TaskMetrics(task_id="root")])
        with tempfile.TemporaryDirectory() as tmp:
            feedback_path = Path(tmp) / "feedback.jsonl"
            generated_rules = Path(tmp) / "generated.json"
            with patch("server.app.settings.feedback_store_path", str(feedback_path)), patch("server.app.settings.generated_heuristics_path", str(generated_rules)):
                client = TestClient(create_app(snapshot_provider=lambda: snapshot))

                response = client.post("/api/feedback", json={
                    "category": "event_noise",
                    "task_id": "root",
                    "original_text": "session_meta",
                    "corrected_text": "应过滤",
                    "notes": "这是系统噪声",
                })
                listing = client.get("/api/feedback")

            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data["feedback"]["category"], "event_noise")
            self.assertEqual(listing.status_code, 200)
            self.assertEqual(listing.json()["items"][0]["original_text"], "session_meta")


class HeuristicsTests(unittest.TestCase):
    def test_load_heuristics_merges_default_and_generated_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "base.json"
            generated = Path(tmp) / "generated.json"
            base.write_text(json.dumps({
                "title_rewrites": {"English title": "中文标题"},
                "system_markers": ["custom marker"],
            }), encoding="utf-8")
            generated.write_text(json.dumps({
                "tool_activity_labels": {"functions.custom_tool": "自定义工具"},
                "noise_exact_texts": ["session_meta"],
            }), encoding="utf-8")

            rules = load_heuristics(str(base), str(generated))

            self.assertEqual(rules.title_rewrites["English title"], "中文标题")
            self.assertIn("custom marker", rules.system_markers)
            self.assertEqual(rules.tool_activity_labels["functions.custom_tool"], "自定义工具")
            self.assertIn("session_meta", rules.noise_exact_texts)

    def test_aggregate_tasks_uses_configurable_title_rewrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "base.json"
            base.write_text(json.dumps({
                "title_rewrites": {"English title": "中文标题"}
            }), encoding="utf-8")
            rules = load_heuristics(str(base), None)
            sessions = [SessionRecord(id="root", model="gpt-5.4", title="English title", started_at=1)]

            snapshot = aggregate_tasks(sessions, [], heuristics=rules)

            self.assertEqual(snapshot.tasks[0].display_title, "中文标题")


class EvaluationSummaryTests(unittest.TestCase):
    def test_evaluation_summary_counts_unnamed_leaks_and_feedback(self):
        snapshot = DashboardSnapshot(
            tasks=[
                Task(task_id="a", root_session_id="a", display_title="未命名任务", progress_source="unknown"),
                Task(task_id="b", root_session_id="b", display_title="正常任务", progress_source="event_based"),
            ],
            metrics=[TaskMetrics(task_id="a"), TaskMetrics(task_id="b")],
            events=[
                Event(event_id="e1", task_id="b", session_id="b", role="primary", type="assistant_message", summary="正常", timestamp=1),
                Event(event_id="e2", task_id="b", session_id="b", role="primary", type="assistant_message", summary="browser_snapshot raw", timestamp=2),
            ],
        )
        feedback_items = [{"category": "title_correction"}, {"category": "event_noise"}]

        summary = build_evaluation_summary(snapshot, feedback_items)

        self.assertEqual(summary["unnamed_task_count"], 1)
        self.assertEqual(summary["feedback_count"], 2)
        self.assertEqual(summary["feedback_by_category"]["title_correction"], 1)
        self.assertEqual(summary["progress_source_breakdown"]["unknown"], 1)
        self.assertEqual(summary["leak_signals"]["tool_noise_event_count"], 1)


class RecalibrationTests(unittest.TestCase):
    def test_run_recalibration_writes_generated_rule_pack_from_feedback(self):
        feedback = [
            {
                "category": "title_correction",
                "original_text": "Clarifying Page Parameter Context",
                "corrected_text": "澄清页面参数上下文",
            },
            {
                "category": "event_noise",
                "original_text": "session_meta",
                "corrected_text": "应过滤",
            },
        ]
        with tempfile.TemporaryDirectory() as tmp:
            generated = Path(tmp) / "generated.json"

            report = run_recalibration(feedback, generated)

            payload = json.loads(generated.read_text(encoding="utf-8"))
            self.assertEqual(report["generated_rule_count"], 2)
            self.assertEqual(payload["title_rewrites"]["Clarifying Page Parameter Context"], "澄清页面参数上下文")
            self.assertIn("session_meta", payload["noise_exact_texts"])


class EvolutionApiTests(unittest.TestCase):

    def test_heuristics_endpoint_returns_rule_pack_metadata(self):
        snapshot = DashboardSnapshot(tasks=[], metrics=[])
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "base.json"
            generated = Path(tmp) / "generated.json"
            base.write_text(json.dumps({"title_rewrites": {"A": "甲"}}), encoding="utf-8")
            generated.write_text(json.dumps({"noise_exact_texts": ["session_meta"]}), encoding="utf-8")
            with patch("server.app.settings.heuristics_path", str(base)), patch("server.app.settings.generated_heuristics_path", str(generated)):
                client = TestClient(create_app(snapshot_provider=lambda: snapshot))
                response = client.get("/api/heuristics")

            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertGreaterEqual(data["title_rewrite_count"], 1)
            self.assertGreaterEqual(data["noise_exact_text_count"], 1)
            self.assertEqual(data["base_path"], str(base))
            self.assertEqual(data["generated_path"], str(generated))

    def test_evaluation_and_recalibration_endpoints_return_live_data(self):
        snapshot = DashboardSnapshot(
            tasks=[Task(task_id="root", root_session_id="root", title="Task", display_title="未命名任务", progress_source="unknown")],
            metrics=[TaskMetrics(task_id="root")],
        )
        with tempfile.TemporaryDirectory() as tmp:
            feedback_path = Path(tmp) / "feedback.jsonl"
            generated_path = Path(tmp) / "generated.json"
            store = FeedbackStore(feedback_path)
            store.append({
                "category": "title_correction",
                "task_id": "root",
                "original_text": "Clarifying Page Parameter Context",
                "corrected_text": "澄清页面参数上下文",
            })
            with patch("server.app.settings.feedback_store_path", str(feedback_path)), patch("server.app.settings.generated_heuristics_path", str(generated_path)):
                client = TestClient(create_app(snapshot_provider=lambda: snapshot))

                evaluation = client.get("/api/evaluation/summary")
                recalibration = client.post("/api/recalibration/run")

            self.assertEqual(evaluation.status_code, 200)
            self.assertEqual(evaluation.json()["unnamed_task_count"], 1)
            self.assertEqual(recalibration.status_code, 200)
            self.assertEqual(recalibration.json()["report"]["generated_rule_count"], 1)
            self.assertTrue(generated_path.exists())


if __name__ == "__main__":
    unittest.main()

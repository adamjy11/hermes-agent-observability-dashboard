from __future__ import annotations

import time
from pathlib import Path
from typing import Callable, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .aggregator import aggregate_tasks
from .config import settings
from .evaluation import build_evaluation_summary
from .event_bus import serialize_snapshot_event
from .feedback_store import FeedbackStore
from .heuristics import load_heuristics
from .jsonl_tailer import JsonlTailer
from .models import DashboardSnapshot
from .recalibration import run_recalibration
from .state_db_reader import StateDbReader


jsonl_tailer = JsonlTailer(settings.hermes_sessions_dir)


def assess_connection_status(provider: Callable[[], DashboardSnapshot], stale_after_seconds: float, now: Optional[float] = None) -> Dict:
    current_time = time.time() if now is None else now
    try:
        snapshot = provider()
    except Exception as exc:  # surfaced as degraded connection metadata, not hidden
        return {
            "level": "disconnected",
            "status": "error",
            "message": f"数据源连接失败：{exc}",
            "checked_at": current_time,
        }
    timestamps = [task.updated_at for task in snapshot.tasks if task.updated_at is not None]
    latest = max(timestamps) if timestamps else None
    if latest is None:
        return {
            "level": "degraded",
            "status": "empty",
            "message": "未读取到任务数据",
            "checked_at": current_time,
            "latest_update_at": None,
        }
    age = max(0, current_time - latest)
    if age > stale_after_seconds:
        return {
            "level": "degraded",
            "status": "stale",
            "message": f"数据超过 {int(stale_after_seconds)} 秒未更新",
            "checked_at": current_time,
            "latest_update_at": latest,
            "age_seconds": round(age, 1),
        }
    return {
        "level": "ok",
        "status": "connected",
        "message": "实时数据正常",
        "checked_at": current_time,
        "latest_update_at": latest,
        "age_seconds": round(age, 1),
    }


def _latest_event(events: List[Dict]) -> Optional[Dict]:
    if not events:
        return None
    return max(events, key=lambda event: event.get("timestamp") or 0)


def _build_stream_summary(role: str, work_units: List[Dict], events: List[Dict], metrics: Optional[Dict]) -> Dict:
    role_work_units = [work for work in work_units if work["role"] == role]
    role_events = [event for event in events if event["role"] == role]
    latest = _latest_event(role_events)
    token_metrics = (metrics or {}).get(role) or {}
    primary_tokens = ((metrics or {}).get("primary") or {}).get("total_tokens", 0)
    secondary_tokens = ((metrics or {}).get("secondary") or {}).get("total_tokens", 0)
    total_stream_tokens = primary_tokens + secondary_tokens
    if token_metrics.get("work_share_percent"):
        token_share_percent = token_metrics.get("work_share_percent", 0)
    elif total_stream_tokens:
        token_share_percent = round((token_metrics.get("total_tokens", 0) or 0) * 100 / total_stream_tokens)
    else:
        token_share_percent = 0
    active_units = sum(1 for work in role_work_units if work["status"] == "running")
    models = sorted({work["model"] for work in role_work_units if work.get("model")})
    activity_candidates = [work for work in role_work_units if work["status"] == "running"] or role_work_units
    latest_work = max(activity_candidates, key=lambda work: work.get("updated_at") or work.get("started_at") or 0, default=None)
    started_candidates = [work.get("started_at") for work in role_work_units if work.get("started_at") is not None]
    ended_candidates = [work.get("ended_at") for work in role_work_units if work.get("ended_at") is not None]
    updated_candidates = [
        work.get("updated_at") if work.get("updated_at") is not None else work.get("started_at")
        for work in role_work_units
        if work.get("updated_at") is not None or work.get("started_at") is not None
    ]

    return {
        "role": role,
        "work_units": len(role_work_units),
        "active_units": active_units,
        "models": models,
        "status": "running" if active_units else ("idle" if role_work_units else "empty"),
        "current_activity": latest_work.get("current_activity") if latest_work else None,
        "message_count": sum(work.get("message_count") or 0 for work in role_work_units),
        "tool_call_count": sum(work.get("tool_call_count") or 0 for work in role_work_units),
        "event_count": len(role_events),
        "latest_event_summary": latest.get("summary") if latest else None,
        "latest_event_at": latest.get("timestamp") if latest else None,
        "started_at": min(started_candidates) if started_candidates else None,
        "ended_at": max(ended_candidates) if ended_candidates else None,
        "last_update_at": max(updated_candidates) if updated_candidates else None,
        "total_tokens": token_metrics.get("total_tokens", 0),
        "input_tokens": token_metrics.get("input_tokens", 0),
        "output_tokens": token_metrics.get("output_tokens", 0),
        "reasoning_tokens": token_metrics.get("reasoning_tokens", 0),
        "cache_read_tokens": token_metrics.get("cache_read_tokens", 0),
        "cache_write_tokens": token_metrics.get("cache_write_tokens", 0),
        "token_share_percent": token_share_percent,
    }


def build_snapshot() -> DashboardSnapshot:
    reader = StateDbReader(settings.hermes_state_db)
    sessions = reader.read_recent_sessions(settings.recent_session_limit)
    messages = reader.read_messages_for_sessions([s.id for s in sessions], limit_per_session=50)
    messages.extend(jsonl_tailer.read_snapshot_messages_for_sessions([s.id for s in sessions], limit_per_session=50))
    heuristics = load_heuristics(settings.heuristics_path, settings.generated_heuristics_path)
    return aggregate_tasks(sessions, messages, heuristics=heuristics)




def _feedback_store() -> FeedbackStore:
    return FeedbackStore(Path(settings.feedback_store_path))


def _load_feedback(limit: int = 100) -> List[Dict]:
    return _feedback_store().list_entries(limit=limit)


def _build_evolution_payload(snapshot: DashboardSnapshot) -> Dict:
    feedback_items = _load_feedback()
    evaluation = build_evaluation_summary(snapshot, feedback_items)
    heuristics = load_heuristics(settings.heuristics_path, settings.generated_heuristics_path)
    return {
        "feedback": {"items": feedback_items},
        "evaluation": evaluation,
        "heuristics": {
            "title_rewrite_count": len(heuristics.title_rewrites),
            "system_marker_count": len(heuristics.system_markers),
            "tool_activity_label_count": len(heuristics.tool_activity_labels),
            "noise_exact_text_count": len(heuristics.noise_exact_texts),
        },
    }

def build_metrics_summary(snapshot: DashboardSnapshot) -> Dict:
    metrics = snapshot.metrics
    tasks = snapshot.tasks
    return {
        "task_count": len(tasks),
        "running_task_count": sum(1 for task in tasks if task.status == "running"),
        "completed_task_count": sum(1 for task in tasks if task.status == "completed"),
        "failed_task_count": sum(1 for task in tasks if task.status == "failed"),
        "primary_active_units": sum((metric.primary.active_units or 0) for metric in metrics),
        "secondary_active_units": sum((metric.secondary.active_units or 0) for metric in metrics),
        "primary_total_tokens": sum(metric.primary.total_tokens for metric in metrics),
        "secondary_total_tokens": sum(metric.secondary.total_tokens for metric in metrics),
        "total_tokens": sum(metric.primary.total_tokens + metric.secondary.total_tokens for metric in metrics),
    }


def stream_snapshot_events(provider: Callable[[], DashboardSnapshot]):
    yield serialize_snapshot_event(provider())


def create_app(snapshot_provider: Optional[Callable[[], DashboardSnapshot]] = None) -> FastAPI:
    provider = snapshot_provider or build_snapshot
    app = FastAPI(title="Hermes Agent Observatory", version="0.1.0")
    root = Path(__file__).resolve().parent.parent
    web_dir = root / "web"

    if web_dir.exists():
        app.mount("/static", StaticFiles(directory=str(web_dir)), name="static")

    @app.get("/")
    def index():
        index_file = web_dir / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        return {"status": "ok", "message": "web/index.html not found"}

    @app.get("/health")
    def health():
        connection = assess_connection_status(provider, settings.stale_after_seconds)
        return {"status": "ok", "state_db": settings.hermes_state_db, "sessions_dir": settings.hermes_sessions_dir, "connection": connection}

    @app.get("/api/tasks")
    def tasks():
        snapshot = provider()
        data = snapshot.as_dict()
        data["connection"] = assess_connection_status(provider, settings.stale_after_seconds)
        data["evolution"] = _build_evolution_payload(snapshot)
        return data

    @app.get("/api/tasks/{task_id}")
    def task_detail(task_id: str):
        snapshot = provider()
        data = snapshot.as_dict()
        matches = [task for task in data["tasks"] if task["task_id"] == task_id]
        if not matches:
            raise HTTPException(status_code=404, detail="task not found")
        work_units = [w for w in data["work_units"] if w["task_id"] == task_id]
        metrics = next((m for m in data["metrics"] if m["task_id"] == task_id), None)
        events = sorted(
            [e for e in data["events"] if e["task_id"] == task_id],
            key=lambda event: event.get("timestamp") or 0,
        )[-50:]
        return {
            "task": matches[0],
            "work_units": work_units,
            "metrics": metrics,
            "events": events,
            "streams": {
                "primary": _build_stream_summary("primary", work_units, events, metrics),
                "secondary": _build_stream_summary("secondary", work_units, events, metrics),
            },
        }

    @app.get("/api/tasks/{task_id}/events")
    def task_events(task_id: str, limit: int = 200):
        snapshot = provider().as_dict()
        return {"events": [e for e in snapshot["events"] if e["task_id"] == task_id][-limit:]}

    @app.get("/api/feedback")
    def list_feedback(limit: int = 100):
        return {"items": _load_feedback(limit=limit)}

    @app.post("/api/feedback")
    def add_feedback(payload: Dict):
        feedback = _feedback_store().append(payload)
        return {"feedback": feedback}


    @app.get("/api/heuristics")
    def heuristics_summary():
        heuristics = load_heuristics(settings.heuristics_path, settings.generated_heuristics_path)
        return {
            "base_path": settings.heuristics_path,
            "generated_path": settings.generated_heuristics_path,
            "title_rewrite_count": len(heuristics.title_rewrites),
            "system_marker_count": len(heuristics.system_markers),
            "tool_activity_label_count": len(heuristics.tool_activity_labels),
            "noise_exact_text_count": len(heuristics.noise_exact_texts),
        }

    @app.get("/api/evaluation/summary")
    def evaluation_summary():
        snapshot = provider()
        return build_evaluation_summary(snapshot, _load_feedback())

    @app.post("/api/recalibration/run")
    def recalibration_run():
        report = run_recalibration(_load_feedback(limit=1000), Path(settings.generated_heuristics_path))
        heuristics = load_heuristics(settings.heuristics_path, settings.generated_heuristics_path)
        return {"report": report, "heuristics": {
            "title_rewrite_count": len(heuristics.title_rewrites),
            "system_marker_count": len(heuristics.system_markers),
            "tool_activity_label_count": len(heuristics.tool_activity_labels),
            "noise_exact_text_count": len(heuristics.noise_exact_texts),
        }}

    @app.get("/api/metrics/summary")
    def metrics_summary():
        summary = build_metrics_summary(provider())
        summary["evaluation"] = build_evaluation_summary(provider(), _load_feedback())
        return summary

    @app.get("/events")
    def events():
        return StreamingResponse(stream_snapshot_events(provider), media_type="text/event-stream")

    return app


app = create_app()

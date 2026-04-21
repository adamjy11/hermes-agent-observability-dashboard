from __future__ import annotations

from pathlib import Path
from typing import Callable, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .aggregator import aggregate_tasks
from .config import settings
from .models import DashboardSnapshot
from .state_db_reader import StateDbReader


def _latest_event(events: List[Dict]) -> Optional[Dict]:
    if not events:
        return None
    return max(events, key=lambda event: event.get("timestamp") or 0)


def _build_stream_summary(role: str, work_units: List[Dict], events: List[Dict], metrics: Optional[Dict]) -> Dict:
    role_work_units = [work for work in work_units if work["role"] == role]
    role_events = [event for event in events if event["role"] == role]
    latest = _latest_event(role_events)
    token_metrics = (metrics or {}).get(role) or {}
    active_units = sum(1 for work in role_work_units if work["status"] == "running")
    models = sorted({work["model"] for work in role_work_units if work.get("model")})
    activity_candidates = [work for work in role_work_units if work["status"] == "running"] or role_work_units
    latest_work = max(activity_candidates, key=lambda work: work.get("updated_at") or work.get("started_at") or 0, default=None)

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
        "total_tokens": token_metrics.get("total_tokens", 0),
        "input_tokens": token_metrics.get("input_tokens", 0),
        "output_tokens": token_metrics.get("output_tokens", 0),
        "reasoning_tokens": token_metrics.get("reasoning_tokens", 0),
        "cache_read_tokens": token_metrics.get("cache_read_tokens", 0),
        "cache_write_tokens": token_metrics.get("cache_write_tokens", 0),
    }


def build_snapshot() -> DashboardSnapshot:
    reader = StateDbReader(settings.hermes_state_db)
    sessions = reader.read_recent_sessions(settings.recent_session_limit)
    messages = reader.read_messages_for_sessions([s.id for s in sessions], limit_per_session=50)
    return aggregate_tasks(sessions, messages)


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
        return {"status": "ok", "state_db": settings.hermes_state_db}

    @app.get("/api/tasks")
    def tasks():
        return provider().as_dict()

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

    return app


app = create_app()

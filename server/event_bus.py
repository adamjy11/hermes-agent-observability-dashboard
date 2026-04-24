from __future__ import annotations

import json
from typing import Any

from .models import DashboardSnapshot


def format_sse(event: str, data: Any) -> str:
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


def serialize_snapshot_event(snapshot: DashboardSnapshot) -> str:
    return format_sse("tasks", {"type": "tasks", "snapshot": snapshot.as_dict()})

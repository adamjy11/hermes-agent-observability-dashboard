from __future__ import annotations

from typing import Iterable, Tuple

from .models import AgentWork, Task


def calculate_progress(task: Task, work_units: Iterable[AgentWork], event_count: int = 0) -> Tuple[int, str]:
    works = list(work_units)
    if task.ended_at is not None or task.status == "completed":
        return 100, "explicit"
    if not works and event_count == 0:
        return 0, "unknown"

    percent = 10
    source = "estimated"

    if any(w.role == "primary" and (w.tool_call_count > 0 or w.message_count > 0) for w in works):
        percent = max(percent, 25)
        source = "event_based"
    if any(w.role == "secondary" for w in works):
        percent = max(percent, 40)
        source = "event_based"
    if event_count >= 3 or any(w.tool_call_count > 1 for w in works):
        percent = max(percent, 60)
        source = "event_based"
    if any(w.status == "completed" for w in works) and any(w.status == "running" for w in works):
        percent = max(percent, 70)
        source = "event_based"
    if event_count >= 8:
        percent = max(percent, 80)
        source = "event_based"

    return min(percent, 95), source

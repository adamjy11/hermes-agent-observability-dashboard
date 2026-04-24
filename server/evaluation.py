from __future__ import annotations

from collections import Counter
from typing import Dict, Iterable

from .models import DashboardSnapshot


TOOL_NOISE_MARKERS = (
    'browser_snapshot',
    '"snapshot":"- document"',
    'element_count',
)


def build_evaluation_summary(snapshot: DashboardSnapshot, feedback_items: Iterable[Dict]) -> Dict:
    feedback_list = list(feedback_items or [])
    progress_breakdown = Counter((task.progress_source or 'unknown') for task in snapshot.tasks)
    feedback_by_category = Counter((item.get('category') or 'unknown') for item in feedback_list)
    tool_noise_event_count = sum(
        1 for event in snapshot.events
        if any(marker in (event.summary or '') for marker in TOOL_NOISE_MARKERS)
    )
    return {
        'task_count': len(snapshot.tasks),
        'unnamed_task_count': sum(1 for task in snapshot.tasks if (task.display_title or '').strip() == '未命名任务'),
        'feedback_count': len(feedback_list),
        'feedback_by_category': dict(feedback_by_category),
        'progress_source_breakdown': dict(progress_breakdown),
        'leak_signals': {
            'tool_noise_event_count': tool_noise_event_count,
        },
    }

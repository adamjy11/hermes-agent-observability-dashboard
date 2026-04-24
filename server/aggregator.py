from __future__ import annotations

from collections import defaultdict
from typing import Dict, Iterable, List, Optional

from .heuristics import Heuristics, load_heuristics
from .models import AgentWork, DashboardSnapshot, Event, MessageRecord, SessionRecord, Task, TaskMetrics
from .privacy import summarize_content
from .progress import calculate_progress


DEFAULT_HEURISTICS = load_heuristics(None, None)


def _looks_like_system_text(text: str, heuristics: Optional[Heuristics] = None) -> bool:
    normalized = (text or "").strip().lower()
    if not normalized:
        return True
    prefixes = (
        "[system:",
        "[system ",
        "[system note:",
        "[note:",
        "[note ",
        "system:",
        "note:",
    )
    rule_pack = heuristics or DEFAULT_HEURISTICS
    markers = tuple((rule_pack.system_markers or []))
    return normalized.startswith(prefixes) or any(marker in normalized for marker in markers)


def _normalize_display_title(title: str, heuristics: Optional[Heuristics] = None) -> str:
    rule_pack = heuristics or DEFAULT_HEURISTICS
    if title in rule_pack.title_rewrites:
        return rule_pack.title_rewrites[title]
    normalized = title.lower()
    if "delegate_task" in normalized and "date" in normalized:
        return "委派子任务获取日期"
    return title


def _display_title(raw_title: Optional[str], messages: Optional[List[MessageRecord]] = None, heuristics: Optional[Heuristics] = None) -> str:
    title = summarize_content(raw_title or "", max_length=120).strip()
    if title and not _looks_like_system_text(title, heuristics):
        return _normalize_display_title(title, heuristics)
    for message in sorted(messages or [], key=lambda m: m.timestamp or 0):
        if message.role == "user" and message.content:
            title = summarize_content(message.content, max_length=120).strip()
            if _looks_like_system_text(title, heuristics):
                continue
            if title:
                return _normalize_display_title(title, heuristics)
    return "未命名任务"


def _status_for_session(session: SessionRecord) -> str:
    if session.ended_at is not None:
        if session.end_reason in {"cancelled", "canceled"}:
            return "cancelled"
        if session.end_reason == "error":
            return "failed"
        return "completed"
    return "running"


def _safe_summary(text: Optional[str], max_length: int = 72) -> str:
    return summarize_content(text or "", max_length=max_length).strip()


def _tool_activity_label(tool_name: Optional[str], heuristics: Optional[Heuristics] = None) -> str:
    summary = _safe_summary(tool_name, max_length=80)
    if not summary:
        return ""
    rule_pack = heuristics or DEFAULT_HEURISTICS
    labels = rule_pack.tool_activity_labels or {}
    return labels.get(summary, labels.get(summary.split(".")[-1], summary))


def _recent_tool_labels(messages: List[MessageRecord], limit: int = 3, heuristics: Optional[Heuristics] = None) -> List[str]:
    labels: List[str] = []
    for message in reversed(messages):
        label = _tool_activity_label(message.tool_name, heuristics)
        if label and label not in labels:
            labels.append(label)
        if len(labels) >= limit:
            break
    return list(reversed(labels))


def _latest_user_context(messages: List[MessageRecord], heuristics: Optional[Heuristics] = None) -> str:
    for message in reversed(messages):
        if message.role != "user" or not message.content:
            continue
        summary = _safe_summary(message.content)
        if summary and not _looks_like_system_text(summary, heuristics):
            return summary
    return ""


def _activity_fallback(session: SessionRecord, status: str) -> str:
    if session.tool_call_count:
        prefix = "正在执行" if status == "running" else "最近执行"
        return f"{prefix}工具调用（{session.tool_call_count} 次）"
    if session.message_count:
        prefix = "正在处理" if status == "running" else "最近处理"
        return f"{prefix}消息（{session.message_count} 条）"
    return "idle"


def _infer_current_activity(session: SessionRecord, messages: List[MessageRecord], status: str, heuristics: Optional[Heuristics] = None) -> str:
    ordered = sorted(messages, key=lambda message: message.timestamp or 0)
    recent = ordered[-10:]
    displayable = [
        message for message in recent
        if message.tool_name or _safe_summary(message.content)
    ]
    latest = displayable[-1] if displayable else None
    tool_labels = _recent_tool_labels(recent, heuristics=heuristics)
    user_context = _latest_user_context(recent, heuristics=heuristics)

    if latest and latest.tool_name:
        tools = "、".join(tool_labels) if tool_labels else _tool_activity_label(latest.tool_name)
        prefix = "正在调用工具" if status == "running" else "最近调用工具"
        return f"{prefix}：{tools}" if tools else _activity_fallback(session, status)

    if latest and latest.role == "tool":
        if tool_labels:
            prefix = "正在处理工具结果" if status == "running" else "最近处理工具结果"
            return f"{prefix}：{'、'.join(tool_labels)}"
        return "正在处理工具返回结果" if status == "running" else "最近处理工具返回结果"

    if latest and latest.role == "assistant":
        summary = _safe_summary(latest.content)
        if summary and not _looks_like_system_text(summary, heuristics):
            prefix = "正在整理回复" if status == "running" else "最近回复"
            return f"{prefix}：{summary}"
        if tool_labels:
            prefix = "正在整理工具结果" if status == "running" else "最近整理工具结果"
            return f"{prefix}：{'、'.join(tool_labels)}"

    if latest and latest.role == "user" and user_context:
        prefix = "正在处理用户请求" if status == "running" else "最近处理用户请求"
        return f"{prefix}：{user_context}"

    if tool_labels:
        prefix = "正在使用工具" if status == "running" else "最近使用工具"
        return f"{prefix}：{'、'.join(tool_labels)}"
    if user_context:
        prefix = "正在处理用户请求" if status == "running" else "最近处理用户请求"
        return f"{prefix}：{user_context}"
    return _activity_fallback(session, status)


def _make_work(
    session: SessionRecord,
    task_id: str,
    role: str,
    messages: Optional[List[MessageRecord]] = None,
    force_completed: bool = False,
    heuristics: Optional[Heuristics] = None,
) -> AgentWork:
    status = "completed" if force_completed else _status_for_session(session)
    activity = _infer_current_activity(session, messages or [], status, heuristics)
    return AgentWork(
        work_id=session.id,
        task_id=task_id,
        session_id=session.id,
        role=role,
        model=session.model or "unknown",
        status=status,
        current_activity=activity,
        input_tokens=session.input_tokens,
        output_tokens=session.output_tokens,
        reasoning_tokens=session.reasoning_tokens,
        cache_read_tokens=session.cache_read_tokens,
        cache_write_tokens=session.cache_write_tokens,
        tool_call_count=session.tool_call_count,
        message_count=session.message_count,
        started_at=session.started_at,
        updated_at=session.ended_at or session.started_at,
        ended_at=session.ended_at,
    )


def _add_to_metrics(metrics: TaskMetrics, work: AgentWork) -> None:
    bucket = metrics.primary if work.role == "primary" else metrics.secondary
    bucket.work_units += 1
    if work.status == "running":
        bucket.active_units += 1
    bucket.input_tokens += work.input_tokens
    bucket.output_tokens += work.output_tokens
    bucket.reasoning_tokens += work.reasoning_tokens
    bucket.cache_read_tokens += work.cache_read_tokens
    bucket.cache_write_tokens += work.cache_write_tokens


def aggregate_tasks(sessions: Iterable[SessionRecord], messages: Iterable[MessageRecord], heuristics: Optional[Heuristics] = None) -> DashboardSnapshot:
    rule_pack = heuristics or DEFAULT_HEURISTICS
    session_list = list(sessions)
    by_id = {s.id: s for s in session_list}
    roots = [s for s in session_list if not s.parent_session_id or s.parent_session_id not in by_id]
    children_by_parent: Dict[str, List[SessionRecord]] = defaultdict(list)
    for session in session_list:
        if session.parent_session_id and session.parent_session_id in by_id:
            children_by_parent[session.parent_session_id].append(session)

    messages_by_session: Dict[str, List[MessageRecord]] = defaultdict(list)
    for message in messages:
        messages_by_session[message.session_id].append(message)

    snapshot = DashboardSnapshot()
    running_roots = [s for s in roots if s.ended_at is None]
    current_root_id = max(running_roots, key=lambda s: s.started_at or 0).id if running_roots else None
    for root in sorted(roots, key=lambda s: s.started_at or 0, reverse=True):
        task_id = root.id
        group = [root] + sorted(children_by_parent.get(root.id, []), key=lambda s: s.started_at or 0)
        task_completed = root.ended_at is not None
        works = [
            _make_work(
                session,
                task_id,
                "primary" if session.id == root.id else "secondary",
                messages_by_session.get(session.id, []),
                force_completed=task_completed,
                heuristics=rule_pack,
            )
            for session in group
        ]
        status = "completed" if task_completed else ("running" if any(w.status == "running" for w in works) else "unknown")
        task = Task(
            task_id=task_id,
            root_session_id=root.id,
            title=summarize_content(root.title or root.id, max_length=120),
            display_title=_display_title(root.title, messages_by_session.get(root.id, []), rule_pack),
            status=status,
            is_current=root.id == current_root_id,
            started_at=root.started_at,
            updated_at=max([w.updated_at or 0 for w in works] or [root.started_at or 0]),
            ended_at=root.ended_at,
        )
        metrics = TaskMetrics(task_id=task_id)
        for work in works:
            _add_to_metrics(metrics, work)
        total = metrics.primary.total_tokens + metrics.secondary.total_tokens
        if total > 0:
            metrics.primary.work_share_percent = round(metrics.primary.total_tokens * 100 / total)
            metrics.secondary.work_share_percent = 100 - metrics.primary.work_share_percent
            metrics.share_source = "token_based"
        else:
            unit_total = metrics.primary.work_units + metrics.secondary.work_units
            if unit_total:
                metrics.primary.work_share_percent = round(metrics.primary.work_units * 100 / unit_total)
                metrics.secondary.work_share_percent = 100 - metrics.primary.work_share_percent
                metrics.share_source = "event_based"
        event_count = sum(len(messages_by_session.get(s.id, [])) for s in group)
        task.progress_percent, task.progress_source = calculate_progress(task, works, event_count)
        snapshot.tasks.append(task)
        snapshot.work_units.extend(works)
        snapshot.metrics.append(metrics)

        for session in group:
            role = "primary" if session.id == root.id else "secondary"
            for message in messages_by_session.get(session.id, [])[-20:]:
                if message.tool_name and message.role == "tool":
                    event_type = "tool_result"
                    summary = _tool_activity_label(message.tool_name, rule_pack) or summarize_content(message.content or "工具返回", max_length=120)
                elif message.tool_name:
                    event_type = "tool_start"
                    summary = _tool_activity_label(message.tool_name, rule_pack) or summarize_content(message.tool_name, max_length=120)
                elif message.role == "user":
                    event_type = "user_message"
                    summary = summarize_content(message.content, max_length=120)
                elif message.role == "assistant":
                    event_type = "assistant_message"
                    summary = summarize_content(message.content, max_length=120)
                else:
                    event_type = "message"
                    summary = summarize_content(message.content or message.role, max_length=120)
                if not summary:
                    continue
                if summary in (rule_pack.noise_exact_texts or []):
                    continue
                snapshot.events.append(Event(
                    event_id=str(message.id),
                    task_id=task_id,
                    session_id=session.id,
                    role=role,
                    type=event_type,
                    summary=summary,
                    timestamp=message.timestamp,
                    raw_source=getattr(message, "raw_source", "state_db"),
                ))

    return snapshot

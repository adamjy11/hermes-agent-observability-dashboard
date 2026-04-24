from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


Status = str
Role = str
ProgressSource = str


@dataclass
class SessionRecord:
    id: str
    model: str = ""
    parent_session_id: Optional[str] = None
    title: Optional[str] = None
    started_at: Optional[float] = None
    ended_at: Optional[float] = None
    end_reason: Optional[str] = None
    message_count: int = 0
    tool_call_count: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    reasoning_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return (
            self.input_tokens
            + self.output_tokens
            + self.cache_read_tokens
            + self.cache_write_tokens
            + self.reasoning_tokens
        )


@dataclass
class MessageRecord:
    id: str
    session_id: str
    role: str
    content: Optional[str] = None
    tool_name: Optional[str] = None
    timestamp: Optional[float] = None
    token_count: int = 0
    raw_source: str = "state_db"


@dataclass
class Task:
    task_id: str
    root_session_id: str
    title: str = "Untitled task"
    display_title: str = "未命名任务"
    status: Status = "unknown"
    is_current: bool = False
    progress_percent: int = 0
    progress_source: ProgressSource = "unknown"
    started_at: Optional[float] = None
    updated_at: Optional[float] = None
    ended_at: Optional[float] = None


@dataclass
class AgentWork:
    work_id: str
    task_id: str
    session_id: str
    role: Role
    model: str
    status: Status = "unknown"
    current_activity: str = "idle"
    input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    tool_call_count: int = 0
    message_count: int = 0
    started_at: Optional[float] = None
    updated_at: Optional[float] = None
    ended_at: Optional[float] = None

    @property
    def total_tokens(self) -> int:
        return (
            self.input_tokens
            + self.output_tokens
            + self.reasoning_tokens
            + self.cache_read_tokens
            + self.cache_write_tokens
        )


@dataclass
class RoleMetrics:
    work_units: int = 0
    active_units: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    work_share_percent: int = 0

    @property
    def total_tokens(self) -> int:
        return (
            self.input_tokens
            + self.output_tokens
            + self.reasoning_tokens
            + self.cache_read_tokens
            + self.cache_write_tokens
        )


@dataclass
class TaskMetrics:
    task_id: str
    primary: RoleMetrics = field(default_factory=RoleMetrics)
    secondary: RoleMetrics = field(default_factory=RoleMetrics)
    share_source: str = "unknown"


@dataclass
class Event:
    event_id: str
    task_id: str
    session_id: str
    role: Role
    type: str
    summary: str
    timestamp: Optional[float]
    raw_source: str = "state_db"


@dataclass
class DashboardSnapshot:
    tasks: List[Task] = field(default_factory=list)
    work_units: List[AgentWork] = field(default_factory=list)
    metrics: List[TaskMetrics] = field(default_factory=list)
    events: List[Event] = field(default_factory=list)

    def as_dict(self) -> Dict:
        def obj(value):
            if hasattr(value, "__dataclass_fields__"):
                data = {k: obj(getattr(value, k)) for k in value.__dataclass_fields__}
                if hasattr(value, "total_tokens"):
                    data["total_tokens"] = value.total_tokens
                return data
            if isinstance(value, list):
                return [obj(x) for x in value]
            return value

        return obj(self)

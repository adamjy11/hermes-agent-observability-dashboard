from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from .models import MessageRecord


class JsonlTailer:
    """Incrementally reads Hermes session JSONL files as supplemental message events."""

    def __init__(self, sessions_dir: str | Path):
        self.sessions_dir = Path(sessions_dir).expanduser()
        self._offsets: Dict[Path, int] = {}

    def _path_for_session(self, session_id: str) -> Optional[Path]:
        candidates = [self.sessions_dir / f"{session_id}.jsonl"]
        candidates.extend(self.sessions_dir.glob(f"*{session_id}*.jsonl"))
        for path in candidates:
            if path.exists() and path.is_file():
                return path
        return None

    def _parse_timestamp(self, value) -> Optional[float]:
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        text = str(value).strip()
        if not text:
            return None
        try:
            return float(text)
        except ValueError:
            pass
        try:
            if text.endswith("Z"):
                text = text[:-1] + "+00:00"
            dt = datetime.fromisoformat(text)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.timestamp()
        except ValueError:
            return None

    def _record_from_payload(self, session_id: str, index: int, payload: dict) -> Optional[MessageRecord]:
        role = payload.get("role")
        if not role or role == "session_meta":
            return None
        tool_name = payload.get("tool_name") or payload.get("name")
        tool_calls = payload.get("tool_calls")
        if not tool_name and isinstance(tool_calls, list) and tool_calls:
            first = tool_calls[0] or {}
            function = first.get("function") if isinstance(first, dict) else None
            if isinstance(function, dict):
                tool_name = function.get("name")
        content = payload.get("content")
        if content is not None and not isinstance(content, str):
            content = json.dumps(content, ensure_ascii=False, sort_keys=True)
        return MessageRecord(
            id=f"jsonl:{session_id}:{index}",
            session_id=session_id,
            role=str(role),
            content=content,
            tool_name=tool_name,
            timestamp=self._parse_timestamp(payload.get("timestamp")),
            token_count=int(payload.get("token_count") or 0),
            raw_source="jsonl",
        )

    def _read_messages_for_session_from_path(self, session_id: str, path: Path, limit_per_session: int, start: int = 0, update_offset: bool = False) -> List[MessageRecord]:
        if not path.exists() or not path.is_file():
            return []
        if path.stat().st_size < start:
            start = 0
        with path.open("r", encoding="utf-8", errors="replace") as f:
            f.seek(start)
            local: List[MessageRecord] = []
            for idx, line in enumerate(f, start=1):
                try:
                    payload = json.loads(line)
                except json.JSONDecodeError:
                    continue
                record = self._record_from_payload(session_id, idx, payload)
                if record:
                    local.append(record)
            if update_offset:
                self._offsets[path] = f.tell()
        return local[-limit_per_session:]

    def read_snapshot_messages_for_sessions(self, session_ids: Iterable[str], limit_per_session: int = 50) -> List[MessageRecord]:
        messages: List[MessageRecord] = []
        for session_id in session_ids:
            path = self._path_for_session(session_id)
            if not path:
                continue
            messages.extend(self._read_messages_for_session_from_path(session_id, path, limit_per_session, start=0, update_offset=False))
        return sorted(messages, key=lambda m: m.timestamp or 0)

    def read_messages_for_sessions(self, session_ids: Iterable[str], limit_per_session: int = 50) -> List[MessageRecord]:
        messages: List[MessageRecord] = []
        for session_id in session_ids:
            path = self._path_for_session(session_id)
            if not path:
                continue
            start = self._offsets.get(path, 0)
            messages.extend(self._read_messages_for_session_from_path(session_id, path, limit_per_session, start=start, update_offset=True))
        return sorted(messages, key=lambda m: m.timestamp or 0)

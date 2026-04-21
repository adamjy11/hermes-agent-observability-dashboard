from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterable, List
from urllib.parse import quote

from .models import MessageRecord, SessionRecord


class StateDbReader:
    def __init__(self, db_path: str):
        self.db_path = str(Path(db_path).expanduser())

    def readonly_uri(self) -> str:
        return "file:" + quote(self.db_path, safe="/") + "?mode=ro"

    @contextmanager
    def connect(self):
        con = sqlite3.connect(self.readonly_uri(), uri=True)
        con.row_factory = sqlite3.Row
        try:
            yield con
        finally:
            con.close()

    def read_recent_sessions(self, limit: int = 50) -> List[SessionRecord]:
        sql = """
        select id, model, parent_session_id, title, started_at, ended_at, end_reason,
               coalesce(message_count, 0) as message_count,
               coalesce(tool_call_count, 0) as tool_call_count,
               coalesce(input_tokens, 0) as input_tokens,
               coalesce(output_tokens, 0) as output_tokens,
               coalesce(cache_read_tokens, 0) as cache_read_tokens,
               coalesce(cache_write_tokens, 0) as cache_write_tokens,
               coalesce(reasoning_tokens, 0) as reasoning_tokens
        from sessions
        order by coalesce(started_at, 0) desc
        limit ?
        """
        with self.connect() as con:
            rows = con.execute(sql, (limit,)).fetchall()
        return [SessionRecord(**dict(row)) for row in rows]

    def read_messages_for_sessions(self, session_ids: Iterable[str], limit_per_session: int = 100) -> List[MessageRecord]:
        ids = list(session_ids)
        if not ids:
            return []
        placeholders = ",".join("?" for _ in ids)
        sql = f"""
        select id, session_id, role, content, tool_name, timestamp,
               coalesce(token_count, 0) as token_count
        from messages
        where session_id in ({placeholders})
        order by coalesce(timestamp, 0) asc
        """
        with self.connect() as con:
            rows = con.execute(sql, ids).fetchall()
        grouped = {}
        for row in rows:
            grouped.setdefault(row["session_id"], []).append(MessageRecord(**dict(row)))
        result: List[MessageRecord] = []
        for session_id in ids:
            result.extend(grouped.get(session_id, [])[-limit_per_session:])
        return result

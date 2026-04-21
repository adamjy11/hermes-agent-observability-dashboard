from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    hermes_state_db: str = os.environ.get("HERMES_STATE_DB", str(Path.home() / ".hermes" / "state.db"))
    host: str = os.environ.get("HOST", "127.0.0.1")
    port: int = int(os.environ.get("PORT", "8765"))
    poll_interval_seconds: float = float(os.environ.get("POLL_INTERVAL_SECONDS", "1"))
    recent_session_limit: int = int(os.environ.get("RECENT_SESSION_LIMIT", "50"))


settings = Settings()

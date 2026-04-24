from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Settings:
    hermes_state_db: str = os.environ.get("HERMES_STATE_DB", str(Path.home() / ".hermes" / "state.db"))
    hermes_sessions_dir: str = os.environ.get("HERMES_SESSIONS_DIR", str(Path.home() / ".hermes" / "sessions"))
    host: str = os.environ.get("HOST", "127.0.0.1")
    port: int = int(os.environ.get("PORT", "8765"))
    poll_interval_seconds: float = float(os.environ.get("POLL_INTERVAL_SECONDS", "1"))
    recent_session_limit: int = int(os.environ.get("RECENT_SESSION_LIMIT", "50"))
    stale_after_seconds: float = float(os.environ.get("STALE_AFTER_SECONDS", "120"))
    heuristics_path: str = os.environ.get("HEURISTICS_PATH", str(Path(__file__).resolve().parent.parent / "docs" / "heuristics.base.json"))
    generated_heuristics_path: str = os.environ.get("GENERATED_HEURISTICS_PATH", str(Path.home() / ".hermes" / "dashboard" / "generated_heuristics.json"))
    feedback_store_path: str = os.environ.get("FEEDBACK_STORE_PATH", str(Path.home() / ".hermes" / "dashboard" / "feedback.jsonl"))


settings = Settings()

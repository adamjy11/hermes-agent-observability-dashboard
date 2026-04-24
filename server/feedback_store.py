from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Dict, List


class FeedbackStore:
    def __init__(self, path: Path):
        self.path = Path(path)

    def append(self, payload: Dict) -> Dict:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "feedback_id": payload.get("feedback_id") or uuid.uuid4().hex,
            "created_at": payload.get("created_at") or time.time(),
            **payload,
        }
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record

    def list_entries(self, limit: int = 100) -> List[Dict]:
        if not self.path.exists():
            return []
        rows: List[Dict] = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
        return list(reversed(rows))[:limit]

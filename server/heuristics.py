from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional


DEFAULT_TITLE_REWRITES = {
    "Clarifying Page Parameter Context": "澄清页面参数上下文",
}

DEFAULT_SYSTEM_MARKERS = [
    "model was just switched",
    "the user has invoked",
    "previous turn was interrupted",
    "internal instruction",
]

DEFAULT_TOOL_ACTIVITY_LABELS = {
    "apply_patch": "修改代码",
    "exec_command": "执行终端命令",
    "functions.exec_command": "执行终端命令",
    "functions.apply_patch": "修改代码",
    "mcp__xcodebuildmcp__build_run_sim": "构建并运行 iOS 应用",
    "mcp__xcodebuildmcp__test_sim": "运行 iOS 测试",
    "spawn_agent": "委派子任务",
    "wait_agent": "等待子任务结果",
}

DEFAULT_NOISE_EXACT_TEXTS = [
    "session_meta",
]


@dataclass
class Heuristics:
    title_rewrites: Dict[str, str] = field(default_factory=lambda: dict(DEFAULT_TITLE_REWRITES))
    system_markers: List[str] = field(default_factory=lambda: list(DEFAULT_SYSTEM_MARKERS))
    tool_activity_labels: Dict[str, str] = field(default_factory=lambda: dict(DEFAULT_TOOL_ACTIVITY_LABELS))
    noise_exact_texts: List[str] = field(default_factory=lambda: list(DEFAULT_NOISE_EXACT_TEXTS))


def _read_json(path: Optional[str]) -> Dict:
    if not path:
        return {}
    file_path = Path(path)
    if not file_path.exists():
        return {}
    return json.loads(file_path.read_text(encoding="utf-8") or "{}")


def load_heuristics(base_path: Optional[str], generated_path: Optional[str]) -> Heuristics:
    base = _read_json(base_path)
    generated = _read_json(generated_path)
    rules = Heuristics()
    for payload in (base, generated):
        if not payload:
            continue
        rules.title_rewrites.update(payload.get("title_rewrites") or {})
        rules.tool_activity_labels.update(payload.get("tool_activity_labels") or {})
        for marker in payload.get("system_markers") or []:
            if marker not in rules.system_markers:
                rules.system_markers.append(marker)
        for text in payload.get("noise_exact_texts") or []:
            if text not in rules.noise_exact_texts:
                rules.noise_exact_texts.append(text)
    return rules

from __future__ import annotations

import re
from typing import Optional

SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key\s*[:=]\s*)([^\s,&]+)"),
    re.compile(r"(?i)(join[_-]?key\s*[:=]\s*)([^\s,&]+)"),
    re.compile(r"(?i)(token\s*[:=]\s*)([^\s,&]+)"),
    re.compile(r"(?i)(authorization\s*:\s*bearer\s+)([^\s,&]+)"),
    re.compile(r"\b(sk-[A-Za-z0-9][A-Za-z0-9._-]{8,})\b"),
]
THINK_BLOCK_RE = re.compile(r"(?is)<think>.*?</think>")
UNCLOSED_THINK_RE = re.compile(r"(?is)<think>.*$")
SYSTEM_LIKE_PREFIXES = (
    "[system:",
    "[system ",
    "[system note:",
    "[note:",
    "[note ",
    "system:",
    "note:",
)
SYSTEM_LIKE_MARKERS = (
    "model was just switched",
    "the user has invoked",
    "previous turn was interrupted",
    "internal instruction",
    "chain of thought",
    "hidden planning",
    "session_meta",
)
TOOL_NOISE_PATTERNS = (
    re.compile(r'(?is)^\s*\{\s*"tool"\s*:\s*"[^"]+".*\}\s*$'),
    re.compile(r'(?is)^\s*\{\s*"snapshot"\s*:\s*"- document".*\}\s*$'),
    re.compile(r'(?is)^\s*\{\s*"success"\s*:\s*(true|false)\s*,\s*"snapshot"\s*:\s*"- document".*\}\s*$'),
    re.compile(r'(?is)^\s*\{.*"snapshot"\s*:\s*"- document".*("element_count"|"success").*\}\s*$'),
)


def strip_reasoning_text(text: Optional[str]) -> str:
    if not text:
        return ""
    value = str(text)
    value = THINK_BLOCK_RE.sub(" ", value)
    value = UNCLOSED_THINK_RE.sub(" ", value)
    return value.strip()


def redact_sensitive_text(text: Optional[str]) -> str:
    if not text:
        return ""
    redacted = strip_reasoning_text(text)
    for pattern in SECRET_PATTERNS:
        if pattern.groups >= 2:
            redacted = pattern.sub(lambda m: m.group(1) + "[REDACTED]", redacted)
        else:
            redacted = pattern.sub("[REDACTED]", redacted)
    return redacted


def looks_like_system_or_noise_text(text: Optional[str]) -> bool:
    normalized = " ".join((text or "").strip().lower().split())
    if not normalized:
        return True
    if normalized.startswith(SYSTEM_LIKE_PREFIXES):
        return True
    if any(marker in normalized for marker in SYSTEM_LIKE_MARKERS):
        return True
    return any(pattern.match((text or "").strip()) for pattern in TOOL_NOISE_PATTERNS)


def summarize_content(text: Optional[str], max_length: int = 160) -> str:
    clean = " ".join(redact_sensitive_text(text).split())
    if looks_like_system_or_noise_text(clean):
        return ""
    if len(clean) <= max_length:
        return clean
    return clean[: max(0, max_length - 1)] + "…"

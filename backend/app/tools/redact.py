from __future__ import annotations

import re
from typing import Any

_PATTERNS = [
    (re.compile(r"(?i)(authorization\s*[:=]\s*(?:bearer\s+)?|bearer\s+)[^\s,;\"']+"), r"\1[REDACTED]"),
    # key=value, key: value and JSON "key":"value"
    (re.compile(r"(?i)(api[_-]?key|token|secret|password|passwd|pwd)[\"']?\s*[:=]\s*[\"']?[^\s,;\"']+"), r"\1=[REDACTED]"),
    (re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"), "[REDACTED_EMAIL]"),
    (re.compile(r"sk-[0-9A-Za-z_-]{16,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"exh_[0-9A-Za-z_-]{16,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"AIza[0-9A-Za-z\-_]{20,}"), "[REDACTED_API_KEY]"),
]


def redact_text(text: str) -> str:
    """Strip tokens, API keys, passwords, and email addresses before sending telemetry to a model."""
    if not text:
        return text
    out = text
    for pattern, repl in _PATTERNS:
        out = pattern.sub(repl, out)
    return out


def redact_obj(obj: Any) -> Any:
    """Recursively redact strings inside dicts and lists."""
    if isinstance(obj, str):
        return redact_text(obj)
    if isinstance(obj, list):
        return [redact_obj(x) for x in obj]
    if isinstance(obj, dict):
        return {k: redact_obj(v) for k, v in obj.items()}
    return obj

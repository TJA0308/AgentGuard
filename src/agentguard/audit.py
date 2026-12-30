"""Append-only JSONL log: one line per tool call decision, with likely secrets hidden."""

import datetime as dt
import json
import re
import threading
from pathlib import Path

HIDDEN = "[redacted]"
MAX_DEPTH = 20

SECRET_NAME = re.compile(r"password|passwd|secret|token|api[-_]?key|authorization|credential|private[-_]?key|cookie",
                         re.IGNORECASE)

# (pattern, replacement). Pattern matching cannot catch every secret, only the recognisable ones.
SECRET_TEXT = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.DOTALL), HIDDEN),
    (re.compile(r"\b(AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|sk-[\w-]{16,})"), HIDDEN),
    (re.compile(r"\b(bearer\s+)[\w.~+/=-]{8,}", re.IGNORECASE), rf"\1{HIDDEN}"),
    (re.compile(r"((?:password|passwd|secret|token|api[-_]?key)\s*[=:]\s*)[^\s\"'&]+", re.IGNORECASE), rf"\1{HIDDEN}"),
    (re.compile(r"(://[^/\s:@]+:)[^/\s@]+@"), rf"\1{HIDDEN}@"),
]


def redact_text(text: str) -> str:
    for pattern, replacement in SECRET_TEXT:
        text = pattern.sub(replacement, text)
    return text


def redact(value, depth: int = 0):
    """A copy of a JSON value that is safe to write down. The original is not changed."""
    if isinstance(value, str):
        return redact_text(value)
    if not isinstance(value, (dict, list)):
        return value
    if depth >= MAX_DEPTH:
        return "[too deep to log]"
    if isinstance(value, list):
        return [redact(item, depth + 1) for item in value]
    return {key: HIDDEN if SECRET_NAME.search(key) else redact(item, depth + 1) for key, item in value.items()}


class AuditLog:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def append(self, tool: str, arguments: dict, effect: str, reason: str) -> None:
        record = {
            "ts": dt.datetime.now(dt.timezone.utc).isoformat(),
            "tool": tool,
            "arguments": redact(arguments),
            "effect": effect,
            "reason": redact_text(reason),
        }
        with self._lock, self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record) + "\n")

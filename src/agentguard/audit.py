"""Append-only JSONL log: one line per tool call decision."""

import datetime as dt
import json
import threading
from pathlib import Path


class AuditLog:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def append(self, tool: str, arguments: dict, effect: str, reason: str) -> None:
        record = {
            "ts": dt.datetime.now(dt.timezone.utc).isoformat(),
            "tool": tool,
            "arguments": arguments,  # may contain secrets: redaction is a later task
            "effect": effect,
            "reason": reason,
        }
        with self._lock, self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record) + "\n")

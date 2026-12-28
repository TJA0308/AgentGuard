"""Human approval for `ask` calls. The proxy and the web page are separate processes sharing SQLite."""

import json
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY,
    created REAL NOT NULL,
    expires REAL NOT NULL,
    tool TEXT NOT NULL,
    arguments TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
)"""


class Store:
    def __init__(self, path: str | Path):
        self.path = str(path)
        with self._db() as db:
            db.execute(SCHEMA)

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.path, timeout=5)  # one connection per use, so threads never share one
        try:
            with db:  # commits, or rolls back on error
                yield db
        finally:
            db.close()

    def add(self, tool: str, arguments: dict, timeout: float) -> int:
        now = time.time()
        with self._db() as db:
            return db.execute(
                "INSERT INTO requests (created, expires, tool, arguments) VALUES (?, ?, ?, ?)",
                (now, now + timeout, tool, json.dumps(arguments)),  # ASCII only: no invisible characters
            ).lastrowid

    def resolve(self, request_id: int, status: str) -> bool:
        """Change a pending request. The first answer wins; later ones do nothing."""
        with self._db() as db:
            changed = db.execute(
                "UPDATE requests SET status = ? WHERE id = ? AND status = 'pending'", (status, request_id)
            )
            return changed.rowcount == 1

    def status(self, request_id: int) -> str:
        with self._db() as db:
            return db.execute("SELECT status FROM requests WHERE id = ?", (request_id,)).fetchone()[0]

    def pending(self) -> list[tuple]:
        with self._db() as db:
            return db.execute(
                "SELECT id, tool, arguments FROM requests WHERE status = 'pending' AND expires > ? ORDER BY id",
                (time.time(),),
            ).fetchall()

    def history(self, limit: int = 20) -> list[tuple]:
        with self._db() as db:
            return db.execute(
                "SELECT tool, arguments, status FROM requests WHERE status != 'pending' ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()


class Approver:
    """Blocks until a human answers. Timeout, cancellation and shutdown all mean no."""

    def __init__(self, store: Store, timeout: float = 60, poll: float = 0.2):
        self.store, self.timeout, self.poll = store, timeout, poll
        self.closed = threading.Event()
        self._cancelled: set = set()

    def cancel(self, call_id) -> None:
        self._cancelled.add(call_id)

    def __call__(self, tool: str, arguments: dict, call_id) -> bool:
        def abandoned() -> bool:
            return self.closed.is_set() or call_id in self._cancelled

        row = self.store.add(tool, arguments, self.timeout)
        deadline = time.monotonic() + self.timeout
        while self.store.status(row) == "pending":
            if abandoned() or time.monotonic() >= deadline:
                self.store.resolve(row, "expired")
                break
            time.sleep(self.poll)
        return self.store.status(row) == "approved" and not abandoned()

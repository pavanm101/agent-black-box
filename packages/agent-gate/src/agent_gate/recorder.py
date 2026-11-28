"""Flight recorders for gate decisions.

The demo app stores events in SQLite. These recorders are the small,
dependency-free options for a library user: memory for tests, JSONL for a
file you can tail, ship, or replay.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol


def utc_now() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


class Recorder(Protocol):
    def record(self, event_type: str, actor: str, payload: dict) -> dict: ...


class MemoryRecorder:
    """Keeps events in a list. Useful in tests and short-lived processes."""

    def __init__(self) -> None:
        self.events: list[dict] = []
        self._lock = threading.Lock()

    def record(self, event_type: str, actor: str, payload: dict) -> dict:
        with self._lock:
            event = {
                "id": len(self.events) + 1,
                "type": event_type,
                "actor": actor,
                "payload": payload,
                "created_at": utc_now(),
            }
            self.events.append(event)
            return event

    def reset(self) -> None:
        with self._lock:
            self.events.clear()


class JsonlRecorder:
    """Appends one JSON object per line. Safe to share between threads."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._count = len(self.read())

    def record(self, event_type: str, actor: str, payload: dict) -> dict:
        with self._lock:
            self._count += 1
            event = {
                "id": self._count,
                "type": event_type,
                "actor": actor,
                "payload": payload,
                "created_at": utc_now(),
            }
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(event, ensure_ascii=False) + "\n")
            return event

    def read(self) -> list[dict]:
        if not self.path.exists():
            return []
        with self.path.open(encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]

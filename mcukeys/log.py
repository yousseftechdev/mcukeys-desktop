"""Thread-safe in-memory application log."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class LogEntry:
    seq: int
    timestamp: float
    level: str
    message: str

    @property
    def time_text(self) -> str:
        local = time.localtime(self.timestamp)
        millis = int((self.timestamp % 1) * 1000)
        return time.strftime("%H:%M:%S", local) + f".{millis:03d}"


class LogBus:
    def __init__(self, capacity: int = 4000) -> None:
        self._entries: list[LogEntry] = []
        self._capacity = capacity
        self._lock = threading.Lock()
        self._seq = 0

    def add(self, level: str, message: str) -> None:
        with self._lock:
            self._seq += 1
            self._entries.append(LogEntry(self._seq, time.time(), level, message))
            if len(self._entries) > self._capacity:
                del self._entries[: len(self._entries) - self._capacity]

    def since(self, seq: int) -> list[LogEntry]:
        with self._lock:
            if not self._entries:
                return []
            if seq <= 0:
                return list(self._entries)
            # The list is append-only and bounded; scan from the end.
            for index in range(len(self._entries) - 1, -1, -1):
                if self._entries[index].seq <= seq:
                    return list(self._entries[index + 1 :])
            return list(self._entries)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def snapshot(self) -> list[LogEntry]:
        with self._lock:
            return list(self._entries)

    @property
    def last_seq(self) -> int:
        with self._lock:
            return self._seq

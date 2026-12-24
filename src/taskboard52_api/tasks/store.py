"""In-memory task store."""

from __future__ import annotations

import threading
import uuid
from datetime import date

from .models import Task


class TaskStore:
    """Tasks in insertion order, guarded by a lock (sync endpoints run in threads)."""

    def __init__(self) -> None:
        self._tasks: list[Task] = []
        self._lock = threading.Lock()

    def add(self, title: str, due_date: date | None) -> Task:
        task = Task(id=str(uuid.uuid4()), title=title, due_date=due_date)
        with self._lock:
            self._tasks.append(task)
        return task

    def list(self) -> list[Task]:
        with self._lock:
            return self._tasks[:]

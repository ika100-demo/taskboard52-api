"""Postgres task store."""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date

import psycopg
import structlog
from psycopg_pool import ConnectionPool, PoolTimeout

from .db import DatabaseUnavailableError, create_pool, ensure_schema
from .models import Task

logger = structlog.get_logger(__name__)


class PostgresTaskStore:
    """Tasks in a Postgres table, oldest first."""

    def __init__(self, pool: ConnectionPool | None) -> None:
        self._pool = pool
        self._schema_ready = False

    @classmethod
    def from_env(cls) -> PostgresTaskStore:
        """Build the store from ``DATABASE_URL``; the pool opens without waiting."""
        url = os.environ.get("DATABASE_URL")
        if not url:
            return cls(None)
        pool = create_pool(url)
        pool.open(wait=False)
        return cls(pool)

    def try_init_schema(self) -> bool:
        """Startup attempt to create the schema; logs and returns False when down."""
        try:
            with self._connection():
                pass
        except DatabaseUnavailableError as exc:
            logger.warning("database_unavailable", phase="startup", error=str(exc))
            return False
        return True

    def add(self, title: str, due_date: date | None) -> Task:
        task_id = uuid.uuid4()
        with self._connection() as conn:
            conn.execute(
                "INSERT INTO tasks (id, title, due_date) VALUES (%s, %s, %s)",
                (task_id, title, due_date),
            )
        return Task(id=str(task_id), title=title, due_date=due_date)

    def list(self) -> list[Task]:
        with self._connection() as conn:
            rows = conn.execute("SELECT id, title, due_date FROM tasks ORDER BY seq").fetchall()
        return [Task(id=str(r[0]), title=r[1], due_date=r[2]) for r in rows]

    def close(self) -> None:
        if self._pool is not None:
            self._pool.close()

    @contextmanager
    def _connection(self) -> Iterator[psycopg.Connection]:
        """A pooled connection, schema ensured; outages raise DatabaseUnavailableError."""
        if self._pool is None:
            raise DatabaseUnavailableError("DATABASE_URL is not set")
        try:
            with self._pool.connection() as conn:
                if not self._schema_ready:
                    ensure_schema(conn)
                    self._schema_ready = True
                yield conn
        except (psycopg.OperationalError, PoolTimeout) as exc:
            raise DatabaseUnavailableError(type(exc).__name__) from exc

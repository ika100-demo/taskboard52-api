"""Postgres access: pool, schema and the one error type for "database unavailable"."""

from __future__ import annotations

import psycopg
from psycopg_pool import ConnectionPool

SCHEMA_LOCK_KEY = 5_200_002

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS tasks (
    seq        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id         UUID NOT NULL UNIQUE,
    title      TEXT NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
    due_date   DATE NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""


class DatabaseUnavailableError(Exception):
    """The database cannot be reached or did not answer in time."""


def create_pool(url: str) -> ConnectionPool:
    """A closed pool; the caller opens it with ``open(wait=False)``."""
    return ConnectionPool(
        url,
        min_size=1,
        max_size=10,
        timeout=3.0,
        open=False,
        check=ConnectionPool.check_connection,
        kwargs={"connect_timeout": 2, "options": "-c statement_timeout=3000"},
    )


def ensure_schema(conn: psycopg.Connection) -> None:
    """Create the schema when missing; safe to run twice and from two instances at once."""
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (SCHEMA_LOCK_KEY,))
        conn.execute(SCHEMA_SQL)

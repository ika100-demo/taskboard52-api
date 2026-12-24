"""Unit tests for the task store and request model."""

from __future__ import annotations

import time
from collections.abc import Iterator
from datetime import date
from typing import Any

import psycopg
import pytest
from pydantic import ValidationError

from taskboard52_api.tasks.db import DatabaseUnavailableError, create_pool, ensure_schema
from taskboard52_api.tasks.models import TaskCreate
from taskboard52_api.tasks.store import PostgresTaskStore


@pytest.fixture()
def store(postgres_url: str) -> Iterator[PostgresTaskStore]:
    pool = create_pool(postgres_url)
    pool.open(wait=True)
    s = PostgresTaskStore(pool)
    yield s
    s.close()


def test_store_creates_schema_on_first_call(store: PostgresTaskStore, postgres_url: str) -> None:
    assert store.list() == []
    with psycopg.connect(postgres_url, autocommit=True) as conn:
        row = conn.execute("SELECT to_regclass('public.tasks') IS NOT NULL").fetchone()
    assert row is not None and row[0] is True


def test_store_keeps_insertion_order_and_unique_ids(store: PostgresTaskStore) -> None:
    added = [store.add(t, None) for t in ("c", "a", "b")]
    listed = store.list()
    assert [t.title for t in listed] == ["c", "a", "b"]
    assert listed == added
    assert len({t.id for t in listed}) == 3


def test_ensure_schema_twice_keeps_rows(store: PostgresTaskStore, postgres_url: str) -> None:
    store.add("kept", date(2027, 1, 2))
    with psycopg.connect(postgres_url, autocommit=True) as conn:
        ensure_schema(conn)
        ensure_schema(conn)
    assert [(t.title, t.due_date) for t in store.list()] == [("kept", date(2027, 1, 2))]


def test_store_raises_unavailable_within_six_seconds_when_cut(db_proxy: Any) -> None:
    db_proxy.cut()
    pool = create_pool(db_proxy.url)
    pool.open(wait=False)
    s = PostgresTaskStore(pool)
    try:
        for call in (s.list, lambda: s.add("x", None)):
            started = time.monotonic()
            with pytest.raises(DatabaseUnavailableError):
                call()
            assert time.monotonic() - started < 6.0
    finally:
        s.close()


def test_store_without_pool_raises_unavailable() -> None:
    with pytest.raises(DatabaseUnavailableError):
        PostgresTaskStore(None).list()


def test_title_length_boundary() -> None:
    assert TaskCreate(title="x" * 200).title == "x" * 200
    with pytest.raises(ValidationError):
        TaskCreate(title="x" * 201)


@pytest.mark.parametrize("title", ["", "   ", 42, None])
def test_title_rejected(title: object) -> None:
    with pytest.raises(ValidationError) as exc:
        TaskCreate.model_validate({"title": title})
    assert exc.value.errors()[0]["loc"] == ("title",)


def test_due_date_valid_and_null() -> None:
    assert TaskCreate(title="a", due_date="2024-02-29").due_date == date(2024, 2, 29)  # type: ignore[arg-type]
    assert TaskCreate(title="a").due_date is None


@pytest.mark.parametrize("value", ["2027-02-30", 42, True, "2027-1-5", "2027-01-15T00:00:00"])
def test_due_date_rejected(value: object) -> None:
    with pytest.raises(ValidationError) as exc:
        TaskCreate.model_validate({"title": "a", "due_date": value})
    assert exc.value.errors()[0]["loc"] == ("due_date",)


def test_unknown_fields_ignored() -> None:
    model = TaskCreate.model_validate({"title": "a", "id": "mine", "extra": 1})
    assert not hasattr(model, "id")

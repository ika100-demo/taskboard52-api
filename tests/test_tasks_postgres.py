"""Acceptance tests for spec 002: tasks are kept in Postgres."""

from __future__ import annotations

import time
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient

from taskboard52_api.main import app

UNAVAILABLE = {"detail": "Database unavailable. Try again later."}
MAX_SECONDS = 6.0


def _triples(tasks: list[dict[str, Any]]) -> list[tuple[Any, Any, Any]]:
    return [(t["id"], t["title"], t["due_date"]) for t in tasks]


def _stored_count(postgres_url: str) -> int:
    assert _table_exists(postgres_url), "the tasks table does not exist"
    with psycopg.connect(postgres_url, autocommit=True, connect_timeout=5) as conn:
        row = conn.execute("SELECT count(*) FROM tasks").fetchone()
    assert row is not None
    return int(row[0])


def _table_exists(postgres_url: str) -> bool:
    with psycopg.connect(postgres_url, autocommit=True, connect_timeout=5) as conn:
        row = conn.execute("SELECT to_regclass('public.tasks') IS NOT NULL").fetchone()
    assert row is not None
    return bool(row[0])


def _timed(call: Any, *args: Any, **kwargs: Any) -> tuple[Any, float]:
    started = time.monotonic()
    response = call(*args, **kwargs)
    return response, time.monotonic() - started


def test_tasks_survive_restart_oldest_first(postgres_url):  # AC-002.1
    with TestClient(app) as c:
        created = [
            c.post("/tasks", json={"title": "zeta", "due_date": "2027-03-01"}).json(),
            c.post("/tasks", json={"title": "alpha"}).json(),
            c.post("/tasks", json={"title": "mid", "due_date": "2027-01-15"}).json(),
        ]
        assert [t["title"] for t in created] == ["zeta", "alpha", "mid"]
    with TestClient(app) as c:
        response = c.get("/tasks")
        assert response.status_code == 200
        assert _triples(response.json()) == _triples(created)
        assert len({t["id"] for t in response.json()}) == 3


def test_new_task_after_restart_is_listed_last(postgres_url):  # AC-002.1
    with TestClient(app) as c:
        first = c.post("/tasks", json={"title": "before"}).json()
    with TestClient(app) as c:
        second = c.post("/tasks", json={"title": "after"}).json()
        assert _triples(c.get("/tasks").json()) == _triples([first, second])


def test_list_is_empty_when_database_has_no_task(client, postgres_url):  # AC-002.2
    assert _table_exists(postgres_url)
    response = client.get("/tasks")
    assert response.status_code == 200
    assert response.json() == []


def test_list_is_empty_after_restart_without_tasks(postgres_url):  # AC-002.2
    with TestClient(app):
        pass
    with TestClient(app) as c:
        assert _table_exists(postgres_url)
        assert c.get("/tasks").json() == []


def test_503_while_database_is_down_then_recovery(db_proxy):  # AC-002.3
    with TestClient(app) as c:
        before = c.post("/tasks", json={"title": "before outage"})
        assert before.status_code == 201

        db_proxy.cut()
        listed, list_time = _timed(c.get, "/tasks")
        assert listed.status_code == 503
        assert listed.json() == UNAVAILABLE
        assert list_time < MAX_SECONDS

        posted, post_time = _timed(c.post, "/tasks", json={"title": "during outage"})
        assert posted.status_code == 503
        assert posted.json() == UNAVAILABLE
        assert post_time < MAX_SECONDS

        db_proxy.restore()
        after = c.post("/tasks", json={"title": "after outage"})
        assert after.status_code == 201
        titles = [t["title"] for t in c.get("/tasks").json()]
        assert titles == ["before outage", "after outage"]


def test_503_does_not_store_the_task(db_proxy, postgres_url):  # AC-002.3
    with TestClient(app) as c:
        db_proxy.cut()
        lost, lost_time = _timed(c.post, "/tasks", json={"title": "lost"})
        assert lost.status_code == 503
        assert lost_time < MAX_SECONDS
        db_proxy.restore()
        assert c.get("/tasks").json() == []
        assert _stored_count(postgres_url) == 0


def test_database_down_at_start_serves_probes_and_503(db_proxy):  # AC-002.4
    db_proxy.cut()
    with TestClient(app) as c:
        assert c.get("/health").status_code == 200
        assert c.get("/ready").status_code == 200
        # no live connection in the pool and the connect is refused
        listed, list_time = _timed(c.get, "/tasks")
        assert listed.status_code == 503
        assert listed.json() == UNAVAILABLE
        assert list_time < MAX_SECONDS
        posted, post_time = _timed(c.post, "/tasks", json={"title": "too early"})
        assert posted.status_code == 503
        assert posted.json() == UNAVAILABLE
        assert post_time < MAX_SECONDS


def test_first_request_after_late_database_creates_schema(db_proxy, postgres_url):  # AC-002.4
    db_proxy.cut()
    with TestClient(app) as c:
        assert c.get("/tasks").status_code == 503
        db_proxy.restore()
        created = c.post("/tasks", json={"title": "first light"})
        assert created.status_code == 201
        assert _table_exists(postgres_url)
        assert _triples(c.get("/tasks").json()) == _triples([created.json()])


def test_schema_exists_before_ready_and_survives_second_start(postgres_url):  # AC-002.5
    assert not _table_exists(postgres_url)
    with TestClient(app) as c:
        assert c.get("/ready").status_code == 200
        assert _table_exists(postgres_url)
        created = c.post("/tasks", json={"title": "kept"}).json()
    with TestClient(app) as c:
        assert c.get("/ready").status_code == 200
        assert _triples(c.get("/tasks").json()) == _triples([created])


def test_create_task_with_due_date_is_listed_last(client, postgres_url):  # AC-002.6
    client.post("/tasks", json={"title": "earlier"})
    response = client.post("/tasks", json={"title": "Buy milk", "due_date": "2027-01-15"})
    assert response.status_code == 201
    body = response.json()
    assert isinstance(body["id"], str) and body["id"]
    assert body["title"] == "Buy milk"
    assert body["due_date"] == "2027-01-15"
    assert client.get("/tasks").json()[-1] == body
    assert _stored_count(postgres_url) == 2


def test_create_task_without_due_date_is_null_and_listed_last(client, postgres_url):  # AC-002.6
    response = client.post("/tasks", json={"title": "Call Bob"})
    assert response.status_code == 201
    body = response.json()
    assert isinstance(body["id"], str) and body["id"]
    assert body["title"] == "Call Bob"
    assert body["due_date"] is None
    assert client.get("/tasks").json()[-1] == body
    assert _stored_count(postgres_url) == 1


def test_title_is_stored_and_listed_as_sent(client, postgres_url):  # AC-002.6
    response = client.post("/tasks", json={"title": "  padded title  "})
    assert response.status_code == 201
    assert response.json()["title"] == "  padded title  "
    listed = client.get("/tasks").json()
    assert [t["title"] for t in listed] == ["  padded title  "]
    assert _stored_count(postgres_url) == 1


def test_title_of_200_code_points_with_non_bmp_is_persisted(client, postgres_url):  # AC-002.6
    title = "\U0001f600" * 100 + "x" * 100
    assert len(title) == 200
    response = client.post("/tasks", json={"title": title})
    assert response.status_code == 201
    assert response.json()["title"] == title
    listed = client.get("/tasks")
    assert listed.status_code == 200
    assert [t["title"] for t in listed.json()] == [title]
    assert _stored_count(postgres_url) == 1


@pytest.mark.parametrize(
    ("payload", "field", "error_type"),
    [
        ({}, "title", "missing"),
        ({"due_date": "2027-01-15"}, "title", "missing"),
        ({"title": 42}, "title", None),
        ({"title": None}, "title", None),
        ({"title": ""}, "title", "string_too_short"),
        ({"title": "   "}, "title", "value_error"),
        ({"title": "x" * 201}, "title", "string_too_long"),
        ({"title": "ok", "due_date": "15.01.2027"}, "due_date", "value_error"),
        ({"title": "ok", "due_date": "2027-02-30"}, "due_date", "value_error"),
        ({"title": "ok", "due_date": "2027-1-5"}, "due_date", "value_error"),
        ({"title": "ok", "due_date": 42}, "due_date", None),
    ],
)
def test_invalid_input_is_rejected_and_not_stored(
    client, postgres_url, payload, field, error_type
):  # AC-002.7
    assert _table_exists(postgres_url)
    response = client.post("/tasks", json=payload)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert isinstance(detail, list)
    assert all("type" in entry and "msg" in entry for entry in detail)
    named = [entry for entry in detail if entry["loc"][-1] == field]
    assert named
    assert any(entry["loc"] == ["body", field] for entry in named)
    if error_type is not None:
        assert any(entry["type"] == error_type for entry in named)
    assert client.get("/tasks").json() == []
    assert _stored_count(postgres_url) == 0


def test_invalid_input_is_422_while_database_is_down(db_proxy, postgres_url):  # AC-002.7
    with TestClient(app) as c:
        assert _table_exists(postgres_url)
        db_proxy.cut()
        response = c.post("/tasks", json={"title": ""})
        assert response.status_code == 422
        assert ["body", "title"] in [entry["loc"] for entry in response.json()["detail"]]

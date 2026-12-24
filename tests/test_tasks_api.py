"""Acceptance tests for spec 001: create and list tasks (in memory)."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from taskboard52_api.main import app


def _locs(response: Any) -> list[list[Any]]:
    return [entry["loc"] for entry in response.json()["detail"]]


def _fields(response: Any) -> set[Any]:
    return {loc[-1] for loc in _locs(response)}


def test_create_task_with_due_date():  # AC-001.1
    with TestClient(app) as c:
        response = c.post("/tasks", json={"title": "Buy milk", "due_date": "2027-01-15"})
        assert response.status_code == 201
        body = response.json()
        assert isinstance(body["id"], str) and body["id"]
        assert body["title"] == "Buy milk"
        assert body["due_date"] == "2027-01-15"


def test_create_task_without_due_date_is_null():  # AC-001.2
    with TestClient(app) as c:
        response = c.post("/tasks", json={"title": "Call Bob"})
        assert response.status_code == 201
        assert response.json()["due_date"] is None


def test_list_returns_created_tasks_oldest_first():  # AC-001.3
    with TestClient(app) as c:
        created = [
            c.post("/tasks", json={"title": "first", "due_date": "2027-01-15"}).json(),
            c.post("/tasks", json={"title": "second"}).json(),
            c.post("/tasks", json={"title": "third", "due_date": "2027-03-01"}).json(),
        ]
        response = c.get("/tasks")
        assert response.status_code == 200
        listed = response.json()
        assert isinstance(listed, list)
        assert [(t["id"], t["title"], t["due_date"]) for t in listed] == [
            (t["id"], t["title"], t["due_date"]) for t in created
        ]
        assert len({t["id"] for t in listed}) == 3


def test_list_is_empty_initially():  # AC-001.4
    with TestClient(app) as c:
        response = c.get("/tasks")
        assert response.status_code == 200
        assert response.json() == []


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"due_date": "2027-01-15"},
        {"title": 42},
        {"title": None},
        {"title": True},
        {"title": []},
        {"title": ""},
        {"title": "   "},
        {"title": "x" * 201},
    ],
)
def test_invalid_title_is_rejected(payload):  # AC-001.5
    with TestClient(app) as c:
        response = c.post("/tasks", json=payload)
        assert response.status_code == 422
        assert ["body", "title"] in _locs(response)
        assert c.get("/tasks").json() == []


def test_title_of_200_characters_is_accepted():  # AC-001.5
    with TestClient(app) as c:
        response = c.post("/tasks", json={"title": "x" * 200})
        assert response.status_code == 201
        assert response.json()["title"] == "x" * 200


@pytest.mark.parametrize(
    "due_date",
    ["15.01.2027", "2027-02-30", "2027-1-5", "2027-01-15T00:00:00", 42, True],
)
def test_invalid_due_date_is_rejected(due_date):  # AC-001.6
    with TestClient(app) as c:
        response = c.post("/tasks", json={"title": "ok", "due_date": due_date})
        assert response.status_code == 422
        assert ["body", "due_date"] in _locs(response)
        assert c.get("/tasks").json() == []


def test_both_fields_invalid_names_both():  # AC-001.5, AC-001.6
    with TestClient(app) as c:
        response = c.post("/tasks", json={"title": "", "due_date": "nope"})
        assert response.status_code == 422
        assert {"title", "due_date"} <= _fields(response)


def test_tasks_do_not_survive_restart():  # AC-001.7
    with TestClient(app) as c:
        assert c.post("/tasks", json={"title": "Buy milk"}).status_code == 201
        assert len(c.get("/tasks").json()) == 1
    with TestClient(app) as c:
        assert c.get("/tasks").json() == []

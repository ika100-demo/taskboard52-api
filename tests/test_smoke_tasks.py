"""Smoke tests (spec 001, AC-001.1 to AC-001.3): reach the service only through its URL."""

from __future__ import annotations

import json
import urllib.request
import uuid
from typing import Any

import pytest


def _post(base: str, payload: dict[str, Any]) -> tuple[int, Any]:
    request = urllib.request.Request(
        base + "/tasks",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return response.status, json.load(response)


def _list(base: str) -> tuple[int, Any]:
    with urllib.request.urlopen(base + "/tasks", timeout=10) as response:
        return response.status, json.load(response)


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_create_task_with_due_date(smoke_base_url: str) -> None:  # AC-001.1
    title = f"smoke-{uuid.uuid4()}"
    status, body = _post(smoke_base_url, {"title": title, "due_date": "2027-01-15"})
    assert status == 201
    assert isinstance(body["id"], str) and body["id"]
    assert body["title"] == title
    assert body["due_date"] == "2027-01-15"


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_create_task_without_due_date(smoke_base_url: str) -> None:  # AC-001.2
    status, body = _post(smoke_base_url, {"title": f"smoke-{uuid.uuid4()}"})
    assert status == 201
    assert body["due_date"] is None


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_created_tasks_are_listed(smoke_base_url: str) -> None:  # AC-001.3
    first = _post(smoke_base_url, {"title": f"smoke-{uuid.uuid4()}", "due_date": "2027-01-15"})[1]
    second = _post(smoke_base_url, {"title": f"smoke-{uuid.uuid4()}"})[1]
    status, listed = _list(smoke_base_url)
    assert status == 200
    ids = [t["id"] for t in listed]
    assert len(ids) == len(set(ids))
    assert first["id"] != second["id"]
    assert ids.index(first["id"]) < ids.index(second["id"])
    by_id = {t["id"]: t for t in listed}
    assert by_id[first["id"]] == first
    assert by_id[second["id"]] == second


@pytest.mark.smoke
def test_smoke_list_tasks_is_readable(smoke_base_url: str) -> None:  # AC-001.3
    status, listed = _list(smoke_base_url)
    assert status == 200
    assert isinstance(listed, list)

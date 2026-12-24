"""Unit tests for the task store and request model."""

from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError

from taskboard52_api.tasks.models import TaskCreate
from taskboard52_api.tasks.store import TaskStore


def test_store_keeps_insertion_order_and_unique_ids() -> None:
    store = TaskStore()
    added = [store.add(f"t{i}", None) for i in range(5)]
    listed = store.list()
    assert [t.title for t in listed] == [f"t{i}" for i in range(5)]
    assert listed == added
    assert len({t.id for t in listed}) == 5


def test_store_list_returns_a_copy() -> None:
    store = TaskStore()
    store.add("a", date(2027, 1, 15))
    store.list().clear()
    assert len(store.list()) == 1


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

"""Shared pytest fixtures."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from taskboard52_api.main import app


@pytest.fixture()
def client() -> Iterator[TestClient]:
    """A TestClient for the FastAPI application; the lifespan runs, so the task store is empty."""
    with TestClient(app) as c:
        yield c

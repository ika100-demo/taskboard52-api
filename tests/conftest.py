"""Shared pytest fixtures: a real Postgres, a clean database per test, an outage proxy."""

from __future__ import annotations

import importlib.util
import os
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient

from taskboard52_api.main import app


def _load_outage_proxy() -> type:
    """Load scripts/outage_proxy.py by path (the repo root is not on sys.path)."""
    path = Path(__file__).resolve().parent.parent / "scripts" / "outage_proxy.py"
    spec = importlib.util.spec_from_file_location("outage_proxy", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("outage_proxy", module)
    spec.loader.exec_module(module)
    return module.OutageProxy  # type: ignore[no-any-return]


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    """URL of a real Postgres: TEST_DATABASE_URL, else a postgres:17-alpine testcontainer."""
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        yield url
        return
    try:
        from testcontainers.postgres import PostgresContainer

        container = PostgresContainer("postgres:17-alpine", driver=None)
        container.start()
    except Exception as exc:  # noqa: BLE001 - any failure means no database for the tests
        pytest.fail(
            "No Postgres for the tests: set TEST_DATABASE_URL or make Docker available "
            f"for testcontainers ({type(exc).__name__}: {exc})",
            pytrace=False,
        )
    try:
        yield container.get_connection_url()
    finally:
        container.stop()


@pytest.fixture(autouse=True)
def _clean_database(postgres_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Point the service at the test database and start every test without the tasks table."""
    monkeypatch.setenv("DATABASE_URL", postgres_url)
    with psycopg.connect(postgres_url, autocommit=True, connect_timeout=5) as conn:
        conn.execute("DROP TABLE IF EXISTS tasks")


@pytest.fixture()
def client() -> Iterator[TestClient]:
    """A TestClient for the application; the lifespan runs: one service start."""
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def contract_send() -> Iterator[Callable[[str, dict[str, Any]], tuple[int, Any]]]:
    """Contract check sender: enters the TestClient so the lifespan opens the pool."""
    with TestClient(app) as c:

        def send(endpoint: str, body: dict[str, Any]) -> tuple[int, Any]:
            method, path = endpoint.split(" ", 1)
            response = c.request(method, path, json=body)
            try:
                return response.status_code, response.json()
            except ValueError:
                return response.status_code, response.text

        yield send


@pytest.fixture()
def db_proxy(postgres_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[object]:
    """An OutageProxy in front of the test database; the service is pointed at the proxy."""
    proxy_class = _load_outage_proxy()
    with proxy_class.for_url(postgres_url) as proxy:  # type: ignore[attr-defined]
        monkeypatch.setenv("DATABASE_URL", proxy.url)
        yield proxy

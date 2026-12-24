---
spec_id: 002-keep-tasks-in-postgres
shape: service-python
spec_hash: 9c828a3469d3
summary: Tasks stored in Postgres via psycopg 3 with an app-managed schema, 503 while the database is down
tasks:
  - id: t1
    title: Add psycopg, psycopg-pool and testcontainers dependencies
    files: [pyproject.toml, uv.lock]
    covers: []
    parallel_safe: true
    depends_on: []
    done: true
  - id: t2
    title: Replace the in-memory store with a Postgres store, 503 handler and test fixtures
    files: [src/taskboard52_api/tasks/db.py, src/taskboard52_api/tasks/store.py, src/taskboard52_api/tasks/router.py, src/taskboard52_api/tasks/__init__.py, src/taskboard52_api/main.py, tests/conftest.py, tests/test_tasks_unit.py, docs/env-vars.md, docs/project-notes.md]
    covers: [AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5, AC-002.6, AC-002.7]
    parallel_safe: true
    depends_on: [t1]
    done: true
---

# Plan — 002 Keep tasks in Postgres

Two tasks: the dependencies first (the build installs them before tests import them), then the store swap. The store, router, lifespan and fixtures are one task because replacing the in-memory store breaks `main.py` and every task test until all of them change together. The contract, schema and fixture names are in [design.md](design.md). The system's gitops part already wires `DATABASE_URL` (`uses: postgres`), so there is no gitops task.

## t1 — Add psycopg, psycopg-pool and testcontainers dependencies

**Files:** pyproject.toml, uv.lock
**Covers:** none
**Goal:** The runtime and test dependencies are declared and locked.

**Implementation notes:**
- `[project] dependencies`: add `psycopg[binary]>=3.2` and `psycopg-pool>=3.2`.
- `[project.optional-dependencies] dev`: add `testcontainers[postgres]>=4.8`.
- Regenerate `uv.lock` through the devbox environment (its init hook runs `uv sync --all-extras`), never `uv add` or `pip` directly.

**Done when:** `devbox run audit` passes on the new lock and `devbox run ci` is otherwise unchanged.

## t2 — Replace the in-memory store with a Postgres store, 503 handler and test fixtures

**Files:** src/taskboard52_api/tasks/db.py, src/taskboard52_api/tasks/store.py, src/taskboard52_api/tasks/router.py, src/taskboard52_api/tasks/__init__.py, src/taskboard52_api/main.py, tests/conftest.py, tests/test_tasks_unit.py, docs/env-vars.md, docs/project-notes.md
**Covers:** AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5, AC-002.6, AC-002.7
**Goal:** Tasks are stored in Postgres per design.md: they survive restarts, list oldest first, the API answers `503` with the fixed body within 6 s while the database is unreachable and recovers without a restart, the service starts and is ready with the database down, and validation keeps spec 001's `422`.

**Implementation notes:**
- `tasks/db.py`: `DatabaseUnavailableError`, the schema SQL from design.md, `ensure_schema(conn)` under `pg_advisory_xact_lock(SCHEMA_LOCK_KEY)`, `create_pool(url)` with `kwargs={"connect_timeout": 2, "options": "-c statement_timeout=3000"}`, `min_size=1`, `max_size=10`, `timeout=3.0`, `check=ConnectionPool.check_connection`, `open=False`.
- `tasks/store.py`: `PostgresTaskStore` (signatures in design.md) replaces `TaskStore`. `add` inserts a Python `uuid4` and returns the row; `list` selects `ORDER BY seq`. Each call takes one pooled connection, runs `ensure_schema` first while the schema flag is false, and maps `psycopg.OperationalError` and `psycopg_pool.PoolTimeout` to `DatabaseUnavailableError`. No pool (unset `DATABASE_URL`) raises it too.
- `tasks/router.py`: `get_task_store` returns `request.app.state.task_store` as `PostgresTaskStore`; add `database_unavailable_handler` returning `503 {"detail": "Database unavailable. Try again later."}` and logging `database_unavailable` with the exception class (never the URL or the title). Endpoints stay sync and unchanged otherwise.
- `tasks/__init__.py`: export the names listed in design.md; drop `TaskStore`.
- `main.py`: lifespan does `store = PostgresTaskStore.from_env()`, `store.try_init_schema()`, sets `app.state.task_store`, yields, then `store.close()`. Remove the import-time `TaskStore()`. Register the handler with `app.add_exception_handler(DatabaseUnavailableError, ...)`. Log a warning at startup when `DATABASE_URL` is unset. `/health`, `/ready`, `/ping`, `/metrics`, middleware and tracing unchanged.
- `tests/conftest.py`: the fixtures `postgres_url`, `_clean_database` (autouse), `client`, `db_proxy` exactly as named and described in design.md (`OutageProxy` from `scripts.outage_proxy`; env via `monkeypatch.setenv`). Override `contract_send` as a generator fixture that enters `with TestClient(app)` so the lifespan opens the pool; keep `contract_base` default.
- `tests/test_tasks_unit.py`: drop the in-memory `TaskStore` tests; keep the `TaskCreate` tests; add `PostgresTaskStore` tests against `postgres_url` (insertion order, unique ids, schema created on first call, `ensure_schema` twice keeps rows) and one that a store whose pool points at a cut `db_proxy` raises `DatabaseUnavailableError` within 6 s.
- `docs/env-vars.md`: add a `Database` section with `DATABASE_URL` (required for task endpoints; unset means `503`; example `postgresql://<host>:5432/<db>`, no credentials) and `TEST_DATABASE_URL` (tests only).
- `docs/project-notes.md` (new): tests need Docker for testcontainers, or `TEST_DATABASE_URL` pointing at a Postgres the tests may drop the `tasks` table in.

**Done when:** the acceptance tests for AC-002.1 to AC-002.7 pass, the contract check and the health, metrics and tracing tests still pass, and `devbox run ci` is green. Spec 001's acceptance test `test_tasks_do_not_survive_restart` (AC-001.7, replaced by AC-002.1) is the testers' to retire; coders do not edit acceptance test files.

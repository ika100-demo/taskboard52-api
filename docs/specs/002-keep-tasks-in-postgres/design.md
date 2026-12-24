# Design — 002 Keep tasks in Postgres

## Decisions

- **Driver: psycopg 3 with `psycopg_pool.ConnectionPool`, sync.** The endpoints are already sync (FastAPI runs them in its thread pool), so a sync driver keeps the router unchanged in shape. No ORM: one table, three queries. ADR to create (see the plan's report): "Persist service data in Postgres with psycopg 3 and an app-managed idempotent schema; test against a real Postgres via testcontainers".
- **Connection only from `DATABASE_URL`**, read when the lifespan starts (not at import), so tests can point each "service start" at a different database or at an outage proxy. The `PG*` variables are ignored. The URL is never logged (it carries the password).
- **Timeouts** (spec Timeouts, AC-002.3): connection kwargs `connect_timeout=2` and `options="-c statement_timeout=3000"`; pool `timeout=3.0` (how long a request waits for a connection). The worst case for a `503` is therefore about 3 s (pool wait) or 2 s connect + 3 s statement, inside the 6 s of AC-002.3 and the web UI's 8 s.
- **Reconnect without restart** (AC-002.3, AC-002.4): the pool is opened with `open(wait=False)`, `min_size=1`, `max_size=10`, `check=ConnectionPool.check_connection` (a connection broken by an outage is dropped when it is handed out, not given to a request). A broken connection returned after an error is discarded by the pool; new ones are made on demand once the database answers again.
- **Schema created by the app**, no migration tool (AC-002.4, AC-002.5): `ensure_schema()` runs `CREATE TABLE IF NOT EXISTS` inside a transaction holding `pg_advisory_xact_lock(<fixed key>)`, so two instances starting together do not collide. The lifespan tries it once; when the database is down it logs `database_unavailable` and the service still starts (`/health`, `/ready` stay `200`, they never touch the database). Until it has succeeded, every task request runs it first, on the same connection, so the first request that reaches the database creates the schema.
- **One error type for "database unavailable"**: the store turns `psycopg.OperationalError` (refused, lost connection, statement timeout `QueryCanceled`) and `psycopg_pool.PoolTimeout` into `DatabaseUnavailableError`; an app-level exception handler maps it to the `503` body. A missing `DATABASE_URL` behaves the same (the store has no pool and raises it), so the app still starts without a database configured.
- **Order and ids** (AC-002.1): `seq BIGINT GENERATED ALWAYS AS IDENTITY` gives the oldest-first order without ties; `id` is a Python `uuid4` stored in a `uuid` column and returned as its string.
- **Validation unchanged** (AC-002.7): FastAPI validates the body before the handler runs, so a `422` never touches the database and stores nothing. `TaskCreate` and `Task` stay as in spec 001.
- **Tests need a real Postgres**: `testcontainers[postgres]` starts `postgres:17-alpine` once per test session; `TEST_DATABASE_URL`, when set, is used instead (runners without Docker). Outages are simulated with the platform's `scripts/outage_proxy.py`.
- Departs from note "Store `id` (UUID string)": stored in a native `uuid` column, returned as its canonical string; the API value is the same, the column is smaller and rejects malformed ids.

## Modules

| Module | Responsibility | New / changed |
|---|---|---|
| `src/taskboard52_api/tasks/db.py` | `create_pool(url) -> ConnectionPool`, `ensure_schema(conn)`, `DatabaseUnavailableError`, schema SQL | new |
| `src/taskboard52_api/tasks/store.py` | `PostgresTaskStore` replaces the in-memory `TaskStore` | changed |
| `src/taskboard52_api/tasks/router.py` | `get_task_store` typed to `PostgresTaskStore`; `database_unavailable_handler` | changed |
| `src/taskboard52_api/tasks/__init__.py` | exports `router`, `PostgresTaskStore`, `get_task_store`, `DatabaseUnavailableError`, `database_unavailable_handler` | changed |
| `src/taskboard52_api/main.py` | lifespan builds the store from `DATABASE_URL`, tries the schema, closes the pool on shutdown; registers the 503 handler; no store at import time | changed |
| `tests/conftest.py` | Postgres fixtures, per-test clean database, `contract_send` override | changed |

Signatures (no production code):

```python
# tasks/db.py
class DatabaseUnavailableError(Exception): ...

SCHEMA_LOCK_KEY: int                      # fixed advisory-lock key
def create_pool(url: str) -> ConnectionPool:      # open=False; caller opens with open(wait=False)
def ensure_schema(conn: psycopg.Connection) -> None:  # idempotent, under pg_advisory_xact_lock

# tasks/store.py
class PostgresTaskStore:
    def __init__(self, pool: ConnectionPool | None) -> None: ...   # None: DATABASE_URL unset
    @classmethod
    def from_env(cls) -> "PostgresTaskStore": ...  # reads DATABASE_URL, opens the pool without waiting
    def try_init_schema(self) -> bool: ...         # startup attempt; logs and returns False when down
    def add(self, title: str, due_date: date | None) -> Task: ...   # raises DatabaseUnavailableError
    def list(self) -> list[Task]: ...                                # ORDER BY seq; raises DatabaseUnavailableError
    def close(self) -> None: ...

# tasks/router.py
def database_unavailable_handler(request: Request, exc: DatabaseUnavailableError) -> JSONResponse:
    # 503 {"detail": "Database unavailable. Try again later."}; logs "database_unavailable" with the error class
```

Request flow (pseudocode):

```
with pool.connection() as conn:          # PoolTimeout after 3 s -> DatabaseUnavailableError
    if not schema_ready: ensure_schema(conn); schema_ready = True
    INSERT ... RETURNING / SELECT ... ORDER BY seq
except (OperationalError, PoolTimeout): raise DatabaseUnavailableError
```

## Contract

Unchanged from spec 001 for valid and invalid input, plus `503`. JSON in and out, no authentication.

### `POST /tasks`

Request: `{"title": string, "due_date": "YYYY-MM-DD" | null}`; `due_date` optional; other fields (including `id`) ignored.

| Status | Body | When |
|---|---|---|
| `201` | `{"id": "<uuid string>", "title": "<as sent>", "due_date": "YYYY-MM-DD" \| null}` | stored (AC-002.6) |
| `422` | `{"detail": [{"type": str, "loc": ["body", "title" \| "due_date"], "msg": str, "input": any}]}` | title missing (`type` `missing`), not a string, `""` (`string_too_short`), only whitespace (`value_error`), > 200 code points (`string_too_long`); due_date not a real `YYYY-MM-DD` (`value_error`); nothing stored (AC-002.7) |
| `503` | `{"detail": "Database unavailable. Try again later."}` | database unreachable, connect or statement timeout, lost connection; nothing stored (AC-002.3) |

### `GET /tasks`

| Status | Body | When |
|---|---|---|
| `200` | JSON array of Task, oldest first (creation order); `[]` when none (AC-002.1, AC-002.2) | database reachable |
| `503` | `{"detail": "Database unavailable. Try again later."}` | as above (AC-002.3) |

A validation error is answered `422` even while the database is down (validation runs first).

### Probes

`/health` and `/ready` answer `200` regardless of the database (AC-002.4). `/ready` answers only once the lifespan has run, i.e. after the startup schema attempt (AC-002.5).

### Test fixtures (for the acceptance tests, in `tests/conftest.py`)

| Fixture | Scope | Gives |
|---|---|---|
| `postgres_url` | session | URL of a real Postgres: `TEST_DATABASE_URL` if set, else a `testcontainers` `postgres:17-alpine`; fails with a clear message when neither works |
| `_clean_database` | function, autouse | sets `DATABASE_URL` to `postgres_url` and drops the `tasks` table before each test, so every test starts without the table |
| `client` | function | `with TestClient(app) as c` (the lifespan runs: one "service start") |
| `db_proxy` | function | an `OutageProxy` in front of `postgres_url`, with `DATABASE_URL` set to `proxy.url`; `cut()` makes the database unreachable, `restore()` brings it back on the same port |

A restart in a test is leaving one `with TestClient(app)` block and entering another (AC-002.1, AC-002.5); "database down at startup" is `db_proxy.cut()` before entering the block (AC-002.4).

## Data

Table `tasks` (created by `ensure_schema`, AC-002.5):

```sql
CREATE TABLE IF NOT EXISTS tasks (
    seq        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id         UUID NOT NULL UNIQUE,
    title      TEXT NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
    due_date   DATE NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

Configuration: `DATABASE_URL` (`postgresql://<host>:5432/<db>`, injected by the system's `uses: postgres`); `TEST_DATABASE_URL` for tests only. New dependencies: `psycopg[binary]`, `psycopg-pool` (runtime), `testcontainers[postgres]` (dev).

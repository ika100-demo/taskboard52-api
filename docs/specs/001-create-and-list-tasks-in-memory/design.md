# Design — 001 Create and list tasks (in memory)

## Decisions

- Tasks live in a `TaskStore` object held on `app.state.task_store`, not in a module-level global. The FastAPI lifespan replaces it with a fresh, empty store on every startup, so a restart empties the list (AC-001.7) and every `with TestClient(app)` block is an isolated "service start" for tests. `main.py` also creates one at import time so a `TestClient(app)` used without its context manager (the existing contract test) still works.
- Endpoints reach the store only through a FastAPI dependency `get_task_store(request) -> TaskStore`. When persistence comes later, only the store implementation changes.
- The store is a list in insertion order guarded by a `threading.Lock`, because sync FastAPI endpoints run in a thread pool. Insertion order gives "oldest first" (AC-001.3) without a timestamp.
- `id` is `str(uuid.uuid4())` (A2): unique without coordination; a client-sent `id` is ignored like any other unknown field (A7).
- Validation uses FastAPI's native 422 body (A5); no custom error handler. `due_date` is validated strictly: only a JSON string of the form `YYYY-MM-DD` that is a real calendar date, or `null`/absent, is accepted. Pydantic's lax `date` would accept `42` (Unix timestamp) and datetime strings, which AC-001.6 rejects.
- `title` is kept exactly as sent (A4); whitespace-only is rejected by a validator, not by trimming.
- No ADR: the in-memory store is feature-local and is replaced when persistence arrives (spec non-goal).

## Modules

| Module | Responsibility | New / changed |
|---|---|---|
| `src/taskboard52_api/tasks/__init__.py` | exports `router`, `TaskStore`, `get_task_store` | new |
| `src/taskboard52_api/tasks/models.py` | `TaskCreate` (request), `Task` (response) pydantic models and their validators | new |
| `src/taskboard52_api/tasks/store.py` | `TaskStore`: `add(title, due_date) -> Task`, `list() -> list[Task]` | new |
| `src/taskboard52_api/tasks/router.py` | `APIRouter` with `POST /tasks`, `GET /tasks`; `get_task_store` dependency | new |
| `src/taskboard52_api/main.py` | lifespan that sets a fresh `app.state.task_store`; `app.include_router(tasks.router)` | changed |
| `tests/conftest.py` | `client` fixture enters `with TestClient(app)` so the lifespan runs and each test starts with an empty store | changed |

Signatures (no production code):

```python
class TaskCreate(BaseModel):          # extra fields ignored (model_config extra="ignore")
    title: str                        # strict str, 1..200 chars, must contain a non-whitespace char
    due_date: date | None = None      # strict: JSON string "YYYY-MM-DD" that is a valid date, or null

class Task(BaseModel):
    id: str
    title: str
    due_date: date | None             # serialised as "YYYY-MM-DD" or null

class TaskStore:
    def add(self, title: str, due_date: date | None) -> Task: ...
    def list(self) -> list[Task]: ...  # copy, insertion order

def get_task_store(request: Request) -> TaskStore:
    return request.app.state.task_store
```

## Contract

Content type `application/json` in and out. No authentication.

### `POST /tasks`

Request body (JSON object):

| Field | Type | Rules |
|---|---|---|
| `title` | string | required; 1 to 200 characters; not only whitespace; stored as sent (AC-001.5) |
| `due_date` | string \| null | optional, default `null`; `YYYY-MM-DD`, a real calendar date; past dates accepted (AC-001.6) |

Any other field is ignored, including `id` (A7).

`201 Created`, body:

```json
{"id": "3f2b8c1e-6a4d-4c4e-9b1a-2d7e5f0a9c11", "title": "Buy milk", "due_date": "2027-01-15"}
```

- `id`: non-empty string (UUID v4), assigned by the server, unique (AC-001.1, AC-001.3).
- `due_date`: the date as `"YYYY-MM-DD"`, or `null` when absent or sent as `null` (AC-001.2).

`422 Unprocessable Entity` on invalid input; nothing is stored (AC-001.5, AC-001.6). FastAPI native body:

```json
{"detail": [{"type": "<error type>", "loc": ["body", "title"], "msg": "<message>", "input": "<value>"}]}
```

The offending field is named by the last element of `loc` (`"title"` or `"due_date"`); tests assert on `loc`, not on `type` or `msg`. Cases:

| Input | `loc` |
|---|---|
| `title` missing | `["body", "title"]` |
| `title` not a string (`42`, `null`, `true`, `[]`) | `["body", "title"]` |
| `title` `""`, whitespace only (`"   "`), or > 200 characters | `["body", "title"]` |
| `due_date` not a string or null (`42`, `true`) | `["body", "due_date"]` |
| `due_date` a string not of form `YYYY-MM-DD` (`"15.01.2027"`, `"2027-1-5"`, `"2027-01-15T00:00:00"`) | `["body", "due_date"]` |
| `due_date` an impossible date (`"2027-02-30"`) | `["body", "due_date"]` |

When both fields are invalid, `detail` holds an entry for each.

### `GET /tasks`

`200 OK`, body: JSON array of task objects (same shape as the `201` body), oldest first, all tasks, no paging (AC-001.3). `[]` when no task was created since the service started (AC-001.4, AC-001.7).

## Data

In memory only: `TaskStore._tasks: list[Task]` plus a `threading.Lock`. Lost on restart; not shared between instances (A8, non-goal). No configuration, no new environment variables, no new dependencies.

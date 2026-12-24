---
spec_id: 001-create-and-list-tasks-in-memory
shape: service-python
spec_hash: eb5423280799
summary: In-memory POST /tasks and GET /tasks with strict title and due_date validation
tasks:
  - id: t1
    title: Add tasks package (models, in-memory store, router) and wire it into the app
    files: [src/taskboard52_api/tasks/__init__.py, src/taskboard52_api/tasks/models.py, src/taskboard52_api/tasks/store.py, src/taskboard52_api/tasks/router.py, src/taskboard52_api/main.py, tests/conftest.py, tests/test_tasks_unit.py]
    covers: [AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6, AC-001.7]
    parallel_safe: true
    depends_on: []
    done: true
---

# Plan — 001 Create and list tasks (in memory)

One task: the models, the store and the router are small, and none of the acceptance tests can pass until all of them are wired into `main.py`, so splitting them would leave a task whose checks cannot pass alone. The contract is in [design.md](design.md).

## t1 — Add tasks package (models, in-memory store, router) and wire it into the app

**Files:** src/taskboard52_api/tasks/__init__.py, src/taskboard52_api/tasks/models.py, src/taskboard52_api/tasks/store.py, src/taskboard52_api/tasks/router.py, src/taskboard52_api/main.py, tests/conftest.py, tests/test_tasks_unit.py
**Covers:** AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6, AC-001.7
**Goal:** Clients can create tasks with `POST /tasks` and list them with `GET /tasks`, exactly per the contract in design.md; invalid input returns FastAPI's native 422 naming the field and stores nothing; a service restart (lifespan restart) empties the list.

**Implementation notes:**
- `models.py`: `TaskCreate` with `model_config = ConfigDict(extra="ignore")`; `title` a strict `str` with `min_length=1`, `max_length=200` and a validator rejecting whitespace-only values (error located at `title`); `due_date: date | None = None` validated strictly so that only a JSON string matching `^\d{4}-\d{2}-\d{2}$` that `date.fromisoformat` accepts, or `null`, passes. Ints (`42`), booleans and datetime strings must fail at `due_date` (pydantic's lax date accepts `42`). `Task` response model: `id: str`, `title: str`, `due_date: date | None`.
- `store.py`: `TaskStore` with a `list[Task]` and a `threading.Lock`; `add(title, due_date)` assigns `str(uuid.uuid4())`, appends and returns the `Task`; `list()` returns a copy in insertion order.
- `router.py`: `APIRouter(tags=["tasks"])`; `get_task_store(request) -> TaskStore` returns `request.app.state.task_store`; `POST /tasks` (`status_code=201`, `response_model=Task`) and `GET /tasks` (`response_model=list[Task]`), both sync. Log task creation with structlog (`task_created`, `task_id`), never the title.
- `__init__.py`: export `router`, `TaskStore`, `get_task_store`.
- `main.py`: add a lifespan that sets `app.state.task_store = TaskStore()` on startup; also set one right after `app = FastAPI(...)` so a `TestClient(app)` without context manager works; `app.include_router(router)`. Keep `/health`, `/ready`, `/ping`, `/metrics`, the metrics middleware and tracing as they are.
- `tests/conftest.py`: the `client` fixture yields from `with TestClient(app) as c:` so the lifespan runs and each test starts with an empty store. Keep its name and type so existing tests still work.
- `tests/test_tasks_unit.py`: unit tests for `TaskStore` (order, unique ids, `list()` returns a copy) and `TaskCreate` boundary values (200 vs 201 characters, `"   "`, `"2024-02-29"` accepted, `"2027-02-30"` and `42` rejected, unknown fields ignored).
- No new dependencies and no new environment variables; `docs/env-vars.md` stays unchanged.

**Done when:** the acceptance tests for AC-001.1 to AC-001.7 pass (AC-001.7 restarts the service by entering a second `with TestClient(app)` block), the existing health, metrics, tracing and contract tests still pass, and `devbox run ci` is green.

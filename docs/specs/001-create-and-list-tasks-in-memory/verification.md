# Verification — 001 Create and list tasks (in memory)

**Result:** pass
**Commit:** f1904cc · **Base:** f37a746 · **Trace:** 7/7 criteria named by tests · **Cycle:** 1

| Criterion | Verdict | Tests | Implementation | Notes |
|---|---|---|---|---|
| AC-001.1 | met | `tests/test_tasks_api.py::test_create_task_with_due_date`, `tests/test_smoke_tasks.py::test_smoke_create_task_with_due_date` | `src/taskboard52_api/tasks/router.py:25`, `src/taskboard52_api/tasks/store.py:20` | asserts 201, non-empty string `id`, `title` "Buy milk", `due_date` "2027-01-15" (smoke uses a `smoke-<uuid>` title per smoke rules) |
| AC-001.2 | met | `tests/test_tasks_api.py::test_create_task_without_due_date_is_null`, `tests/test_smoke_tasks.py::test_smoke_create_task_without_due_date` | `src/taskboard52_api/tasks/models.py:20`, `src/taskboard52_api/tasks/models.py:32` | asserts 201 and `due_date is None` |
| AC-001.3 | met | `tests/test_tasks_api.py::test_list_returns_created_tasks_oldest_first`, `tests/test_smoke_tasks.py::test_smoke_created_tasks_are_listed` | `src/taskboard52_api/tasks/router.py:33`, `src/taskboard52_api/tasks/store.py:25` | asserts 200, list equal in order to the created `(id, title, due_date)` tuples, 3 distinct ids; smoke checks order, equality and distinct ids |
| AC-001.4 | met | `tests/test_tasks_api.py::test_list_is_empty_initially` | `src/taskboard52_api/main.py:30`, `src/taskboard52_api/tasks/store.py:16` | asserts 200 and `== []` in a fresh lifespan |
| AC-001.5 | met | `tests/test_tasks_api.py::test_invalid_title_is_rejected` (9 cases: missing, 42, null, true, [], "", "   ", 201 chars), `::test_title_of_200_characters_is_accepted`, `::test_both_fields_invalid_names_both` | `src/taskboard52_api/tasks/models.py:19`, `src/taskboard52_api/tasks/models.py:24` | asserts 422, `["body","title"]` in `loc`, and following `GET /tasks` is `[]`; strict str rejects non-strings |
| AC-001.6 | met | `tests/test_tasks_api.py::test_invalid_due_date_is_rejected` ("15.01.2027", "2027-02-30", "2027-1-5", datetime string, 42, true), `::test_both_fields_invalid_names_both` | `src/taskboard52_api/tasks/models.py:31` | asserts 422, `["body","due_date"]` in `loc`, following `GET /tasks` is `[]`; all three spec examples covered |
| AC-001.7 | met | `tests/test_tasks_api.py::test_tasks_do_not_survive_restart` | `src/taskboard52_api/main.py:28` | creates a task, confirms one listed, re-enters a second `TestClient(app)` (lifespan restart) and asserts `[]` |

## Non-goals

No persistence, no single-task read/update/delete, no filtering/sorting/paging, no auth, no task limit. The store is process memory only (`store.py:16`). No template-owned layout (header, footer, navigation) touched; `/health`, `/ready`, `/ping`, `/metrics`, middleware and tracing are unchanged in `main.py`. ✔

## Deviations from the plan

- `tests/test_tasks_api.py` and `tests/test_smoke_tasks.py` are in no task's `files`: they are the acceptance tests written from the criteria before t1 (commits f792742, 24833cc); acceptable.
- `docs/specs/001-.../spec.md`, `plan.md`, `design.md` are spec artifacts, not code; acceptable.
- Task t1 is `done: true`. No `ux.md` (service, no screens).

## Contract

Matches `design.md`: `POST /tasks` 201 with `{id, title, due_date}`, `GET /tasks` 200 array oldest first, FastAPI native 422 with field in `loc`, extra fields ignored (`models.py:17`), `get_task_store` dependency on `app.state.task_store` (`router.py:17`), store with `threading.Lock` and `uuid4` ids (`store.py:17`, `store.py:20`), creation logged as `task_created` with `task_id` only (`router.py:29`). ✔

## Mutation check (report only)

14 of 16 mutants of the changed code were caught by the acceptance tests (88 %; spec 152, report only).

Survived (a test that names the criterion would fail if it checked this):
- `src/taskboard52_api/tasks/models.py:19 True → False`
- `src/taskboard52_api/tasks/models.py:19 1 → 2`

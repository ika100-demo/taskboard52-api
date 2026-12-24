# Verification — 002 Keep tasks in Postgres

**Result:** pass
**Commit:** 57de161 · **Base:** 85afccb · **Trace:** 7/7 criteria named by tests

| Criterion | Verdict | Tests | Implementation | Notes |
|---|---|---|---|---|
| AC-002.1 | met | `tests/test_tasks_postgres.py::test_tasks_survive_restart_oldest_first`, `::test_new_task_after_restart_is_listed_last` | `src/taskboard52_api/main.py:34-44`, `src/taskboard52_api/tasks/store.py:48-60`, `src/taskboard52_api/tasks/db.py:10-18` | restart = new `TestClient` block, new pool; asserts `200`, exact `(id, title, due_date)` triples in creation order (non-alphabetical titles), unique ids; order from `ORDER BY seq` (identity, no ties). `test_tasks_api.py` only carries a comment naming AC-002.1 (retired AC-001.7 test). |
| AC-002.2 | met | `tests/test_tasks_postgres.py::test_list_is_empty_when_database_has_no_task`, `::test_list_is_empty_after_restart_without_tasks` | `src/taskboard52_api/tasks/store.py:57-60` | asserts `200` and `== []` with the table present. |
| AC-002.3 | met | `tests/test_tasks_postgres.py::test_503_while_database_is_down_then_recovery`, `::test_503_does_not_store_the_task` | `src/taskboard52_api/tasks/store.py:66-78`, `src/taskboard52_api/tasks/router.py:27-31`, `src/taskboard52_api/tasks/db.py:25-35`, `src/taskboard52_api/main.py:48-51` | asserts exact body, status `503`, `< 6.0` s for GET and POST, recovery POST `201` listed after restore in the same client, nothing stored (row count 0). Timeouts: connect 2 s, statement 3 s, pool wait 3 s. |
| AC-002.4 | met | `tests/test_tasks_postgres.py::test_database_down_at_start_serves_probes_and_503`, `::test_first_request_after_late_database_creates_schema` | `src/taskboard52_api/tasks/store.py:29-46`, `:72-75`, `src/taskboard52_api/main.py:38-39` | proxy cut before start; `/health`, `/ready` `200`; GET/POST `503` exact body within 6 s; after restore first POST `201`, table exists, listed. |
| AC-002.5 | met | `tests/test_tasks_postgres.py::test_schema_exists_before_ready_and_survives_second_start` | `src/taskboard52_api/main.py:39`, `src/taskboard52_api/tasks/db.py:38-42` | asserts table absent before start, present when `/ready` is `200`, task kept across a second start. |
| AC-002.6 | met | `tests/test_tasks_postgres.py::test_create_task_with_due_date_is_listed_last`, `::test_create_task_without_due_date_is_null_and_listed_last`, `::test_title_is_stored_and_listed_as_sent`, `::test_title_of_200_code_points_with_non_bmp_is_persisted` | `src/taskboard52_api/tasks/router.py:34-39`, `src/taskboard52_api/tasks/store.py:48-55` | exact payloads from the criterion; `201`, non-empty string id, title as sent, `due_date` `"2027-01-15"` / `null`, last element of GET equals the body, stored row count checked. |
| AC-002.7 | met | `tests/test_tasks_postgres.py::test_invalid_input_is_rejected_and_not_stored` (11 cases), `::test_invalid_input_is_422_while_database_is_down` | `src/taskboard52_api/tasks/models.py:19-39` (unchanged from 001) | every listed input class covered (missing, not a string `42`/`null`, `""`, whitespace, 201 chars, `15.01.2027`, `2027-02-30`, `2027-1-5`, `42`); asserts `422`, `detail` list, `loc == ["body", field]`, empty list and 0 rows. Exact `type` not asserted for non-string cases; the criterion does not state a type, so the test is not looser than the criterion. |

## Non-goals

The spec lists no non-goals. No template-owned layout change: `/health`, `/ready`, `/ping`, `/metrics`, middleware and tracing are unchanged in `src/taskboard52_api/main.py`. ✔

## Deviations from the plan

- Files outside every task's `files`: `contract/001-persistent-tasks-in-postgres-with-a-web.json` (written by `/component:spec --from-plan`), `docs/specs/002-.../{spec,plan,design}.md`, `docs/backlog.md` (generated index), `docs/adr/001-tasks-in-postgres.md` + `docs/adr/README.md` (the ADR design.md asks for), `docs/specs/001-.../spec.md` (AC-001.4, AC-001.7 struck as superseded), `tests/test_tasks_api.py` (AC-001.7 test retired, as the plan assigns to testers), `tests/test_tasks_postgres.py` (acceptance tests). All acceptable: spec/plan workflow artefacts or tester-owned files.
- `PostgresTaskStore.add` (`src/taskboard52_api/tasks/store.py:48-55`) returns the task built from the inserted values rather than `INSERT ... RETURNING` the row; the values are identical (title as sent, the Python `uuid4`). Acceptable.
- Both tasks t1, t2 are `done: true`. No `ux.md` (service, no screens).

## Contract

Matches `design.md`: `201` Task, `422` FastAPI `detail` with `loc ["body", field]`, `503` `{"detail": "Database unavailable. Try again later."}`, `GET` oldest first; schema SQL in `src/taskboard52_api/tasks/db.py:10-18` is the one in design.md; pool settings per design (`db.py:25-35`). Contract check (`tests/test_contract.py`) runs through the `contract_send` override in `tests/conftest.py`. The 503 handler and startup log record only the error class, never the URL or title. ✔

## Unresolved test-review findings

| Test | Criterion | Finding |
|---|---|---|
| `tests/test_tasks_postgres.py::test_invalid_input_is_rejected_and_not_stored` | AC-002.7 | contract: exact `type` for non-string `title` and `due_date` `42` cases not listed in design.md, so only presence of `type` and `msg` is checked. Judged: does not affect the verdict, since AC-002.7 requires `422` and `loc` only, both asserted exactly. |

## Mutation check (report only)

1 of 20 mutants tested in 90 s (time budget of 90 s, `--budget`); the score covers the tested ones.

0 of 1 mutants of the changed code were caught by the acceptance tests (0 %; spec 152, report only).

Survived (a test that names the criterion would fail if it checked this):
- `src/taskboard52_api/main.py:36 not dropped`

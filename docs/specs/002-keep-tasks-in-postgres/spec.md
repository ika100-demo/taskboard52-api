---
spec_id: 002-keep-tasks-in-postgres
title: Keep tasks in Postgres
status: done
priority: P1
shape: service-python
parent: ika100-demo/taskboard52-gitops:001-persistent-tasks-in-postgres-with-a-web
---

# 002 — Keep tasks in Postgres

## Problem

The Task API of taskboard52 keeps tasks in the service's memory, so every restart or redeploy of the API loses all tasks, and only clients that speak HTTP/JSON can record or see them. The web UI exists but shows no tasks. This feature keeps tasks in a Postgres database, so they survive restarts, and lets people see and create tasks in the web UI, so the system is usable without an API client.

## System context

Slice of the system plan `001-persistent-tasks-in-postgres-with-a-web` in `ika100-demo/taskboard52-gitops` for `taskboard52-api` (service-python). The system criteria and the contract below are binding: every criterion of this spec implements one of them and names it: `(system AC-<NNN>.<n>)`.

### System criteria

- **AC-001.1** Given tasks were created with `POST /tasks` on the Task API, when the Task API restarts or is redeployed, then `GET /tasks` still returns every one of them, oldest first, with the same `id`, `title` and `due_date` their creation returned.
- **AC-001.2** Given the database is unreachable, when a client sends `GET /tasks` or `POST /tasks` to the Task API, then the response is `503` with a JSON body holding a `detail` message, no task is created, and once the database is reachable again the next request succeeds without restarting the API.
- **AC-001.3** Given the Task API runs with the database, when a client creates and lists tasks, then requests, responses and validation errors keep the contract of the Task API's spec 001 (create `201`, list `200` oldest first, `422` naming `title` or `due_date`). (guard)

### Contract

Provider: `taskboard52-api`. Consumer: `taskboard52-web` (server side only), at `TASK_API_URL` = `http://taskboard52-api` in every environment. JSON in and out, `Content-Type: application/json`. No authentication.

**Task** object: `{"id": string (non-empty, server-assigned UUID), "title": string (1 to 200 characters, as sent, not only whitespace), "due_date": "YYYY-MM-DD" | null}`.

`GET /tasks`
- `200`: JSON array of every Task, oldest first (creation order). `[]` when there is none. No pagination.
- `503`: `{"detail": "Database unavailable. Try again later."}` when the database is unreachable.

`POST /tasks`
- Request: `{"title": string, "due_date": "YYYY-MM-DD" | null}`; `due_date` may be omitted or `null`; other fields (including `id`) are ignored. The web UI always sends both fields, `due_date` as `null` when the date input is empty, and the title exactly as typed (not trimmed).
- `201`: the created Task.
- `422`: validation error (see Rules and Errors); nothing is stored.
- `503`: `{"detail": "Database unavailable. Try again later."}`; nothing is stored.

Probes: `/health` and `/ready` of the API stay `200` while the database is down (A4). No events.

### Rules

```yaml
rules:
  - id: title-required
    endpoint: POST /tasks
    field: title
    kind: required
    value: true
    code: missing
    provider: taskboard52-api
    consumers: [taskboard52-web]
  - id: title-min
    endpoint: POST /tasks
    field: title
    kind: min_length
    value: 1
    code: string_too_short
    provider: taskboard52-api
    consumers: [taskboard52-web]
  - id: title-max
    endpoint: POST /tasks
    field: title
    kind: max_length
    value: 200
    code: string_too_long
    provider: taskboard52-api
    consumers: [taskboard52-web]
```

Rules no tool checks:
- A `title` made only of whitespace is rejected with `422`, `loc` ending in `title`, `type` `value_error`; the web UI rejects it before sending.
- Length counts Unicode code points (Python `len`); the web UI counts the same way (`[...title].length`), not UTF-16 units.
- `due_date` must be a string `YYYY-MM-DD` naming a real calendar date, else `422` with `loc` ending in `due_date`, `type` `value_error`. The web UI's date input only yields that form or empty, so it has no own date rule; it still maps an API `422` on `due_date` to `Enter a due date as YYYY-MM-DD.`

### Errors

`service-python` provider, FastAPI's native validation body:

```yaml
errors:
  status: 422
  body: {list: detail, field: loc, rule: type, message: msg}
  unlisted: {message: "The task could not be saved. Try again later."}
  shown: {taskboard52-web: fixed}
```

The web UI shows its own fixed message at the field a `422` names: `Enter a title of 1 to 200 characters.` for `title`, `Enter a due date as YYYY-MM-DD.` for `due_date` (A5, AC-001.7). A `422` that names neither field is treated as unlisted.

Unlisted responses (anything other than `200` for `GET /tasks`, or `201`/`422` for `POST /tasks`, including the `503` above, any `5xx`, a non-JSON body, a refused connection or a timeout): on `GET /tasks` the page shows `Tasks could not be loaded. Try again later.` and still renders the create form; on `POST /tasks` it shows `The task could not be saved. Try again later.`, keeps the entered values and leaves the list unchanged. The web UI logs the status (or the network error) through `@/lib/logger`, never the request body.

### Timeouts

- `taskboard52-web` → `GET /tasks` and `POST /tasks`: 8 s total per call, no retry (a retried `POST` could create the task twice). On timeout or refused connection it behaves as for an unlisted response.
- `taskboard52-api` → Postgres: connect timeout 2 s, statement timeout 3 s; on either, or on a lost connection, the request answers `503` (well inside the web UI's 8 s). The connection pool reconnects on the next request, so no restart is needed when the database is back.
- Database down at API startup: the API starts and reports ready, answers `503` to task requests, and creates the schema on the first request that reaches the database.

### Contract rules

Copy: `contract/001-persistent-tasks-in-postgres-with-a-web.json`, from plan `001-persistent-tasks-in-postgres-with-a-web` at `ika100-demo/taskboard52-gitops@01bc62f`. The repo's contract check reads it.

| Rule | Endpoint | Field | Kind | Value | Status | Code | Role |
|---|---|---|---|---|---|---|---|
| title-max | POST /tasks | title | max_length | 200 | 422 | string_too_long | provider |
| title-min | POST /tasks | title | min_length | 1 | 422 | string_too_short | provider |
| title-required | POST /tasks | title | required | True | 422 | missing | provider |

Errors: status 422; body `detail[]` of objects with `loc`, `type`, `msg`; the message shown: the provider's message at the field; responses the contract does not list: show "The task could not be saved. Try again later.".

### Provided by the system

The gitops part of this plan wires these for this repo; rely on them, do not ask for them again:

- resource `postgres`: env `DATABASE_URL`, `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`

### Notes for this repo

Read the connection from DATABASE_URL (injected by `uses: postgres`). Store `id` (UUID string), `title`, `due_date` (date, nullable)
and a monotonically increasing sequence column for the oldest-first order. Connect timeout 2 s, statement timeout 3 s, so a 503 comes
back well inside the web UI's 8 s timeout. Tests need a real Postgres (e.g. a container in the test run); the in-memory store goes.

## Stories

<!-- As a <persona>, I want <goal>, so that <benefit>. -->

## Acceptance criteria

- **AC-002.1** Given tasks were created with `POST /tasks`, when the service restarts or a new instance starts against the same database, then `GET /tasks` returns `200` with every one of them, oldest first (creation order, ties impossible), each with the `id`, `title` and `due_date` its creation returned (system AC-001.1) (replaces AC-001.7)
- **AC-002.2** Given the database holds no task, when a client sends `GET /tasks`, then the response is `200` with an empty JSON array `[]` (system AC-001.3) (replaces AC-001.4)
- **AC-002.3** Given the database is unreachable, when a client sends `GET /tasks` or a valid `POST /tasks`, then the response is `503` with the JSON body `{"detail": "Database unavailable. Try again later."}` within 6 seconds, and once the database is reachable again a following `POST /tasks` is stored and listed by `GET /tasks` without restarting the service (system AC-001.2)
- **AC-002.4** Given the database is unreachable when the service starts, when the service has started, then `/health` and `/ready` answer `200`, task requests answer `503`, and once the database is reachable the first task request creates the schema and succeeds (system AC-001.2)
- **AC-002.5** Given the database is reachable and empty of the tasks table, when the service starts, then it creates the schema before `/ready` answers `200`, and starting again against an existing schema keeps every task (system AC-001.1)
- **AC-002.6** Given the service runs with the database, when a client sends `POST /tasks` with `{"title": "Buy milk", "due_date": "2027-01-15"}` or only `{"title": "Call Bob"}`, then the response is `201` with a non-empty string `id`, the title as sent and `due_date` `"2027-01-15"` or `null`, and the following `GET /tasks` ends with that task (system AC-001.3)
- **AC-002.7** Given the service runs with the database, when a client sends `POST /tasks` whose `title` is missing, not a string, empty, only whitespace or longer than 200 characters, or whose `due_date` is not a calendar date `YYYY-MM-DD`, then the response is `422` with the FastAPI `detail` list whose `loc` ends with `title` or `due_date`, and no task is stored (system AC-001.3)

## Non-goals

## Assumptions

<!-- Spec 149: decisions taken by default, approved with the spec. One bullet each: - **A1** <the decision> (other option: <…>; affects AC-…). A revised one is struck through (~~…~~), never deleted. -->

## Open questions

<!-- Only what may not be decided by default (spec 149): security or access, money, destroying or migrating data, or a request too ambiguous to build. Approval is refused while any is open. Strike answered ones (~~…~~) and fold the answer into the criteria. -->

<!-- Priority levels (spec 196) for the product-manager's PRIORITY line: P0 an outage, data loss, a security problem, or something that blocks all other work; P1 a normal bug or feature; the fallback when nothing signals urgency; P2 cosmetic, a convenience, or something with an easy workaround. A reason is "P<n>: <phrase>", one of: P0: outage, data loss, security problem, blocks all other work; P1: normal bug or feature; P2: cosmetic, convenience, easy workaround. -->

## Changelog

- 2026-12-24 created from the system plan, with its criteria (spec 147)
- 2026-12-24 approved
- 2026-12-24 building
- 2026-12-24 done

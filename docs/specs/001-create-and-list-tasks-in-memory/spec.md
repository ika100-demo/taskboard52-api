---
spec_id: 001-create-and-list-tasks-in-memory
title: Create and list tasks (in memory)
status: done
priority: P1
shape: service-python
---

# 001 — Create and list tasks (in memory)

## Problem

The Task API offers only health, metrics and docs today, so a client of taskboard52 cannot record or see a single task. This first feature makes the API useful: a client creates tasks with a title and an optional due date and lists them back. Tasks are kept in the service's memory to get the API in front of users quickly. Persistence comes later.

## Stories

As a client of the Task API, I want to create a task with a title and, if I want, a due date, so that I can record what has to be done.

As a client of the Task API, I want to list all tasks, so that I can see what has been recorded.

## Acceptance criteria

- **AC-001.1** Given the service is running, when a client sends `POST /tasks` with `{"title": "Buy milk", "due_date": "2027-01-15"}`, then the response is `201` with a JSON object holding a server-assigned non-empty string `id`, `title` `"Buy milk"` and `due_date` `"2027-01-15"`. (smoke)
- **AC-001.2** Given the service is running, when a client sends `POST /tasks` with only `{"title": "Call Bob"}`, then the response is `201` and the returned task has `due_date` `null`. (smoke)
- **AC-001.3** Given tasks were created, when a client sends `GET /tasks`, then the response is `200` with a JSON array holding every created task, oldest first, each with the same `id`, `title` and `due_date` its creation returned, and the ids are all different. (smoke)
- ~~**AC-001.4**~~ superseded by AC-002.2 on 2026-12-24: Given no task has been created since the service started, when a client sends `GET /tasks`, then the response is `200` with an empty JSON array `[]`.
- **AC-001.5** Given the service is running, when a client sends `POST /tasks` whose `title` is missing, not a string, empty, only whitespace, or longer than 200 characters, then the response is `422` naming the `title` field, and a following `GET /tasks` lists no new task.
- **AC-001.6** Given the service is running, when a client sends `POST /tasks` whose `due_date` is not a calendar date in `YYYY-MM-DD` form (for example `"15.01.2027"`, `"2027-02-30"` or `42`), then the response is `422` naming the `due_date` field, and a following `GET /tasks` lists no new task.
- ~~**AC-001.7**~~ superseded by AC-002.1 on 2026-12-24: Given tasks were created, when the service restarts, then `GET /tasks` returns `[]`.

## Non-goals

- Persistence across restarts, or tasks shared between several running instances of the service.
- Reading, changing, completing or deleting a single task.
- Filtering, sorting options, search or pagination of the list.
- Users, authentication or per-user task lists.
- A limit on the number of tasks kept.

## Assumptions

- **A1** Create is `POST /tasks` and list is `GET /tasks`, JSON in and out (other option: a versioned path such as `/v1/tasks`; affects AC-001.1–AC-001.7).
- **A2** `id` is a server-assigned unique string (for example a UUID); clients cannot choose it (other option: increasing integers; affects AC-001.1, AC-001.3).
- **A3** `due_date` is a calendar date `YYYY-MM-DD` without time or time zone; past dates are accepted (other option: a full ISO 8601 timestamp, or rejecting past dates; affects AC-001.1, AC-001.6).
- **A4** `title` is 1 to 200 characters, is stored as sent, and is rejected when it holds only whitespace (other option: trim it, or another length limit; affects AC-001.5).
- **A5** Validation errors use the API's standard `422` error body, naming the field (other option: `400` with a custom body; affects AC-001.5, AC-001.6).
- **A6** The list is ordered oldest first and returns all tasks in one response (other option: newest first; affects AC-001.3).
- **A7** Fields other than `title` and `due_date` in a create request are ignored (other option: reject them with `422`; affects AC-001.1, AC-001.2).
- **A8** The service runs as one instance, since tasks in memory are not shared between instances (other option: shared storage, out of scope here; affects AC-001.3).

## Open questions

## Changelog

- 2026-12-24 created
- 2026-12-24 priority P1 proposed: P1: normal bug or feature
- 2026-12-24 approved
- 2026-12-24 building
- 2026-12-24 done
- 2026-12-24 AC-001.7 superseded by AC-002.1
- 2026-12-24 AC-001.4 superseded by AC-002.2

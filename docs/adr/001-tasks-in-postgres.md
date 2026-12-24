# ADR-001: Tasks in postgres

**Status:** Proposed (2026-12-24)

## Context

Spec 002 replaces the in-memory task store with durable storage. The system provides a Postgres instance through `DATABASE_URL`. The service has one table and three queries, its endpoints are sync, it must stay up and answer `/health` and `/ready` while the database is down, and it must reconnect without a restart.

## Decision

Persist service data in Postgres with psycopg 3 and an app-managed idempotent schema; test against a real Postgres via testcontainers.

- Sync psycopg 3 with `psycopg_pool.ConnectionPool`, no ORM.
- The app creates its schema with `CREATE TABLE IF NOT EXISTS` under an advisory lock, so there is no migration tool.
- Tests run against a real Postgres (`testcontainers`, or `TEST_DATABASE_URL`), not a mock or SQLite.

## Consequences

- Easier: tasks survive restarts, and the tests exercise real SQL and real outages.
- Harder: the test job needs Docker or a `TEST_DATABASE_URL`. Schema changes beyond `IF NOT EXISTS` need a migration tool, to be introduced by a later ADR.
- A later change must keep `/health` and `/ready` independent of the database and map database failures to `503`.

# Project notes

- Tests need a real Postgres: Docker for testcontainers (`postgres:17-alpine`), or `TEST_DATABASE_URL` pointing at a Postgres in which the tests may drop the `tasks` table.

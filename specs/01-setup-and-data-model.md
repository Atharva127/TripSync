# Phase 1: setup and data model

## Goal

A fresh clone runs from the README, the full schema exists as a migration, and CI is green.

## In scope

- Python 3.13 project with pinned dependencies
- Settings read from environment variables or `.env`
- PostgreSQL 16 in Docker for development and tests
- SQLAlchemy models for all seven tables, and the first Alembic migration
- `GET /health`, which only reports that the process is up
- CI: Ruff and Pytest against a real PostgreSQL

## Out of scope

Auth, trip endpoints, Redis, the app's own Dockerfile. Each has its own phase.

## Done when

1. `alembic upgrade head` produces the same schema as the SQL in the project plan.
2. Migrations go up, down and up again.
3. Models and migrations agree (`alembic check` finds nothing to add).
4. Tests show the database itself rejects: overlapping activities, a second owner,
   a payer who is not a member, removing a member who has expenses, and two
   accounts whose emails differ only by case.
5. `GET /health` returns 200.

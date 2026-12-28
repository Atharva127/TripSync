# TripSync

A collaborative trip planning API: create a trip, invite people, plan activities
day by day, and split shared expenses.

**Status: in progress.** The database schema, first migration and CI are in place.
There are no trip endpoints yet, only `GET /health`.

## Stack

Python 3.13, FastAPI, SQLAlchemy 2.0, Alembic, PostgreSQL 16, Pytest, Ruff

## Run it locally

You need Python 3.13 and Docker. Commands are for PowerShell, from the repo folder.

```powershell
py -3.13 -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
docker compose up -d --wait
alembic upgrade head
uvicorn app.main:app --reload
```

On macOS or Linux, use `python3.13 -m venv venv`, `source venv/bin/activate` and
`cp .env.example .env` instead.

Then open http://127.0.0.1:8000/health, or http://127.0.0.1:8000/docs for the API docs.

## Test and lint

```powershell
pytest
ruff check .
ruff format --check .
```

Tests use a separate `tripsync_test` database in the same container, so they never
touch your development data.

## Change the schema

Edit the models, then generate a migration and read it before applying it:

```powershell
alembic revision --autogenerate -m "describe the change"
alembic upgrade head
```

Autogenerate does not notice changes to CHECK or EXCLUDE constraints. Write those by hand.

## Layout

- `app/` the API. Routes handle HTTP, services hold logic, models hold data.
- `alembic/` migrations
- `specs/` one short spec per task
- `docs/decisions.md` why things are the way they are

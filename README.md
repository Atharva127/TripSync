# TripSync

Plan a trip together: create it, invite people, plan activities day by day, and split
shared expenses. A FastAPI backend with a small web frontend.

**Status: in progress.** Working: accounts, trips, invitations, activities with overlap
detection, expense splitting, balances, a cached trip summary, rate limits and a basic
frontend. Not yet: deployment. Planned: a React and TypeScript frontend.

## Stack

Python 3.13, FastAPI, SQLAlchemy 2.0, Alembic, PostgreSQL 16, PyJWT, Argon2,
Redis 7, Docker, Pytest, Ruff. The frontend is plain HTML, CSS and JavaScript.

## Run it

You only need Docker:

```powershell
docker compose up --build
```

Then open http://127.0.0.1:8000 and create an account.

Invitation emails are printed in the server's terminal. To try one, open its link in a
private window and register with the invited address.

The API docs are at http://127.0.0.1:8000/docs. To call endpoints there that need you to be
signed in, log in and paste the `access_token` into **Authorize**.

Stop it with Ctrl+C. Your data stays until you run `docker compose down --volumes`.

## Develop

Run the databases in Docker and the app on your machine, so it reloads when you save.
You also need Python 3.13. Commands are for PowerShell, from the repo folder.

```powershell
py -3.13 -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.example .env
docker compose up -d --wait db redis
alembic upgrade head
uvicorn app.main:app --reload
```

If `docker compose up` ran before, free port 8000 first: `docker compose stop app`.

On macOS or Linux, use `python3.13 -m venv venv`, `source venv/bin/activate` and
`cp .env.example .env` instead.

## Test and lint

```powershell
pytest
ruff check .
ruff format --check .
```

The frontend's logic has its own tests. They need Node 22 or newer, but no packages:

```powershell
node --test tests/*.mjs
```

The Python tests need `db` and `redis` running. They use a separate `tripsync_test` database and
Redis database 1, so they never touch your development data.

## Change the schema

Edit the models, then generate a migration and read it before applying it:

```powershell
alembic revision --autogenerate -m "describe the change"
alembic upgrade head
```

Autogenerate does not notice changes to CHECK or EXCLUDE constraints. Write those by hand.

## Layout

- `app/` the API. Routes handle HTTP, services hold logic, models hold data.
- `frontend/` the web pages, served by the app
- `alembic/` migrations
- `specs/` one short spec per task
- `docs/decisions.md` why things are the way they are
- `docs/performance.md` what the cache saves, and how that was measured

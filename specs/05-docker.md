# Phase 5: Docker

## Goal

`docker compose up` starts the whole backend on a machine that has only Docker, using
the same image that production will run.

## Image

- Two stages: the first installs packages, the second receives only the result.
- Runs as a user without root rights, who cannot change the code.
- Contains the app and its migrations. No tests, test tools, `.env` or Git history.

## Compose

Start order, each step waiting for the one before:

1. `db` and `redis`, until their health checks pass
2. `migrate`, which runs `alembic upgrade head` and exits
3. `app`, only if `migrate` succeeded

For day-to-day work, start only `db` and `redis`, and run the app outside Docker with
`--reload`.

## Health endpoints

| Endpoint | Question it answers | Used for |
|---|---|---|
| `/health` | Is the process alive? | The container's health check. Restarting helps if not. |
| `/ready` | Can it do its work? | Deploys (Phase 7). 503 names what is unreachable. |

Restarting the app does not repair a database, so `/ready` must not be used as the
container's health check.

## Waits for a later phase

- **Phase 6:** using Redis. Here it is only started and checked. Measured here: a frozen
  Redis is noticed after 1 second, but a stopped one takes 3 to 7 on Docker Desktop. Its
  name no longer exists, and looking that up is slow. Check that this does not slow down
  every request once the cache uses Redis.
- **Phase 7:** `docker-compose.prod.yml`, Caddy, and pushing the image to ECR.

## Done when

1. A clean copy of the repo starts with one command and no other setup.
2. The container does not run as root, and holds no secrets or test tools.
3. `/ready` returns 503 within 10 seconds when PostgreSQL or Redis stops, and 200
   again when it returns, without restarting the app.
4. The app does not start if a migration fails.
5. CI builds the image and starts everything the same way.

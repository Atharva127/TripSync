import time

import pytest
from redis import Redis
from sqlalchemy import create_engine

# Nothing listens on this port
CLOSED = "127.0.0.1:1"


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready(client):
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"database": "ok", "redis": "ok"}


@pytest.mark.parametrize("down", ["database", "redis"])
def test_not_ready(client, monkeypatch, logs, down):
    if down == "database":
        broken = create_engine(f"postgresql+psycopg2://user:private@{CLOSED}/db")
        monkeypatch.setattr("app.api.health.engine", broken)
    else:
        broken = Redis.from_url(f"redis://{CLOSED}")
        monkeypatch.setattr("app.api.health.redis_client", broken)

    started_at = time.perf_counter()
    response = client.get("/ready")

    assert time.perf_counter() - started_at < 10
    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "NOT_READY"
    assert error["details"] == {"database": "ok", "redis": "ok"} | {down: "unreachable"}
    # The cause is in the log only
    assert CLOSED.split(":")[0] not in response.text
    assert logs()[0]["message"] == f"{down} is unreachable"
    assert "private" not in str(logs())


def test_health_does_not_need_the_database(client, monkeypatch):
    monkeypatch.setattr("app.api.health.engine", None)
    assert client.get("/health").status_code == 200

import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.database import engine
from app.main import app


def test_each_request_is_logged_once(world, logs):
    response = world.as_member.get(world.url)
    [entry] = logs()
    assert entry.pop("duration_ms") > 0
    assert entry.pop("time")
    assert entry == {
        "level": "INFO",
        "logger": "app.core.middleware",
        "message": "request",
        "request_id": response.headers["x-request-id"],
        "method": "GET",
        "route": "/trips/{trip_id}",
        "status": 200,
        "user_id": str(world.member.id),
    }


def test_requests_without_a_user_or_route(client, logs):
    client.get("/health")
    client.get("/nope")
    found = [(entry["route"], entry["status"], entry["user_id"]) for entry in logs()]
    assert found == [("/health", 200, None), (None, 404, None)]


def test_request_id_from_the_client_is_ignored(client):
    response = client.get("/health", headers={"X-Request-ID": "forged"})
    assert re.fullmatch("[0-9a-f]{32}", response.headers["x-request-id"])


def test_slow_queries_are_logged_without_values(logs):
    query = text("SELECT pg_sleep(:seconds), :value")
    with engine.connect() as connection:
        connection.execute(query, {"seconds": 0, "value": "fast"})
        connection.execute(query, {"seconds": 0.25, "value": "private"})
    [entry] = logs()
    assert entry["message"] == "slow query"
    assert entry["level"] == "WARNING"
    assert entry["duration_ms"] > 200
    assert "pg_sleep" in entry["statement"]
    assert "private" not in str(entry)


def test_database_errors_do_not_contain_values():
    with engine.connect() as connection, pytest.raises(DBAPIError) as error:
        connection.execute(text("SELECT 1 / :zero, :value"), {"zero": 0, "value": "x9"})
    assert "x9" not in str(error.value)


def test_no_secrets_in_the_logs(live, logs, capsys):
    """Sign up, sign in, refresh and join by invite, then search all log lines."""
    client = TestClient(app, base_url="https://testserver")
    account = {
        "email": "new@example.com",
        "name": "New",
        "password": "a-secret-password",
    }
    client.post("/api/v1/auth/register", json=account)
    login = client.post(
        "/api/v1/auth/login",
        json={"email": account["email"], "password": account["password"]},
    )
    access_token = login.json()["access_token"]
    refresh_token = client.cookies["refresh_token"]
    client.post("/api/v1/auth/refresh")
    live.as_owner.post(f"{live.url}/invitations", json={"email": account["email"]})
    invite_token = re.search(r"#token=(\S+)", capsys.readouterr().out)[1]
    accepted = client.post(
        "/api/v1/invitations/accept",
        json={"token": invite_token},
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert accepted.status_code == 200

    lines = logs()
    assert len(lines) == 5
    for secret in (account["password"], access_token, refresh_token, invite_token):
        assert secret not in str(lines)

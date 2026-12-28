from types import SimpleNamespace

import pytest

from app.core.redis import redis_client

LOGIN = "/api/v1/auth/login"


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    """Stand still, 20 seconds into a minute, so no test crosses into the next one."""
    clock = SimpleNamespace(now=6000.0 * 60 + 20)
    clock.time = lambda: clock.now
    monkeypatch.setattr("app.core.rate_limit.time", clock)
    return clock


def statuses(call, times: int) -> list[int]:
    return [call().status_code for _ in range(times)]


def login(client, email="asha@example.com", password="wrong-password"):
    return client.post(LOGIN, json={"email": email, "password": password})


def test_user_limit(world, clock):
    def call():
        return world.as_owner.get(world.url)

    assert statuses(call, 100) == [200] * 100
    blocked = call()
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"
    assert blocked.headers["retry-after"] == "40"

    # Somebody else is not affected
    assert world.as_member.get(world.url).status_code == 200

    clock.now += 40
    assert call().status_code == 200


def test_login_limit(client, clock):
    assert statuses(lambda: login(client), 5) == [401] * 5
    assert login(client).status_code == 429
    # Same account, other letters
    assert login(client, "ASHA@example.com").status_code == 429
    assert login(client, "ravi@example.com").status_code == 401

    clock.now += 40
    assert login(client).status_code == 401


def test_correct_password_does_not_help_once_blocked(client):
    account = {"email": "asha@example.com", "name": "A", "password": "right-password"}
    client.post("/api/v1/auth/register", json=account)
    statuses(lambda: login(client), 5)
    assert login(client, password="right-password").status_code == 429


@pytest.mark.parametrize("path", ["register", "login", "refresh"])
def test_ip_limit_for_public_endpoints(client, path):
    def call():
        return client.post(f"/api/v1/auth/{path}", json={})

    assert 429 not in statuses(call, 100)
    assert call().status_code == 429


def test_health_checks_are_not_limited(client):
    assert set(statuses(lambda: client.get("/health"), 150)) == {200}


def test_counters_expire(world):
    world.as_owner.get(world.url)
    [key] = redis_client.keys("rate:*")
    assert 0 < redis_client.ttl(key) <= 60


def test_no_limits_without_redis(client, redis_down):
    assert statuses(lambda: login(client), 10) == [401] * 10

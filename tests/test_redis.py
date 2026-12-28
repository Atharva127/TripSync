"""What use_redis does when Redis fails, without needing a real outage."""

from types import SimpleNamespace

import pytest
from redis import ConnectionError

from app.core import redis
from app.core.redis import PAUSE_SECONDS, RedisUnavailable, use_redis


@pytest.fixture
def clock(monkeypatch):
    clock = SimpleNamespace(now=1000.0)
    clock.monotonic = lambda: clock.now
    monkeypatch.setattr(redis, "time", clock)
    return clock


class FakeOperation:
    """Fails while down is True, and counts how often it was really tried."""

    def __init__(self):
        self.down, self.tries = True, 0

    def __call__(self, client):
        self.tries += 1
        if self.down:
            raise ConnectionError
        return "answer"


def test_after_a_failure_redis_is_left_alone_for_a_while(clock, logs):
    operation = FakeOperation()
    for _ in range(50):
        with pytest.raises(RedisUnavailable):
            use_redis(operation)
    assert operation.tries == 1
    assert [line["message"] for line in logs()] == ["redis is unavailable"]


def test_one_call_tries_again_while_others_still_skip(clock):
    operation = FakeOperation()
    with pytest.raises(RedisUnavailable):
        use_redis(operation)
    clock.now += PAUSE_SECONDS

    def slow_operation(client):
        # Another request arrives while this one is still waiting for Redis
        with pytest.raises(RedisUnavailable):
            use_redis(operation)
        return "answer"

    assert use_redis(slow_operation) == "answer"
    assert operation.tries == 1


def test_everything_is_normal_after_redis_returns(clock):
    operation = FakeOperation()
    with pytest.raises(RedisUnavailable):
        use_redis(operation)
    clock.now += PAUSE_SECONDS
    operation.down = False
    assert [use_redis(operation) for _ in range(3)] == ["answer"] * 3

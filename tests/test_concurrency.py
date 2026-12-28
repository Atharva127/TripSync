"""Races between real transactions on separate connections.

A race that depends on lucky timing proves little. So most tests here hold a lock in
one transaction, wait until PostgreSQL reports that the request is blocked by it, and
only then let go.
"""

import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, text, update

from app.api.deps import lock_trip
from app.core.security import create_token
from app.database import SessionLocal, engine
from app.main import app
from app.models import Trip
from app.services.invites import hash_token
from tests.factories import (
    client_for,
    make_activity,
    make_expense,
    make_invitation,
    make_split,
)


@pytest.fixture
def background():
    with ThreadPoolExecutor(1) as pool:
        yield lambda call, *args, **kwargs: pool.submit(call, *args, **kwargs)


def wait_until_a_request_is_blocked() -> None:
    query = text(
        "SELECT count(*) FROM pg_stat_activity"
        " WHERE datname = current_database() AND wait_event_type = 'Lock'"
    )
    with engine.connect() as connection:
        connection.execution_options(isolation_level="AUTOCOMMIT")
        for _ in range(500):
            if connection.scalar(query):
                return
            time.sleep(0.01)
    raise AssertionError("no request was blocked")


def activity_body(start: int, end: int) -> dict:
    return {
        "title": "Rival",
        "starts_at": f"2027-01-01T{start}:00:00Z",
        "ends_at": f"2027-01-01T{end}:00:00Z",
    }


def test_overlap_that_passes_the_first_check(live, background):
    with SessionLocal() as other:
        # Skips the lock, as a script might. Not committed yet, so the request's own
        # check cannot see it.
        first = make_activity(other, live.trip, live.owner, 10, 12)
        first_id = str(first.id)
        request = background(
            live.as_member.post, f"{live.url}/activities", json=activity_body(11, 13)
        )
        wait_until_a_request_is_blocked()
        other.commit()

    response = request.result()
    assert response.status_code == 409
    assert response.json()["error"]["details"] == {"conflicts": [first_id]}


def test_activity_changes_in_one_trip_take_turns(live, background):
    with SessionLocal() as other:
        lock_trip(other, live.trip.id)
        request = background(
            live.as_member.post, f"{live.url}/activities", json=activity_body(10, 12)
        )
        wait_until_a_request_is_blocked()
        # Other work on the trip carries on, or this insert would hang
        make_expense(other, live.trip, live.owner)
        with SessionLocal() as third:
            make_expense(third, live.trip, live.owner)
        other.commit()

    assert request.result().status_code == 201


def test_edit_that_passes_the_version_check(live, background):
    with SessionLocal() as other:
        other.execute(
            update(Trip).where(Trip.id == live.trip.id).values(name="First", version=2)
        )
        # Loads version 1, which matches, then has to wait to save
        request = background(
            live.as_owner.patch, live.url, json={"version": 1, "name": "Second"}
        )
        wait_until_a_request_is_blocked()
        other.commit()

    response = request.result()
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "VERSION_CONFLICT"
    assert live.as_owner.get(live.url).json()["name"] == "First"


def test_expense_added_while_the_trip_is_deleted(live, background):
    with SessionLocal() as other:
        make_split(other, make_expense(other, live.trip, live.owner), live.owner)
        request = background(live.as_owner.delete, live.url)
        wait_until_a_request_is_blocked()
        other.commit()

    assert request.result().status_code == 204


def test_activity_added_while_the_trip_is_deleted(live, background):
    with SessionLocal() as other:
        other.execute(delete(Trip).where(Trip.id == live.trip.id))
        # Still sees the trip and passes require_member, then waits for the lock
        request = background(
            live.as_member.post, f"{live.url}/activities", json=activity_body(10, 12)
        )
        wait_until_a_request_is_blocked()
        other.commit()

    assert request.result().status_code == 404


def at_the_same_moment(calls: list) -> list[int]:
    barrier = Barrier(len(calls))

    def run(call) -> int:
        barrier.wait()
        return call().status_code

    with ThreadPoolExecutor(len(calls)) as pool:
        return sorted(pool.map(run, calls))


def test_many_overlapping_inserts_leave_one_winner(live):
    calls = [
        lambda: client_for(live.member).post(
            f"{live.url}/activities", json=activity_body(10, 12)
        )
    ] * 10
    assert at_the_same_moment(calls) == [201] + [409] * 9


def test_two_updates_leave_one_winner(live):
    calls = [
        lambda: client_for(live.owner).patch(
            live.url, json={"version": 1, "name": "Mine"}
        )
    ] * 2
    assert at_the_same_moment(calls) == [200, 409]


@pytest.mark.parametrize("action", ["create", "resend", "accept"])
def test_invitation_changes_wait_for_a_trip_being_deleted(live, background, action):
    with SessionLocal() as db:
        invitation = make_invitation(db, live.trip, live.owner)
        invitation.token_hash = hash_token("known")
        db.commit()
        invites = f"{live.url}/invitations"
        path, body = {
            "create": (invites, {"email": "new@example.com"}),
            "resend": (f"{invites}/{invitation.id}/resend", None),
            "accept": ("/api/v1/invitations/accept", {"token": "known"}),
        }[action]
        db.commit()

        db.execute(delete(Trip).where(Trip.id == live.trip.id))
        request = background(live.as_owner.post, path, json=body)
        wait_until_a_request_is_blocked()
        db.commit()

    assert request.result().status_code == 404


def test_inviting_the_same_person_twice_at_once(live):
    calls = [
        lambda: client_for(live.owner).post(
            f"{live.url}/invitations", json={"email": "new@example.com"}
        )
    ] * 5
    assert at_the_same_moment(calls) == [201] + [409] * 4


def test_accepting_twice_at_once(live):
    with SessionLocal() as db:
        invitation = make_invitation(db, live.trip, live.owner)
        invitation.token_hash = hash_token("known")
        invitation.email = live.outsider.email
        db.commit()
    calls = [
        lambda: client_for(live.outsider).post(
            "/api/v1/invitations/accept", json={"token": "known"}
        )
    ] * 5
    assert at_the_same_moment(calls) == [200] + [409] * 4


def test_refresh_token_used_twice_at_once(live):
    cookie = {"Cookie": f"refresh_token={create_token(live.owner.id, 'refresh')}"}
    calls = [lambda: TestClient(app).post("/api/v1/auth/refresh", headers=cookie)] * 10
    assert at_the_same_moment(calls) == [200] + [401] * 9


def test_rate_limit_counts_simultaneous_requests(live, monkeypatch):
    monkeypatch.setattr("app.core.rate_limit.time", SimpleNamespace(time=lambda: 0))
    monkeypatch.setattr("app.api.deps.REQUESTS_PER_WINDOW", 4)
    calls = [lambda: client_for(live.owner).get(live.url)] * 10
    assert at_the_same_moment(calls) == [200] * 4 + [429] * 6

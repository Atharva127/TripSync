import pytest

from app.core.redis import redis_client
from app.database import SessionLocal
from app.services import summary as summary_service
from app.services.invites import hash_token
from app.services.summary import build_summary, cache_key
from tests.factories import (
    make_activity,
    make_expense,
    make_invitation,
    make_split,
)


def test_summary_groups_by_day_in_the_trip_timezone(db, world):
    """The trip is in India, 5:30 ahead of UTC, so its day starts at 18:30 UTC."""
    make_activity(db, world.trip, world.owner, 19, 20).title = "Night"
    make_activity(db, world.trip, world.owner, 10, 12).title = "Day"
    make_activity(db, world.trip, world.owner, 14, 15).title = "Later"
    for payer in (world.owner, world.member):
        make_split(db, make_expense(db, world.trip, payer), world.owner)
    db.flush()

    summary = world.as_member.get(f"{world.url}/summary").json()

    days = {
        day["date"]: [activity["title"] for activity in day["activities"]]
        for day in summary["days"]
    }
    assert days == {"2027-01-01": ["Day", "Later"], "2027-01-02": ["Night"]}
    assert summary["total_cents"] == 20000
    assert summary["balances"] == world.as_member.get(f"{world.url}/balances").json()


def test_empty_trip(world):
    summary = world.as_owner.get(f"{world.url}/summary").json()
    assert (summary["days"], summary["total_cents"]) == ([], 0)
    assert len(summary["balances"]) == 2


def test_second_read_comes_from_the_cache(world):
    url = f"{world.url}/summary"
    first, second = world.as_owner.get(url), world.as_member.get(url)
    assert (first.headers["x-cache"], second.headers["x-cache"]) == ("miss", "hit")
    assert first.content == second.content
    assert 0 < redis_client.ttl(cache_key(world.trip.id)) <= 60


def test_outsider_cannot_read_a_cached_summary(world):
    world.as_owner.get(f"{world.url}/summary")
    assert world.as_outsider.get(f"{world.url}/summary").status_code == 404


def test_works_without_redis(world, redis_down):
    url = f"{world.url}/summary"
    for _ in range(2):
        response = world.as_owner.get(url)
        assert response.status_code == 200
        assert response.headers["x-cache"] == "miss"
    # A change is saved too, although the cache cannot be cleared
    response = world.as_owner.patch(world.url, json={"version": 1, "name": "New"})
    assert response.status_code == 200


ACTIVITY = {
    "title": "Walk",
    "starts_at": "2027-01-03T08:00:00Z",
    "ends_at": "2027-01-03T09:00:00Z",
}


def expense_body(user) -> dict:
    return {
        "description": "Taxi",
        "amount_cents": 500,
        "paid_by": str(user.id),
        "spent_on": "2027-01-02",
        "split_type": "equal",
        "splits": [{"user_id": str(user.id)}],
    }


CHANGES = {
    "edit trip": lambda w, a, e: w.as_owner.patch(
        w.url, json={"version": 1, "timezone": "America/New_York"}
    ),
    "remove member": lambda w, a, e: w.as_owner.delete(
        f"{w.url}/members/{w.member.id}"
    ),
    "join": lambda w, a, e: w.as_outsider.post(
        "/api/v1/invitations/accept", json={"token": "known"}
    ),
    "add activity": lambda w, a, e: w.as_owner.post(
        f"{w.url}/activities", json=ACTIVITY
    ),
    "edit activity": lambda w, a, e: w.as_owner.patch(
        f"{w.url}/activities/{a}", json={"version": 1, "title": "Other"}
    ),
    "delete activity": lambda w, a, e: w.as_owner.delete(f"{w.url}/activities/{a}"),
    "add expense": lambda w, a, e: w.as_owner.post(
        f"{w.url}/expenses", json=expense_body(w.owner)
    ),
    "edit expense": lambda w, a, e: w.as_owner.patch(
        f"{w.url}/expenses/{e}",
        json={
            "version": 1,
            "amount_cents": 500,
            "split_type": "equal",
            "splits": [{"user_id": str(w.owner.id)}],
        },
    ),
    "delete expense": lambda w, a, e: w.as_owner.delete(f"{w.url}/expenses/{e}"),
}


@pytest.mark.parametrize("change", CHANGES)
def test_every_change_clears_the_cache_after_its_commit(live, change, monkeypatch):
    with SessionLocal() as db:
        # 19:00 UTC is already the next day in India, but not in New York
        activity = make_activity(db, live.trip, live.owner, 19, 20).id
        expense = make_expense(db, live.trip, live.owner)
        make_split(db, expense, live.owner)
        expense = expense.id
        invitation = make_invitation(db, live.trip, live.owner)
        invitation.token_hash = hash_token("known")
        invitation.email = live.outsider.email
        db.commit()

    def in_database():
        with SessionLocal() as db:
            return build_summary(db, live.trip.id)

    before = in_database()
    url = f"{live.url}/summary"
    assert live.as_owner.get(url).headers["x-cache"] == "miss"
    assert live.as_owner.get(url).headers["x-cache"] == "hit"

    # What another request would read, and cache again, at the moment of clearing
    seen_when_clearing = []
    real_use_redis = summary_service.use_redis

    def spy(operation):
        seen_when_clearing.append(in_database())
        return real_use_redis(operation)

    monkeypatch.setattr(summary_service, "use_redis", spy)
    response = CHANGES[change](live, activity, expense)
    monkeypatch.undo()

    assert response.is_success, response.text
    after = in_database()
    assert after != before
    assert seen_when_clearing == [after]
    fresh = live.as_owner.get(url)
    assert fresh.headers["x-cache"] == "miss"
    assert fresh.json() == after.model_dump(mode="json")


def test_deleting_a_trip_clears_the_cache(world):
    world.as_owner.get(f"{world.url}/summary")
    world.as_owner.delete(world.url)
    assert not redis_client.exists(cache_key(world.trip.id))


def test_failed_change_keeps_the_cache(world):
    world.as_owner.get(f"{world.url}/summary")
    world.as_owner.patch(world.url, json={"version": 9, "name": "Stale"})
    assert world.as_owner.get(f"{world.url}/summary").headers["x-cache"] == "hit"

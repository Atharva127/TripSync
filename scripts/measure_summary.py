"""Measure GET /trips/{id}/summary with and without its cache.

Run it inside the app container, as described in docs/performance.md. It adds two
trips, measures, and removes them again.
"""

import statistics
import time
from datetime import UTC, date, datetime, timedelta
from http.client import HTTPConnection
from uuid import UUID, uuid4

from sqlalchemy import delete

from app.core.redis import redis_client
from app.core.security import create_token
from app.database import SessionLocal
from app.models import Activity, Expense, ExpenseSplit, Trip, TripMember, User
from app.services.splits import allocate
from app.services.summary import cache_key

REQUESTS = 1000
SIZES = {
    "typical": {"members": 4, "activities": 15, "expenses": 25},
    "large": {"members": 10, "activities": 100, "expenses": 500},
}


def create_trip(
    members: int, activities: int, expenses: int
) -> tuple[UUID, list[UUID]]:
    """Every expense is split equally between all members."""
    start = datetime(2027, 1, 1, tzinfo=UTC)
    with SessionLocal() as db:
        users = [
            User(email=f"{uuid4()}@example.com", name="Measure", password_hash="x")
            for _ in range(members)
        ]
        trip = Trip(
            name="Measure",
            start_date=date(2027, 1, 1),
            end_date=date(2027, 1, 14),
            timezone="Asia/Kolkata",
            currency="INR",
        )
        db.add_all([trip, *users])
        db.flush()
        for number, user in enumerate(users):
            role = "owner" if number == 0 else "member"
            db.add(TripMember(trip_id=trip.id, user_id=user.id, role=role))
        db.flush()
        for number in range(activities):
            begins = start + timedelta(hours=3 * number)
            db.add(
                Activity(
                    trip_id=trip.id,
                    title="Activity",
                    location="Somewhere",
                    starts_at=begins,
                    ends_at=begins + timedelta(hours=2),
                    created_by=users[0].id,
                )
            )
        for number in range(expenses):
            amount = 1000 + number
            db.add(
                Expense(
                    trip_id=trip.id,
                    paid_by=users[number % members].id,
                    description="Expense",
                    amount_cents=amount,
                    split_type="equal",
                    spent_on=date(2027, 1, 1),
                    splits=[
                        ExpenseSplit(user_id=user.id, share_cents=share)
                        for user, share in zip(
                            users, allocate(amount, [1] * members), strict=True
                        )
                    ],
                )
            )
        db.commit()
        return trip.id, [user.id for user in users]


def delete_trip(trip_id: UUID, user_ids: list[UUID]) -> None:
    with SessionLocal() as db:
        db.execute(delete(Expense).where(Expense.trip_id == trip_id))
        db.execute(delete(Trip).where(Trip.id == trip_id))
        db.execute(delete(User).where(User.id.in_(user_ids)))
        db.commit()
    redis_client.delete(cache_key(trip_id))


def measure(connection: HTTPConnection, trip_id: UUID, user_id: UUID, cached: bool):
    """Time REQUESTS requests, one after another, in milliseconds."""
    headers = {"Authorization": f"Bearer {create_token(user_id, 'access')}"}
    expected = "hit" if cached else "miss"
    times = []
    for number in range(REQUESTS + 20):
        if number % 50 == 0:  # stay under the rate limit, which would stop us at 100
            for key in redis_client.scan_iter(f"rate:user:{user_id}:*"):
                redis_client.delete(key)
        if not cached:
            redis_client.delete(cache_key(trip_id))

        started_at = time.perf_counter()
        connection.request("GET", f"/api/v1/trips/{trip_id}/summary", headers=headers)
        response = connection.getresponse()
        size = len(response.read())
        elapsed = (time.perf_counter() - started_at) * 1000

        assert response.status == 200, response.status
        if number >= 20:  # the first ones warm up connections
            # The entry can expire while measuring, which gives one miss per minute
            if response.headers["X-Cache"] == expected:
                times.append(elapsed)
    return times, size


def main() -> None:
    connection = HTTPConnection("127.0.0.1", 8000)
    print("trip     cache  median ms  p95 ms  requests  bytes")
    for name, counts in SIZES.items():
        trip_id, user_ids = create_trip(**counts)
        try:
            for cached in (False, True):
                times, size = measure(connection, trip_id, user_ids[0], cached)
                median = statistics.median(times)
                p95 = statistics.quantiles(times, n=20)[-1]
                label = "on" if cached else "off"
                print(
                    f"{name:8} {label:5} {median:9.1f} {p95:7.1f}"
                    f" {len(times):9} {size:6}"
                )
        finally:
            delete_trip(trip_id, user_ids)


if __name__ == "__main__":
    main()

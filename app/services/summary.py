from datetime import date
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.redis import RedisUnavailable, use_redis
from app.models import Activity, Trip
from app.schemas.activity import ActivityOut
from app.schemas.expense import BalanceOut
from app.schemas.summary import DayOut, SummaryOut
from app.services.balances import trip_balances

CACHE_SECONDS = 60


def cache_key(trip_id: UUID) -> str:
    return f"trip:{trip_id}:summary"


def get_summary_json(db: Session, trip_id: UUID) -> tuple[bytes, bool]:
    """Return the summary as JSON, and whether it came from the cache.

    The caller must check membership first. The cache does not know who is asking.
    """
    key = cache_key(trip_id)
    try:
        cached = use_redis(lambda redis: redis.get(key))
    except RedisUnavailable:
        cached = None
    if cached is not None:
        return cached, True

    summary = build_summary(db, trip_id).model_dump_json().encode()
    try:
        # A change that commits while we build this can be overwritten here by our
        # older result. The expiry limits how long that lasts.
        use_redis(lambda redis: redis.set(key, summary, ex=CACHE_SECONDS))
    except RedisUnavailable:
        pass
    return summary, False


def clear_summary(trip_id: UUID) -> None:
    """Call after commit. Before it, a reader could put the old data straight back."""
    try:
        use_redis(lambda redis: redis.delete(cache_key(trip_id)))
    except RedisUnavailable:
        pass  # the change is saved, and the old summary expires by itself


def build_summary(db: Session, trip_id: UUID) -> SummaryOut:
    zone = ZoneInfo(db.get_one(Trip, trip_id).timezone)
    activities = db.scalars(
        select(Activity)
        .where(Activity.trip_id == trip_id)
        .order_by(Activity.starts_at, Activity.id)
    )
    by_day: dict[date, list[ActivityOut]] = {}
    for activity in activities:
        day = activity.starts_at.astimezone(zone).date()
        by_day.setdefault(day, []).append(ActivityOut.model_validate(activity))
    balances = trip_balances(db, trip_id)
    return SummaryOut(
        days=[DayOut(date=day, activities=by_day[day]) for day in sorted(by_day)],
        # Every payer is a member, so this is every expense
        total_cents=sum(balance.paid_cents for balance in balances),
        balances=[BalanceOut.model_validate(balance) for balance in balances],
    )

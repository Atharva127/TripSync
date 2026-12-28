from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Expense, ExpenseSplit, TripMember, User


@dataclass
class Balance:
    user_id: UUID
    name: str
    paid_cents: int
    share_cents: int

    @property
    def balance_cents(self) -> int:
        """Positive: the others owe this person. Negative: this person owes."""
        return self.paid_cents - self.share_cents


def trip_balances(db: Session, trip_id: UUID) -> list[Balance]:
    # Two separate sums. Joining both tables to members at once would count a
    # payment once for every split that person has.
    paid = (
        select(Expense.paid_by, func.sum(Expense.amount_cents).label("cents"))
        .where(Expense.trip_id == trip_id)
        .group_by(Expense.paid_by)
        .subquery()
    )
    shared = (
        select(ExpenseSplit.user_id, func.sum(ExpenseSplit.share_cents).label("cents"))
        .where(ExpenseSplit.trip_id == trip_id)
        .group_by(ExpenseSplit.user_id)
        .subquery()
    )
    # Outer joins keep members who have not paid or shared anything yet
    rows = db.execute(
        select(
            TripMember.user_id,
            User.name,
            func.coalesce(paid.c.cents, 0),
            func.coalesce(shared.c.cents, 0),
        )
        .join(User)
        .outerjoin(paid, paid.c.paid_by == TripMember.user_id)
        .outerjoin(shared, shared.c.user_id == TripMember.user_id)
        .where(TripMember.trip_id == trip_id)
        .order_by(TripMember.joined_at, TripMember.user_id)
    )
    # sum() of bigint comes back as Decimal
    return [
        Balance(user_id, name, int(paid_cents), int(share_cents))
        for user_id, name, paid_cents, share_cents in rows
    ]

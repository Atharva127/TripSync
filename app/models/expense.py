from datetime import date, datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Expense(Base):
    __tablename__ = "expenses"
    __table_args__ = (
        CheckConstraint("amount_cents > 0", name="expenses_amount_cents_check"),
        CheckConstraint(
            "split_type IN ('equal', 'exact', 'percent')",
            name="expenses_split_type_check",
        ),
        # Lets expense_splits reference (id, trip_id) together
        UniqueConstraint("id", "trip_id"),
        # The payer must be a member of this trip
        ForeignKeyConstraint(
            ["trip_id", "paid_by"], ["trip_members.trip_id", "trip_members.user_id"]
        ),
        Index("ix_expenses_trip_date", "trip_id", "spent_on"),
    )

    id: Mapped[UUID] = mapped_column(
        primary_key=True, server_default=text("gen_random_uuid()")
    )
    trip_id: Mapped[UUID] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"))
    paid_by: Mapped[UUID]
    description: Mapped[str] = mapped_column(Text)
    # Integer cents, because floats cannot represent most cent values exactly
    amount_cents: Mapped[int] = mapped_column(BigInteger)
    split_type: Mapped[str] = mapped_column(Text)
    spent_on: Mapped[date]
    version: Mapped[int] = mapped_column(server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    splits: Mapped[list["ExpenseSplit"]] = relationship(
        cascade="all, delete-orphan", order_by="ExpenseSplit.user_id"
    )

    __mapper_args__ = {"version_id_col": version}  # explained in trip.py


class ExpenseSplit(Base):
    __tablename__ = "expense_splits"
    __table_args__ = (
        CheckConstraint("share_cents >= 0", name="expense_splits_share_cents_check"),
        # trip_id is repeated here so both rules below can be checked by the
        # database: the split belongs to an expense of this trip...
        ForeignKeyConstraint(
            ["expense_id", "trip_id"],
            ["expenses.id", "expenses.trip_id"],
            ondelete="CASCADE",
        ),
        # ...and the person sharing the cost is a member of the same trip
        ForeignKeyConstraint(
            ["trip_id", "user_id"], ["trip_members.trip_id", "trip_members.user_id"]
        ),
    )

    expense_id: Mapped[UUID] = mapped_column(primary_key=True)
    trip_id: Mapped[UUID]
    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    share_cents: Mapped[int] = mapped_column(BigInteger)

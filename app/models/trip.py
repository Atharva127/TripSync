from datetime import date, datetime
from uuid import UUID

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Trip(Base):
    __tablename__ = "trips"
    __table_args__ = (CheckConstraint("end_date >= start_date", name="ck_trip_dates"),)

    id: Mapped[UUID] = mapped_column(
        primary_key=True, server_default=text("gen_random_uuid()")
    )
    name: Mapped[str] = mapped_column(Text)
    destination: Mapped[str | None] = mapped_column(Text)
    start_date: Mapped[date]
    end_date: Mapped[date]
    timezone: Mapped[str] = mapped_column(Text)
    currency: Mapped[str] = mapped_column(CHAR(3))
    version: Mapped[int] = mapped_column(server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Adds "AND version = <loaded version>" to every UPDATE and raises the version.
    # If someone else saved first, no row matches and we get StaleDataError.
    __mapper_args__ = {"version_id_col": version}


class TripMember(Base):
    __tablename__ = "trip_members"
    __table_args__ = (
        CheckConstraint("role IN ('owner', 'member')", name="trip_members_role_check"),
        # Partial unique index: at most one row per trip may have role 'owner'
        Index(
            "uq_one_owner",
            "trip_id",
            unique=True,
            postgresql_where=text("role = 'owner'"),
        ),
        Index("ix_members_user", "user_id"),
    )

    trip_id: Mapped[UUID] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    role: Mapped[str] = mapped_column(Text)
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

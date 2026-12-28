"""Importing this package registers every table on Base.metadata for Alembic."""

from app.models.activity import Activity
from app.models.expense import Expense, ExpenseSplit
from app.models.invitation import Invitation
from app.models.trip import Trip, TripMember
from app.models.user import User

__all__ = [
    "Activity",
    "Expense",
    "ExpenseSplit",
    "Invitation",
    "Trip",
    "TripMember",
    "User",
]

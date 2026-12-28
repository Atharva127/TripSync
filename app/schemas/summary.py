from datetime import date

from pydantic import BaseModel

from app.schemas.activity import ActivityOut
from app.schemas.expense import BalanceOut


class DayOut(BaseModel):
    date: date
    activities: list[ActivityOut]


class SummaryOut(BaseModel):
    days: list[DayOut]
    total_cents: int
    balances: list[BalanceOut]

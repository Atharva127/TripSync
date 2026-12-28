from datetime import date, datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from app.schemas.common import Cents, Day, ShortText

SplitType = Literal["equal", "exact", "percent"]


class SplitIn(BaseModel):
    user_id: UUID
    # Cents for "exact", basis points (2550 = 25.5%) for "percent",
    # left out for "equal"
    value: Cents | None = None


def check_no_repeats(splits: list[SplitIn]) -> list[SplitIn]:
    if len({split.user_id for split in splits}) != len(splits):
        raise ValueError("each person can appear only once")
    return splits


Splits = Annotated[
    list[SplitIn],
    Field(min_length=1, max_length=100),
    AfterValidator(check_no_repeats),
]
Amount = Annotated[Cents, Field(gt=0)]


class ExpenseCreate(BaseModel):
    description: ShortText
    amount_cents: Amount
    paid_by: UUID
    spent_on: Day
    split_type: SplitType
    splits: Splits


class ExpenseUpdate(BaseModel):
    """Works like TripUpdate, plus one rule for changing the split."""

    model_config = ConfigDict(extra="forbid")

    version: int
    description: ShortText = None
    paid_by: UUID = None
    spent_on: Day = None
    amount_cents: Amount = None
    split_type: SplitType = None
    splits: Splits = None

    @model_validator(mode="after")
    def check_split_is_complete(self) -> Self:
        # Only final shares are stored, so they cannot be recalculated from
        # one of these alone
        sent = self.model_fields_set & {"amount_cents", "split_type", "splits"}
        if len(sent) not in (0, 3):
            raise ValueError("send amount_cents, split_type and splits together")
        return self


class SplitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID
    share_cents: int


class ExpenseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    description: str
    amount_cents: int
    paid_by: UUID
    spent_on: date
    split_type: SplitType
    splits: list[SplitOut]
    version: int
    created_at: datetime


class BalanceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID
    name: str
    paid_cents: int
    share_cents: int
    balance_cents: int

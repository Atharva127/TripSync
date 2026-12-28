from datetime import date, datetime
from typing import Annotated
from uuid import UUID
from zoneinfo import available_timezones

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.schemas.common import Day, ShortText

TIMEZONES = available_timezones()


def check_timezone(name: str) -> str:
    if name not in TIMEZONES:
        raise ValueError("must be a timezone name such as Asia/Kolkata")
    return name


Timezone = Annotated[str, AfterValidator(check_timezone)]


class TripCreate(BaseModel):
    name: ShortText
    destination: ShortText | None = None
    start_date: Day
    end_date: Day
    timezone: Timezone
    currency: str = Field(pattern=r"^[A-Z]{3}$")


class TripUpdate(BaseModel):
    """Send version plus only the fields to change.

    Defaults are not validated, so "= None" makes a field optional to send while
    an explicit null is still refused.
    """

    model_config = ConfigDict(extra="forbid")

    version: int
    name: ShortText = None
    destination: ShortText | None = None
    start_date: Day = None
    end_date: Day = None
    timezone: Timezone = None


class TripOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    destination: str | None
    start_date: date
    end_date: date
    timezone: str
    currency: str
    version: int
    created_at: datetime


class MemberOut(BaseModel):
    user_id: UUID
    name: str
    email: str
    role: str
    joined_at: datetime

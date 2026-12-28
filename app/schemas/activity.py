from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.schemas.common import Moment, ShortText


class ActivityCreate(BaseModel):
    title: ShortText
    location: ShortText | None = None
    starts_at: Moment
    ends_at: Moment
    allow_overlap: bool = False


class ActivityUpdate(BaseModel):
    """Works like TripUpdate."""

    model_config = ConfigDict(extra="forbid")

    version: int
    title: ShortText = None
    location: ShortText | None = None
    starts_at: Moment = None
    ends_at: Moment = None
    allow_overlap: bool = None


class ActivityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    location: str | None
    starts_at: datetime
    ends_at: datetime
    allow_overlap: bool
    created_by: UUID
    version: int

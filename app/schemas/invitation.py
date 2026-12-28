from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class InvitationCreate(BaseModel):
    email: EmailStr


class InvitationOut(BaseModel):
    """Never includes the token: only the invited person should get the link."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    expires_at: datetime


class InvitationAccept(BaseModel):
    token: str = Field(max_length=100)

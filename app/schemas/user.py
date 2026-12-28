from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.schemas.common import ShortText


class UserCreate(BaseModel):
    email: EmailStr
    name: ShortText
    # The upper limit stops huge passwords from tying up the server in hashing
    password: str = Field(min_length=8, max_length=128)


class UserOut(BaseModel):
    """What clients may see. password_hash is left out on purpose."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    name: str
    created_at: datetime


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class AccessTokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"

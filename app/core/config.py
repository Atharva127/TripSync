from typing import Literal, Self

from pydantic import EmailStr, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App settings. Real environment variables win over values in .env."""

    # hide_input: a startup error would otherwise print the secrets it was given
    model_config = SettingsConfigDict(env_file=".env", hide_input_in_errors=True)

    # No defaults: the app should fail at startup if one of these is missing
    database_url: str
    redis_url: str
    # HS256 needs a key of at least 32 bytes
    jwt_secret: str = Field(min_length=32)
    # Where the frontend is served. Invite links start with it.
    app_url: str

    # "console" prints emails, including working invite links. Development only.
    email_backend: Literal["console", "smtp"]
    email_from: EmailStr | None = None
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None

    @model_validator(mode="after")
    def check_smtp_is_complete(self) -> Self:
        needed = ("email_from", "smtp_host", "smtp_username", "smtp_password")
        missing = [name for name in needed if not getattr(self, name)]
        if self.email_backend == "smtp" and missing:
            raise ValueError(f"EMAIL_BACKEND=smtp also needs {', '.join(missing)}")
        return self


settings = Settings()

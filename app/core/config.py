from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App settings. Real environment variables win over values in .env."""

    model_config = SettingsConfigDict(env_file=".env")

    # No defaults: the app should fail at startup if one of these is missing
    database_url: str
    # HS256 needs a key of at least 32 bytes
    jwt_secret: str = Field(min_length=32)


settings = Settings()

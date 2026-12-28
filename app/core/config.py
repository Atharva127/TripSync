from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App settings. Real environment variables win over values in .env."""

    model_config = SettingsConfigDict(env_file=".env")

    # No default: the app should fail at startup if this is missing
    database_url: str


settings = Settings()

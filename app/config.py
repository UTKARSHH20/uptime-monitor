"""Settings, read from the environment and from a local .env file."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Local default matches docker-compose.yml. On Neon, set DATABASE_URL instead.
    database_url: str = "postgresql://uptime:uptime@localhost:5432/uptime"

    # TODO(night 10): require this as a header on the write endpoints before the
    # API is public. Empty means "no secret configured yet".
    api_secret: str = ""


settings = Settings()

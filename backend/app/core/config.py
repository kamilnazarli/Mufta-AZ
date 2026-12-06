"""Application settings, read from environment variables (and backend/.env locally)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "local"
    # Required. Example: postgresql+psycopg://user:password@localhost:5432/mufta
    database_url: str
    # Seconds to wait for a new database connection before failing.
    database_connect_timeout: int = 5


@lru_cache
def get_settings() -> Settings:
    return Settings()  # values come from the environment

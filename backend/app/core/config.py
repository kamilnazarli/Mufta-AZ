"""Application settings, read from environment variables (and backend/.env locally)."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: Literal["local", "ci", "staging", "production"] = "local"
    # Required. Example: postgresql+psycopg://user:password@localhost:5432/mufta
    database_url: str
    # Seconds to wait for a new database connection before failing.
    database_connect_timeout: int = 5
    # Browser origins allowed to send state-changing requests (CSRF defence).
    # Same-origin requests are always allowed. JSON list in the environment,
    # e.g. ALLOWED_ORIGINS='["https://mufta.az"]'.
    allowed_origins: list[str] = ["http://localhost:5173"]
    # Whether fictional demo garages are listed. Unset: shown in local and CI,
    # hidden in staging and production.
    show_demo_data: bool | None = None

    @property
    def demo_data_visible(self) -> bool:
        if self.show_demo_data is not None:
            return self.show_demo_data
        return self.environment in ("local", "ci")

    @property
    def cookies_secure(self) -> bool:
        """Cookies are HTTPS-only everywhere except plain-HTTP local and CI runs."""
        return self.environment not in ("local", "ci")


@lru_cache
def get_settings() -> Settings:
    return Settings()  # values come from the environment

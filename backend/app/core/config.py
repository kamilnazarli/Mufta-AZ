"""Application settings, read from environment variables (and backend/.env locally)."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PLAIN_SCHEMES = ("postgres", "postgresql")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)

    environment: Literal["local", "ci", "staging", "production"] = "local"
    # Required. Example: postgresql+psycopg://user:password@localhost:5432/mufta
    database_url: str
    # Header holding the visitor's address when a proxy sets it, e.g.
    # CF-Connecting-IP on Render. Only set it where visitors cannot send their
    # own value past the proxy: the per-IP rate limits trust it.
    client_ip_header: str | None = None
    # Seconds to wait for a new database connection before failing.
    database_connect_timeout: int = 5
    # Browser origins allowed to send state-changing requests (CSRF defence).
    # Same-origin requests are always allowed. JSON list in the environment,
    # e.g. ALLOWED_ORIGINS='["https://mufta.az"]'.
    allowed_origins: list[str] = ["http://localhost:5173"]
    # Whether fictional demo garages are listed. Unset: shown in local and CI,
    # hidden in staging and production.
    show_demo_data: bool | None = None
    # Most garages one repair request can be sent to (owner decision
    # 2026-12-13: 5 for everyone until premium accounts exist).
    max_request_recipients: int = Field(default=5, ge=1, le=20)
    # Days after the garage marks a repair done before it completes on its
    # own, if the customer neither confirms nor disputes (owner decision 2026-12-13).
    auto_confirm_days: int = Field(default=3, ge=1, le=30)

    # Photo storage (D-20): private S3-compatible bucket, SeaweedFS locally and in CI.
    # Unset endpoint: AWS S3 itself. The public endpoint is the address the
    # browser uses for the short-lived download links, when it differs from the
    # one the API uses (e.g. http://seaweedfs:8333 inside docker-compose).
    s3_endpoint_url: str | None = None
    s3_public_endpoint_url: str | None = None
    s3_bucket: str = "mufta-media"
    s3_region: str = "us-east-1"
    s3_access_key_id: str | None = None
    s3_secret_access_key: SecretStr | None = None
    # Upload limits (DESIGN.md §9, proposed until the owner reviews the feature).
    max_upload_bytes: int = Field(default=10 * 1024 * 1024, ge=1024)
    # Per repair request, progress update, extra-work proposal and garage.
    max_photos_per_request: int = Field(default=10, ge=1, le=50)

    # --- Email (password reset and email verification) ---
    # "console" prints emails to the log (local and CI only); "smtp" sends them.
    # Gmail SMTP is for testing only; the production provider is open (D-4).
    email_backend: Literal["console", "smtp"] = "console"
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_timeout_seconds: int = Field(default=10, ge=1, le=60)
    email_from: str = ""
    # Where the web client runs; links in emails point here.
    frontend_base_url: str = "http://localhost:5173"

    # --- Help assistant (DESIGN.md §13) ---
    # Without a key the chat says the assistant is unavailable; nothing else changes.
    openai_api_key: SecretStr | None = None
    assistant_model: str = "gpt-6-luna"
    assistant_embedding_model: str = "text-embedding-3-large"
    assistant_timeout_seconds: int = Field(default=15, ge=1, le=60)

    @field_validator("database_url")
    @classmethod
    def _use_psycopg(cls, url: str) -> str:
        """Hosting providers hand out postgres(ql):// addresses; SQLAlchemy needs the driver."""
        scheme, separator, rest = url.partition("://")
        return f"postgresql+psycopg{separator}{rest}" if scheme in PLAIN_SCHEMES else url

    @property
    def demo_data_visible(self) -> bool:
        if self.show_demo_data is not None:
            return self.show_demo_data
        return self.environment in ("local", "ci")

    @property
    def console_email_allowed(self) -> bool:
        """Console emails contain live links, so they are refused outside local and CI."""
        return self.environment in ("local", "ci")

    @property
    def cookies_secure(self) -> bool:
        """Cookies are HTTPS-only everywhere except plain-HTTP local and CI runs."""
        return self.environment not in ("local", "ci")


@lru_cache
def get_settings() -> Settings:
    return Settings()  # values come from the environment

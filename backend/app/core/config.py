"""
Application configuration management.

Centralizes every environment-driven setting behind a single, typed
`Settings` object (via `pydantic-settings`) instead of scattering
`os.environ.get(...)` calls across the codebase. Benefits:

- One source of truth: every module reads config through `get_settings()`.
- Type safety: wrong types (e.g. a non-boolean `DEBUG`) fail fast at startup
  instead of causing subtle bugs deep in the code.
- Environment portability: local dev reads from a `.env` file; Railway (or
  any other host) supplies the same variable names as real environment
  variables — no code change needed between environments.
- Testability: `get_settings()` is `lru_cache`d per-process, but tests can
  still override it by constructing `Settings(...)` directly or monkeypatching
  environment variables before the first call.
"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings, populated from environment variables / .env."""

    # --- App metadata ---
    APP_NAME: str = "TrackIt Licensing Backend"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: str = "development"  # development | staging | production
    DEBUG: bool = False

    # --- API ---
    API_V1_PREFIX: str = "/api/v1"

    # --- CORS ---
    # Comma-separated list of allowed origins, or "*" to allow any origin.
    ALLOWED_ORIGINS: str = "*"

    # --- Database ---
    # Defaults to a local SQLite file so the project runs with zero external
    # setup. Railway injects a Postgres DATABASE_URL automatically when a
    # Postgres plugin is attached to the service.
    DATABASE_URL: str = "sqlite:///./trackit_dev.db"

    # --- Logging ---
    LOG_LEVEL: str = "INFO"

    # --- Security placeholder ---
    # Not used yet. Reserved for a future session/JWT scheme -- distinct from
    # ADMIN_API_KEY below, which is the mechanism actually in use today.
    SECRET_KEY: str = "change-me-in-production"

    # --- Admin API authentication ---
    # A single static key, checked via `Authorization: Bearer <key>` by
    # `app.core.security.require_admin_auth` on every admin-only route (see
    # that module for exactly which routes). Empty by default -- fails
    # closed: an unconfigured key rejects every admin request rather than
    # silently leaving the API open. Deliberately separate from SECRET_KEY
    # above, which is reserved for a different, still-undesigned future use
    # (session/JWT signing) -- conflating the two would be confusing later.
    ADMIN_API_KEY: str = ""

    # --- License signing (M9 Phase 3) ---
    # The production Ed25519 private signing key, base64url-encoded (32-byte
    # seed, no padding) -- the same encoding `core/licensing.py`'s public key
    # already uses. Empty by default -- fails closed: server-side license
    # signing is unavailable until this is set. Supplied only via the real
    # deployment environment, never committed -- see
    # `app.core.license_signature._load_signing_key`.
    LICENSE_SIGNING_PRIVATE_KEY_B64: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    @property
    def allowed_origins_list(self) -> list[str]:
        """`ALLOWED_ORIGINS` parsed into the list shape CORSMiddleware expects."""
        if self.ALLOWED_ORIGINS.strip() == "*":
            return ["*"]
        return [origin.strip() for origin in self.ALLOWED_ORIGINS.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide `Settings` instance, constructed once and cached."""
    return Settings()

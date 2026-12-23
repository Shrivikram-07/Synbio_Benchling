import os
import ssl
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from pydantic import BaseModel

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB_PATH = os.path.join(BACKEND_DIR, "syndatax.db").replace("\\", "/")
_DEV_JWT_PLACEHOLDER = "dev-only-syndatax-change-in-production-secret-key"


def _normalize_database_url(raw_url: str) -> str:
    """Normalize standard PostgreSQL URLs (Neon, Render, Railway) to SQLAlchemy asyncpg driver.

    Also strips libpq-only query parameters (sslmode, channel_binding) that asyncpg rejects;
    use get_database_connect_args() to pass the equivalent SSL configuration to asyncpg.
    """
    url = (raw_url or "").strip()
    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://"):]

    if url.startswith("postgresql+asyncpg://"):
        parts = urlsplit(url)
        if parts.query:
            filtered = [
                (k, v)
                for k, v in parse_qsl(parts.query, keep_blank_values=True)
                if k.lower() not in ("sslmode", "channel_binding")
            ]
            url = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(filtered), parts.fragment))
    return url


def get_database_connect_args(raw_url: str | None = None) -> dict:
    """Return SQLAlchemy/driver connect_args matching the configured database URL."""
    raw = (raw_url if raw_url is not None else os.getenv("DATABASE_URL", "")).strip()
    if raw.startswith("sqlite") or (not raw and settings.DATABASE_URL.startswith("sqlite")):
        return {"check_same_thread": False}
    if raw.startswith(("postgres://", "postgresql://", "postgresql+asyncpg://")):
        parts = urlsplit(raw)
        params = {k.lower(): v.lower() for k, v in parse_qsl(parts.query, keep_blank_values=True)}
        sslmode = params.get("sslmode", "")
        if sslmode in ("require", "verify-ca", "verify-full", "prefer") or "neon.tech" in parts.netloc.lower():
            if sslmode == "verify-full":
                return {"ssl": ssl.create_default_context()}
            # asyncpg accepts ssl="require" for TLS-encrypted managed Postgres (e.g. Neon)
            return {"ssl": "require"}
    return {}


class Settings(BaseModel):
    PROJECT_NAME: str = "SynDatax Research Platform"
    VERSION: str = "2.5.0"
    API_PREFIX: str = "/api"
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development").strip().lower()
    DATABASE_URL: str = _normalize_database_url(
        os.getenv("DATABASE_URL", f"sqlite+aiosqlite:///{DEFAULT_DB_PATH}")
    )
    # Auto-create tables on startup only for SQLite dev convenience; production PostgreSQL uses Alembic.
    AUTO_CREATE_SCHEMA: bool = os.getenv(
        "AUTO_CREATE_SCHEMA",
        "true" if os.getenv("DATABASE_URL", "").startswith("sqlite") or "DATABASE_URL" not in os.environ else "false",
    ).lower() in ("1", "true", "yes")
    DEFAULT_ACTOR_ID: str = os.getenv("DEFAULT_ACTOR_ID", "researcher_default")
    CORS_ORIGINS: list[str] = [
        o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()
    ]
    # Authentication & Security Configuration
    JWT_SECRET: str = os.getenv("JWT_SECRET", _DEV_JWT_PLACEHOLDER)
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES", "720"))
    ALLOW_SELF_REGISTER_DEFAULT_PROJECT: bool = os.getenv(
        "ALLOW_SELF_REGISTER_DEFAULT_PROJECT",
        "true" if os.getenv("ENVIRONMENT", "development").strip().lower() == "development" else "false",
    ).lower() in ("1", "true", "yes")
    # ELN Attachment Storage
    ELN_UPLOAD_DIR: str = os.getenv("ELN_UPLOAD_DIR", os.path.join(BACKEND_DIR, "uploads", "eln"))
    ELN_MAX_UPLOAD_BYTES: int = int(os.getenv("ELN_MAX_UPLOAD_BYTES", str(10 * 1024 * 1024)))
    # Optional Grounded AI LLM Provider (server-side secrets only)
    AI_PROVIDER: str = os.getenv("AI_PROVIDER", "none").strip().lower()  # "none" | "openai_compatible"
    AI_API_KEY: str = os.getenv("AI_API_KEY", os.getenv("OPENAI_API_KEY", ""))
    AI_BASE_URL: str = os.getenv("AI_BASE_URL", os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"))
    AI_MODEL: str = os.getenv("AI_MODEL", "gpt-4o-mini")

    def validate_security_config(self) -> None:
        """Fail fast if running in production with an insecure/default JWT secret."""
        is_prod = self.ENVIRONMENT in ("production", "prod", "staging")
        is_non_sqlite = not self.DATABASE_URL.startswith("sqlite")
        if is_prod or is_non_sqlite:
            if not self.JWT_SECRET or self.JWT_SECRET == _DEV_JWT_PLACEHOLDER or len(self.JWT_SECRET) < 32:
                raise RuntimeError(
                    "Insecure JWT_SECRET configuration: production/non-SQLite deployments require "
                    "a strong non-default JWT_SECRET environment variable of at least 32 characters."
                )


settings = Settings()

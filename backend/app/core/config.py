from pathlib import Path
from urllib.parse import urlsplit

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


def normalize_database_url(database_url: str) -> str:
    url = make_url(database_url)
    if url.drivername in {"postgres", "postgresql"}:
        url = url.set(drivername="postgresql+psycopg")
    elif url.drivername != "postgresql+psycopg":
        raise ValueError("DATABASE_URL must use PostgreSQL with Psycopg 3")
    return url.render_as_string(hide_password=False)

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parents[3] / ".env", extra="ignore")
    database_url: str = "postgresql+psycopg://jaseemquraishi@localhost:5432/stock_bridge_db"
    jwt_secret: str = "development-only-change-me"
    jwt_algorithm: str = "HS256"
    recaptcha_secret: str = ""
    access_token_minutes: int = 30
    cors_origins: str = "http://localhost:5173"
    environment: str = "development"
    log_level: str = "INFO"
    storage_dir: str = "./storage"
    storage_backend: str = "local"
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    supabase_storage_bucket: str = "stockbridge-documents"

    @field_validator("database_url", mode="before")
    @classmethod
    def use_psycopg3(cls, value: str) -> str:
        return normalize_database_url(value)

    @model_validator(mode="after")
    def validate_production_secrets(self):
        if self.environment == "production":
            if self.jwt_secret == "development-only-change-me" or len(self.jwt_secret) < 32:
                raise ValueError("JWT_SECRET must be a production secret of at least 32 characters")
            if not self.recaptcha_secret:
                raise ValueError("RECAPTCHA_SECRET is required in production")
            if self.storage_backend != "supabase":
                raise ValueError("STORAGE_BACKEND must be supabase in production")
            if not self.supabase_url or not self.supabase_service_role_key:
                raise ValueError("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required in production")
            database_host = (make_url(self.database_url).host or "").lower()
            if not database_host or database_host in {"localhost", "127.0.0.1", "::1", "db"} or database_host.endswith(".localhost"):
                raise ValueError("DATABASE_URL must point to a production PostgreSQL host")
            origins = [origin.strip().rstrip("/").lower() for origin in self.cors_origins.split(",") if origin.strip()]
            if not origins or any(
                parsed.scheme != "https"
                or not parsed.hostname
                or "*" in parsed.hostname
                or parsed.path not in ("", "/")
                or parsed.query
                or parsed.fragment
                or parsed.username
                or parsed.password
                for parsed in (urlsplit(origin) for origin in origins)
            ):
                raise ValueError("CORS_ORIGINS must contain exact HTTPS frontend origins in production")
        return self

settings = Settings()


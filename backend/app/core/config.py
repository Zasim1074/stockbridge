from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parents[2] / ".env", extra="ignore")
    database_url: str = "postgresql+psycopg://jaseemquraishi@localhost:5432/stock_bridge_db"
    jwt_secret: str = "development-only-change-me"
    jwt_algorithm: str = "HS256"
    recaptcha_secret: str = ""
    access_token_minutes: int = 30
    cors_origins: str = "http://localhost:5173"
    environment: str = "development"
    log_level: str = "INFO"
    storage_dir: str = "./storage"

    @model_validator(mode="after")
    def validate_production_secrets(self):
        if self.environment == "production":
            if self.jwt_secret == "development-only-change-me" or len(self.jwt_secret) < 32:
                raise ValueError("JWT_SECRET must be a production secret of at least 32 characters")
            if not self.recaptcha_secret:
                raise ValueError("RECAPTCHA_SECRET is required in production")
        return self

settings = Settings()


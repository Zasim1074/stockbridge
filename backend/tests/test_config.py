import pytest
from alembic.config import Config
from pydantic import ValidationError
from sqlalchemy.engine import make_url

from app.core.config import Settings, normalize_database_url


@pytest.mark.parametrize(
    "database_url",
    [
        "postgresql://user:p%40ss@db.example:5432/stockbridge",
        "postgres://user:p%40ss@db.example:5432/stockbridge",
    ],
)
def test_normalize_database_url_uses_psycopg3(database_url):
    normalized = normalize_database_url(database_url)

    assert normalized == "postgresql+psycopg://user:p%40ss@db.example:5432/stockbridge"


def test_normalize_database_url_preserves_psycopg3_url():
    database_url = "postgresql+psycopg://user@db.example:5432/stockbridge"

    assert normalize_database_url(database_url) == database_url


def test_normalize_database_url_rejects_psycopg2():
    with pytest.raises(ValueError, match="Psycopg 3"):
        normalize_database_url("postgresql+psycopg2://user@db.example:5432/stockbridge")


def test_alembic_config_uses_psycopg3_and_preserves_encoded_password():
    database_url = normalize_database_url(
        "postgresql://user:p%40ss@db.example:5432/stockbridge"
    )
    config = Config()
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    configured_url = make_url(config.get_main_option("sqlalchemy.url"))

    assert configured_url.drivername == "postgresql+psycopg"
    assert configured_url.password == "p@ss"


def _development_settings(**overrides) -> Settings:
    values = {
        "environment": "development",
        "database_url": "postgresql://postgres.project:password@aws-0-region.pooler.supabase.com:5432/postgres?sslmode=require",
        "supabase_url": "https://project.supabase.co",
        "supabase_service_role_key": "test-service-role-key",
    }
    return Settings(**(values | overrides))


def test_all_environments_require_supabase_postgresql_and_storage():
    with pytest.raises(ValidationError, match="Supabase PostgreSQL"):
        _development_settings(
            database_url="postgresql://user:password@localhost/stockbridge?sslmode=require",
        )

    with pytest.raises(ValidationError, match="STORAGE_BACKEND"):
        _development_settings(storage_backend="local")


def test_supabase_database_url_requires_tls():
    with pytest.raises(ValidationError, match="require TLS"):
        _development_settings(
            database_url="postgresql://postgres.project:password@aws-0-region.pooler.supabase.com:5432/postgres",
        )

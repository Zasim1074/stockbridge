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


@pytest.mark.parametrize("database_name", ["postgres\n", "postgres%0A", "postgres%0D%0A", "postgres%20"])
def test_normalize_database_url_removes_database_name_whitespace(database_name):
    value = f"postgresql://user:p%40ss@db.example:5432/{database_name}?sslmode=require"
    url = make_url(normalize_database_url(value))
    assert url.database == "postgres"
    assert url.password == "p@ss"
    assert url.query["sslmode"] == "require"


def test_normalize_database_url_removes_outer_whitespace():
    value = "  postgresql://user@db.example:5432/postgres?sslmode=require\r\n"
    assert make_url(normalize_database_url(value)).query["sslmode"] == "require"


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


def test_development_allows_local_postgresql_but_requires_supabase_storage():
    settings = _development_settings(
        database_url="postgresql://user:password@localhost/stockbridge",
    )
    assert make_url(settings.database_url).host == "localhost"
    with pytest.raises(ValidationError, match="STORAGE_BACKEND"):
        _development_settings(storage_backend="local")


def test_supabase_database_url_requires_tls():
    with pytest.raises(ValidationError, match="require TLS"):
        _development_settings(
            database_url="postgresql://postgres.project:password@aws-0-region.pooler.supabase.com:5432/postgres",
        )


def test_local_postgresql_is_rejected_outside_development():
    with pytest.raises(ValidationError, match="local PostgreSQL in development"):
        _development_settings(
            environment="production",
            database_url="postgresql://user:password@localhost/stockbridge",
        )


def test_development_rejects_nonlocal_non_supabase_database_hosts():
    with pytest.raises(ValidationError, match="local PostgreSQL in development"):
        _development_settings(
            database_url="postgresql://user:password@db.example/stockbridge?sslmode=require",
        )

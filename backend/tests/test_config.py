import pytest
from alembic.config import Config
from sqlalchemy.engine import make_url

from app.core.config import normalize_database_url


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

import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.core.config import normalize_database_url
from app.db import session as db_module
import app.seed as seed_module
from app.db.base import Base
from app.main import app


@pytest.fixture(autouse=True)
def stub_recaptcha(monkeypatch):
    monkeypatch.setattr("app.api.auth.verify_recaptcha", lambda *_args: None)


@pytest.fixture(scope="session")
def integration_engine():
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL integration tests.")

    database_url = normalize_database_url(database_url)
    database_name = make_url(database_url).database or ""
    if not database_name.endswith("_test"):
        pytest.fail("TEST_DATABASE_URL must target a dedicated database ending in '_test'.")

    engine = create_engine(database_url, pool_pre_ping=True)
    with engine.begin() as connection:
        Base.metadata.drop_all(connection)
        Base.metadata.create_all(connection)
    yield engine
    with engine.begin() as connection:
        Base.metadata.drop_all(connection)
    engine.dispose()


@pytest.fixture
def test_session_factory(integration_engine, monkeypatch) -> Iterator[sessionmaker]:
    connection = integration_engine.connect()
    transaction = connection.begin()
    factory = sessionmaker(
        bind=connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    monkeypatch.setattr(db_module, "SessionLocal", factory)
    monkeypatch.setattr(seed_module, "SessionLocal", factory)
    yield factory
    transaction.rollback()
    connection.close()


@pytest.fixture
def api_client(test_session_factory) -> Iterator[TestClient]:
    with TestClient(app) as client:
        yield client

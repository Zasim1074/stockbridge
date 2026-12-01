from contextlib import contextmanager

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import OperationalError

from app import main


class FakeConnection:
    def execute(self, _statement):
        return None


class FakeMigrationContext:
    def get_current_heads(self):
        return ["0008_support_tickets"]


class FakeScriptDirectory:
    def get_heads(self):
        return ["0008_support_tickets"]


class FakeEngine:
    @contextmanager
    def connect(self):
        yield FakeConnection()


def _mock_migration_heads(monkeypatch, current_heads):
    class MigrationContextStub:
        @staticmethod
        def configure(_connection):
            return type("Context", (), {"get_current_heads": lambda self: current_heads})()

    class ScriptDirectoryStub:
        @staticmethod
        def from_config(_config):
            return FakeScriptDirectory()

    monkeypatch.setattr(main, "MigrationContext", MigrationContextStub)
    monkeypatch.setattr(main, "ScriptDirectory", ScriptDirectoryStub)


def test_health_reports_database_and_migration_readiness(monkeypatch):
    monkeypatch.setattr(main, "engine", FakeEngine())
    _mock_migration_heads(monkeypatch, ["0008_support_tickets"])

    assert main.health() == {
        "status": "ok",
        "service": "stockbridge-api",
        "database": "connected",
        "migrations": "current",
    }


def test_health_fails_when_database_cannot_be_reached(monkeypatch):
    class UnavailableEngine:
        @contextmanager
        def connect(self):
            raise OperationalError("SELECT 1", {}, Exception("connection refused"))
            yield

    monkeypatch.setattr(main, "engine", UnavailableEngine())

    with pytest.raises(HTTPException) as error:
        main.health()

    assert error.value.status_code == 503
    assert error.value.detail == "Database is unavailable"


def test_health_fails_when_migrations_are_pending(monkeypatch):
    monkeypatch.setattr(main, "engine", FakeEngine())
    _mock_migration_heads(monkeypatch, [])

    with pytest.raises(HTTPException) as error:
        main.health()

    assert error.value.status_code == 503
    assert error.value.detail == "Database migrations are not current"

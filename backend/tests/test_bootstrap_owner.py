from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlalchemy import select

from app import models as m
from app.bootstrap_owner import create_initial_owner


def test_bootstrap_creates_owner_and_audit_event(monkeypatch):
    db = Mock()
    db.scalar.side_effect = [None, None, None]
    monkeypatch.setattr("app.bootstrap_owner.hash_password", lambda _password: "hashed")

    organization, owner = create_initial_owner(
        db,
        organization_name=" Example Distributor ",
        owner_email="OWNER@example.com",
        owner_full_name=" First Owner ",
        owner_password="A-long-development-password",
    )

    assert organization.name == "Example Distributor"
    assert owner.organization_id == organization.id
    assert owner.email == "owner@example.com"
    assert owner.full_name == "First Owner"
    assert owner.password_hash == "hashed"
    assert owner.role == m.Role.OWNER
    assert any(
        isinstance(entry, m.AuditLog) and entry.action == "owner.bootstrap"
        for (entry,), _kwargs in db.add.call_args_list
    )
    db.execute.assert_called_once()


def test_bootstrap_refuses_an_existing_owner_without_creating_records(monkeypatch):
    db = Mock()
    db.scalar.return_value = uuid4()
    monkeypatch.setattr("app.bootstrap_owner.hash_password", lambda _password: "hashed")

    with pytest.raises(RuntimeError, match="An owner already exists"):
        create_initial_owner(
            db,
            organization_name="Example Distributor",
            owner_email="owner@example.com",
            owner_full_name="First Owner",
            owner_password="A-long-development-password",
        )

    db.add_all.assert_not_called()
    db.commit.assert_not_called()


def test_bootstrap_rejects_short_password_before_database_access():
    db = Mock()

    with pytest.raises(ValueError, match="12 to 128 characters"):
        create_initial_owner(
            db,
            organization_name="Example Distributor",
            owner_email="owner@example.com",
            owner_full_name="First Owner",
            owner_password="short",
        )

    db.execute.assert_not_called()


def test_bootstrap_persists_owner_and_organization(test_session_factory):
    with test_session_factory() as db:
        organization, owner = create_initial_owner(
            db,
            organization_name="Bootstrap Integration",
            owner_email="bootstrap@example.com",
            owner_full_name="Bootstrap Owner",
            owner_password="A-long-integration-password",
        )
        db.commit()

        assert db.scalar(select(m.User).where(m.User.id == owner.id)).role == m.Role.OWNER
        assert db.scalar(
            select(m.Organization.id).where(m.Organization.id == organization.id)
        ) == organization.id
        assert db.scalar(
            select(m.AuditLog.action).where(
                m.AuditLog.organization_id == organization.id,
                m.AuditLog.action == "owner.bootstrap",
            )
        ) == "owner.bootstrap"

from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app import models as m
from app.api.organization import update_organization
from app.schemas.organization import OrganizationUpdate


def test_organization_update_validates_gstin_and_iana_timezone():
    settings = OrganizationUpdate(
        name=" Example Distributor ",
        gstin="27aaaaa0000a1z5",
        timezone="Asia/Kolkata",
    )

    assert settings.name == "Example Distributor"
    assert settings.gstin == "27AAAAA0000A1Z5"
    assert settings.timezone == "Asia/Kolkata"

    with pytest.raises(ValidationError):
        OrganizationUpdate(name="Example", gstin="not-a-gstin", timezone="UTC")
    with pytest.raises(ValidationError):
        OrganizationUpdate(name="Example", timezone="Mars/Olympus")


def test_owner_can_update_organization_and_audit_settings():
    organization_id = uuid4()
    owner_id = uuid4()
    organization = m.Organization(id=organization_id, name="Old Name", timezone="UTC")
    owner = SimpleNamespace(id=owner_id, organization_id=organization_id)
    db = Mock()
    db.scalar.side_effect = [organization, None]
    request = OrganizationUpdate(
        name="New Name",
        gstin="27AAAAA0000A1Z5",
        timezone="Asia/Kolkata",
    )

    result = update_organization(request, db, owner)

    assert result is organization
    assert organization.name == "New Name"
    assert organization.gstin == "27AAAAA0000A1Z5"
    assert organization.timezone == "Asia/Kolkata"
    db.commit.assert_called_once()
    db.add.assert_called_once()
    assert db.add.call_args.args[0].action == "organization.update"


def test_organization_name_collision_is_rejected_without_commit():
    organization_id = uuid4()
    organization = m.Organization(id=organization_id, name="Current", timezone="UTC")
    owner = SimpleNamespace(id=uuid4(), organization_id=organization_id)
    db = Mock()
    db.scalar.side_effect = [organization, uuid4()]

    with pytest.raises(HTTPException) as error:
        update_organization(
            OrganizationUpdate(name="Taken", timezone="UTC"),
            db,
            owner,
        )

    assert error.value.status_code == 409
    db.commit.assert_not_called()
    assert organization.name == "Current"

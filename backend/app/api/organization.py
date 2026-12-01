from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models as m, schemas as s, services as svc
from app.core.dependencies import allow
from app.db.session import get_db

router = APIRouter(prefix="/api/v1/organization", tags=["organization"])


@router.get("", response_model=s.OrganizationOut)
def get_organization(
    db: Session = Depends(get_db),
    user: m.User = Depends(allow(m.Role.OWNER)),
):
    organization = db.get(m.Organization, user.organization_id)
    if not organization:
        raise HTTPException(404, "Organization not found")
    return organization


@router.put("", response_model=s.OrganizationOut)
def update_organization(
    data: s.OrganizationUpdate,
    db: Session = Depends(get_db),
    user: m.User = Depends(allow(m.Role.OWNER)),
):
    organization = db.scalar(
        select(m.Organization)
        .where(m.Organization.id == user.organization_id)
        .with_for_update()
    )
    if not organization:
        raise HTTPException(404, "Organization not found")
    duplicate = db.scalar(
        select(m.Organization.id).where(
            m.Organization.name == data.name,
            m.Organization.id != organization.id,
        )
    )
    if duplicate:
        raise HTTPException(409, "An organization with this name already exists")

    organization.name = data.name
    organization.gstin = data.gstin
    organization.timezone = data.timezone
    svc.audit(
        db,
        user,
        "organization.update",
        organization,
        {"name": data.name, "gstin": data.gstin, "timezone": data.timezone},
    )
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    return organization

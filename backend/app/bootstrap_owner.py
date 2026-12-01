import sys
from getpass import getpass
from uuid import uuid4

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app import models as m
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.services.common import audit

_BOOTSTRAP_LOCK_ID = 741281945337723281


def create_initial_owner(
    db: Session,
    *,
    organization_name: str,
    owner_email: str,
    owner_full_name: str,
    owner_password: str,
) -> tuple[m.Organization, m.User]:
    name = organization_name.strip()
    full_name = owner_full_name.strip()
    email = owner_email.strip().lower()
    if not 2 <= len(name) <= 160:
        raise ValueError("Organization name must contain 2 to 160 characters.")
    if not 2 <= len(full_name) <= 120:
        raise ValueError("Owner name must contain 2 to 120 characters.")
    if not 12 <= len(owner_password) <= 128:
        raise ValueError("Owner password must contain 12 to 128 characters.")
    try:
        email = str(TypeAdapter(EmailStr).validate_python(email)).lower()
    except ValidationError as exc:
        raise ValueError("Owner email must be valid.") from exc

    db.execute(
        text("SELECT pg_advisory_xact_lock(:lock_id)"),
        {"lock_id": _BOOTSTRAP_LOCK_ID},
    )
    existing_owner = db.scalar(
        select(m.User.id).where(m.User.role == m.Role.OWNER).limit(1)
    )
    if existing_owner:
        raise RuntimeError("An owner already exists; use owner-managed user provisioning.")
    if db.scalar(select(m.User.id).where(m.User.email == email).limit(1)):
        raise RuntimeError("An account already uses the requested owner email.")
    if db.scalar(
        select(m.Organization.id).where(m.Organization.name == name).limit(1)
    ):
        raise RuntimeError("An organization with the requested name already exists.")

    organization = m.Organization(id=uuid4(), name=name)
    owner = m.User(
        id=uuid4(),
        organization_id=organization.id,
        email=email,
        full_name=full_name,
        password_hash=hash_password(owner_password),
        role=m.Role.OWNER,
    )
    db.add_all([organization, owner])
    db.flush()
    audit(db, owner, "owner.bootstrap", owner, {"organization": name})
    db.flush()
    return organization, owner


def main() -> None:
    if not sys.stdin.isatty():
        raise RuntimeError("Run owner provisioning from an interactive terminal.")
    organization_name = input("Organization name: ")
    owner_full_name = input("Owner full name: ")
    owner_email = input("Owner email: ")
    owner_password = getpass("Owner password (12-128 characters): ")
    password_confirmation = getpass("Confirm owner password: ")
    if owner_password != password_confirmation:
        raise ValueError("The password entries do not match.")

    with SessionLocal.begin() as db:
        organization, owner = create_initial_owner(
            db,
            organization_name=organization_name,
            owner_email=owner_email,
            owner_full_name=owner_full_name,
            owner_password=owner_password,
        )
    print(f"Created initial owner {owner.email} for {organization.name}.")


if __name__ == "__main__":
    main()

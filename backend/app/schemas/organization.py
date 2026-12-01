import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.schemas.base import ORM


class OrganizationUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    gstin: str | None = Field(default=None, max_length=15)
    timezone: str = Field(min_length=1, max_length=50)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 2:
            raise ValueError("Organization name must contain at least 2 characters.")
        return normalized

    @field_validator("gstin", mode="before")
    @classmethod
    def normalize_gstin(cls, value: object) -> str | None:
        if value is None:
            return None
        normalized = str(value).strip().upper()
        return normalized or None

    @field_validator("gstin")
    @classmethod
    def validate_gstin(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(
            r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]",
            value,
        ):
            raise ValueError("GSTIN must be a valid 15-character GST registration number.")
        return value

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Timezone is required.")
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Timezone must be a recognized IANA timezone.") from exc
        return value


class OrganizationOut(ORM):
    id: UUID
    name: str
    gstin: str | None
    timezone: str

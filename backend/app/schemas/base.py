from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator
from app.models import PartyKind, PaymentDirection, Role

class ORM(BaseModel): model_config=ConfigDict(from_attributes=True)

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.base import ORM


class SupportTicketCreate(BaseModel):
    subject: str = Field(min_length=3, max_length=160)
    description: str = Field(min_length=10, max_length=4000)
    category: Literal["account", "billing", "inventory", "orders", "payments", "technical", "other"]
    priority: Literal["low", "normal", "high"] = "normal"


class SupportTicketUpdate(BaseModel):
    status: Literal["open", "in_progress", "resolved", "closed"]


class SupportTicketOut(ORM):
    id: UUID
    created_by: UUID
    subject: str
    description: str
    category: str
    priority: str
    status: str
    created_at: datetime
    updated_at: datetime


class SupportFAQ(BaseModel):
    question: str
    answer: str


class SupportChatRequest(BaseModel):
    message: str = Field(min_length=2, max_length=500)


class SupportChatResponse(BaseModel):
    answer: str
    matched: bool
    suggested_question: str | None = None

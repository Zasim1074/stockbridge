from app.models.base import *
from app.models.core import *

class ExpenseCategory(Base):
    __tablename__="expense_categories"
    __table_args__=(UniqueConstraint("organization_id","name"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True)
    name: Mapped[str]=mapped_column(String(100))
    account_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("accounts.id"))
    is_active: Mapped[bool]=mapped_column(Boolean, default=True)

class Expense(Base):
    __tablename__="expenses"
    __table_args__=(UniqueConstraint("organization_id","number"), CheckConstraint("amount > 0"))
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True)
    number: Mapped[str]=mapped_column(String(40))
    category_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("expense_categories.id"))
    payee_id: Mapped[uuid.UUID|None]=mapped_column(ForeignKey("parties.id"))
    description: Mapped[str]=mapped_column(String(500))
    amount: Mapped[Decimal]=mapped_column(Money)
    expense_date: Mapped[date]=mapped_column(Date, default=date.today)
    method: Mapped[str]=mapped_column(String(10))
    reference: Mapped[str|None]=mapped_column(String(100))
    status: Mapped[str]=mapped_column(String(20), default="submitted")
    created_by: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id"))
    approved_by: Mapped[uuid.UUID|None]=mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now)
    posted_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))

class DeliveryCollection(Base):
    __tablename__="delivery_collections"
    __table_args__=(UniqueConstraint("organization_id","number"),UniqueConstraint("organization_id","idempotency_key"),CheckConstraint("amount > 0"))
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True)
    number: Mapped[str]=mapped_column(String(40))
    delivery_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("deliveries.id"), index=True)
    idempotency_key: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True))
    amount: Mapped[Decimal]=mapped_column(Money)
    method: Mapped[str]=mapped_column(String(10))
    reference: Mapped[str|None]=mapped_column(String(100))
    status: Mapped[str]=mapped_column(String(20), default="recorded")
    payment_id: Mapped[uuid.UUID|None]=mapped_column(ForeignKey("payments.id"), unique=True)
    recorded_by: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id"))
    reconciled_by: Mapped[uuid.UUID|None]=mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now)
    reconciled_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))


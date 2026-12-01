from app.models.base import *
from app.models.core import *

class Account(Base):
    __tablename__="accounts"; __table_args__=(UniqueConstraint("organization_id","code"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid); organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True); code: Mapped[str]=mapped_column(String(20)); name: Mapped[str]=mapped_column(String(100)); account_type: Mapped[str]=mapped_column(String(30))
class JournalEntry(Base):
    __tablename__="journal_entries"; __table_args__=(UniqueConstraint("organization_id","source_type","source_id"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid); organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True); number: Mapped[str]=mapped_column(String(40)); entry_date: Mapped[date]=mapped_column(Date); description: Mapped[str]=mapped_column(String(255)); source_type: Mapped[str]=mapped_column(String(40)); source_id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True)); posted_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now); lines: Mapped[list["JournalLine"]]=relationship(cascade="all, delete-orphan", lazy="selectin")
class JournalLine(Base):
    __tablename__="journal_lines"; __table_args__=(CheckConstraint("debit >= 0 AND credit >= 0 AND NOT (debit > 0 AND credit > 0)"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid); journal_entry_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("journal_entries.id", ondelete="CASCADE"), index=True); account_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("accounts.id")); party_id: Mapped[uuid.UUID|None]=mapped_column(ForeignKey("parties.id")); debit: Mapped[Decimal]=mapped_column(Money, default=0); credit: Mapped[Decimal]=mapped_column(Money, default=0)

class Payment(Base):
    __tablename__="payments"; __table_args__=(UniqueConstraint("organization_id","number"), CheckConstraint("allocated_amount >= 0 AND allocated_amount <= amount"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid); organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True); number: Mapped[str]=mapped_column(String(40)); direction: Mapped[PaymentDirection]=mapped_column(Enum(PaymentDirection, name="payment_direction")); party_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("parties.id")); amount: Mapped[Decimal]=mapped_column(Money); allocated_amount: Mapped[Decimal]=mapped_column(Money, default=0); method: Mapped[str]=mapped_column(String(30)); reference: Mapped[str|None]=mapped_column(String(100)); payment_date: Mapped[date]=mapped_column(Date); posted_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now); created_by: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id")); allocations: Mapped[list["PaymentAllocation"]]=relationship(cascade="all, delete-orphan", lazy="selectin")
class PaymentAllocation(Base):
    __tablename__="payment_allocations"; __table_args__=(UniqueConstraint("payment_id","invoice_id"), CheckConstraint("amount > 0"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid); payment_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("payments.id", ondelete="CASCADE")); invoice_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("invoices.id")); amount: Mapped[Decimal]=mapped_column(Money)

class ReturnDocument(Base):
    __tablename__="return_documents"
    __table_args__=(UniqueConstraint("organization_id","number"), CheckConstraint("total >= 0 AND applied_amount >= 0 AND refunded_amount >= 0 AND applied_amount + refunded_amount <= total"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True)
    number: Mapped[str]=mapped_column(String(40))
    kind: Mapped[str]=mapped_column(String(20))
    invoice_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("invoices.id"), index=True)
    party_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("parties.id"))
    warehouse_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("warehouses.id"))
    status: Mapped[str]=mapped_column(String(20), default="submitted")
    reason: Mapped[str]=mapped_column(Text)
    total: Mapped[Decimal]=mapped_column(Money, default=0)
    applied_amount: Mapped[Decimal]=mapped_column(Money, default=0)
    refunded_amount: Mapped[Decimal]=mapped_column(Money, default=0)
    created_by: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id"))
    inspected_by: Mapped[uuid.UUID|None]=mapped_column(ForeignKey("users.id"))
    approved_by: Mapped[uuid.UUID|None]=mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now)
    inspected_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    posted_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    items: Mapped[list["ReturnDocumentItem"]]=relationship(cascade="all, delete-orphan", lazy="selectin")

class ReturnDocumentItem(Base):
    __tablename__="return_document_items"
    __table_args__=(UniqueConstraint("return_id","invoice_item_id"), CheckConstraint("quantity > 0 AND line_total >= 0 AND unit_cost >= 0"))
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    return_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("return_documents.id", ondelete="CASCADE"), index=True)
    invoice_item_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("invoice_items.id"))
    product_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("products.id"))
    quantity: Mapped[Decimal]=mapped_column(Quantity)
    unit_price: Mapped[Decimal]=mapped_column(Numeric(18,4))
    tax_rate: Mapped[Decimal]=mapped_column(Numeric(7,4), default=0)
    line_total: Mapped[Decimal]=mapped_column(Money)
    unit_cost: Mapped[Decimal]=mapped_column(Numeric(18,4), default=0)
    disposition: Mapped[str]=mapped_column(String(20), default="quarantined")
    inspection_note: Mapped[str|None]=mapped_column(Text)

class CustomerRefund(Base):
    __tablename__="customer_refunds"
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True)
    return_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("return_documents.id"), index=True)
    amount: Mapped[Decimal]=mapped_column(Money)
    method: Mapped[str]=mapped_column(String(30))
    reference: Mapped[str|None]=mapped_column(String(100))
    created_by: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now)

class FinancialReversal(Base):
    __tablename__="financial_reversals"
    __table_args__=(UniqueConstraint("organization_id","source_type","source_id"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True)
    source_type: Mapped[str]=mapped_column(String(40))
    source_id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True))
    reason: Mapped[str]=mapped_column(Text)
    created_by: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now)

class AuditLog(Base):
    __tablename__="audit_logs"
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid); organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True); actor_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id")); action: Mapped[str]=mapped_column(String(80)); entity_type: Mapped[str]=mapped_column(String(50)); entity_id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True)); details: Mapped[dict]=mapped_column(JSONB, default=dict); created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now, index=True)

class DocumentSequence(Base):
    __tablename__="document_sequences"; __table_args__=(UniqueConstraint("organization_id","prefix"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid); organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id")); prefix: Mapped[str]=mapped_column(String(10)); next_value: Mapped[int]=mapped_column(default=1)

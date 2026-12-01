import enum
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, Enum, ForeignKey, Index, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db import Base

Money = Numeric(18, 2)
Quantity = Numeric(18, 4)

def uid(): return uuid.uuid4()
def now(): return datetime.now(timezone.utc)

class Role(str, enum.Enum):
    OWNER="owner"; PURCHASE="purchase_manager"; INVENTORY="inventory_manager"; SALES="sales_manager"; ACCOUNTANT="accountant"; WAREHOUSE="warehouse_staff"; DELIVERY="delivery_person"; SALESPERSON="salesperson"; CUSTOMER="customer"
class PartyKind(str, enum.Enum): CUSTOMER="customer"; SUPPLIER="supplier"; BOTH="both"
class DocStatus(str, enum.Enum): DRAFT="draft"; SUBMITTED="submitted"; APPROVED="approved"; POSTED="posted"; CONFIRMED="confirmed"; PARTIAL="partial"; COMPLETE="complete"; CANCELLED="cancelled"; CREDIT_HOLD="credit_hold"
class PaymentDirection(str, enum.Enum): RECEIPT="receipt"; PAYMENT="payment"

class Organization(Base):
    __tablename__="organizations"
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    name: Mapped[str]=mapped_column(String(160), unique=True)
    gstin: Mapped[str|None]=mapped_column(String(15))
    timezone: Mapped[str]=mapped_column(String(50), default="Asia/Kolkata")
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now)

class User(Base):
    __tablename__="users"
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True)
    email: Mapped[str]=mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str]=mapped_column(String(120))
    password_hash: Mapped[str]=mapped_column(String(255))
    role: Mapped[Role]=mapped_column(Enum(Role, name="user_role"))
    is_active: Mapped[bool]=mapped_column(Boolean, default=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now)

class RefreshSession(Base):
    __tablename__="refresh_sessions"
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    user_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str]=mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]=mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))

class Party(Base):
    __tablename__="parties"
    __table_args__=(UniqueConstraint("organization_id","code"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True)
    code: Mapped[str]=mapped_column(String(30))
    name: Mapped[str]=mapped_column(String(180), index=True)
    kind: Mapped[PartyKind]=mapped_column(Enum(PartyKind, name="party_kind"))
    gstin: Mapped[str|None]=mapped_column(String(15))
    email: Mapped[str|None]=mapped_column(String(255))
    phone: Mapped[str|None]=mapped_column(String(20))
    address: Mapped[str|None]=mapped_column(Text)
    credit_limit: Mapped[Decimal]=mapped_column(Money, default=0)
    credit_days: Mapped[int]=mapped_column(default=0)
    is_active: Mapped[bool]=mapped_column(Boolean, default=True)

class Product(Base):
    __tablename__="products"
    __table_args__=(UniqueConstraint("organization_id","sku"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True)
    sku: Mapped[str]=mapped_column(String(50))
    name: Mapped[str]=mapped_column(String(180), index=True)
    category: Mapped[str]=mapped_column(String(80), default="General")
    unit: Mapped[str]=mapped_column(String(30), default="piece")
    hsn_code: Mapped[str|None]=mapped_column(String(20))
    tax_rate: Mapped[Decimal]=mapped_column(Numeric(7,4), default=0)
    standard_cost: Mapped[Decimal]=mapped_column(Numeric(18,4), default=0)
    selling_price: Mapped[Decimal]=mapped_column(Numeric(18,4), default=0)
    reorder_point: Mapped[Decimal]=mapped_column(Quantity, default=0)
    is_active: Mapped[bool]=mapped_column(Boolean, default=True)

class Warehouse(Base):
    __tablename__="warehouses"; __table_args__=(UniqueConstraint("organization_id","code"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True)
    code: Mapped[str]=mapped_column(String(30)); name: Mapped[str]=mapped_column(String(120)); address: Mapped[str|None]=mapped_column(Text)

class StockBalance(Base):
    __tablename__="stock_balances"
    __table_args__=(UniqueConstraint("organization_id","warehouse_id","product_id"), CheckConstraint("physical_qty >= 0 AND reserved_qty >= 0 AND blocked_qty >= 0"))
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True)
    warehouse_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("warehouses.id"), index=True)
    product_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("products.id"), index=True)
    physical_qty: Mapped[Decimal]=mapped_column(Quantity, default=0)
    reserved_qty: Mapped[Decimal]=mapped_column(Quantity, default=0)
    blocked_qty: Mapped[Decimal]=mapped_column(Quantity, default=0)
    average_cost: Mapped[Decimal]=mapped_column(Numeric(18,4), default=0)
    version: Mapped[int]=mapped_column(default=0)

class StockMovement(Base):
    __tablename__="stock_movements"; __table_args__=(Index("ix_stock_ledger", "organization_id","product_id","created_at"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True)
    warehouse_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("warehouses.id")); product_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("products.id"))
    movement_type: Mapped[str]=mapped_column(String(40)); quantity: Mapped[Decimal]=mapped_column(Quantity); unit_cost: Mapped[Decimal]=mapped_column(Numeric(18,4), default=0)
    source_type: Mapped[str]=mapped_column(String(40)); source_id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True)); source_item_id: Mapped[uuid.UUID|None]=mapped_column(UUID(as_uuid=True)); created_by: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id")); created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now)

class PurchaseOrder(Base):
    __tablename__="purchase_orders"; __table_args__=(UniqueConstraint("organization_id","number"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid); organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True)
    number: Mapped[str]=mapped_column(String(40)); supplier_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("parties.id")); warehouse_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("warehouses.id")); status: Mapped[DocStatus]=mapped_column(Enum(DocStatus, name="po_status"), default=DocStatus.DRAFT); order_date: Mapped[date]=mapped_column(Date, default=date.today); total: Mapped[Decimal]=mapped_column(Money, default=0); created_by: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id")); created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now)
    items: Mapped[list["PurchaseOrderItem"]]=relationship(cascade="all, delete-orphan", lazy="selectin")
class PurchaseOrderItem(Base):
    __tablename__="purchase_order_items"
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid); order_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("purchase_orders.id", ondelete="CASCADE"), index=True); product_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("products.id")); quantity: Mapped[Decimal]=mapped_column(Quantity); received_qty: Mapped[Decimal]=mapped_column(Quantity, default=0); unit_price: Mapped[Decimal]=mapped_column(Numeric(18,4)); tax_rate: Mapped[Decimal]=mapped_column(Numeric(7,4), default=0); line_total: Mapped[Decimal]=mapped_column(Money)

class GoodsReceipt(Base):
    __tablename__="goods_receipts"; __table_args__=(UniqueConstraint("organization_id","number"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid); organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True); number: Mapped[str]=mapped_column(String(40)); purchase_order_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("purchase_orders.id")); status: Mapped[DocStatus]=mapped_column(Enum(DocStatus, name="grn_status"), default=DocStatus.DRAFT); posted_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True)); created_by: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id")); items: Mapped[list["GoodsReceiptItem"]]=relationship(cascade="all, delete-orphan", lazy="selectin")
class GoodsReceiptItem(Base):
    __tablename__="goods_receipt_items"
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid); receipt_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("goods_receipts.id", ondelete="CASCADE")); purchase_order_item_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("purchase_order_items.id")); product_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("products.id")); received_qty: Mapped[Decimal]=mapped_column(Quantity); accepted_qty: Mapped[Decimal]=mapped_column(Quantity); rejected_qty: Mapped[Decimal]=mapped_column(Quantity, default=0); unit_cost: Mapped[Decimal]=mapped_column(Numeric(18,4))

class SalesOrder(Base):
    __tablename__="sales_orders"; __table_args__=(UniqueConstraint("organization_id","number"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid); organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True); number: Mapped[str]=mapped_column(String(40)); customer_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("parties.id")); warehouse_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("warehouses.id")); status: Mapped[DocStatus]=mapped_column(Enum(DocStatus, name="so_status"), default=DocStatus.DRAFT); order_date: Mapped[date]=mapped_column(Date, default=date.today); total: Mapped[Decimal]=mapped_column(Money, default=0); override_reason: Mapped[str|None]=mapped_column(Text); confirmed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True)); created_by: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id")); items: Mapped[list["SalesOrderItem"]]=relationship(cascade="all, delete-orphan", lazy="selectin")
class SalesOrderItem(Base):
    __tablename__="sales_order_items"
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid); order_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("sales_orders.id", ondelete="CASCADE"), index=True); product_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("products.id")); quantity: Mapped[Decimal]=mapped_column(Quantity); dispatched_qty: Mapped[Decimal]=mapped_column(Quantity, default=0); unit_price: Mapped[Decimal]=mapped_column(Numeric(18,4)); tax_rate: Mapped[Decimal]=mapped_column(Numeric(7,4), default=0); line_total: Mapped[Decimal]=mapped_column(Money)

class Invoice(Base):
    __tablename__="invoices"; __table_args__=(UniqueConstraint("organization_id","number"), CheckConstraint("outstanding >= 0"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid); organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True); number: Mapped[str]=mapped_column(String(40)); kind: Mapped[str]=mapped_column(String(20)); party_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("parties.id"), index=True); source_id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True)); invoice_date: Mapped[date]=mapped_column(Date); due_date: Mapped[date]=mapped_column(Date, index=True); total: Mapped[Decimal]=mapped_column(Money); outstanding: Mapped[Decimal]=mapped_column(Money); status: Mapped[DocStatus]=mapped_column(Enum(DocStatus, name="invoice_status"), default=DocStatus.DRAFT); posted_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True)); created_by: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id"))

class Delivery(Base):
    __tablename__="deliveries"; __table_args__=(UniqueConstraint("organization_id","number"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid); organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id",), index=True); number: Mapped[str]=mapped_column(String(40)); sales_order_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("sales_orders.id")); status: Mapped[str]=mapped_column(String(30), default="pending"); recipient_name: Mapped[str|None]=mapped_column(String(120)); dispatched_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True)); delivered_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True)); created_by: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id")); items: Mapped[list["DeliveryItem"]]=relationship(cascade="all, delete-orphan", lazy="selectin")
class DeliveryItem(Base):
    __tablename__="delivery_items"
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid); delivery_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("deliveries.id", ondelete="CASCADE")); sales_order_item_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("sales_order_items.id")); product_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("products.id")); quantity: Mapped[Decimal]=mapped_column(Quantity)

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

class AuditLog(Base):
    __tablename__="audit_logs"
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid); organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True); actor_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id")); action: Mapped[str]=mapped_column(String(80)); entity_type: Mapped[str]=mapped_column(String(50)); entity_id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True)); details: Mapped[dict]=mapped_column(JSONB, default=dict); created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now, index=True)

class DocumentSequence(Base):
    __tablename__="document_sequences"; __table_args__=(UniqueConstraint("organization_id","prefix"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid); organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id")); prefix: Mapped[str]=mapped_column(String(10)); next_value: Mapped[int]=mapped_column(default=1)

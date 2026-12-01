from app.models.base import *
from app.models.core import *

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


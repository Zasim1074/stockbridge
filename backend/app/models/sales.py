from app.models.base import *
from app.models.core import *

class SalesOrder(Base):
    __tablename__="sales_orders"; __table_args__=(UniqueConstraint("organization_id","number"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid); organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True); number: Mapped[str]=mapped_column(String(40)); customer_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("parties.id")); warehouse_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("warehouses.id")); status: Mapped[DocStatus]=mapped_column(Enum(DocStatus, name="so_status"), default=DocStatus.DRAFT); order_date: Mapped[date]=mapped_column(Date, default=date.today); total: Mapped[Decimal]=mapped_column(Money, default=0); override_reason: Mapped[str|None]=mapped_column(Text); confirmed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True)); created_by: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id")); items: Mapped[list["SalesOrderItem"]]=relationship(cascade="all, delete-orphan", lazy="selectin")
class SalesOrderItem(Base):
    __tablename__="sales_order_items"
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid); order_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("sales_orders.id", ondelete="CASCADE"), index=True); product_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("products.id")); quantity: Mapped[Decimal]=mapped_column(Quantity); dispatched_qty: Mapped[Decimal]=mapped_column(Quantity, default=0); unit_price: Mapped[Decimal]=mapped_column(Numeric(18,4)); tax_rate: Mapped[Decimal]=mapped_column(Numeric(7,4), default=0); line_total: Mapped[Decimal]=mapped_column(Money)

class Invoice(Base):
    __tablename__="invoices"; __table_args__=(UniqueConstraint("organization_id","number"), CheckConstraint("outstanding >= 0"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid); organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True); number: Mapped[str]=mapped_column(String(40)); kind: Mapped[str]=mapped_column(String(20)); party_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("parties.id"), index=True); source_id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True)); invoice_date: Mapped[date]=mapped_column(Date); due_date: Mapped[date]=mapped_column(Date, index=True); total: Mapped[Decimal]=mapped_column(Money); outstanding: Mapped[Decimal]=mapped_column(Money); status: Mapped[DocStatus]=mapped_column(Enum(DocStatus, name="invoice_status"), default=DocStatus.DRAFT); posted_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True)); created_by: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id")); items: Mapped[list["InvoiceItem"]]=relationship(cascade="all, delete-orphan", lazy="selectin")
class InvoiceItem(Base):
    __tablename__="invoice_items"
    __table_args__=(
        CheckConstraint("(purchase_order_item_id IS NOT NULL AND sales_order_item_id IS NULL) OR (purchase_order_item_id IS NULL AND sales_order_item_id IS NOT NULL)"),
        CheckConstraint("quantity > 0"),
        UniqueConstraint("invoice_id","purchase_order_item_id"),
        UniqueConstraint("invoice_id","sales_order_item_id"),
    )
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    invoice_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), index=True)
    purchase_order_item_id: Mapped[uuid.UUID|None]=mapped_column(ForeignKey("purchase_order_items.id"))
    sales_order_item_id: Mapped[uuid.UUID|None]=mapped_column(ForeignKey("sales_order_items.id"))
    product_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("products.id"))
    quantity: Mapped[Decimal]=mapped_column(Quantity)
    unit_price: Mapped[Decimal]=mapped_column(Numeric(18,4))
    tax_rate: Mapped[Decimal]=mapped_column(Numeric(7,4), default=0)
    line_total: Mapped[Decimal]=mapped_column(Money)

class Delivery(Base):
    __tablename__="deliveries"; __table_args__=(UniqueConstraint("organization_id","number"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid); organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id",), index=True); number: Mapped[str]=mapped_column(String(40)); sales_order_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("sales_orders.id")); status: Mapped[str]=mapped_column(String(30), default="pending"); recipient_name: Mapped[str|None]=mapped_column(String(120)); failure_reason: Mapped[str|None]=mapped_column(Text); picked_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True)); packed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True)); dispatched_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True)); delivered_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True)); returned_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True)); created_by: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id")); items: Mapped[list["DeliveryItem"]]=relationship(cascade="all, delete-orphan", lazy="selectin"); collections: Mapped[list["DeliveryCollection"]]=relationship(cascade="all, delete-orphan", lazy="selectin")
class DeliveryItem(Base):
    __tablename__="delivery_items"
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid); delivery_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("deliveries.id", ondelete="CASCADE")); sales_order_item_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("sales_order_items.id")); product_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("products.id")); quantity: Mapped[Decimal]=mapped_column(Quantity)


from app.models.base import *
from app.models.core import *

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


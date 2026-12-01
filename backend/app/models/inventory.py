from app.models.base import *
from app.models.core import *

class StockMovement(Base):
    __tablename__="stock_movements"; __table_args__=(Index("ix_stock_ledger", "organization_id","product_id","created_at"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True)
    warehouse_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("warehouses.id")); product_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("products.id"))
    movement_type: Mapped[str]=mapped_column(String(40)); quantity: Mapped[Decimal]=mapped_column(Quantity); unit_cost: Mapped[Decimal]=mapped_column(Numeric(18,4), default=0)
    source_type: Mapped[str]=mapped_column(String(40)); source_id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True)); source_item_id: Mapped[uuid.UUID|None]=mapped_column(UUID(as_uuid=True)); created_by: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id")); created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now)

class StockTransfer(Base):
    __tablename__="stock_transfers"; __table_args__=(UniqueConstraint("organization_id","number"), CheckConstraint("from_warehouse_id <> to_warehouse_id"))
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True)
    number: Mapped[str]=mapped_column(String(40))
    from_warehouse_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("warehouses.id"))
    to_warehouse_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("warehouses.id"))
    status: Mapped[str]=mapped_column(String(20), default="draft")
    created_by: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id"))
    dispatched_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    items: Mapped[list["StockTransferItem"]]=relationship(cascade="all, delete-orphan", lazy="selectin")
    receipts: Mapped[list["StockTransferReceipt"]]=relationship(cascade="all, delete-orphan", lazy="selectin")
class StockTransferItem(Base):
    __tablename__="stock_transfer_items"; __table_args__=(
        UniqueConstraint("transfer_id","product_id"),
        CheckConstraint("quantity > 0 AND unit_cost >= 0"),
        CheckConstraint("received_qty >= 0 AND received_qty <= quantity",name="ck_stock_transfer_items_received_range"),
    )
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    transfer_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("stock_transfers.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("products.id"))
    quantity: Mapped[Decimal]=mapped_column(Quantity)
    unit_cost: Mapped[Decimal]=mapped_column(Numeric(18,4), default=0)
    received_qty: Mapped[Decimal]=mapped_column(Quantity, default=0)

class StockTransferReceipt(Base):
    __tablename__="stock_transfer_receipts"; __table_args__=(UniqueConstraint("organization_id","number",name="uq_stock_transfer_receipt_org_number"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True)
    transfer_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("stock_transfers.id"), index=True)
    number: Mapped[str]=mapped_column(String(40))
    received_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now)
    created_by: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id"))
    items: Mapped[list["StockTransferReceiptItem"]]=relationship(cascade="all, delete-orphan", lazy="selectin")

class StockTransferReceiptItem(Base):
    __tablename__="stock_transfer_receipt_items"; __table_args__=(
        UniqueConstraint("receipt_id","transfer_item_id",name="uq_stock_transfer_receipt_item"),
        CheckConstraint("received_qty > 0",name="ck_stock_transfer_receipt_item_received_qty"),
    )
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    receipt_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("stock_transfer_receipts.id", ondelete="CASCADE"), index=True)
    transfer_item_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("stock_transfer_items.id"), index=True)
    received_qty: Mapped[Decimal]=mapped_column(Quantity)

class StockAdjustment(Base):
    __tablename__="stock_adjustments"; __table_args__=(UniqueConstraint("organization_id","number"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True)
    number: Mapped[str]=mapped_column(String(40))
    warehouse_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("warehouses.id"))
    status: Mapped[str]=mapped_column(String(20), default="submitted")
    reason: Mapped[str]=mapped_column(Text)
    created_by: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id"))
    approved_by: Mapped[uuid.UUID|None]=mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now)
    posted_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    items: Mapped[list["StockAdjustmentItem"]]=relationship(cascade="all, delete-orphan", lazy="selectin")
class StockAdjustmentItem(Base):
    __tablename__="stock_adjustment_items"; __table_args__=(UniqueConstraint("adjustment_id","product_id"), CheckConstraint("(quantity_delta != 0 OR blocked_delta != 0) AND unit_cost >= 0"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    adjustment_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("stock_adjustments.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("products.id"))
    quantity_delta: Mapped[Decimal]=mapped_column(Quantity, default=0)
    blocked_delta: Mapped[Decimal]=mapped_column(Quantity, default=0)
    disposition: Mapped[str]=mapped_column(String(20), default="resalable")
    unit_cost: Mapped[Decimal]=mapped_column(Numeric(18,4), default=0)
    reason: Mapped[str|None]=mapped_column(Text)

class StockCount(Base):
    __tablename__="stock_counts"; __table_args__=(UniqueConstraint("organization_id","number"),)
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True)
    number: Mapped[str]=mapped_column(String(40))
    warehouse_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("warehouses.id"))
    status: Mapped[str]=mapped_column(String(20), default="counting")
    reason: Mapped[str]=mapped_column(Text)
    created_by: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id"))
    reconciled_by: Mapped[uuid.UUID|None]=mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now)
    reconciled_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    items: Mapped[list["StockCountItem"]]=relationship(cascade="all, delete-orphan", lazy="selectin")
class StockCountItem(Base):
    __tablename__="stock_count_items"; __table_args__=(UniqueConstraint("count_id","product_id"), CheckConstraint("snapshot_qty >= 0 AND counted_qty >= 0"))
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    count_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("stock_counts.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("products.id"))
    snapshot_qty: Mapped[Decimal]=mapped_column(Quantity)
    counted_qty: Mapped[Decimal]=mapped_column(Quantity)
    snapshot_version: Mapped[int]=mapped_column(default=0)


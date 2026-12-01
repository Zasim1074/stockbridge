from app.schemas.base import *

class StockTransferLineIn(BaseModel): product_id: UUID; quantity: Decimal=Field(gt=0)
class StockTransferIn(BaseModel):
    from_warehouse_id: UUID
    to_warehouse_id: UUID
    items: list[StockTransferLineIn]=Field(min_length=1)
class StockTransferReceiptLineIn(BaseModel): transfer_item_id: UUID; quantity: Decimal=Field(gt=0)
class StockTransferReceiptIn(BaseModel): items: list[StockTransferReceiptLineIn]=Field(min_length=1)
class StockTransferItemOut(ORM): id: UUID; product_id: UUID; quantity: Decimal; received_qty: Decimal; unit_cost: Decimal
class StockTransferReceiptItemOut(ORM): transfer_item_id: UUID; received_qty: Decimal
class StockTransferReceiptOut(ORM):
    id: UUID; number: str; received_at: datetime; items: list[StockTransferReceiptItemOut]
class StockTransferOut(ORM):
    id: UUID; number: str; from_warehouse_id: UUID; to_warehouse_id: UUID
    status: str; dispatched_at: datetime|None; received_at: datetime|None
    items: list[StockTransferItemOut]; receipts: list[StockTransferReceiptOut]
class StockAdjustmentLineIn(BaseModel):
    product_id: UUID
    quantity_delta: Decimal=Decimal("0")
    blocked_delta: Decimal=Decimal("0")
    disposition: Literal["resalable","damaged","quarantined"]="resalable"
    reason: str|None=Field(default=None,max_length=500)
    @model_validator(mode="after")
    def require_change(self):
        if self.quantity_delta==0 and self.blocked_delta==0:
            raise ValueError("An adjustment must change physical or blocked quantity")
        return self
class StockAdjustmentIn(BaseModel):
    warehouse_id: UUID
    reason: str=Field(min_length=5,max_length=500)
    items: list[StockAdjustmentLineIn]=Field(min_length=1)
class StockAdjustmentItemOut(ORM):
    id: UUID; product_id: UUID; quantity_delta: Decimal; blocked_delta: Decimal
    disposition: str; unit_cost: Decimal; reason: str|None
class StockAdjustmentOut(ORM):
    id: UUID; number: str; warehouse_id: UUID; status: str; reason: str
    created_by: UUID; created_at: datetime; posted_at: datetime|None; items: list[StockAdjustmentItemOut]
class StockCountLineIn(BaseModel): product_id: UUID; counted_qty: Decimal=Field(ge=0)
class StockCountIn(BaseModel):
    warehouse_id: UUID
    reason: str=Field(min_length=5,max_length=500)
    items: list[StockCountLineIn]=Field(min_length=1)
class StockCountItemOut(ORM):
    id: UUID; product_id: UUID; snapshot_qty: Decimal; counted_qty: Decimal; snapshot_version: int
class StockCountOut(ORM):
    id: UUID; number: str; warehouse_id: UUID; status: str; reason: str
    created_at: datetime; reconciled_at: datetime|None; items: list[StockCountItemOut]

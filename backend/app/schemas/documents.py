from app.schemas.base import *

class LineIn(BaseModel): product_id: UUID; quantity: Decimal=Field(gt=0); unit_price: Decimal=Field(ge=0); tax_rate: Decimal=Field(default=0, ge=0)
class OrderIn(BaseModel): party_id: UUID; warehouse_id: UUID; items: list[LineIn]=Field(min_length=1)
class ReceiptLineIn(BaseModel): purchase_order_item_id: UUID; accepted_qty: Decimal=Field(gt=0); rejected_qty: Decimal=Field(default=0, ge=0)
class ReceiptIn(BaseModel): purchase_order_id: UUID; items: list[ReceiptLineIn]=Field(min_length=1)
class InvoiceLineIn(BaseModel): source_item_id: UUID; quantity: Decimal=Field(gt=0)
class InvoiceIn(BaseModel):
    source_id: UUID
    invoice_date: date=Field(default_factory=date.today)
    items: list[InvoiceLineIn]|None=Field(default=None,min_length=1)
class ConfirmIn(BaseModel): override_reason: str|None=None
class DeliveryLineIn(BaseModel): sales_order_item_id: UUID; quantity: Decimal=Field(gt=0)
class DeliveryIn(BaseModel): sales_order_id: UUID; items: list[DeliveryLineIn]=Field(min_length=1)
class CompleteDelivery(BaseModel): recipient_name: str=Field(min_length=2)
class DeliveryFailureIn(BaseModel): reason: str=Field(min_length=5,max_length=500)
class DeliveryCollectionIn(BaseModel):
    idempotency_key: UUID
    amount: Decimal=Field(gt=0)
    method: Literal["cash","bank"]
    reference: str|None=Field(default=None,max_length=100)
class DeliveryCollectionOut(ORM):
    id: UUID
    number: str
    delivery_id: UUID
    amount: Decimal
    method: str
    reference: str|None
    status: str
    payment_id: UUID|None
    recorded_by: UUID
    reconciled_by: UUID|None
    created_at: datetime
    reconciled_at: datetime|None

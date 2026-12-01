from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator
from app.models import PartyKind, PaymentDirection, Role

class ORM(BaseModel): model_config=ConfigDict(from_attributes=True)
class Login(BaseModel): email: str; password: str
class UserOut(ORM): id: UUID; email: str; full_name: str; role: str
class UserCreate(BaseModel):
    email: EmailStr
    full_name: str=Field(min_length=2,max_length=120)
    password: str=Field(min_length=12,max_length=128)
    role: Role
class UserUpdate(BaseModel):
    full_name: str=Field(min_length=2,max_length=120)
    role: Role
    is_active: bool
class PasswordChange(BaseModel):
    current_password: str
    new_password: str=Field(min_length=12,max_length=128)
class UserAdminOut(ORM): id: UUID; email: str; full_name: str; role: Role; is_active: bool; created_at: datetime
class PartyIn(BaseModel):
    code: str; name: str; kind: PartyKind; gstin: str|None=None; email: str|None=None; phone: str|None=None; address: str|None=None; credit_limit: Decimal=0; credit_days: int=0
class PartyOut(PartyIn, ORM): id: UUID; is_active: bool
class ProductIn(BaseModel):
    sku: str; name: str; category: str="General"; unit: str="piece"; hsn_code: str|None=None; tax_rate: Decimal=0; standard_cost: Decimal=0; selling_price: Decimal=0; reorder_point: Decimal=0
class ProductOut(ProductIn, ORM): id: UUID; is_active: bool
class WarehouseIn(BaseModel): code: str; name: str; address: str|None=None
class WarehouseOut(WarehouseIn, ORM): id: UUID; organization_id: UUID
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
class AllocationIn(BaseModel): invoice_id: UUID; amount: Decimal=Field(gt=0)
class PaymentIn(BaseModel): direction: PaymentDirection; party_id: UUID; amount: Decimal=Field(gt=0); method: str; reference: str|None=None; payment_date: date=Field(default_factory=date.today); allocations: list[AllocationIn]=[]
class PaymentAllocationsIn(BaseModel): allocations: list[AllocationIn]=Field(min_length=1)
class ExpenseCategoryIn(BaseModel):
    name: str=Field(min_length=2,max_length=100)
    account_id: UUID
class ExpenseCategoryOut(ORM):
    id: UUID
    name: str
    account_id: UUID
    is_active: bool
class ExpenseIn(BaseModel):
    category_id: UUID
    payee_id: UUID|None=None
    description: str=Field(min_length=3,max_length=500)
    amount: Decimal=Field(gt=0)
    expense_date: date=Field(default_factory=date.today)
    method: Literal["cash","bank"]
    reference: str|None=Field(default=None,max_length=100)
class ExpenseOut(ORM):
    id: UUID
    number: str
    category_id: UUID
    payee_id: UUID|None
    description: str
    amount: Decimal
    expense_date: date
    method: str
    reference: str|None
    status: str
    created_by: UUID
    approved_by: UUID|None
    created_at: datetime
    posted_at: datetime|None
class AttachmentOut(ORM):
    id: UUID
    entity_type: str
    entity_id: UUID
    original_name: str
    content_type: str
    size_bytes: int
    uploaded_by: UUID
    created_at: datetime
class PaymentAllocationOut(ORM): invoice_id: UUID; amount: Decimal
class PaymentOut(ORM):
    id: UUID
    number: str
    direction: PaymentDirection
    party_id: UUID
    amount: Decimal
    allocated_amount: Decimal
    method: str
    reference: str|None
    payment_date: date
    posted_at: datetime
    created_by: UUID
    allocations: list[PaymentAllocationOut]
    is_reversed: bool=False
class ReturnLineIn(BaseModel): invoice_item_id: UUID; quantity: Decimal=Field(gt=0)
class ReturnIn(BaseModel):
    invoice_id: UUID
    reason: str=Field(min_length=5,max_length=500)
    items: list[ReturnLineIn]=Field(min_length=1)
class ReturnInspectionLineIn(BaseModel):
    return_item_id: UUID
    disposition: Literal["resalable","damaged","quarantined"]
    inspection_note: str|None=Field(default=None,max_length=500)
class ReturnInspectionIn(BaseModel): items: list[ReturnInspectionLineIn]=Field(min_length=1)
class ReturnItemOut(ORM):
    id: UUID
    invoice_item_id: UUID
    product_id: UUID
    quantity: Decimal
    unit_price: Decimal
    tax_rate: Decimal
    line_total: Decimal
    unit_cost: Decimal
    disposition: str
    inspection_note: str|None
class ReturnOut(ORM):
    id: UUID
    number: str
    kind: str
    invoice_id: UUID
    party_id: UUID
    warehouse_id: UUID
    status: str
    reason: str
    total: Decimal
    applied_amount: Decimal
    refunded_amount: Decimal
    created_at: datetime
    inspected_at: datetime|None
    posted_at: datetime|None
    items: list[ReturnItemOut]
class RefundIn(BaseModel):
    amount: Decimal=Field(gt=0)
    method: Literal["cash","bank"]
    reference: str|None=Field(default=None,max_length=100)
class ReversalIn(BaseModel): reason: str=Field(min_length=5,max_length=500)
class ReversalOut(ORM):
    id: UUID
    source_type: str
    source_id: UUID
    reason: str
    created_at: datetime
class StockTransferLineIn(BaseModel): product_id: UUID; quantity: Decimal=Field(gt=0)
class StockTransferIn(BaseModel):
    from_warehouse_id: UUID
    to_warehouse_id: UUID
    items: list[StockTransferLineIn]=Field(min_length=1)
class StockTransferItemOut(ORM): id: UUID; product_id: UUID; quantity: Decimal; unit_cost: Decimal
class StockTransferOut(ORM):
    id: UUID; number: str; from_warehouse_id: UUID; to_warehouse_id: UUID
    status: str; dispatched_at: datetime|None; received_at: datetime|None
    items: list[StockTransferItemOut]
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
    created_at: datetime; posted_at: datetime|None; items: list[StockAdjustmentItemOut]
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
class DashboardOut(BaseModel):
    sales: Decimal; purchases: Decimal; gross_margin: Decimal; inventory_value: Decimal; receivables: Decimal; payables: Decimal; cash_in: Decimal; cash_out: Decimal; low_stock: int; pending_orders: int; recent: list[dict]


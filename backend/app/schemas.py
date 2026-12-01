from datetime import date
from decimal import Decimal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator
from app.models import PartyKind, PaymentDirection

class ORM(BaseModel): model_config=ConfigDict(from_attributes=True)
class Login(BaseModel): email: str; password: str
class UserOut(ORM): id: UUID; email: str; full_name: str; role: str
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
class InvoiceIn(BaseModel): source_id: UUID; invoice_date: date=Field(default_factory=date.today)
class ConfirmIn(BaseModel): override_reason: str|None=None
class DeliveryLineIn(BaseModel): sales_order_item_id: UUID; quantity: Decimal=Field(gt=0)
class DeliveryIn(BaseModel): sales_order_id: UUID; items: list[DeliveryLineIn]=Field(min_length=1)
class CompleteDelivery(BaseModel): recipient_name: str=Field(min_length=2)
class AllocationIn(BaseModel): invoice_id: UUID; amount: Decimal=Field(gt=0)
class PaymentIn(BaseModel): direction: PaymentDirection; party_id: UUID; amount: Decimal=Field(gt=0); method: str; reference: str|None=None; payment_date: date=Field(default_factory=date.today); allocations: list[AllocationIn]=[]
class PaymentAllocationsIn(BaseModel): allocations: list[AllocationIn]=Field(min_length=1)
class DashboardOut(BaseModel):
    sales: Decimal; purchases: Decimal; gross_margin: Decimal; inventory_value: Decimal; receivables: Decimal; payables: Decimal; cash_in: Decimal; cash_out: Decimal; low_stock: int; pending_orders: int; recent: list[dict]


from app.schemas.base import *

class DashboardOut(BaseModel):
    sales: Decimal; purchases: Decimal; gross_margin: Decimal; inventory_value: Decimal; receivables: Decimal; payables: Decimal; cash_in: Decimal; cash_out: Decimal; low_stock: int; pending_orders: int; recent: list[dict]


from app.schemas.base import *

class PartyIn(BaseModel):
    code: str; name: str; kind: PartyKind; gstin: str|None=None; email: str|None=None; phone: str|None=None; address: str|None=None; credit_limit: Decimal=0; credit_days: int=0
class PartyOut(PartyIn, ORM): id: UUID; is_active: bool
class ProductIn(BaseModel):
    sku: str; name: str; category: str="General"; unit: str="piece"; hsn_code: str|None=None; tax_rate: Decimal=0; standard_cost: Decimal=0; selling_price: Decimal=0; reorder_point: Decimal=0
class ProductOut(ProductIn, ORM): id: UUID; is_active: bool
class WarehouseIn(BaseModel): code: str; name: str; address: str|None=None
class WarehouseOut(WarehouseIn, ORM): id: UUID; organization_id: UUID

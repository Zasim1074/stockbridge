from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app import models as m

ZERO=Decimal("0"); TWOPLACES=Decimal("0.01")
def money(v): return Decimal(v).quantize(TWOPLACES, rounding=ROUND_HALF_UP)
def sequence(db: Session, org: UUID, prefix: str):
    row=db.scalar(select(m.DocumentSequence).where(m.DocumentSequence.organization_id==org,m.DocumentSequence.prefix==prefix).with_for_update())
    if not row: row=m.DocumentSequence(organization_id=org,prefix=prefix,next_value=1); db.add(row); db.flush()
    value=row.next_value; row.next_value+=1
    return f"{prefix}-{value:06d}"
def audit(db,user,action,entity,details=None): db.add(m.AuditLog(organization_id=user.organization_id,actor_id=user.id,action=action,entity_type=entity.__class__.__name__,entity_id=entity.id,details=details or {}))
def balance(db,org,warehouse,product,lock=True):
    stmt=select(m.StockBalance).where(m.StockBalance.organization_id==org,m.StockBalance.warehouse_id==warehouse,m.StockBalance.product_id==product)
    row=db.scalar(stmt.with_for_update() if lock else stmt)
    if not row: row=m.StockBalance(organization_id=org,warehouse_id=warehouse,product_id=product); db.add(row); db.flush()
    return row
def account(db,org,code):
    row=db.scalar(select(m.Account).where(m.Account.organization_id==org,m.Account.code==code))
    if not row: raise HTTPException(500,f"Missing account {code}")
    return row
def journal(db,user,source_type,source_id,description,lines):
    if db.scalar(select(m.JournalEntry).where(m.JournalEntry.organization_id==user.organization_id,m.JournalEntry.source_type==source_type,m.JournalEntry.source_id==source_id)): raise HTTPException(409,"Transaction already posted")
    debits=sum((money(x[2]) for x in lines),ZERO); credits=sum((money(x[3]) for x in lines),ZERO)
    if debits != credits: raise HTTPException(422,"Journal entry is not balanced")
    entry=m.JournalEntry(organization_id=user.organization_id,number=sequence(db,user.organization_id,"JE"),entry_date=__import__('datetime').date.today(),description=description,source_type=source_type,source_id=source_id)
    db.add(entry); db.flush()
    for code,party,debit,credit in lines: entry.lines.append(m.JournalLine(account_id=account(db,user.organization_id,code).id,party_id=party,debit=money(debit),credit=money(credit)))
    return entry
def order_total(items): return money(sum((Decimal(i.quantity)*Decimal(i.unit_price)*(Decimal(1)+Decimal(i.tax_rate)/100) for i in items),ZERO))

def build_invoice_items(kind,source_items,requested_items,previously_invoiced=None,invoiceable_quantities=None):
    source_by_id={item.id:item for item in source_items}
    invoiced=previously_invoiced or {}
    invoiceable=invoiceable_quantities or {}
    requested=requested_items
    if requested is None:
        requested=[]
        for source in source_items:
            default_maximum=ZERO if kind=="purchase" and invoiceable_quantities is not None else source.quantity
            maximum=Decimal(invoiceable.get(source.id,default_maximum))
            remaining=maximum-Decimal(invoiced.get(source.id,ZERO))
            if remaining>ZERO:
                requested.append((source.id,remaining))
    seen=set()
    result=[]
    for line in requested:
        source_item_id,quantity=(line if isinstance(line,tuple) else (line.source_item_id,line.quantity))
        if source_item_id not in source_by_id:
            raise HTTPException(422,"Invoice line is not part of the source order")
        if source_item_id in seen:
            raise HTTPException(422,"Invoice source line may only be included once")
        seen.add(source_item_id)
        source=source_by_id[source_item_id]
        default_maximum=ZERO if kind=="purchase" and invoiceable_quantities is not None else source.quantity
        maximum=Decimal(invoiceable.get(source.id,default_maximum))
        remaining=maximum-Decimal(invoiced.get(source.id,ZERO))
        if quantity>remaining:
            raise HTTPException(422,{"message":"Invoice quantity exceeds the uninvoiced quantity","source_item_id":str(source.id),"remaining":str(max(remaining,ZERO))})
        line_total=money(Decimal(quantity)*Decimal(source.unit_price)*(Decimal(1)+Decimal(source.tax_rate)/100))
        values={
            "product_id":source.product_id,
            "quantity":quantity,
            "unit_price":source.unit_price,
            "tax_rate":source.tax_rate,
            "line_total":line_total,
        }
        if kind=="purchase":
            values["purchase_order_item_id"]=source.id
        else:
            values["sales_order_item_id"]=source.id
        result.append(m.InvoiceItem(**values))
    if not result:
        raise HTTPException(409,"The source order has no uninvoiced quantity")
    return result


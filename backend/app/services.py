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

def approve_grn(db: Session,user,grn:m.GoodsReceipt):
    if grn.status==m.DocStatus.POSTED: raise HTTPException(409,"GRN already approved")
    po=db.scalar(select(m.PurchaseOrder).where(m.PurchaseOrder.id==grn.purchase_order_id,m.PurchaseOrder.organization_id==user.organization_id).with_for_update())
    if not po or po.status not in (m.DocStatus.APPROVED,m.DocStatus.PARTIAL): raise HTTPException(409,"Purchase order is not receivable")
    po_items={x.id:x for x in po.items}
    for item in grn.items:
        source=po_items[item.purchase_order_item_id]; remaining=source.quantity-source.received_qty
        if item.accepted_qty+item.rejected_qty>remaining: raise HTTPException(422,"Receipt exceeds pending purchase quantity")
        stock=balance(db,user.organization_id,po.warehouse_id,item.product_id)
        old_value=stock.physical_qty*stock.average_cost; added=item.accepted_qty*item.unit_cost
        stock.physical_qty+=item.accepted_qty; stock.average_cost=(old_value+added)/stock.physical_qty if stock.physical_qty else ZERO; stock.version+=1; source.received_qty+=item.accepted_qty+item.rejected_qty
        db.add(m.StockMovement(organization_id=user.organization_id,warehouse_id=po.warehouse_id,product_id=item.product_id,movement_type="grn",quantity=item.accepted_qty,unit_cost=item.unit_cost,source_type="goods_receipt",source_id=grn.id,source_item_id=item.id,created_by=user.id))
    grn.status=m.DocStatus.POSTED; grn.posted_at=m.now(); po.status=m.DocStatus.COMPLETE if all(x.received_qty==x.quantity for x in po.items) else m.DocStatus.PARTIAL; audit(db,user,"grn.approve",grn)

def confirm_sales(db,user,order:m.SalesOrder,override_reason=None):
    if order.status==m.DocStatus.CONFIRMED: raise HTTPException(409,"Order already confirmed")
    if order.status!=m.DocStatus.DRAFT: raise HTTPException(409,"Order cannot be confirmed")
    customer=db.get(m.Party,order.customer_id)
    receivable=db.scalar(select(func.coalesce(func.sum(m.Invoice.outstanding),0)).where(m.Invoice.organization_id==user.organization_id,m.Invoice.party_id==order.customer_id,m.Invoice.kind=="sales",m.Invoice.status==m.DocStatus.POSTED)) or ZERO
    commitments=db.scalar(select(func.coalesce(func.sum(m.SalesOrder.total),0)).where(m.SalesOrder.organization_id==user.organization_id,m.SalesOrder.customer_id==order.customer_id,m.SalesOrder.status==m.DocStatus.CONFIRMED)) or ZERO
    projected=Decimal(receivable)+Decimal(commitments)+order.total
    if projected>customer.credit_limit and not override_reason: order.status=m.DocStatus.CREDIT_HOLD; raise HTTPException(409,{"message":"Credit limit exceeded","projected":str(projected),"limit":str(customer.credit_limit)})
    for item in sorted(order.items,key=lambda x:str(x.product_id)):
        stock=balance(db,user.organization_id,order.warehouse_id,item.product_id)
        available=stock.physical_qty-stock.reserved_qty-stock.blocked_qty
        if available<item.quantity: raise HTTPException(409,f"Insufficient stock for product {item.product_id}")
        stock.reserved_qty+=item.quantity; stock.version+=1
    order.status=m.DocStatus.CONFIRMED; order.confirmed_at=m.now(); order.override_reason=override_reason; audit(db,user,"sales_order.confirm",order,{"projected_exposure":str(projected),"override_reason":override_reason})

def cancel_sales_order(db,user,order:m.SalesOrder):
    if order.status in (m.DocStatus.DRAFT,m.DocStatus.CREDIT_HOLD):
        order.status=m.DocStatus.CANCELLED
        audit(db,user,"sales_order.cancel",order)
        return
    if order.status not in (m.DocStatus.CONFIRMED,m.DocStatus.PARTIAL):
        raise HTTPException(409,"Sales order cannot be cancelled")
    if db.scalar(select(m.Invoice.id).where(
        m.Invoice.organization_id==user.organization_id,
        m.Invoice.kind=="sales",
        m.Invoice.source_id==order.id,
    ).limit(1)):
        raise HTTPException(409,"Sales order has an invoice and cannot be cancelled")
    pending_by_product={}
    stocks={}
    for item in order.items:
        remaining=item.quantity-item.dispatched_qty
        if remaining<=0: continue
        stock=balance(db,user.organization_id,order.warehouse_id,item.product_id)
        key=item.product_id
        pending_by_product[key]=pending_by_product.get(key,ZERO)+remaining
        stocks[key]=stock
    for product_id,remaining in pending_by_product.items():
        if stocks[product_id].reserved_qty<remaining:
            raise HTTPException(409,"Reserved stock is unavailable for cancellation")
    for product_id,remaining in pending_by_product.items():
        stock=stocks[product_id]
        stock.reserved_qty-=remaining
        stock.version+=1
    order.status=m.DocStatus.CANCELLED
    audit(db,user,"sales_order.cancel",order,{"released_reservations":{str(key):str(value) for key,value in pending_by_product.items()}})

def dispatch(db,user,delivery:m.Delivery):
    if delivery.status=="dispatched": raise HTTPException(409,"Delivery already dispatched")
    order=db.scalar(select(m.SalesOrder).where(m.SalesOrder.id==delivery.sales_order_id,m.SalesOrder.organization_id==user.organization_id).with_for_update())
    if not order or order.status not in (m.DocStatus.CONFIRMED,m.DocStatus.PARTIAL): raise HTTPException(409,"Order is not dispatchable")
    items={x.id:x for x in order.items}
    cogs=ZERO
    for line in delivery.items:
        source=items[line.sales_order_item_id]; remaining=source.quantity-source.dispatched_qty
        if line.quantity>remaining: raise HTTPException(422,"Dispatch exceeds pending quantity")
        stock=balance(db,user.organization_id,order.warehouse_id,line.product_id)
        if stock.physical_qty<line.quantity or stock.reserved_qty<line.quantity: raise HTTPException(409,"Reserved stock is unavailable")
        stock.physical_qty-=line.quantity; stock.reserved_qty-=line.quantity; stock.version+=1; source.dispatched_qty+=line.quantity; cogs+=line.quantity*stock.average_cost
        db.add(m.StockMovement(organization_id=user.organization_id,warehouse_id=order.warehouse_id,product_id=line.product_id,movement_type="dispatch",quantity=-line.quantity,unit_cost=stock.average_cost,source_type="delivery",source_id=delivery.id,source_item_id=line.id,created_by=user.id))
    journal(db,user,"delivery",delivery.id,f"COGS for {delivery.number}",[("COGS",None,cogs,0),("INVENTORY",None,0,cogs)])
    delivery.status="dispatched"; delivery.dispatched_at=m.now(); order.status=m.DocStatus.COMPLETE if all(x.dispatched_qty==x.quantity for x in order.items) else m.DocStatus.PARTIAL; audit(db,user,"delivery.dispatch",delivery)

def post_invoice(db,user,invoice:m.Invoice):
    if invoice.status==m.DocStatus.POSTED: raise HTTPException(409,"Invoice already posted")
    if invoice.kind=="purchase": lines=[("GRNI",None,invoice.total,0),("AP",invoice.party_id,0,invoice.total)]
    else: lines=[("AR",invoice.party_id,invoice.total,0),("SALES",None,0,invoice.total)]
    journal(db,user,f"{invoice.kind}_invoice",invoice.id,f"Post {invoice.number}",lines); invoice.status=m.DocStatus.POSTED; invoice.outstanding=invoice.total; invoice.posted_at=m.now(); audit(db,user,"invoice.post",invoice)

def post_payment(db,user,payment:m.Payment):
    expected="sales" if payment.direction==m.PaymentDirection.RECEIPT else "purchase"
    total=ZERO
    for allocation in payment.allocations:
        inv=db.scalar(select(m.Invoice).where(m.Invoice.id==allocation.invoice_id,m.Invoice.organization_id==user.organization_id).with_for_update())
        if not inv or inv.party_id!=payment.party_id or inv.kind!=expected: raise HTTPException(422,"Invoice is not eligible for this payment")
        if allocation.amount>inv.outstanding: raise HTTPException(422,"Allocation exceeds invoice outstanding")
        inv.outstanding-=allocation.amount; total+=allocation.amount
    if total>payment.amount: raise HTTPException(422,"Allocations exceed payment amount")
    payment.allocated_amount=total
    unallocated=payment.amount-total
    if payment.direction==m.PaymentDirection.RECEIPT:
        lines=[("CASH",None,payment.amount,0)]
        if total: lines.append(("AR",payment.party_id,0,total))
        if unallocated: lines.append(("CUSTOMER_ADVANCES",payment.party_id,0,unallocated))
    else:
        lines=[("CASH",None,0,payment.amount)]
        if total: lines.append(("AP",payment.party_id,total,0))
        if unallocated: lines.append(("SUPPLIER_ADVANCES",payment.party_id,unallocated,0))
    journal(db,user,"payment",payment.id,f"Post {payment.number}",lines); audit(db,user,"payment.post",payment)

def allocate_payment(db,user,payment:m.Payment,allocations):
    if payment.organization_id!=user.organization_id:
        raise HTTPException(404,"Payment not found")
    total=sum((Decimal(item.amount) for item in allocations),ZERO)
    if payment.allocated_amount+total>payment.amount:
        raise HTTPException(422,"Allocations exceed the unallocated payment amount")

    expected="sales" if payment.direction==m.PaymentDirection.RECEIPT else "purchase"
    for item in allocations:
        existing=db.scalar(select(m.PaymentAllocation).where(
            m.PaymentAllocation.payment_id==payment.id,
            m.PaymentAllocation.invoice_id==item.invoice_id,
        ))
        if existing:
            raise HTTPException(409,"This payment is already allocated to that invoice")
        invoice=db.scalar(select(m.Invoice).where(
            m.Invoice.id==item.invoice_id,
            m.Invoice.organization_id==user.organization_id,
        ).with_for_update())
        if not invoice or invoice.party_id!=payment.party_id or invoice.kind!=expected or invoice.status!=m.DocStatus.POSTED:
            raise HTTPException(422,"Invoice is not eligible for this payment")
        if item.amount>invoice.outstanding:
            raise HTTPException(422,"Allocation exceeds invoice outstanding")

        allocation=m.PaymentAllocation(payment_id=payment.id,invoice_id=invoice.id,amount=item.amount)
        db.add(allocation)
        db.flush()
        invoice.outstanding-=item.amount
        payment.allocated_amount+=item.amount
        if payment.direction==m.PaymentDirection.RECEIPT:
            lines=[("CUSTOMER_ADVANCES",payment.party_id,item.amount,0),("AR",payment.party_id,0,item.amount)]
        else:
            lines=[("AP",payment.party_id,item.amount,0),("SUPPLIER_ADVANCES",payment.party_id,0,item.amount)]
        journal(db,user,"payment_allocation",allocation.id,f"Allocate {payment.number}",lines)
    audit(db,user,"payment.allocate",payment,{"allocated_amount":str(total)})

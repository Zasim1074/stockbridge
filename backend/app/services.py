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

def approve_grn(db: Session,user,grn:m.GoodsReceipt):
    if grn.status==m.DocStatus.POSTED: raise HTTPException(409,"GRN already approved")
    po=db.scalar(select(m.PurchaseOrder).where(m.PurchaseOrder.id==grn.purchase_order_id,m.PurchaseOrder.organization_id==user.organization_id).with_for_update())
    if not po or po.status not in (m.DocStatus.APPROVED,m.DocStatus.PARTIAL): raise HTTPException(409,"Purchase order is not receivable")
    po_items={x.id:x for x in po.items}
    received_value=ZERO
    for item in grn.items:
        source=po_items[item.purchase_order_item_id]; remaining=source.quantity-source.received_qty
        if item.accepted_qty+item.rejected_qty>remaining: raise HTTPException(422,"Receipt exceeds pending purchase quantity")
        stock=balance(db,user.organization_id,po.warehouse_id,item.product_id)
        old_value=stock.physical_qty*stock.average_cost; added=item.accepted_qty*item.unit_cost
        stock.physical_qty+=item.accepted_qty; stock.average_cost=(old_value+added)/stock.physical_qty if stock.physical_qty else ZERO; stock.version+=1; source.received_qty+=item.accepted_qty+item.rejected_qty
        received_value+=added
        db.add(m.StockMovement(organization_id=user.organization_id,warehouse_id=po.warehouse_id,product_id=item.product_id,movement_type="grn",quantity=item.accepted_qty,unit_cost=item.unit_cost,source_type="goods_receipt",source_id=grn.id,source_item_id=item.id,created_by=user.id))
    if received_value:
        journal(db,user,"goods_receipt",grn.id,f"Inventory received for {grn.number}",[("INVENTORY",None,received_value,0),("GRNI",None,0,received_value)])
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

def pick_delivery(db,user,delivery:m.Delivery):
    if delivery.status!="pending":
        raise HTTPException(409,"Delivery is not awaiting picking")
    delivery.status="picked"
    delivery.picked_at=m.now()
    audit(db,user,"delivery.pick",delivery)

def pack_delivery(db,user,delivery:m.Delivery):
    if delivery.status!="picked":
        raise HTTPException(409,"Delivery must be picked before packing")
    delivery.status="packed"
    delivery.packed_at=m.now()
    audit(db,user,"delivery.pack",delivery)

def dispatch(db,user,delivery:m.Delivery):
    if delivery.status!="packed": raise HTTPException(409,"Delivery must be packed before dispatch")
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

def fail_delivery(db,user,delivery:m.Delivery,reason:str):
    if delivery.status!="dispatched":
        raise HTTPException(409,"Only a dispatched delivery can be marked failed")
    delivery.status="failed"
    delivery.failure_reason=reason.strip()
    audit(db,user,"delivery.fail",delivery,{"reason":delivery.failure_reason})

def return_failed_delivery(db,user,delivery:m.Delivery):
    if delivery.status!="failed":
        raise HTTPException(409,"Delivery must be marked failed before returning stock")
    if db.scalar(select(m.JournalEntry.id).where(
        m.JournalEntry.organization_id==user.organization_id,
        m.JournalEntry.source_type=="delivery_return",
        m.JournalEntry.source_id==delivery.id,
    )):
        raise HTTPException(409,"Delivery stock has already been returned")
    order=db.scalar(select(m.SalesOrder).where(
        m.SalesOrder.id==delivery.sales_order_id,
        m.SalesOrder.organization_id==user.organization_id,
    ).with_for_update())
    if not order:
        raise HTTPException(404,"Sales order not found")
    order_items={item.id:item for item in order.items}
    lines=[]
    total_cost=ZERO
    for item in delivery.items:
        source=order_items.get(item.sales_order_item_id)
        if not source or source.dispatched_qty<item.quantity:
            raise HTTPException(409,"Dispatched quantity no longer matches this delivery")
        movement=db.scalar(select(m.StockMovement).where(
            m.StockMovement.organization_id==user.organization_id,
            m.StockMovement.source_type=="delivery",
            m.StockMovement.source_id==delivery.id,
            m.StockMovement.source_item_id==item.id,
        ))
        if not movement:
            raise HTTPException(409,"Original dispatch movement is missing")
        stock=balance(db,user.organization_id,order.warehouse_id,item.product_id)
        old_value=stock.physical_qty*stock.average_cost
        added_value=item.quantity*movement.unit_cost
        stock.physical_qty+=item.quantity
        stock.reserved_qty+=item.quantity
        stock.average_cost=(old_value+added_value)/stock.physical_qty if stock.physical_qty else ZERO
        stock.version+=1
        source.dispatched_qty-=item.quantity
        total_cost+=added_value
        db.add(m.StockMovement(
            organization_id=user.organization_id,warehouse_id=order.warehouse_id,
            product_id=item.product_id,movement_type="delivery_return",quantity=item.quantity,
            unit_cost=movement.unit_cost,source_type="delivery_return",source_id=delivery.id,
            source_item_id=item.id,created_by=user.id,
        ))
    journal(
        db,user,"delivery_return",delivery.id,f"Return failed delivery {delivery.number}",
        [("INVENTORY",None,total_cost,0),("COGS",None,0,total_cost)],
    )
    delivery.status="returned"
    delivery.returned_at=m.now()
    order.status=m.DocStatus.CONFIRMED if all(item.dispatched_qty==0 for item in order.items) else m.DocStatus.PARTIAL
    audit(db,user,"delivery.return_to_warehouse",delivery,{"restocked_cost":str(total_cost)})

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
    cash_account="CASH" if getattr(payment,"method",None)=="cash" else "BANK"
    if payment.direction==m.PaymentDirection.RECEIPT:
        lines=[(cash_account,None,payment.amount,0)]
        if total: lines.append(("AR",payment.party_id,0,total))
        if unallocated: lines.append(("CUSTOMER_ADVANCES",payment.party_id,0,unallocated))
    else:
        lines=[(cash_account,None,0,payment.amount)]
        if total: lines.append(("AP",payment.party_id,total,0))
        if unallocated: lines.append(("SUPPLIER_ADVANCES",payment.party_id,unallocated,0))
    journal(db,user,"payment",payment.id,f"Post {payment.number}",lines); audit(db,user,"payment.post",payment)

def approve_expense(db,user,expense:m.Expense):
    if expense.status!="submitted":
        raise HTTPException(409,"Expense is not awaiting approval")
    if user.role!=m.Role.OWNER and expense.created_by==user.id:
        raise HTTPException(409,"A different manager must approve the expense")
    category=db.scalar(select(m.ExpenseCategory).where(
        m.ExpenseCategory.id==expense.category_id,
        m.ExpenseCategory.organization_id==user.organization_id,
        m.ExpenseCategory.is_active.is_(True),
    ))
    if not category:
        raise HTTPException(409,"Expense category is unavailable")
    category_account=db.scalar(select(m.Account).where(
        m.Account.id==category.account_id,
        m.Account.organization_id==user.organization_id,
        m.Account.account_type=="expense",
    ))
    if not category_account:
        raise HTTPException(409,"Expense category must use an expense account")
    journal(
        db,user,"expense",expense.id,f"Post {expense.number}",
        [(category_account.code,None,expense.amount,0),
         ("CASH" if expense.method=="cash" else "BANK",None,0,expense.amount)],
    )
    expense.status="approved"
    expense.approved_by=user.id
    expense.posted_at=m.now()
    audit(db,user,"expense.approve",expense,{"amount":str(expense.amount)})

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

def post_return(db,user,document:m.ReturnDocument):
    if document.status!="inspected":
        raise HTTPException(409,"Return must be inspected before approval")
    invoice=db.scalar(select(m.Invoice).where(
        m.Invoice.id==document.invoice_id,
        m.Invoice.organization_id==user.organization_id,
    ).with_for_update())
    if not invoice or invoice.status!=m.DocStatus.POSTED or invoice.kind!=document.kind:
        raise HTTPException(409,"Original invoice is not eligible for return")

    return_cost=ZERO
    for item in document.items:
        invoice_item=db.scalar(select(m.InvoiceItem).where(
            m.InvoiceItem.id==item.invoice_item_id,
            m.InvoiceItem.invoice_id==invoice.id,
        ))
        if not invoice_item:
            raise HTTPException(409,"Return line no longer matches the original invoice")
        if document.kind=="sales":
            source_order=db.scalar(select(m.SalesOrder).where(
                m.SalesOrder.id==invoice.source_id,
                m.SalesOrder.organization_id==user.organization_id,
            ).with_for_update())
            source=next((line for line in source_order.items if line.id==invoice_item.sales_order_item_id),None) if source_order else None
            if not source:
                raise HTTPException(409,"Original sales order line is unavailable")
            returned=db.scalar(
                select(func.coalesce(func.sum(m.ReturnDocumentItem.quantity),0))
                .join(m.ReturnDocument,m.ReturnDocument.id==m.ReturnDocumentItem.return_id)
                .join(m.InvoiceItem,m.InvoiceItem.id==m.ReturnDocumentItem.invoice_item_id)
                .where(
                    m.ReturnDocument.organization_id==user.organization_id,
                    m.ReturnDocument.kind=="sales",
                    m.ReturnDocument.status!="cancelled",
                    m.InvoiceItem.sales_order_item_id==source.id,
                )
            ) or ZERO
            if returned>source.dispatched_qty:
                raise HTTPException(422,"Sales return exceeds dispatched quantity")
        else:
            source_order=db.scalar(select(m.PurchaseOrder).where(
                m.PurchaseOrder.id==invoice.source_id,
                m.PurchaseOrder.organization_id==user.organization_id,
            ).with_for_update())
            source=next((line for line in source_order.items if line.id==invoice_item.purchase_order_item_id),None) if source_order else None
            if not source:
                raise HTTPException(409,"Original purchase order line is unavailable")
            returned=db.scalar(
                select(func.coalesce(func.sum(m.ReturnDocumentItem.quantity),0))
                .join(m.ReturnDocument,m.ReturnDocument.id==m.ReturnDocumentItem.return_id)
                .where(
                    m.ReturnDocument.organization_id==user.organization_id,
                    m.ReturnDocument.kind=="purchase",
                    m.ReturnDocument.status!="cancelled",
                    m.ReturnDocumentItem.invoice_item_id==invoice_item.id,
                )
            ) or ZERO
            if returned>invoice_item.quantity:
                raise HTTPException(422,"Purchase return exceeds invoiced quantity")

        stock=balance(db,user.organization_id,document.warehouse_id,item.product_id)
        if document.kind=="sales":
            dispatched_qty,dispatched_cost=db.execute(
                select(
                    func.coalesce(func.sum(-m.StockMovement.quantity),0),
                    func.coalesce(func.sum(-m.StockMovement.quantity*m.StockMovement.unit_cost),0),
                )
                .join(m.DeliveryItem,m.DeliveryItem.id==m.StockMovement.source_item_id)
                .where(
                    m.StockMovement.organization_id==user.organization_id,
                    m.StockMovement.source_type=="delivery",
                    m.StockMovement.movement_type=="dispatch",
                    m.DeliveryItem.sales_order_item_id==source.id,
                )
            ).one()
            if Decimal(dispatched_qty or 0)<=0:
                raise HTTPException(409,"No dispatched stock cost exists for this return")
            unit_cost=Decimal(dispatched_cost or 0)/Decimal(dispatched_qty)
            item.unit_cost=unit_cost
            old_value=stock.physical_qty*stock.average_cost
            stock.physical_qty+=item.quantity
            stock.average_cost=(old_value+item.quantity*unit_cost)/stock.physical_qty
            if item.disposition in ("damaged","quarantined"):
                stock.blocked_qty+=item.quantity
            return_cost+=item.quantity*unit_cost
        else:
            unit_cost=stock.average_cost
            if stock.physical_qty-stock.reserved_qty<item.quantity:
                raise HTTPException(409,"Insufficient unreserved stock for purchase return")
            item.unit_cost=unit_cost
            stock.physical_qty-=item.quantity
            stock.blocked_qty-=min(stock.blocked_qty,item.quantity)
            return_cost+=item.quantity*unit_cost
        stock.version+=1
        db.add(m.StockMovement(
            organization_id=user.organization_id,
            warehouse_id=document.warehouse_id,
            product_id=item.product_id,
            movement_type=f"{document.kind}_return",
            quantity=item.quantity if document.kind=="sales" else -item.quantity,
            unit_cost=item.unit_cost,
            source_type="return",
            source_id=document.id,
            source_item_id=item.id,
            created_by=user.id,
        ))

    document.total=money(sum((item.line_total for item in document.items),ZERO))
    document.applied_amount=min(invoice.outstanding,document.total)
    invoice.outstanding-=document.applied_amount
    remaining_credit=document.total-document.applied_amount
    if document.kind=="sales":
        lines=[
            ("SALES_RETURNS",None,document.total,0),
            ("AR",document.party_id,0,document.applied_amount),
            ("CUSTOMER_ADVANCES",document.party_id,0,remaining_credit),
            ("INVENTORY",None,return_cost,0),
            ("COGS",None,0,return_cost),
        ]
    else:
        variance=document.total-return_cost
        lines=[
            ("AP",document.party_id,document.applied_amount,0),
            ("SUPPLIER_ADVANCES",document.party_id,remaining_credit,0),
            ("INVENTORY",None,0,return_cost),
            ("PURCHASE_RETURNS",None,max(-variance,ZERO),max(variance,ZERO)),
        ]
    journal(db,user,f"{document.kind}_return",document.id,f"Post return {document.number}",lines)
    document.status="posted"
    document.approved_by=user.id
    document.posted_at=m.now()
    audit(db,user,f"{document.kind}_return.post",document,{
        "invoice_id":str(invoice.id),
        "amount":str(document.total),
        "applied_amount":str(document.applied_amount),
        "inventory_cost":str(money(return_cost)),
    })

def refund_customer_return(db,user,document:m.ReturnDocument,amount,method,reference=None):
    if document.organization_id!=user.organization_id or document.kind!="sales" or document.status!="posted":
        raise HTTPException(409,"Only posted sales returns can be refunded")
    available=document.total-document.applied_amount-document.refunded_amount
    if amount>available:
        raise HTTPException(422,{"message":"Refund exceeds the unapplied credit-note balance","available":str(available)})
    refund=m.CustomerRefund(
        organization_id=user.organization_id,
        return_id=document.id,
        amount=amount,
        method=method,
        reference=reference,
        created_by=user.id,
    )
    db.add(refund)
    db.flush()
    cash_account="CASH" if method=="cash" else "BANK"
    journal(db,user,"customer_refund",refund.id,f"Refund for return {document.number}",[
        ("CUSTOMER_ADVANCES",document.party_id,amount,0),
        (cash_account,None,0,amount),
    ])
    document.refunded_amount+=amount
    audit(db,user,"customer_refund.post",refund,{"return_id":str(document.id),"amount":str(amount)})
    return refund

def reverse_payment(db,user,payment:m.Payment,reason:str):
    if payment.organization_id!=user.organization_id:
        raise HTTPException(404,"Payment not found")
    if db.scalar(select(m.FinancialReversal.id).where(
        m.FinancialReversal.organization_id==user.organization_id,
        m.FinancialReversal.source_type=="payment",
        m.FinancialReversal.source_id==payment.id,
    )):
        raise HTTPException(409,"Payment has already been reversed")
    allocation_ids=[allocation.id for allocation in payment.allocations]
    query=select(m.JournalEntry,m.JournalLine,m.Account).join(
        m.JournalLine,m.JournalLine.journal_entry_id==m.JournalEntry.id,
    ).join(m.Account,m.Account.id==m.JournalLine.account_id).where(
        m.JournalEntry.organization_id==user.organization_id,
        (m.JournalEntry.source_type=="payment") & (m.JournalEntry.source_id==payment.id)
        | ((m.JournalEntry.source_type=="payment_allocation") & m.JournalEntry.source_id.in_(allocation_ids))
    )
    original_rows=db.execute(query).all()
    if not original_rows:
        raise HTTPException(409,"Payment has no posted journal entry")

    totals={}
    original_entry_ids=set()
    for entry,line,account_row in original_rows:
        original_entry_ids.add(entry.id)
        key=(account_row.code,line.party_id)
        debit,credit=totals.get(key,(ZERO,ZERO))
        totals[key]=(debit+line.debit,credit+line.credit)
    reversal_lines=[
        (code,party,credit,debit)
        for (code,party),(debit,credit) in totals.items()
        if debit or credit
    ]
    for allocation in payment.allocations:
        invoice=db.scalar(select(m.Invoice).where(
            m.Invoice.id==allocation.invoice_id,
            m.Invoice.organization_id==user.organization_id,
        ).with_for_update())
        if not invoice:
            raise HTTPException(409,"A payment allocation references a missing invoice")
        invoice.outstanding+=allocation.amount
        if invoice.outstanding>invoice.total:
            raise HTTPException(409,"Reversal would exceed the original invoice balance")

    reversal=m.FinancialReversal(
        organization_id=user.organization_id,
        source_type="payment",
        source_id=payment.id,
        reason=reason,
        created_by=user.id,
    )
    db.add(reversal)
    db.flush()
    journal(db,user,"financial_reversal",reversal.id,f"Reverse payment {payment.number}",reversal_lines)
    audit(db,user,"payment.reverse",payment,{
        "reversal_id":str(reversal.id),
        "reason":reason,
        "original_journals":[str(value) for value in original_entry_ids],
    })
    return reversal

def dispatch_stock_transfer(db,user,transfer:m.StockTransfer):
    if transfer.status!="draft":
        raise HTTPException(409,"Transfer is not awaiting dispatch")
    total_value=ZERO
    for item in sorted(transfer.items,key=lambda line:str(line.product_id)):
        stock=balance(db,user.organization_id,transfer.from_warehouse_id,item.product_id)
        if stock.physical_qty-stock.reserved_qty-stock.blocked_qty<item.quantity:
            raise HTTPException(409,f"Insufficient available stock for product {item.product_id}")
        item.unit_cost=stock.average_cost
        value=money(item.quantity*item.unit_cost)
        total_value+=value
        stock.physical_qty-=item.quantity
        stock.version+=1
        db.add(m.StockMovement(
            organization_id=user.organization_id,
            warehouse_id=transfer.from_warehouse_id,
            product_id=item.product_id,
            movement_type="transfer_dispatch",
            quantity=-item.quantity,
            unit_cost=item.unit_cost,
            source_type="warehouse_transfer_out",
            source_id=transfer.id,
            source_item_id=item.id,
            created_by=user.id,
        ))
    if total_value:
        journal(db,user,"warehouse_transfer_out",transfer.id,f"Dispatch {transfer.number}",[
            ("INVENTORY_TRANSIT",None,total_value,0),
            ("INVENTORY",None,0,total_value),
        ])
    transfer.status="in_transit"
    transfer.dispatched_at=m.now()
    audit(db,user,"stock_transfer.dispatch",transfer,{"value":str(total_value)})

def receive_stock_transfer(db,user,transfer:m.StockTransfer):
    if transfer.status!="in_transit":
        raise HTTPException(409,"Transfer is not in transit")
    total_value=ZERO
    for item in transfer.items:
        stock=balance(db,user.organization_id,transfer.to_warehouse_id,item.product_id)
        old_value=stock.physical_qty*stock.average_cost
        received_value=item.quantity*item.unit_cost
        stock.physical_qty+=item.quantity
        stock.average_cost=(old_value+received_value)/stock.physical_qty if stock.physical_qty else ZERO
        stock.version+=1
        value=money(received_value)
        total_value+=value
        db.add(m.StockMovement(
            organization_id=user.organization_id,
            warehouse_id=transfer.to_warehouse_id,
            product_id=item.product_id,
            movement_type="transfer_receipt",
            quantity=item.quantity,
            unit_cost=item.unit_cost,
            source_type="warehouse_transfer_in",
            source_id=transfer.id,
            source_item_id=item.id,
            created_by=user.id,
        ))
    if total_value:
        journal(db,user,"warehouse_transfer_in",transfer.id,f"Receive {transfer.number}",[
            ("INVENTORY",None,total_value,0),
            ("INVENTORY_TRANSIT",None,0,total_value),
        ])
    transfer.status="received"
    transfer.received_at=m.now()
    audit(db,user,"stock_transfer.receive",transfer,{"value":str(total_value)})

def approve_stock_adjustment(db,user,adjustment:m.StockAdjustment):
    if adjustment.status!="submitted":
        raise HTTPException(409,"Adjustment is not awaiting approval")
    increases=ZERO
    decreases=ZERO
    for item in sorted(adjustment.items,key=lambda line:str(line.product_id)):
        stock=balance(db,user.organization_id,adjustment.warehouse_id,item.product_id)
        product=db.scalar(select(m.Product).where(
            m.Product.id==item.product_id,
            m.Product.organization_id==user.organization_id,
        ))
        if not product:
            raise HTTPException(422,"Adjustment product is outside this organization")
        item.unit_cost=stock.average_cost or product.standard_cost
        new_physical=stock.physical_qty+item.quantity_delta
        new_blocked=stock.blocked_qty+item.blocked_delta
        if new_physical<0 or new_blocked<0 or new_blocked+stock.reserved_qty>new_physical:
            raise HTTPException(409,"Adjustment would make stock, reservations, or blocked quantities invalid")
        if item.quantity_delta<0 and stock.physical_qty-stock.reserved_qty-stock.blocked_qty < -item.quantity_delta:
            raise HTTPException(409,"Cannot adjust below reserved or blocked stock")
        if item.blocked_delta>0 and item.disposition=="resalable":
            raise HTTPException(422,"Blocked stock must be classified as damaged or quarantined")
        if item.blocked_delta<0 and item.disposition!="resalable":
            raise HTTPException(422,"Unblocking stock must set its disposition to resalable")
        old_value=stock.physical_qty*stock.average_cost
        added_value=max(item.quantity_delta,ZERO)*item.unit_cost
        stock.physical_qty=new_physical
        stock.blocked_qty=new_blocked
        if item.quantity_delta>0:
            stock.average_cost=(old_value+added_value)/new_physical if new_physical else ZERO
            increases+=money(added_value)
        elif item.quantity_delta<0:
            decreases+=money(-item.quantity_delta*item.unit_cost)
        stock.version+=1
        db.add(m.StockMovement(
            organization_id=user.organization_id,
            warehouse_id=adjustment.warehouse_id,
            product_id=item.product_id,
            movement_type="stock_adjustment" if item.quantity_delta else "stock_status_change",
            quantity=item.quantity_delta,
            unit_cost=item.unit_cost,
            source_type="stock_adjustment",
            source_id=adjustment.id,
            source_item_id=item.id,
            created_by=user.id,
        ))
    if increases or decreases:
        journal(db,user,"stock_adjustment",adjustment.id,f"Post {adjustment.number}",[
            ("INVENTORY",None,increases,decreases),
            ("STOCK_ADJUSTMENTS",None,decreases,increases),
        ])
    adjustment.status="posted"
    adjustment.approved_by=user.id
    adjustment.posted_at=m.now()
    audit(db,user,"stock_adjustment.approve",adjustment,{"reason":adjustment.reason})

def reconcile_stock_count(db,user,count:m.StockCount):
    if count.status!="counting":
        raise HTTPException(409,"Stock count has already been reconciled")
    increases=ZERO
    decreases=ZERO
    for item in sorted(count.items,key=lambda line:str(line.product_id)):
        stock=balance(db,user.organization_id,count.warehouse_id,item.product_id)
        if stock.version!=item.snapshot_version:
            raise HTTPException(409,f"Stock changed for product {item.product_id}; recount before reconciliation")
        delta=item.counted_qty-item.snapshot_qty
        if delta<0 and item.counted_qty<stock.reserved_qty+stock.blocked_qty:
            raise HTTPException(409,"Counted stock is below reserved or blocked quantity")
        product=db.scalar(select(m.Product).where(
            m.Product.id==item.product_id,
            m.Product.organization_id==user.organization_id,
        ))
        if not product:
            raise HTTPException(422,"Count product is outside this organization")
        unit_cost=stock.average_cost or product.standard_cost
        old_value=stock.physical_qty*stock.average_cost
        added_value=max(delta,ZERO)*unit_cost
        stock.physical_qty=item.counted_qty
        if delta>0:
            stock.average_cost=(old_value+added_value)/stock.physical_qty if stock.physical_qty else ZERO
            increases+=money(added_value)
        elif delta<0:
            decreases+=money(-delta*unit_cost)
        if delta:
            stock.version+=1
            db.add(m.StockMovement(
                organization_id=user.organization_id,
                warehouse_id=count.warehouse_id,
                product_id=item.product_id,
                movement_type="stock_count_gain" if delta>0 else "stock_count_loss",
                quantity=delta,
                unit_cost=unit_cost,
                source_type="stock_count",
                source_id=count.id,
                source_item_id=item.id,
                created_by=user.id,
            ))
    if increases or decreases:
        journal(db,user,"stock_count",count.id,f"Reconcile {count.number}",[
            ("INVENTORY",None,increases,decreases),
            ("STOCK_ADJUSTMENTS",None,decreases,increases),
        ])
    count.status="reconciled"
    count.reconciled_by=user.id
    count.reconciled_at=m.now()
    audit(db,user,"stock_count.reconcile",count,{"reason":count.reason})

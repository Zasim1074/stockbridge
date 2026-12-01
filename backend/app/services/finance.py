from app.services.common import *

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


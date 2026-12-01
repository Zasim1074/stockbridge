from app.services.common import *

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


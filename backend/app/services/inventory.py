from app.services.common import *
from uuid import uuid4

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

def receive_stock_transfer(db,user,transfer:m.StockTransfer,receipt_quantities=None):
    if transfer.status not in ("in_transit","partially_received"):
        raise HTTPException(409,"Transfer is not in transit")
    remaining_by_item={
        item.id:item.quantity-item.received_qty
        for item in transfer.items
        if item.quantity>item.received_qty
    }
    if receipt_quantities is None:
        receipt_quantities=remaining_by_item.copy()
    if not receipt_quantities:
        raise HTTPException(409,"Transfer has no outstanding quantities to receive")
    for item_id,quantity in receipt_quantities.items():
        remaining=remaining_by_item.get(item_id)
        if remaining is None:
            raise HTTPException(422,"Receipt line is not part of this transfer or is already complete")
        if quantity<=0 or quantity>remaining:
            raise HTTPException(422,"Receipt quantity must be positive and cannot exceed the outstanding quantity")

    received_at=m.now()
    receipt=m.StockTransferReceipt(
        id=uuid4(),
        organization_id=user.organization_id,
        transfer_id=transfer.id,
        number=sequence(db,user.organization_id,"TRR"),
        received_at=received_at,
        created_by=user.id,
    )
    transfer.receipts.append(receipt)
    db.add(receipt)
    db.flush()
    total_value=ZERO
    receipt_lines=[]
    for item in sorted(transfer.items,key=lambda line:str(line.id)):
        quantity=receipt_quantities.get(item.id)
        if quantity is None:
            continue
        stock=balance(db,user.organization_id,transfer.to_warehouse_id,item.product_id)
        old_value=stock.physical_qty*stock.average_cost
        received_value=quantity*item.unit_cost
        stock.physical_qty+=quantity
        stock.average_cost=(old_value+received_value)/stock.physical_qty if stock.physical_qty else ZERO
        stock.version+=1
        value=money(received_value)
        total_value+=value
        item.received_qty+=quantity
        receipt_line=m.StockTransferReceiptItem(
            id=uuid4(),
            transfer_item_id=item.id,
            received_qty=quantity,
        )
        receipt.items.append(receipt_line)
        receipt_lines.append(receipt_line)
        db.add(m.StockMovement(
            organization_id=user.organization_id,
            warehouse_id=transfer.to_warehouse_id,
            product_id=item.product_id,
            movement_type="transfer_receipt",
            quantity=quantity,
            unit_cost=item.unit_cost,
            source_type="warehouse_transfer_in",
            source_id=receipt.id,
            source_item_id=receipt_line.id,
            created_by=user.id,
        ))
    if total_value:
        journal(db,user,"warehouse_transfer_receipt",receipt.id,f"Receive {transfer.number} ({receipt.number})",[
            ("INVENTORY",None,total_value,0),
            ("INVENTORY_TRANSIT",None,0,total_value),
        ])
    complete=all(item.received_qty==item.quantity for item in transfer.items)
    transfer.status="received" if complete else "partially_received"
    transfer.received_at=received_at if complete else None
    audit(db,user,"stock_transfer.receive",transfer,{
        "receipt_id":str(receipt.id),
        "receipt_number":receipt.number,
        "items":[{"transfer_item_id":str(row.transfer_item_id),"received_qty":str(row.received_qty)} for row in receipt_lines],
        "value":str(total_value),
    })
    return receipt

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

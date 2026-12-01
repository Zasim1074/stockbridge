from app.services.common import *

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


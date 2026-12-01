import logging
import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4
from fastapi import APIRouter, Cookie, Depends, File, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session
from app import models as m, schemas as s, services as svc
from app.services import reporting
from app.core.config import settings
from app.db.session import get_db
from app.core.dependencies import allow, current_user
from app.core.security import decode, hash_password, token, token_hash, verify_password

router = APIRouter()
@router.get("/api/v1/purchase-orders")
def purchase_orders(db:Session=Depends(get_db),user:m.User=Depends(current_user)): return db.scalars(select(m.PurchaseOrder).where(m.PurchaseOrder.organization_id==user.organization_id).order_by(m.PurchaseOrder.created_at.desc())).all()
@router.post("/api/v1/purchase-orders",status_code=201)
def create_po(data:s.OrderIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.PURCHASE))):
    row=m.PurchaseOrder(organization_id=user.organization_id,number=svc.sequence(db,user.organization_id,"PO"),supplier_id=data.party_id,warehouse_id=data.warehouse_id,created_by=user.id,total=svc.order_total(data.items))
    for i in data.items: row.items.append(m.PurchaseOrderItem(product_id=i.product_id,quantity=i.quantity,unit_price=i.unit_price,tax_rate=i.tax_rate,line_total=svc.money(i.quantity*i.unit_price*(1+i.tax_rate/100))))
    db.add(row); db.flush(); svc.audit(db,user,"purchase_order.create",row); db.commit(); return row
@router.put("/api/v1/purchase-orders/{id}")
def update_po(id:UUID,data:s.OrderIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.PURCHASE))):
    row=db.scalar(select(m.PurchaseOrder).where(m.PurchaseOrder.id==id,m.PurchaseOrder.organization_id==user.organization_id).with_for_update())
    if not row or row.status!=m.DocStatus.DRAFT: raise HTTPException(409,"Only draft purchase orders can be edited")
    row.supplier_id=data.party_id; row.warehouse_id=data.warehouse_id; row.total=svc.order_total(data.items); row.items.clear()
    for i in data.items: row.items.append(m.PurchaseOrderItem(product_id=i.product_id,quantity=i.quantity,unit_price=i.unit_price,tax_rate=i.tax_rate,line_total=svc.money(i.quantity*i.unit_price*(1+i.tax_rate/100))))
    svc.audit(db,user,"purchase_order.update",row); db.commit(); return row
@router.post("/api/v1/purchase-orders/{id}/approve")
def approve_po(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.PURCHASE))):
    row=db.scalar(select(m.PurchaseOrder).where(m.PurchaseOrder.id==id,m.PurchaseOrder.organization_id==user.organization_id).with_for_update())
    if not row or row.status!=m.DocStatus.DRAFT: raise HTTPException(409,"Purchase order cannot be approved")
    row.status=m.DocStatus.APPROVED; svc.audit(db,user,"purchase_order.approve",row); db.commit(); return row
@router.post("/api/v1/purchase-orders/{id}/cancel")
def cancel_po(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.PURCHASE))):
    row=db.scalar(select(m.PurchaseOrder).where(m.PurchaseOrder.id==id,m.PurchaseOrder.organization_id==user.organization_id).with_for_update())
    if not row or row.status not in (m.DocStatus.DRAFT,m.DocStatus.APPROVED) or any(item.received_qty>0 for item in row.items): raise HTTPException(409,"Purchase order cannot be cancelled")
    row.status=m.DocStatus.CANCELLED; svc.audit(db,user,"purchase_order.cancel",row); db.commit(); return row
@router.post("/api/v1/goods-receipts",status_code=201)
def create_grn(data:s.ReceiptIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.INVENTORY,m.Role.PURCHASE))):
    po=db.get(m.PurchaseOrder,data.purchase_order_id)
    if not po or po.organization_id!=user.organization_id: raise HTTPException(404,"Purchase order not found")
    source={x.id:x for x in po.items}; row=m.GoodsReceipt(organization_id=user.organization_id,number=svc.sequence(db,user.organization_id,"GRN"),purchase_order_id=po.id,created_by=user.id)
    for i in data.items:
        if i.purchase_order_item_id not in source: raise HTTPException(422,"Invalid purchase order line")
        x=source[i.purchase_order_item_id]; row.items.append(m.GoodsReceiptItem(purchase_order_item_id=x.id,product_id=x.product_id,received_qty=i.accepted_qty+i.rejected_qty,accepted_qty=i.accepted_qty,rejected_qty=i.rejected_qty,unit_cost=x.unit_price))
    db.add(row); db.flush(); svc.audit(db,user,"grn.create",row); db.commit(); return row
@router.get("/api/v1/goods-receipts")
def goods_receipts(db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    return db.scalars(select(m.GoodsReceipt).where(m.GoodsReceipt.organization_id==user.organization_id).order_by(m.GoodsReceipt.id.desc())).all()
@router.post("/api/v1/goods-receipts/{id}/approve")
def approve_grn(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.INVENTORY))):
    row=db.scalar(select(m.GoodsReceipt).where(m.GoodsReceipt.id==id,m.GoodsReceipt.organization_id==user.organization_id).with_for_update())
    if not row: raise HTTPException(404,"GRN not found")
    svc.approve_grn(db,user,row); db.commit(); return row


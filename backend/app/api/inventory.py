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
from app.core.dependencies import allow, staff_user
from app.core.security import decode, hash_password, token, token_hash, verify_password

router = APIRouter()
@router.get("/api/v1/inventory/balances")
def inventory(db:Session=Depends(get_db),user:m.User=Depends(staff_user)):
    rows=db.execute(select(m.StockBalance,m.Product,m.Warehouse).join(m.Product,m.Product.id==m.StockBalance.product_id).join(m.Warehouse,m.Warehouse.id==m.StockBalance.warehouse_id).where(m.StockBalance.organization_id==user.organization_id).order_by(m.Product.name)).all()
    return [{"id":str(b.id),"sku":p.sku,"product":p.name,"warehouse":w.name,"physical":b.physical_qty,"reserved":b.reserved_qty,"blocked":b.blocked_qty,"available":b.physical_qty-b.reserved_qty-b.blocked_qty,"average_cost":b.average_cost,"value":svc.money(b.physical_qty*b.average_cost),"reorder_point":p.reorder_point} for b,p,w in rows]
@router.get("/api/v1/inventory/movements")
def stock_movements(product_id:UUID|None=None,warehouse_id:UUID|None=None,page_no:int=Query(1,alias="page",ge=1),size:int=Query(50,le=200),db:Session=Depends(get_db),user:m.User=Depends(staff_user)):
    stmt=select(m.StockMovement).where(m.StockMovement.organization_id==user.organization_id)
    if product_id: stmt=stmt.where(m.StockMovement.product_id==product_id)
    if warehouse_id: stmt=stmt.where(m.StockMovement.warehouse_id==warehouse_id)
    return page(stmt.order_by(m.StockMovement.created_at.desc(),m.StockMovement.id.desc()),db,page_no,size)

@router.get("/api/v1/inventory/reorder-suggestions")
def reorder_suggestions(db:Session=Depends(get_db),user:m.User=Depends(staff_user)):
    rows=db.execute(
        select(m.StockBalance,m.Product,m.Warehouse)
        .join(m.Product,m.Product.id==m.StockBalance.product_id)
        .join(m.Warehouse,m.Warehouse.id==m.StockBalance.warehouse_id)
        .where(
            m.StockBalance.organization_id==user.organization_id,
            m.Product.is_active.is_(True),
            m.Product.reorder_point>0,
            m.StockBalance.physical_qty-m.StockBalance.reserved_qty-m.StockBalance.blocked_qty<=m.Product.reorder_point,
        )
        .order_by(m.Product.name,m.Warehouse.name)
    ).all()
    return [{
        "product_id":str(product.id),"sku":product.sku,"product":product.name,
        "warehouse_id":str(warehouse.id),"warehouse":warehouse.name,
        "available":balance.physical_qty-balance.reserved_qty-balance.blocked_qty,
        "reorder_point":product.reorder_point,
        "suggested_quantity":max(product.reorder_point-(balance.physical_qty-balance.reserved_qty-balance.blocked_qty),Decimal("0")),
    } for balance,product,warehouse in rows]

@router.get("/api/v1/inventory/transfers",response_model=list[s.StockTransferOut])
def stock_transfers(db:Session=Depends(get_db),user:m.User=Depends(staff_user)):
    return db.scalars(select(m.StockTransfer).where(
        m.StockTransfer.organization_id==user.organization_id,
    ).order_by(m.StockTransfer.id.desc())).all()

@router.post("/api/v1/inventory/transfers",response_model=s.StockTransferOut,status_code=201)
def create_stock_transfer(data:s.StockTransferIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.INVENTORY,m.Role.WAREHOUSE))):
    if data.from_warehouse_id==data.to_warehouse_id:
        raise HTTPException(422,"Source and destination warehouses must differ")
    warehouses=db.scalars(select(m.Warehouse).where(
        m.Warehouse.organization_id==user.organization_id,
        m.Warehouse.id.in_([data.from_warehouse_id,data.to_warehouse_id]),
    )).all()
    if len(warehouses)!=2:
        raise HTTPException(404,"Warehouse not found")
    if len({line.product_id for line in data.items})!=len(data.items):
        raise HTTPException(422,"A product may only appear once in a transfer")
    products=set(db.scalars(select(m.Product.id).where(
        m.Product.organization_id==user.organization_id,
        m.Product.id.in_([line.product_id for line in data.items]),
        m.Product.is_active.is_(True),
    )).all())
    if products!={line.product_id for line in data.items}:
        raise HTTPException(422,"Transfer contains an inactive or out-of-organization product")
    transfer=m.StockTransfer(
        organization_id=user.organization_id,
        number=svc.sequence(db,user.organization_id,"TRF"),
        from_warehouse_id=data.from_warehouse_id,
        to_warehouse_id=data.to_warehouse_id,
        created_by=user.id,
        items=[m.StockTransferItem(product_id=line.product_id,quantity=line.quantity) for line in data.items],
    )
    db.add(transfer); db.flush(); svc.audit(db,user,"stock_transfer.create",transfer); db.commit(); return transfer

@router.post("/api/v1/inventory/transfers/{id}/dispatch",response_model=s.StockTransferOut)
def dispatch_stock_transfer(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.INVENTORY))):
    transfer=db.scalar(select(m.StockTransfer).where(
        m.StockTransfer.id==id,m.StockTransfer.organization_id==user.organization_id,
    ).with_for_update())
    if not transfer:
        raise HTTPException(404,"Stock transfer not found")
    try:
        svc.dispatch_stock_transfer(db,user,transfer)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return transfer

@router.post("/api/v1/inventory/transfers/{id}/receive",response_model=s.StockTransferOut)
def receive_stock_transfer(id:UUID,data:s.StockTransferReceiptIn|None=None,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.INVENTORY,m.Role.WAREHOUSE))):
    transfer=db.scalar(select(m.StockTransfer).where(
        m.StockTransfer.id==id,m.StockTransfer.organization_id==user.organization_id,
    ).with_for_update())
    if not transfer:
        raise HTTPException(404,"Stock transfer not found")
    receipt_quantities=None
    if data is not None:
        item_ids=[line.transfer_item_id for line in data.items]
        if len(set(item_ids))!=len(item_ids):
            raise HTTPException(422,"A transfer line may only appear once in a receipt")
        receipt_quantities={line.transfer_item_id:line.quantity for line in data.items}
    try:
        svc.receive_stock_transfer(db,user,transfer,receipt_quantities)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return transfer

@router.get("/api/v1/inventory/adjustments",response_model=list[s.StockAdjustmentOut])
def stock_adjustments(db:Session=Depends(get_db),user:m.User=Depends(staff_user)):
    return db.scalars(select(m.StockAdjustment).where(
        m.StockAdjustment.organization_id==user.organization_id,
    ).order_by(m.StockAdjustment.created_at.desc())).all()

@router.post("/api/v1/inventory/adjustments",response_model=s.StockAdjustmentOut,status_code=201)
def create_stock_adjustment(data:s.StockAdjustmentIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.INVENTORY,m.Role.WAREHOUSE))):
    warehouse=db.scalar(select(m.Warehouse.id).where(
        m.Warehouse.id==data.warehouse_id,m.Warehouse.organization_id==user.organization_id,
    ))
    if not warehouse:
        raise HTTPException(404,"Warehouse not found")
    product_ids=[line.product_id for line in data.items]
    if len(set(product_ids))!=len(product_ids):
        raise HTTPException(422,"A product may only appear once in an adjustment")
    valid_products=set(db.scalars(select(m.Product.id).where(
        m.Product.organization_id==user.organization_id,m.Product.id.in_(product_ids),
    )).all())
    if valid_products!=set(product_ids):
        raise HTTPException(422,"Adjustment contains an out-of-organization product")
    items=[]
    for line in data.items:
        blocked_delta=line.blocked_delta
        if line.quantity_delta>0 and line.disposition in ("damaged","quarantined") and not blocked_delta:
            blocked_delta=line.quantity_delta
        items.append(m.StockAdjustmentItem(
            product_id=line.product_id,
            quantity_delta=line.quantity_delta,
            blocked_delta=blocked_delta,
            disposition=line.disposition,
            reason=line.reason,
        ))
    adjustment=m.StockAdjustment(
        organization_id=user.organization_id,
        number=svc.sequence(db,user.organization_id,"ADJ"),
        warehouse_id=data.warehouse_id,
        reason=data.reason,
        created_by=user.id,
        items=items,
    )
    db.add(adjustment); db.flush(); svc.audit(db,user,"stock_adjustment.create",adjustment,{"reason":data.reason}); db.commit(); return adjustment

@router.post("/api/v1/inventory/adjustments/{id}/approve",response_model=s.StockAdjustmentOut)
def approve_stock_adjustment(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.INVENTORY))):
    adjustment=db.scalar(select(m.StockAdjustment).where(
        m.StockAdjustment.id==id,m.StockAdjustment.organization_id==user.organization_id,
    ).with_for_update())
    if not adjustment:
        raise HTTPException(404,"Stock adjustment not found")
    if user.role!=m.Role.OWNER and adjustment.created_by==user.id:
        raise HTTPException(409,"A different inventory manager must approve the adjustment")
    try:
        svc.approve_stock_adjustment(db,user,adjustment)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return adjustment

@router.get("/api/v1/inventory/counts",response_model=list[s.StockCountOut])
def stock_counts(db:Session=Depends(get_db),user:m.User=Depends(staff_user)):
    return db.scalars(select(m.StockCount).where(
        m.StockCount.organization_id==user.organization_id,
    ).order_by(m.StockCount.created_at.desc())).all()

@router.post("/api/v1/inventory/counts",response_model=s.StockCountOut,status_code=201)
def create_stock_count(data:s.StockCountIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.INVENTORY,m.Role.WAREHOUSE))):
    warehouse=db.scalar(select(m.Warehouse.id).where(
        m.Warehouse.id==data.warehouse_id,m.Warehouse.organization_id==user.organization_id,
    ))
    if not warehouse:
        raise HTTPException(404,"Warehouse not found")
    product_ids=[line.product_id for line in data.items]
    if len(set(product_ids))!=len(product_ids):
        raise HTTPException(422,"A product may only appear once in a stock count")
    valid_products=set(db.scalars(select(m.Product.id).where(
        m.Product.organization_id==user.organization_id,m.Product.id.in_(product_ids),
    )).all())
    if valid_products!=set(product_ids):
        raise HTTPException(422,"Count contains an out-of-organization product")
    count=m.StockCount(
        organization_id=user.organization_id,
        number=svc.sequence(db,user.organization_id,"CNT"),
        warehouse_id=data.warehouse_id,
        reason=data.reason,
        created_by=user.id,
    )
    for line in data.items:
        stock=svc.balance(db,user.organization_id,data.warehouse_id,line.product_id)
        count.items.append(m.StockCountItem(
            product_id=line.product_id,
            snapshot_qty=stock.physical_qty,
            counted_qty=line.counted_qty,
            snapshot_version=stock.version,
        ))
    db.add(count); db.flush(); svc.audit(db,user,"stock_count.create",count,{"reason":data.reason}); db.commit(); return count

@router.post("/api/v1/inventory/counts/{id}/reconcile",response_model=s.StockCountOut)
def reconcile_stock_count(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.INVENTORY))):
    count=db.scalar(select(m.StockCount).where(
        m.StockCount.id==id,m.StockCount.organization_id==user.organization_id,
    ).with_for_update())
    if not count:
        raise HTTPException(404,"Stock count not found")
    if user.role!=m.Role.OWNER and count.created_by==user.id:
        raise HTTPException(409,"A different inventory manager must reconcile the count")
    try:
        svc.reconcile_stock_count(db,user,count)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return count

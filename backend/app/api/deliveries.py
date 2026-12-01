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
@router.post("/api/v1/deliveries",status_code=201)
def create_delivery(data:s.DeliveryIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.WAREHOUSE,m.Role.SALES))):
    so=db.get(m.SalesOrder,data.sales_order_id)
    if not so or so.organization_id!=user.organization_id: raise HTTPException(404,"Sales order not found")
    items={x.id:x for x in so.items}; row=m.Delivery(organization_id=user.organization_id,number=svc.sequence(db,user.organization_id,"DEL"),sales_order_id=so.id,created_by=user.id)
    for i in data.items:
        if i.sales_order_item_id not in items: raise HTTPException(422,"Invalid sales order line")
        row.items.append(m.DeliveryItem(sales_order_item_id=i.sales_order_item_id,product_id=items[i.sales_order_item_id].product_id,quantity=i.quantity))
    db.add(row); db.flush(); svc.audit(db,user,"delivery.create",row); db.commit(); return row
@router.get("/api/v1/deliveries")
def deliveries(db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    return db.scalars(select(m.Delivery).where(m.Delivery.organization_id==user.organization_id).order_by(m.Delivery.dispatched_at.desc().nullslast(),m.Delivery.id.desc())).all()
@router.post("/api/v1/deliveries/{id}/pick")
def pick_delivery(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.WAREHOUSE))):
    row=db.scalar(select(m.Delivery).where(m.Delivery.id==id,m.Delivery.organization_id==user.organization_id).with_for_update())
    if not row: raise HTTPException(404,"Delivery not found")
    svc.pick_delivery(db,user,row); db.commit(); return row
@router.post("/api/v1/deliveries/{id}/pack")
def pack_delivery(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.WAREHOUSE))):
    row=db.scalar(select(m.Delivery).where(m.Delivery.id==id,m.Delivery.organization_id==user.organization_id).with_for_update())
    if not row: raise HTTPException(404,"Delivery not found")
    svc.pack_delivery(db,user,row); db.commit(); return row
@router.post("/api/v1/deliveries/{id}/dispatch")
def dispatch(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.WAREHOUSE))):
    row=db.scalar(select(m.Delivery).where(m.Delivery.id==id,m.Delivery.organization_id==user.organization_id).with_for_update())
    if not row: raise HTTPException(404,"Delivery not found")
    svc.dispatch(db,user,row); db.commit(); return row
@router.post("/api/v1/deliveries/{id}/fail")
def fail_delivery(id:UUID,data:s.DeliveryFailureIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.DELIVERY,m.Role.WAREHOUSE))):
    row=db.scalar(select(m.Delivery).where(m.Delivery.id==id,m.Delivery.organization_id==user.organization_id).with_for_update())
    if not row: raise HTTPException(404,"Delivery not found")
    reason=data.reason.strip()
    if len(reason)<5: raise HTTPException(422,"Failure reason must contain at least five characters")
    svc.fail_delivery(db,user,row,reason); db.commit(); return row
@router.post("/api/v1/deliveries/{id}/return-to-warehouse")
def return_delivery_to_warehouse(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.WAREHOUSE))):
    row=db.scalar(select(m.Delivery).where(m.Delivery.id==id,m.Delivery.organization_id==user.organization_id).with_for_update())
    if not row: raise HTTPException(404,"Delivery not found")
    try:
        svc.return_failed_delivery(db,user,row)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return row
@router.post("/api/v1/deliveries/{id}/complete")
def complete_delivery(id:UUID,data:s.CompleteDelivery,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.DELIVERY,m.Role.WAREHOUSE))):
    row=db.scalar(select(m.Delivery).where(m.Delivery.id==id,m.Delivery.organization_id==user.organization_id).with_for_update())
    if not row or row.status!="dispatched": raise HTTPException(409,"Delivery is not dispatched")
    row.status="delivered"; row.delivered_at=m.now(); row.recipient_name=data.recipient_name; svc.audit(db,user,"delivery.complete",row); db.commit(); return row
@router.post("/api/v1/deliveries/{id}/collections",response_model=s.DeliveryCollectionOut,status_code=201)
def record_delivery_collection(id:UUID,data:s.DeliveryCollectionIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.DELIVERY))):
    delivery=db.scalar(select(m.Delivery).where(
        m.Delivery.id==id,m.Delivery.organization_id==user.organization_id,
    ).with_for_update())
    if not delivery:
        raise HTTPException(404,"Delivery not found")
    existing=db.scalar(select(m.DeliveryCollection).where(
        m.DeliveryCollection.organization_id==user.organization_id,
        m.DeliveryCollection.idempotency_key==data.idempotency_key,
    ))
    if existing:
        if (existing.delivery_id!=delivery.id or existing.amount!=data.amount
                or existing.method!=data.method or existing.reference!=data.reference):
            raise HTTPException(409,"Idempotency key was already used for a different collection")
        return existing
    if delivery.status!="delivered":
        raise HTTPException(409,"Collection can only be recorded for a delivered order")
    row=m.DeliveryCollection(
        organization_id=user.organization_id,number=svc.sequence(db,user.organization_id,"COL"),
        delivery_id=delivery.id,idempotency_key=data.idempotency_key,amount=data.amount,method=data.method,reference=data.reference,
        recorded_by=user.id,
    )
    db.add(row); db.flush(); svc.audit(db,user,"delivery_collection.record",row,{"amount":str(row.amount)}); db.commit()
    return row
@router.get("/api/v1/delivery-collections",response_model=list[s.DeliveryCollectionOut])
def delivery_collections(db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    return db.scalars(select(m.DeliveryCollection).where(
        m.DeliveryCollection.organization_id==user.organization_id,
    ).order_by(m.DeliveryCollection.created_at.desc())).all()
@router.post("/api/v1/delivery-collections/{id}/reconcile",response_model=s.DeliveryCollectionOut)
def reconcile_delivery_collection(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    row=db.scalar(select(m.DeliveryCollection).where(
        m.DeliveryCollection.id==id,m.DeliveryCollection.organization_id==user.organization_id,
    ).with_for_update())
    if not row: raise HTTPException(404,"Delivery collection not found")
    if row.status!="recorded": raise HTTPException(409,"Collection has already been reconciled")
    delivery=db.scalar(select(m.Delivery).where(
        m.Delivery.id==row.delivery_id,m.Delivery.organization_id==user.organization_id,
    ))
    order=db.scalar(select(m.SalesOrder).where(
        m.SalesOrder.id==delivery.sales_order_id,m.SalesOrder.organization_id==user.organization_id,
    ))
    payment=m.Payment(
        organization_id=user.organization_id,number=svc.sequence(db,user.organization_id,"REC"),
        direction=m.PaymentDirection.RECEIPT,party_id=order.customer_id,amount=row.amount,
        method=row.method,reference=row.reference or row.number,payment_date=date.today(),created_by=user.id,
    )
    db.add(payment); db.flush()
    try:
        svc.post_payment(db,user,payment)
        row.payment_id=payment.id; row.status="reconciled"; row.reconciled_by=user.id; row.reconciled_at=m.now()
        svc.audit(db,user,"delivery_collection.reconcile",row,{"payment_id":str(payment.id)})
        db.commit()
    except Exception:
        db.rollback()
        raise
    return row


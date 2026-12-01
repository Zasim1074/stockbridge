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
@router.get("/api/v1/returns",response_model=list[s.ReturnOut])
def returns(db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    return db.scalars(select(m.ReturnDocument).where(
        m.ReturnDocument.organization_id==user.organization_id,
    ).order_by(m.ReturnDocument.created_at.desc(),m.ReturnDocument.id.desc())).all()

@router.post("/api/v1/returns/{kind}",response_model=s.ReturnOut,status_code=201)
def create_return(kind:str,data:s.ReturnIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.SALES,m.Role.PURCHASE))):
    if kind not in ("sales","purchase"):
        raise HTTPException(404,"Return type not found")
    if kind=="sales" and user.role not in (m.Role.OWNER,m.Role.SALES):
        raise HTTPException(403,"Permission denied")
    if kind=="purchase" and user.role not in (m.Role.OWNER,m.Role.PURCHASE):
        raise HTTPException(403,"Permission denied")
    invoice=db.scalar(select(m.Invoice).where(
        m.Invoice.id==data.invoice_id,
        m.Invoice.organization_id==user.organization_id,
        m.Invoice.kind==kind,
        m.Invoice.status==m.DocStatus.POSTED,
    ).with_for_update())
    if not invoice:
        raise HTTPException(404,"Posted source invoice not found")
    if kind=="sales":
        source=db.scalar(select(m.SalesOrder).where(
            m.SalesOrder.id==invoice.source_id,
            m.SalesOrder.organization_id==user.organization_id,
        ).with_for_update())
    else:
        source=db.scalar(select(m.PurchaseOrder).where(
            m.PurchaseOrder.id==invoice.source_id,
            m.PurchaseOrder.organization_id==user.organization_id,
        ).with_for_update())
    if not source:
        raise HTTPException(409,"Original transaction is unavailable")
    invoice_items={item.id:item for item in invoice.items}
    if len({line.invoice_item_id for line in data.items})!=len(data.items):
        raise HTTPException(422,"An invoice line may only be returned once per document")
    returned_items=[]
    return_total=Decimal("0")
    for line in data.items:
        invoice_item=invoice_items.get(line.invoice_item_id)
        if not invoice_item:
            raise HTTPException(422,"Return line is not part of the selected invoice")
        previous=db.scalar(select(func.coalesce(func.sum(m.ReturnDocumentItem.quantity),0))
            .join(m.ReturnDocument,m.ReturnDocument.id==m.ReturnDocumentItem.return_id)
            .where(
                m.ReturnDocument.organization_id==user.organization_id,
                m.ReturnDocument.kind==kind,
                m.ReturnDocument.status!="cancelled",
                m.ReturnDocumentItem.invoice_item_id==invoice_item.id,
            )) or Decimal("0")
        if previous+line.quantity>invoice_item.quantity:
            raise HTTPException(422,"Return quantity exceeds the invoiced quantity")
        if kind=="sales":
            source_item=db.get(m.SalesOrderItem,invoice_item.sales_order_item_id)
            previous_for_order=db.scalar(
                select(func.coalesce(func.sum(m.ReturnDocumentItem.quantity),0))
                .join(m.ReturnDocument,m.ReturnDocument.id==m.ReturnDocumentItem.return_id)
                .join(m.InvoiceItem,m.InvoiceItem.id==m.ReturnDocumentItem.invoice_item_id)
                .where(
                    m.ReturnDocument.organization_id==user.organization_id,
                    m.ReturnDocument.kind=="sales",
                    m.ReturnDocument.status!="cancelled",
                    m.InvoiceItem.sales_order_item_id==source_item.id,
                )
            ) or Decimal("0")
            if previous_for_order+line.quantity>source_item.dispatched_qty:
                raise HTTPException(422,"Return quantity exceeds dispatched quantity")
        unit_price=Decimal(invoice_item.unit_price)
        tax_rate=Decimal(invoice_item.tax_rate)
        line_total=svc.money(line.quantity*unit_price*(Decimal("1")+tax_rate/100))
        return_total+=line_total
        returned_items.append(m.ReturnDocumentItem(
            invoice_item_id=invoice_item.id,
            product_id=invoice_item.product_id,
            quantity=line.quantity,
            unit_price=unit_price,
            tax_rate=tax_rate,
            line_total=line_total,
            disposition="quarantined" if kind=="sales" else "resalable",
        ))
    document=m.ReturnDocument(
        organization_id=user.organization_id,
        number=svc.sequence(db,user.organization_id,"CN" if kind=="sales" else "DN"),
        kind=kind,
        invoice_id=invoice.id,
        party_id=invoice.party_id,
        warehouse_id=source.warehouse_id,
        status="submitted",
        reason=data.reason,
        total=svc.money(return_total),
        created_by=user.id,
        items=returned_items,
    )
    db.add(document)
    db.flush()
    svc.audit(db,user,f"{kind}_return.create",document,{"invoice_id":str(invoice.id),"reason":data.reason})
    db.commit()
    return document

@router.post("/api/v1/returns/{id}/inspect",response_model=s.ReturnOut)
def inspect_return(id:UUID,data:s.ReturnInspectionIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.INVENTORY))):
    document=db.scalar(select(m.ReturnDocument).where(
        m.ReturnDocument.id==id,m.ReturnDocument.organization_id==user.organization_id,
    ).with_for_update())
    if not document or document.status!="submitted":
        raise HTTPException(409,"Return is not awaiting inspection")
    requested={line.return_item_id:line for line in data.items}
    if len(requested)!=len(data.items) or set(requested)!={item.id for item in document.items}:
        raise HTTPException(422,"Inspection must include every return line exactly once")
    for item in document.items:
        inspection=requested[item.id]
        item.disposition=inspection.disposition
        item.inspection_note=inspection.inspection_note
    document.status="inspected"
    document.inspected_by=user.id
    document.inspected_at=m.now()
    svc.audit(db,user,"return.inspect",document,{"line_count":len(document.items)})
    db.commit()
    return document

@router.post("/api/v1/returns/{id}/approve",response_model=s.ReturnOut)
def approve_return(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.SALES,m.Role.PURCHASE))):
    document=db.scalar(select(m.ReturnDocument).where(
        m.ReturnDocument.id==id,m.ReturnDocument.organization_id==user.organization_id,
    ).with_for_update())
    if not document:
        raise HTTPException(404,"Return not found")
    required_role=m.Role.SALES if document.kind=="sales" else m.Role.PURCHASE
    if user.role not in (m.Role.OWNER,required_role):
        raise HTTPException(403,"Permission denied")
    if user.role!=m.Role.OWNER and document.created_by==user.id:
        raise HTTPException(409,"A different manager must approve the return")
    try:
        svc.post_return(db,user,document)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return document

@router.post("/api/v1/returns/{id}/refund",status_code=201)
def refund_return(id:UUID,data:s.RefundIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    document=db.scalar(select(m.ReturnDocument).where(
        m.ReturnDocument.id==id,m.ReturnDocument.organization_id==user.organization_id,
    ).with_for_update())
    if not document:
        raise HTTPException(404,"Return not found")
    try:
        refund=svc.refund_customer_return(db,user,document,data.amount,data.method,data.reference)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return refund


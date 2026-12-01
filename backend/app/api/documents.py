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
def _attachment_entity(db:Session,user:m.User,kind:str,id:UUID):
    models={
        "purchase":m.PurchaseOrder,"sales":m.SalesOrder,"goods-receipts":m.GoodsReceipt,
        "purchase-invoices":m.Invoice,"sales-invoices":m.Invoice,"deliveries":m.Delivery,
        "payments":m.Payment,"returns":m.ReturnDocument,"expenses":m.Expense,
    }
    model=models.get(kind)
    if not model:
        raise HTTPException(404,"Document type not found")
    row=db.scalar(select(model).where(model.id==id,model.organization_id==user.organization_id))
    if not row or (kind=="purchase-invoices" and row.kind!="purchase") or (
        kind=="sales-invoices" and row.kind!="sales"
    ):
        raise HTTPException(404,"Document not found")
    if kind=="deliveries" and row.status!="delivered":
        raise HTTPException(409,"Proof of delivery can only be attached to a completed delivery")
    return row

def _attachment_roles(kind:str,document):
    if kind in ("purchase","goods-receipts","purchase-invoices"):
        return (m.Role.OWNER,m.Role.PURCHASE,m.Role.ACCOUNTANT)
    if kind in ("sales","sales-invoices"):
        return (m.Role.OWNER,m.Role.SALES,m.Role.ACCOUNTANT)
    if kind=="deliveries":
        return (m.Role.OWNER,m.Role.DELIVERY,m.Role.WAREHOUSE)
    if kind=="returns":
        return (m.Role.OWNER,m.Role.SALES if document.kind=="sales" else m.Role.PURCHASE,m.Role.ACCOUNTANT)
    return (m.Role.OWNER,m.Role.ACCOUNTANT)

@router.get("/api/v1/documents/{kind}/{id}/attachments",response_model=list[s.AttachmentOut])
def document_attachments(kind:str,id:UUID,db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    document=_attachment_entity(db,user,kind,id)
    if user.role not in _attachment_roles(kind,document):
        raise HTTPException(403,"Permission denied")
    return db.scalars(select(m.DocumentAttachment).where(
        m.DocumentAttachment.organization_id==user.organization_id,
        m.DocumentAttachment.entity_type==kind,
        m.DocumentAttachment.entity_id==id,
    ).order_by(m.DocumentAttachment.created_at.desc())).all()

@router.post("/api/v1/documents/{kind}/{id}/attachments",response_model=s.AttachmentOut,status_code=201)
async def upload_document_attachment(
    kind:str,id:UUID,file:UploadFile=File(...),db:Session=Depends(get_db),
    user:m.User=Depends(current_user),
):
    document=_attachment_entity(db,user,kind,id)
    if user.role not in _attachment_roles(kind,document):
        raise HTTPException(403,"Permission denied")
    filename=Path(file.filename or "attachment").name
    filename=re.sub(r"[\x00-\x1f/\\]","_",filename).strip()[:255] or "attachment"
    extension=Path(filename).suffix.lower()
    valid_files={
        ".pdf":("application/pdf",lambda content:content.startswith(b"%PDF-")),
        ".png":("image/png",lambda content:content.startswith(b"\x89PNG\r\n\x1a\n")),
        ".jpg":("image/jpeg",lambda content:content.startswith(b"\xff\xd8\xff")),
        ".jpeg":("image/jpeg",lambda content:content.startswith(b"\xff\xd8\xff")),
    }
    expected=valid_files.get(extension)
    if not expected or file.content_type!=expected[0]:
        raise HTTPException(422,"Only PDF, PNG, or JPEG attachments are accepted")
    content=await file.read(5*1024*1024+1)
    if not content or len(content)>5*1024*1024:
        raise HTTPException(413,"Attachment must be between 1 byte and 5 MB")
    if not expected[1](content):
        raise HTTPException(422,"File content does not match the declared format")
    storage_key=f"{uuid4().hex}{extension}"
    storage_root=Path(settings.storage_dir).expanduser().resolve()
    storage_root.mkdir(parents=True,exist_ok=True)
    target=storage_root/storage_key
    target.write_bytes(content)
    row=m.DocumentAttachment(
        organization_id=user.organization_id,entity_type=kind,entity_id=id,
        original_name=filename,content_type=expected[0],storage_key=storage_key,
        size_bytes=len(content),uploaded_by=user.id,
    )
    try:
        db.add(row); db.flush()
        svc.audit(db,user,"document.attachment.upload",row,{"entity_type":kind,"entity_id":str(id)})
        db.commit()
    except Exception:
        db.rollback()
        target.unlink(missing_ok=True)
        raise
    return row

@router.get("/api/v1/attachments/{id}")
def download_attachment(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    row=db.scalar(select(m.DocumentAttachment).where(
        m.DocumentAttachment.id==id,m.DocumentAttachment.organization_id==user.organization_id,
    ))
    if not row:
        raise HTTPException(404,"Attachment not found")
    document=_attachment_entity(db,user,row.entity_type,row.entity_id)
    if user.role not in _attachment_roles(row.entity_type,document):
        raise HTTPException(403,"Permission denied")
    storage_root=Path(settings.storage_dir).expanduser().resolve()
    target=(storage_root/row.storage_key).resolve()
    if target.parent!=storage_root or not target.is_file():
        raise HTTPException(404,"Attachment file is missing")
    return FileResponse(target,media_type=row.content_type,filename=row.original_name)

@router.get("/api/v1/documents/{kind}/{id}")
def document_detail(kind:str,id:UUID,db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    models={
        "purchase":m.PurchaseOrder,"sales":m.SalesOrder,"goods-receipts":m.GoodsReceipt,
        "purchase-invoices":m.Invoice,"sales-invoices":m.Invoice,"deliveries":m.Delivery,
        "payments":m.Payment,"returns":m.ReturnDocument,"expenses":m.Expense,
    }
    model=models.get(kind)
    if not model:
        raise HTTPException(404,"Document type not found")
    document=db.scalar(select(model).where(
        model.id==id,model.organization_id==user.organization_id,
    ))
    if not document or (kind=="purchase-invoices" and document.kind!="purchase") or (
        kind=="sales-invoices" and document.kind!="sales"
    ):
        raise HTTPException(404,"Document not found")
    related={}
    if isinstance(document,m.PurchaseOrder):
        related["goods_receipts"]=db.scalars(select(m.GoodsReceipt).where(
            m.GoodsReceipt.organization_id==user.organization_id,
            m.GoodsReceipt.purchase_order_id==document.id,
        )).all()
        related["invoices"]=db.scalars(select(m.Invoice).where(
            m.Invoice.organization_id==user.organization_id,m.Invoice.kind=="purchase",
            m.Invoice.source_id==document.id,
        )).all()
    elif isinstance(document,m.SalesOrder):
        related["invoices"]=db.scalars(select(m.Invoice).where(
            m.Invoice.organization_id==user.organization_id,m.Invoice.kind=="sales",
            m.Invoice.source_id==document.id,
        )).all()
        related["deliveries"]=db.scalars(select(m.Delivery).where(
            m.Delivery.organization_id==user.organization_id,m.Delivery.sales_order_id==document.id,
        )).all()
    elif isinstance(document,m.GoodsReceipt):
        related["purchase_order"]=db.scalar(select(m.PurchaseOrder).where(
            m.PurchaseOrder.id==document.purchase_order_id,
            m.PurchaseOrder.organization_id==user.organization_id,
        ))
    elif isinstance(document,m.Invoice):
        related["payments"]=db.execute(select(m.PaymentAllocation,m.Payment).join(
            m.Payment,m.Payment.id==m.PaymentAllocation.payment_id,
        ).where(m.Payment.organization_id==user.organization_id,m.PaymentAllocation.invoice_id==document.id)).all()
        related["returns"]=db.scalars(select(m.ReturnDocument).where(
            m.ReturnDocument.organization_id==user.organization_id,
            m.ReturnDocument.invoice_id==document.id,
        )).all()
    elif isinstance(document,m.Delivery):
        related["collections"]=db.scalars(select(m.DeliveryCollection).where(
            m.DeliveryCollection.organization_id==user.organization_id,
            m.DeliveryCollection.delivery_id==document.id,
        )).all()
    elif isinstance(document,m.Payment):
        related["allocations"]=db.scalars(select(m.PaymentAllocation).where(
            m.PaymentAllocation.payment_id==document.id,
        )).all()
    elif isinstance(document,m.ReturnDocument):
        related["invoice"]=db.scalar(select(m.Invoice).where(
            m.Invoice.id==document.invoice_id,m.Invoice.organization_id==user.organization_id,
        ))
    audit_type=type(document).__name__
    audit=db.scalars(select(m.AuditLog).where(
        m.AuditLog.organization_id==user.organization_id,
        m.AuditLog.entity_type==audit_type,m.AuditLog.entity_id==document.id,
    ).order_by(m.AuditLog.created_at.desc())).all()
    return {"document":document,"related":related,"audit":audit}


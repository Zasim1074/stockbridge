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
@router.get("/api/v1/sales-orders")
def sales_orders(db:Session=Depends(get_db),user:m.User=Depends(current_user)): return db.scalars(select(m.SalesOrder).where(m.SalesOrder.organization_id==user.organization_id).order_by(m.SalesOrder.order_date.desc(),m.SalesOrder.id.desc())).all()
@router.post("/api/v1/sales-orders",status_code=201)
def create_so(data:s.OrderIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.SALES,m.Role.SALESPERSON))):
    row=m.SalesOrder(organization_id=user.organization_id,number=svc.sequence(db,user.organization_id,"SO"),customer_id=data.party_id,warehouse_id=data.warehouse_id,created_by=user.id,total=svc.order_total(data.items))
    for i in data.items: row.items.append(m.SalesOrderItem(product_id=i.product_id,quantity=i.quantity,unit_price=i.unit_price,tax_rate=i.tax_rate,line_total=svc.money(i.quantity*i.unit_price*(1+i.tax_rate/100))))
    db.add(row); db.flush(); svc.audit(db,user,"sales_order.create",row); db.commit(); return row
@router.put("/api/v1/sales-orders/{id}")
def update_so(id:UUID,data:s.OrderIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.SALES))):
    row=db.scalar(select(m.SalesOrder).where(m.SalesOrder.id==id,m.SalesOrder.organization_id==user.organization_id).with_for_update())
    if not row or row.status!=m.DocStatus.DRAFT: raise HTTPException(409,"Only draft sales orders can be edited")
    row.customer_id=data.party_id; row.warehouse_id=data.warehouse_id; row.total=svc.order_total(data.items); row.items.clear()
    for i in data.items: row.items.append(m.SalesOrderItem(product_id=i.product_id,quantity=i.quantity,unit_price=i.unit_price,tax_rate=i.tax_rate,line_total=svc.money(i.quantity*i.unit_price*(1+i.tax_rate/100))))
    svc.audit(db,user,"sales_order.update",row); db.commit(); return row
@router.post("/api/v1/sales-orders/{id}/confirm")
def confirm_so(id:UUID,data:s.ConfirmIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.SALES))):
    row=db.scalar(select(m.SalesOrder).where(m.SalesOrder.id==id,m.SalesOrder.organization_id==user.organization_id).with_for_update())
    if not row: raise HTTPException(404,"Sales order not found")
    try: svc.confirm_sales(db,user,row,data.override_reason); db.commit()
    except: db.rollback(); raise
    return row
@router.post("/api/v1/sales-orders/{id}/cancel")
def cancel_so(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.SALES))):
    row=db.scalar(select(m.SalesOrder).where(m.SalesOrder.id==id,m.SalesOrder.organization_id==user.organization_id).with_for_update())
    if not row: raise HTTPException(404,"Sales order not found")
    try: svc.cancel_sales_order(db,user,row); db.commit()
    except: db.rollback(); raise
    return row

def invoiced_quantities(db,user,kind,source_id):
    source_column=m.InvoiceItem.purchase_order_item_id if kind=="purchase" else m.InvoiceItem.sales_order_item_id
    rows=db.execute(
        select(source_column,func.sum(m.InvoiceItem.quantity))
        .join(m.Invoice,m.Invoice.id==m.InvoiceItem.invoice_id)
        .where(
            m.Invoice.organization_id==user.organization_id,
            m.Invoice.kind==kind,
            m.Invoice.source_id==source_id,
        )
        .group_by(source_column)
    ).all()
    return {item_id:Decimal(quantity) for item_id,quantity in rows if item_id is not None}

@router.post("/api/v1/invoices/purchase",status_code=201)
def purchase_invoice(data:s.InvoiceIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT,m.Role.PURCHASE))):
    po=db.scalar(select(m.PurchaseOrder).where(
        m.PurchaseOrder.id==data.source_id,
        m.PurchaseOrder.organization_id==user.organization_id,
    ).with_for_update())
    if not po or po.organization_id!=user.organization_id or po.status not in (m.DocStatus.PARTIAL,m.DocStatus.COMPLETE): raise HTTPException(409,"Purchase order has no approved receipt")
    received=db.execute(
        select(m.GoodsReceiptItem.purchase_order_item_id,func.sum(m.GoodsReceiptItem.accepted_qty))
        .join(m.GoodsReceipt,m.GoodsReceipt.id==m.GoodsReceiptItem.receipt_id)
        .where(
            m.GoodsReceipt.organization_id==user.organization_id,
            m.GoodsReceipt.purchase_order_id==po.id,
            m.GoodsReceipt.status==m.DocStatus.POSTED,
        )
        .group_by(m.GoodsReceiptItem.purchase_order_item_id)
    ).all()
    invoice_items=svc.build_invoice_items(
        "purchase",po.items,data.items,invoiced_quantities(db,user,"purchase",po.id),
        {item_id:Decimal(quantity) for item_id,quantity in received},
    )
    total=svc.money(sum((item.line_total for item in invoice_items),Decimal("0")))
    party=db.get(m.Party,po.supplier_id)
    row=m.Invoice(organization_id=user.organization_id,number=svc.sequence(db,user.organization_id,"PI"),kind="purchase",party_id=po.supplier_id,source_id=po.id,invoice_date=data.invoice_date,due_date=data.invoice_date+timedelta(days=party.credit_days),total=total,outstanding=0,created_by=user.id,items=invoice_items)
    db.add(row); db.flush(); svc.post_invoice(db,user,row); db.commit(); return row
@router.post("/api/v1/invoices/sales",status_code=201)
def sales_invoice(data:s.InvoiceIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT,m.Role.SALES))):
    so=db.scalar(select(m.SalesOrder).where(
        m.SalesOrder.id==data.source_id,
        m.SalesOrder.organization_id==user.organization_id,
    ).with_for_update())
    if not so or so.organization_id!=user.organization_id or so.status not in (m.DocStatus.CONFIRMED,m.DocStatus.PARTIAL,m.DocStatus.COMPLETE): raise HTTPException(409,"Sales order is not confirmed")
    invoice_items=svc.build_invoice_items(
        "sales",so.items,data.items,invoiced_quantities(db,user,"sales",so.id),
    )
    total=svc.money(sum((item.line_total for item in invoice_items),Decimal("0")))
    party=db.get(m.Party,so.customer_id)
    row=m.Invoice(organization_id=user.organization_id,number=svc.sequence(db,user.organization_id,"SI"),kind="sales",party_id=so.customer_id,source_id=so.id,invoice_date=data.invoice_date,due_date=data.invoice_date+timedelta(days=party.credit_days),total=total,outstanding=0,created_by=user.id,items=invoice_items)
    db.add(row); db.flush(); svc.post_invoice(db,user,row); db.commit(); return row
@router.get("/api/v1/invoices")
def invoices(kind:str|None=None,db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    stmt=select(m.Invoice).where(m.Invoice.organization_id==user.organization_id)
    if kind: stmt=stmt.where(m.Invoice.kind==kind)
    return db.scalars(stmt.order_by(m.Invoice.invoice_date.desc(),m.Invoice.id.desc())).all()


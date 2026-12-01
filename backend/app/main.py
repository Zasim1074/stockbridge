import logging
import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4
from fastapi import Cookie, Depends, FastAPI, File, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session
from app import models as m, reporting, schemas as s, services as svc
from app.config import settings
from app.db import get_db
from app.security import allow, current_user, decode, hash_password, token, token_hash, verify_password

logging.basicConfig(level=settings.log_level,format='%(asctime)s %(levelname)s %(name)s %(message)s')
app=FastAPI(title="DistribuERP API",version="1.0.0",openapi_url="/api/v1/openapi.json",docs_url="/api/docs")
app.add_middleware(CORSMiddleware,allow_origins=[x.strip() for x in settings.cors_origins.split(",")],allow_credentials=True,allow_methods=["*"],allow_headers=["*"])

@app.get("/health")
def health(): return {"status":"ok","service":"distribu-erp-api"}

@app.post("/api/v1/auth/login")
def login(data:s.Login,response:Response,db:Session=Depends(get_db)):
    user=db.scalar(select(m.User).where(m.User.email==data.email.lower()))
    if not user or not verify_password(user.password_hash,data.password) or not user.is_active: raise HTTPException(401,"Invalid credentials")
    access=token(user); refresh=token(user,"refresh",60*24*7)
    db.add(m.RefreshSession(user_id=user.id,token_hash=token_hash(refresh),expires_at=datetime.now(timezone.utc)+timedelta(days=7))); db.commit()
    response.set_cookie("refresh_token",refresh,httponly=True,secure=settings.environment=="production",samesite="lax",max_age=604800,path="/api/v1/auth")
    return {"access_token":access,"user":s.UserOut.model_validate(user)}
@app.post("/api/v1/auth/refresh")
def refresh(response:Response,refresh_token:str|None=Cookie(None),db:Session=Depends(get_db)):
    if not refresh_token: raise HTTPException(401,"Refresh token missing")
    payload=decode(refresh_token)
    if payload.get("kind")!="refresh": raise HTTPException(401,"Invalid refresh token")
    session=db.scalar(select(m.RefreshSession).where(m.RefreshSession.token_hash==token_hash(refresh_token),m.RefreshSession.revoked_at.is_(None)).with_for_update())
    if not session or session.expires_at<datetime.now(timezone.utc): raise HTTPException(401,"Session expired")
    user=db.get(m.User,UUID(payload["sub"])); session.revoked_at=datetime.now(timezone.utc)
    new_refresh=token(user,"refresh",60*24*7); db.add(m.RefreshSession(user_id=user.id,token_hash=token_hash(new_refresh),expires_at=datetime.now(timezone.utc)+timedelta(days=7))); db.commit()
    response.set_cookie("refresh_token",new_refresh,httponly=True,secure=settings.environment=="production",samesite="lax",max_age=604800,path="/api/v1/auth")
    return {"access_token":token(user)}
@app.post("/api/v1/auth/logout",status_code=204)
def logout(response:Response,refresh_token:str|None=Cookie(None),db:Session=Depends(get_db)):
    if refresh_token:
        session=db.scalar(select(m.RefreshSession).where(m.RefreshSession.token_hash==token_hash(refresh_token)))
        if session: session.revoked_at=datetime.now(timezone.utc); db.commit()
    response.delete_cookie("refresh_token",path="/api/v1/auth")
@app.get("/api/v1/auth/me",response_model=s.UserOut)
def me(user:m.User=Depends(current_user)): return user
@app.post("/api/v1/auth/change-password",status_code=204)
def change_password(data:s.PasswordChange,db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    if not verify_password(user.password_hash,data.current_password):
        raise HTTPException(422,"Current password is incorrect")
    if data.current_password==data.new_password:
        raise HTTPException(422,"New password must differ from the current password")
    user.password_hash=hash_password(data.new_password)
    for session in db.scalars(select(m.RefreshSession).where(
        m.RefreshSession.user_id==user.id,
        m.RefreshSession.revoked_at.is_(None),
    )):
        session.revoked_at=datetime.now(timezone.utc)
    svc.audit(db,user,"user.password_change",user)
    db.commit()
    return Response(status_code=204)

@app.get("/api/v1/users",response_model=list[s.UserAdminOut])
def users(db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.OWNER))):
    return db.scalars(select(m.User).where(m.User.organization_id==user.organization_id).order_by(m.User.full_name,m.User.id)).all()

@app.post("/api/v1/users",response_model=s.UserAdminOut,status_code=201)
def create_user(data:s.UserCreate,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.OWNER))):
    email=str(data.email).lower()
    if db.scalar(select(m.User.id).where(m.User.email==email)):
        raise HTTPException(409,"An account with this email already exists")
    row=m.User(
        organization_id=user.organization_id,
        email=email,
        full_name=data.full_name,
        password_hash=hash_password(data.password),
        role=data.role,
    )
    db.add(row); db.flush(); svc.audit(db,user,"user.create",row,{"role":row.role.value}); db.commit(); return row

@app.put("/api/v1/users/{id}",response_model=s.UserAdminOut)
def update_user(id:UUID,data:s.UserUpdate,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.OWNER))):
    db.scalar(select(m.Organization.id).where(
        m.Organization.id==user.organization_id,
    ).with_for_update())
    row=db.scalar(select(m.User).where(
        m.User.id==id,m.User.organization_id==user.organization_id,
    ).with_for_update())
    if not row:
        raise HTTPException(404,"User not found")
    if row.id==user.id and not data.is_active:
        raise HTTPException(409,"You cannot deactivate your own account")
    if row.role==m.Role.OWNER and row.is_active and (data.role!=m.Role.OWNER or not data.is_active):
        active_owners=db.scalar(select(func.count()).select_from(m.User).where(
            m.User.organization_id==user.organization_id,
            m.User.role==m.Role.OWNER,
            m.User.is_active.is_(True),
        )) or 0
        if active_owners<=1:
            raise HTTPException(409,"The organization must retain an active owner")
    row.full_name=data.full_name
    row.role=data.role
    row.is_active=data.is_active
    if not row.is_active:
        db.execute(update(m.RefreshSession).where(
            m.RefreshSession.user_id==row.id,
            m.RefreshSession.revoked_at.is_(None),
        ).values(revoked_at=datetime.now(timezone.utc)))
    svc.audit(db,user,"user.update",row,{"role":row.role.value,"is_active":row.is_active})
    db.commit()
    return row

def page(stmt,db,page,size):
    total=db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    return {"items":db.scalars(stmt.offset((page-1)*size).limit(size)).all(),"page":page,"size":size,"total":total}

@app.get("/api/v1/parties")
def parties(search:str="",kind:m.PartyKind|None=None,page_no:int=Query(1,alias="page",ge=1),size:int=Query(20,le=100),db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    stmt=select(m.Party).where(m.Party.organization_id==user.organization_id)
    if search: stmt=stmt.where(or_(m.Party.name.ilike(f"%{search}%"),m.Party.code.ilike(f"%{search}%")))
    if kind: stmt=stmt.where(or_(m.Party.kind==kind,m.Party.kind==m.PartyKind.BOTH))
    return page(stmt.order_by(m.Party.name,m.Party.id),db,page_no,size)
@app.post("/api/v1/parties",response_model=s.PartyOut,status_code=201)
def create_party(data:s.PartyIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.SALES,m.Role.PURCHASE))):
    row=m.Party(organization_id=user.organization_id,**data.model_dump()); db.add(row); db.flush(); svc.audit(db,user,"party.create",row); db.commit(); return row
@app.get("/api/v1/parties/{id}",response_model=s.PartyOut)
def party_detail(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    row=db.scalar(select(m.Party).where(m.Party.id==id,m.Party.organization_id==user.organization_id))
    if not row: raise HTTPException(404,"Party not found")
    return row
@app.put("/api/v1/parties/{id}",response_model=s.PartyOut)
def update_party(id:UUID,data:s.PartyIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.SALES,m.Role.PURCHASE))):
    row=db.scalar(select(m.Party).where(m.Party.id==id,m.Party.organization_id==user.organization_id).with_for_update())
    if not row: raise HTTPException(404,"Party not found")
    for key,value in data.model_dump().items(): setattr(row,key,value)
    svc.audit(db,user,"party.update",row); db.commit(); return row
@app.get("/api/v1/products")
def products(search:str="",page_no:int=Query(1,alias="page",ge=1),size:int=Query(20,le=100),db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    stmt=select(m.Product).where(m.Product.organization_id==user.organization_id)
    if search: stmt=stmt.where(or_(m.Product.name.ilike(f"%{search}%"),m.Product.sku.ilike(f"%{search}%")))
    return page(stmt.order_by(m.Product.name,m.Product.id),db,page_no,size)
@app.post("/api/v1/products",response_model=s.ProductOut,status_code=201)
def create_product(data:s.ProductIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.INVENTORY))):
    row=m.Product(organization_id=user.organization_id,**data.model_dump()); db.add(row); db.flush(); svc.audit(db,user,"product.create",row); db.commit(); return row
@app.get("/api/v1/products/{id}",response_model=s.ProductOut)
def product_detail(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    row=db.scalar(select(m.Product).where(m.Product.id==id,m.Product.organization_id==user.organization_id))
    if not row: raise HTTPException(404,"Product not found")
    return row
@app.put("/api/v1/products/{id}",response_model=s.ProductOut)
def update_product(id:UUID,data:s.ProductIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.INVENTORY))):
    row=db.scalar(select(m.Product).where(m.Product.id==id,m.Product.organization_id==user.organization_id).with_for_update())
    if not row: raise HTTPException(404,"Product not found")
    for key,value in data.model_dump().items(): setattr(row,key,value)
    svc.audit(db,user,"product.update",row); db.commit(); return row
@app.get("/api/v1/warehouses",response_model=list[s.WarehouseOut])
def warehouses(db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    return db.scalars(select(m.Warehouse).where(m.Warehouse.organization_id==user.organization_id).order_by(m.Warehouse.name)).all()
@app.post("/api/v1/warehouses",response_model=s.WarehouseOut,status_code=201)
def create_warehouse(data:s.WarehouseIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.INVENTORY))):
    row=m.Warehouse(organization_id=user.organization_id,**data.model_dump()); db.add(row); db.flush(); svc.audit(db,user,"warehouse.create",row); db.commit(); return row
@app.put("/api/v1/warehouses/{id}",response_model=s.WarehouseOut)
def update_warehouse(id:UUID,data:s.WarehouseIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.INVENTORY))):
    row=db.scalar(select(m.Warehouse).where(m.Warehouse.id==id,m.Warehouse.organization_id==user.organization_id).with_for_update())
    if not row: raise HTTPException(404,"Warehouse not found")
    for key,value in data.model_dump().items(): setattr(row,key,value)
    svc.audit(db,user,"warehouse.update",row); db.commit(); return row
@app.get("/api/v1/parties/{id}/ledger")
def party_ledger(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    party=db.scalar(select(m.Party).where(m.Party.id==id,m.Party.organization_id==user.organization_id))
    if not party: raise HTTPException(404,"Party not found")
    rows=db.execute(select(m.JournalEntry,m.JournalLine,m.Account)
        .join(m.JournalLine,m.JournalLine.journal_entry_id==m.JournalEntry.id)
        .join(m.Account,m.Account.id==m.JournalLine.account_id)
        .where(m.JournalEntry.organization_id==user.organization_id,m.JournalLine.party_id==id)
        .order_by(m.JournalEntry.entry_date,m.JournalEntry.id)
    ).all()
    return [{"journal_number":entry.number,"date":entry.entry_date,"description":entry.description,"account_code":account.code,"account_name":account.name,"debit":line.debit,"credit":line.credit} for entry,line,account in rows]

@app.get("/api/v1/purchase-orders")
def purchase_orders(db:Session=Depends(get_db),user:m.User=Depends(current_user)): return db.scalars(select(m.PurchaseOrder).where(m.PurchaseOrder.organization_id==user.organization_id).order_by(m.PurchaseOrder.created_at.desc())).all()
@app.post("/api/v1/purchase-orders",status_code=201)
def create_po(data:s.OrderIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.PURCHASE))):
    row=m.PurchaseOrder(organization_id=user.organization_id,number=svc.sequence(db,user.organization_id,"PO"),supplier_id=data.party_id,warehouse_id=data.warehouse_id,created_by=user.id,total=svc.order_total(data.items))
    for i in data.items: row.items.append(m.PurchaseOrderItem(product_id=i.product_id,quantity=i.quantity,unit_price=i.unit_price,tax_rate=i.tax_rate,line_total=svc.money(i.quantity*i.unit_price*(1+i.tax_rate/100))))
    db.add(row); db.flush(); svc.audit(db,user,"purchase_order.create",row); db.commit(); return row
@app.put("/api/v1/purchase-orders/{id}")
def update_po(id:UUID,data:s.OrderIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.PURCHASE))):
    row=db.scalar(select(m.PurchaseOrder).where(m.PurchaseOrder.id==id,m.PurchaseOrder.organization_id==user.organization_id).with_for_update())
    if not row or row.status!=m.DocStatus.DRAFT: raise HTTPException(409,"Only draft purchase orders can be edited")
    row.supplier_id=data.party_id; row.warehouse_id=data.warehouse_id; row.total=svc.order_total(data.items); row.items.clear()
    for i in data.items: row.items.append(m.PurchaseOrderItem(product_id=i.product_id,quantity=i.quantity,unit_price=i.unit_price,tax_rate=i.tax_rate,line_total=svc.money(i.quantity*i.unit_price*(1+i.tax_rate/100))))
    svc.audit(db,user,"purchase_order.update",row); db.commit(); return row
@app.post("/api/v1/purchase-orders/{id}/approve")
def approve_po(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.PURCHASE))):
    row=db.scalar(select(m.PurchaseOrder).where(m.PurchaseOrder.id==id,m.PurchaseOrder.organization_id==user.organization_id).with_for_update())
    if not row or row.status!=m.DocStatus.DRAFT: raise HTTPException(409,"Purchase order cannot be approved")
    row.status=m.DocStatus.APPROVED; svc.audit(db,user,"purchase_order.approve",row); db.commit(); return row
@app.post("/api/v1/purchase-orders/{id}/cancel")
def cancel_po(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.PURCHASE))):
    row=db.scalar(select(m.PurchaseOrder).where(m.PurchaseOrder.id==id,m.PurchaseOrder.organization_id==user.organization_id).with_for_update())
    if not row or row.status not in (m.DocStatus.DRAFT,m.DocStatus.APPROVED) or any(item.received_qty>0 for item in row.items): raise HTTPException(409,"Purchase order cannot be cancelled")
    row.status=m.DocStatus.CANCELLED; svc.audit(db,user,"purchase_order.cancel",row); db.commit(); return row
@app.post("/api/v1/goods-receipts",status_code=201)
def create_grn(data:s.ReceiptIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.INVENTORY,m.Role.PURCHASE))):
    po=db.get(m.PurchaseOrder,data.purchase_order_id)
    if not po or po.organization_id!=user.organization_id: raise HTTPException(404,"Purchase order not found")
    source={x.id:x for x in po.items}; row=m.GoodsReceipt(organization_id=user.organization_id,number=svc.sequence(db,user.organization_id,"GRN"),purchase_order_id=po.id,created_by=user.id)
    for i in data.items:
        if i.purchase_order_item_id not in source: raise HTTPException(422,"Invalid purchase order line")
        x=source[i.purchase_order_item_id]; row.items.append(m.GoodsReceiptItem(purchase_order_item_id=x.id,product_id=x.product_id,received_qty=i.accepted_qty+i.rejected_qty,accepted_qty=i.accepted_qty,rejected_qty=i.rejected_qty,unit_cost=x.unit_price))
    db.add(row); db.flush(); svc.audit(db,user,"grn.create",row); db.commit(); return row
@app.get("/api/v1/goods-receipts")
def goods_receipts(db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    return db.scalars(select(m.GoodsReceipt).where(m.GoodsReceipt.organization_id==user.organization_id).order_by(m.GoodsReceipt.id.desc())).all()
@app.post("/api/v1/goods-receipts/{id}/approve")
def approve_grn(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.INVENTORY))):
    row=db.scalar(select(m.GoodsReceipt).where(m.GoodsReceipt.id==id,m.GoodsReceipt.organization_id==user.organization_id).with_for_update())
    if not row: raise HTTPException(404,"GRN not found")
    svc.approve_grn(db,user,row); db.commit(); return row

@app.get("/api/v1/sales-orders")
def sales_orders(db:Session=Depends(get_db),user:m.User=Depends(current_user)): return db.scalars(select(m.SalesOrder).where(m.SalesOrder.organization_id==user.organization_id).order_by(m.SalesOrder.order_date.desc(),m.SalesOrder.id.desc())).all()
@app.post("/api/v1/sales-orders",status_code=201)
def create_so(data:s.OrderIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.SALES,m.Role.SALESPERSON))):
    row=m.SalesOrder(organization_id=user.organization_id,number=svc.sequence(db,user.organization_id,"SO"),customer_id=data.party_id,warehouse_id=data.warehouse_id,created_by=user.id,total=svc.order_total(data.items))
    for i in data.items: row.items.append(m.SalesOrderItem(product_id=i.product_id,quantity=i.quantity,unit_price=i.unit_price,tax_rate=i.tax_rate,line_total=svc.money(i.quantity*i.unit_price*(1+i.tax_rate/100))))
    db.add(row); db.flush(); svc.audit(db,user,"sales_order.create",row); db.commit(); return row
@app.put("/api/v1/sales-orders/{id}")
def update_so(id:UUID,data:s.OrderIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.SALES))):
    row=db.scalar(select(m.SalesOrder).where(m.SalesOrder.id==id,m.SalesOrder.organization_id==user.organization_id).with_for_update())
    if not row or row.status!=m.DocStatus.DRAFT: raise HTTPException(409,"Only draft sales orders can be edited")
    row.customer_id=data.party_id; row.warehouse_id=data.warehouse_id; row.total=svc.order_total(data.items); row.items.clear()
    for i in data.items: row.items.append(m.SalesOrderItem(product_id=i.product_id,quantity=i.quantity,unit_price=i.unit_price,tax_rate=i.tax_rate,line_total=svc.money(i.quantity*i.unit_price*(1+i.tax_rate/100))))
    svc.audit(db,user,"sales_order.update",row); db.commit(); return row
@app.post("/api/v1/sales-orders/{id}/confirm")
def confirm_so(id:UUID,data:s.ConfirmIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.SALES))):
    row=db.scalar(select(m.SalesOrder).where(m.SalesOrder.id==id,m.SalesOrder.organization_id==user.organization_id).with_for_update())
    if not row: raise HTTPException(404,"Sales order not found")
    try: svc.confirm_sales(db,user,row,data.override_reason); db.commit()
    except: db.rollback(); raise
    return row
@app.post("/api/v1/sales-orders/{id}/cancel")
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

@app.post("/api/v1/invoices/purchase",status_code=201)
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
@app.post("/api/v1/invoices/sales",status_code=201)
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
@app.get("/api/v1/invoices")
def invoices(kind:str|None=None,db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    stmt=select(m.Invoice).where(m.Invoice.organization_id==user.organization_id)
    if kind: stmt=stmt.where(m.Invoice.kind==kind)
    return db.scalars(stmt.order_by(m.Invoice.invoice_date.desc(),m.Invoice.id.desc())).all()

@app.get("/api/v1/returns",response_model=list[s.ReturnOut])
def returns(db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    return db.scalars(select(m.ReturnDocument).where(
        m.ReturnDocument.organization_id==user.organization_id,
    ).order_by(m.ReturnDocument.created_at.desc(),m.ReturnDocument.id.desc())).all()

@app.post("/api/v1/returns/{kind}",response_model=s.ReturnOut,status_code=201)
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

@app.post("/api/v1/returns/{id}/inspect",response_model=s.ReturnOut)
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

@app.post("/api/v1/returns/{id}/approve",response_model=s.ReturnOut)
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

@app.post("/api/v1/returns/{id}/refund",status_code=201)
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

@app.post("/api/v1/deliveries",status_code=201)
def create_delivery(data:s.DeliveryIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.WAREHOUSE,m.Role.SALES))):
    so=db.get(m.SalesOrder,data.sales_order_id)
    if not so or so.organization_id!=user.organization_id: raise HTTPException(404,"Sales order not found")
    items={x.id:x for x in so.items}; row=m.Delivery(organization_id=user.organization_id,number=svc.sequence(db,user.organization_id,"DEL"),sales_order_id=so.id,created_by=user.id)
    for i in data.items:
        if i.sales_order_item_id not in items: raise HTTPException(422,"Invalid sales order line")
        row.items.append(m.DeliveryItem(sales_order_item_id=i.sales_order_item_id,product_id=items[i.sales_order_item_id].product_id,quantity=i.quantity))
    db.add(row); db.flush(); svc.audit(db,user,"delivery.create",row); db.commit(); return row
@app.get("/api/v1/deliveries")
def deliveries(db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    return db.scalars(select(m.Delivery).where(m.Delivery.organization_id==user.organization_id).order_by(m.Delivery.dispatched_at.desc().nullslast(),m.Delivery.id.desc())).all()
@app.post("/api/v1/deliveries/{id}/pick")
def pick_delivery(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.WAREHOUSE))):
    row=db.scalar(select(m.Delivery).where(m.Delivery.id==id,m.Delivery.organization_id==user.organization_id).with_for_update())
    if not row: raise HTTPException(404,"Delivery not found")
    svc.pick_delivery(db,user,row); db.commit(); return row
@app.post("/api/v1/deliveries/{id}/pack")
def pack_delivery(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.WAREHOUSE))):
    row=db.scalar(select(m.Delivery).where(m.Delivery.id==id,m.Delivery.organization_id==user.organization_id).with_for_update())
    if not row: raise HTTPException(404,"Delivery not found")
    svc.pack_delivery(db,user,row); db.commit(); return row
@app.post("/api/v1/deliveries/{id}/dispatch")
def dispatch(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.WAREHOUSE))):
    row=db.scalar(select(m.Delivery).where(m.Delivery.id==id,m.Delivery.organization_id==user.organization_id).with_for_update())
    if not row: raise HTTPException(404,"Delivery not found")
    svc.dispatch(db,user,row); db.commit(); return row
@app.post("/api/v1/deliveries/{id}/fail")
def fail_delivery(id:UUID,data:s.DeliveryFailureIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.DELIVERY,m.Role.WAREHOUSE))):
    row=db.scalar(select(m.Delivery).where(m.Delivery.id==id,m.Delivery.organization_id==user.organization_id).with_for_update())
    if not row: raise HTTPException(404,"Delivery not found")
    reason=data.reason.strip()
    if len(reason)<5: raise HTTPException(422,"Failure reason must contain at least five characters")
    svc.fail_delivery(db,user,row,reason); db.commit(); return row
@app.post("/api/v1/deliveries/{id}/return-to-warehouse")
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
@app.post("/api/v1/deliveries/{id}/complete")
def complete_delivery(id:UUID,data:s.CompleteDelivery,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.DELIVERY,m.Role.WAREHOUSE))):
    row=db.scalar(select(m.Delivery).where(m.Delivery.id==id,m.Delivery.organization_id==user.organization_id).with_for_update())
    if not row or row.status!="dispatched": raise HTTPException(409,"Delivery is not dispatched")
    row.status="delivered"; row.delivered_at=m.now(); row.recipient_name=data.recipient_name; svc.audit(db,user,"delivery.complete",row); db.commit(); return row
@app.post("/api/v1/deliveries/{id}/collections",response_model=s.DeliveryCollectionOut,status_code=201)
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
@app.get("/api/v1/delivery-collections",response_model=list[s.DeliveryCollectionOut])
def delivery_collections(db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    return db.scalars(select(m.DeliveryCollection).where(
        m.DeliveryCollection.organization_id==user.organization_id,
    ).order_by(m.DeliveryCollection.created_at.desc())).all()
@app.post("/api/v1/delivery-collections/{id}/reconcile",response_model=s.DeliveryCollectionOut)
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

@app.get("/api/v1/documents/{kind}/{id}/attachments",response_model=list[s.AttachmentOut])
def document_attachments(kind:str,id:UUID,db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    document=_attachment_entity(db,user,kind,id)
    if user.role not in _attachment_roles(kind,document):
        raise HTTPException(403,"Permission denied")
    return db.scalars(select(m.DocumentAttachment).where(
        m.DocumentAttachment.organization_id==user.organization_id,
        m.DocumentAttachment.entity_type==kind,
        m.DocumentAttachment.entity_id==id,
    ).order_by(m.DocumentAttachment.created_at.desc())).all()

@app.post("/api/v1/documents/{kind}/{id}/attachments",response_model=s.AttachmentOut,status_code=201)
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

@app.get("/api/v1/attachments/{id}")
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

@app.get("/api/v1/documents/{kind}/{id}")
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

@app.post("/api/v1/payments",status_code=201)
def payment(data:s.PaymentIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    prefix="REC" if data.direction==m.PaymentDirection.RECEIPT else "PAY"
    row=m.Payment(organization_id=user.organization_id,number=svc.sequence(db,user.organization_id,prefix),direction=data.direction,party_id=data.party_id,amount=data.amount,method=data.method,reference=data.reference,payment_date=data.payment_date,created_by=user.id)
    for x in data.allocations: row.allocations.append(m.PaymentAllocation(invoice_id=x.invoice_id,amount=x.amount))
    db.add(row); db.flush(); svc.post_payment(db,user,row); db.commit(); return row
@app.get("/api/v1/payments")
def payments(db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    rows=db.scalars(select(m.Payment).where(m.Payment.organization_id==user.organization_id).order_by(m.Payment.payment_date.desc(),m.Payment.id.desc())).all()
    reversed_ids=set(db.scalars(select(m.FinancialReversal.source_id).where(
        m.FinancialReversal.organization_id==user.organization_id,
        m.FinancialReversal.source_type=="payment",
    )).all())
    return [{**s.PaymentOut.model_validate(row).model_dump(mode="json"),"is_reversed":row.id in reversed_ids} for row in rows]
@app.post("/api/v1/payments/{id}/allocations",status_code=201)
def allocate_payment(id:UUID,data:s.PaymentAllocationsIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    row=db.scalar(select(m.Payment).where(m.Payment.id==id,m.Payment.organization_id==user.organization_id).with_for_update())
    if not row: raise HTTPException(404,"Payment not found")
    svc.allocate_payment(db,user,row,data.allocations); db.commit(); return row
@app.post("/api/v1/payments/{id}/reverse",response_model=s.ReversalOut,status_code=201)
def reverse_payment(id:UUID,data:s.ReversalIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    row=db.scalar(select(m.Payment).where(
        m.Payment.id==id,m.Payment.organization_id==user.organization_id,
    ).with_for_update())
    if not row:
        raise HTTPException(404,"Payment not found")
    try:
        reversal=svc.reverse_payment(db,user,row,data.reason)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return reversal

@app.get("/api/v1/expense-categories",response_model=list[s.ExpenseCategoryOut])
def expense_categories(db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    return db.scalars(select(m.ExpenseCategory).where(
        m.ExpenseCategory.organization_id==user.organization_id,
        m.ExpenseCategory.is_active.is_(True),
    ).order_by(m.ExpenseCategory.name)).all()

@app.post("/api/v1/expense-categories",response_model=s.ExpenseCategoryOut,status_code=201)
def create_expense_category(data:s.ExpenseCategoryIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    name=data.name.strip()
    if len(name)<2:
        raise HTTPException(422,"Category name must contain at least two characters")
    account=db.scalar(select(m.Account).where(
        m.Account.id==data.account_id,
        m.Account.organization_id==user.organization_id,
        m.Account.account_type=="expense",
    ))
    if not account:
        raise HTTPException(422,"Select an expense account from this organization")
    if db.scalar(select(m.ExpenseCategory.id).where(
        m.ExpenseCategory.organization_id==user.organization_id,
        func.lower(m.ExpenseCategory.name)==name.lower(),
    )):
        raise HTTPException(409,"Expense category already exists")
    row=m.ExpenseCategory(
        organization_id=user.organization_id,name=name,account_id=account.id,
    )
    db.add(row); db.flush(); svc.audit(db,user,"expense_category.create",row); db.commit()
    return row

@app.get("/api/v1/expenses",response_model=list[s.ExpenseOut])
def expenses(db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    return db.scalars(select(m.Expense).where(
        m.Expense.organization_id==user.organization_id,
    ).order_by(m.Expense.expense_date.desc(),m.Expense.created_at.desc())).all()

@app.post("/api/v1/expenses",response_model=s.ExpenseOut,status_code=201)
def create_expense(data:s.ExpenseIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    description=data.description.strip()
    if len(description)<3:
        raise HTTPException(422,"Expense description must contain at least three characters")
    category=db.scalar(select(m.ExpenseCategory).where(
        m.ExpenseCategory.id==data.category_id,
        m.ExpenseCategory.organization_id==user.organization_id,
        m.ExpenseCategory.is_active.is_(True),
    ))
    if not category:
        raise HTTPException(422,"Expense category is unavailable")
    if data.payee_id and not db.scalar(select(m.Party.id).where(
        m.Party.id==data.payee_id,m.Party.organization_id==user.organization_id,
    )):
        raise HTTPException(422,"Payee is not part of this organization")
    row=m.Expense(
        organization_id=user.organization_id,number=svc.sequence(db,user.organization_id,"EXP"),
        category_id=category.id,payee_id=data.payee_id,description=description,
        amount=data.amount,expense_date=data.expense_date,method=data.method,reference=data.reference,
        created_by=user.id,
    )
    db.add(row); db.flush(); svc.audit(db,user,"expense.create",row,{"amount":str(row.amount)}); db.commit()
    return row

@app.post("/api/v1/expenses/{id}/approve",response_model=s.ExpenseOut)
def approve_expense(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT,m.Role.PURCHASE,m.Role.SALES))):
    row=db.scalar(select(m.Expense).where(
        m.Expense.id==id,m.Expense.organization_id==user.organization_id,
    ).with_for_update())
    if not row:
        raise HTTPException(404,"Expense not found")
    try:
        svc.approve_expense(db,user,row)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return row

@app.get("/api/v1/approvals")
def approval_queue(db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    pending=[]
    for row in db.scalars(select(m.Expense).where(
        m.Expense.organization_id==user.organization_id,m.Expense.status=="submitted",
    )).all():
        pending.append({
            "id":row.id,"kind":"expense","number":row.number,"amount":row.amount,
            "created_at":row.created_at,"status":row.status,
        })
    for row in db.scalars(select(m.StockAdjustment).where(
        m.StockAdjustment.organization_id==user.organization_id,m.StockAdjustment.status=="submitted",
    )).all():
        pending.append({
            "id":row.id,"kind":"stock_adjustment","number":row.number,"amount":None,
            "created_at":row.created_at,"status":row.status,
        })
    for row in db.scalars(select(m.ReturnDocument).where(
        m.ReturnDocument.organization_id==user.organization_id,m.ReturnDocument.status=="inspected",
    )).all():
        pending.append({
            "id":row.id,"kind":f"{row.kind}_return","number":row.number,"amount":row.total,
            "created_at":row.inspected_at or row.created_at,"status":row.status,
        })
    return sorted(pending,key=lambda item:item["created_at"],reverse=True)

@app.get("/api/v1/inventory/balances")
def inventory(db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    rows=db.execute(select(m.StockBalance,m.Product,m.Warehouse).join(m.Product,m.Product.id==m.StockBalance.product_id).join(m.Warehouse,m.Warehouse.id==m.StockBalance.warehouse_id).where(m.StockBalance.organization_id==user.organization_id).order_by(m.Product.name)).all()
    return [{"id":str(b.id),"sku":p.sku,"product":p.name,"warehouse":w.name,"physical":b.physical_qty,"reserved":b.reserved_qty,"blocked":b.blocked_qty,"available":b.physical_qty-b.reserved_qty-b.blocked_qty,"average_cost":b.average_cost,"value":svc.money(b.physical_qty*b.average_cost),"reorder_point":p.reorder_point} for b,p,w in rows]
@app.get("/api/v1/inventory/movements")
def stock_movements(product_id:UUID|None=None,warehouse_id:UUID|None=None,page_no:int=Query(1,alias="page",ge=1),size:int=Query(50,le=200),db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    stmt=select(m.StockMovement).where(m.StockMovement.organization_id==user.organization_id)
    if product_id: stmt=stmt.where(m.StockMovement.product_id==product_id)
    if warehouse_id: stmt=stmt.where(m.StockMovement.warehouse_id==warehouse_id)
    return page(stmt.order_by(m.StockMovement.created_at.desc(),m.StockMovement.id.desc()),db,page_no,size)

@app.get("/api/v1/inventory/reorder-suggestions")
def reorder_suggestions(db:Session=Depends(get_db),user:m.User=Depends(current_user)):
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

@app.get("/api/v1/inventory/transfers",response_model=list[s.StockTransferOut])
def stock_transfers(db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    return db.scalars(select(m.StockTransfer).where(
        m.StockTransfer.organization_id==user.organization_id,
    ).order_by(m.StockTransfer.id.desc())).all()

@app.post("/api/v1/inventory/transfers",response_model=s.StockTransferOut,status_code=201)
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

@app.post("/api/v1/inventory/transfers/{id}/dispatch",response_model=s.StockTransferOut)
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

@app.post("/api/v1/inventory/transfers/{id}/receive",response_model=s.StockTransferOut)
def receive_stock_transfer(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.INVENTORY,m.Role.WAREHOUSE))):
    transfer=db.scalar(select(m.StockTransfer).where(
        m.StockTransfer.id==id,m.StockTransfer.organization_id==user.organization_id,
    ).with_for_update())
    if not transfer:
        raise HTTPException(404,"Stock transfer not found")
    try:
        svc.receive_stock_transfer(db,user,transfer)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return transfer

@app.get("/api/v1/inventory/adjustments",response_model=list[s.StockAdjustmentOut])
def stock_adjustments(db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    return db.scalars(select(m.StockAdjustment).where(
        m.StockAdjustment.organization_id==user.organization_id,
    ).order_by(m.StockAdjustment.created_at.desc())).all()

@app.post("/api/v1/inventory/adjustments",response_model=s.StockAdjustmentOut,status_code=201)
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

@app.post("/api/v1/inventory/adjustments/{id}/approve",response_model=s.StockAdjustmentOut)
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

@app.get("/api/v1/inventory/counts",response_model=list[s.StockCountOut])
def stock_counts(db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    return db.scalars(select(m.StockCount).where(
        m.StockCount.organization_id==user.organization_id,
    ).order_by(m.StockCount.created_at.desc())).all()

@app.post("/api/v1/inventory/counts",response_model=s.StockCountOut,status_code=201)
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

@app.post("/api/v1/inventory/counts/{id}/reconcile",response_model=s.StockCountOut)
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
@app.get("/api/v1/reports/ageing")
def ageing(kind:str=Query(pattern="^(sales|purchase)$"),db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    today=__import__('datetime').date.today(); rows=db.execute(select(m.Invoice,m.Party).join(m.Party).where(m.Invoice.organization_id==user.organization_id,m.Invoice.kind==kind,m.Invoice.status==m.DocStatus.POSTED,m.Invoice.outstanding>0).order_by(m.Invoice.due_date)).all()
    out=[]
    for inv,party in rows:
        days=(today-inv.due_date).days; bucket="Not due" if days<=0 else "1–30" if days<=30 else "31–60" if days<=60 else "61–90" if days<=90 else "90+"
        out.append({"invoice":inv.number,"party":party.name,"due_date":inv.due_date,"outstanding":inv.outstanding,"days_overdue":max(0,days),"bucket":bucket})
    return out

@app.get("/api/v1/accounts")
def chart_of_accounts(db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    return db.scalars(select(m.Account).where(m.Account.organization_id==user.organization_id).order_by(m.Account.code)).all()

@app.get("/api/v1/reports/general-ledger")
def general_ledger(account_code:str|None=None,from_date:date|None=None,to_date:date|None=None,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    if from_date and to_date and from_date>to_date: raise HTTPException(422,"from_date must not be after to_date")
    if account_code and not db.scalar(select(m.Account.id).where(m.Account.organization_id==user.organization_id,m.Account.code==account_code)):
        raise HTTPException(404,"Account not found")
    return reporting.general_ledger(db,user.organization_id,account_code,from_date,to_date)

@app.get("/api/v1/reports/trial-balance")
def trial_balance(as_of:date|None=None,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    return reporting.trial_balance(db,user.organization_id,as_of)

@app.get("/api/v1/reports/profit-and-loss")
def profit_and_loss(from_date:date|None=None,to_date:date|None=None,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    if from_date and to_date and from_date>to_date: raise HTTPException(422,"from_date must not be after to_date")
    return reporting.profit_and_loss(db,user.organization_id,from_date,to_date)

@app.get("/api/v1/reports/balance-sheet")
def balance_sheet(as_of:date|None=None,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    return reporting.balance_sheet(db,user.organization_id,as_of)

@app.get("/api/v1/reports/cash-book")
def cash_book(from_date:date|None=None,to_date:date|None=None,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    if from_date and to_date and from_date>to_date: raise HTTPException(422,"from_date must not be after to_date")
    return reporting.cash_book(db,user.organization_id,"CASH",from_date,to_date)

@app.get("/api/v1/reports/bank-book")
def bank_book(from_date:date|None=None,to_date:date|None=None,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    if from_date and to_date and from_date>to_date: raise HTTPException(422,"from_date must not be after to_date")
    return reporting.cash_book(db,user.organization_id,"BANK",from_date,to_date)

@app.get("/api/v1/reports/gst-summary")
def gst_summary(from_date:date|None=None,to_date:date|None=None,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    if from_date and to_date and from_date>to_date: raise HTTPException(422,"from_date must not be after to_date")
    return reporting.gst_summary(db,user.organization_id,from_date,to_date)

@app.get("/api/v1/reports/export.csv")
def export_report(report:str=Query(pattern="^(general-ledger|trial-balance|profit-and-loss|balance-sheet|cash-book|bank-book|gst-summary|receivables-ageing|payables-ageing|chart-of-accounts)$"),from_date:date|None=None,to_date:date|None=None,as_of:date|None=None,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    if from_date and to_date and from_date>to_date: raise HTTPException(422,"from_date must not be after to_date")
    if report=="general-ledger": result=reporting.general_ledger(db,user.organization_id,start_date=from_date,end_date=to_date)
    elif report=="trial-balance": result=reporting.trial_balance(db,user.organization_id,as_of)
    elif report=="profit-and-loss":
        result=reporting.profit_and_loss(db,user.organization_id,from_date,to_date)
        result={"items":[{"section":"income",**item} for item in result["income"]]+[{"section":"expense",**item} for item in result["expenses"]]}
    elif report=="balance-sheet":
        result=reporting.balance_sheet(db,user.organization_id,as_of)
        result={"items":[{"section":"asset",**item} for item in result["assets"]]+[{"section":"liability",**item} for item in result["liabilities"]]+[{"section":"equity",**item} for item in result["equity"]]+[{"section":"retained_earnings","balance":result["retained_earnings"]}]}
    elif report in ("cash-book","bank-book"):
        result=reporting.cash_book(db,user.organization_id,"CASH" if report=="cash-book" else "BANK",from_date,to_date)
    elif report=="gst-summary": result={"items":reporting.gst_summary(db,user.organization_id,from_date,to_date)}
    elif report in ("receivables-ageing","payables-ageing"): result={"items":ageing("sales" if report=="receivables-ageing" else "purchase",db,user)}
    else: result={"items":[{"code":account.code,"name":account.name,"account_type":account.account_type} for account in db.scalars(select(m.Account).where(m.Account.organization_id==user.organization_id).order_by(m.Account.code)).all()]}
    response=Response(content=reporting.to_csv(result.get("items",[])),media_type="text/csv")
    response.headers["Content-Disposition"]=f'attachment; filename="{report}.csv"'
    return response

@app.get("/api/v1/audit")
def audits(db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.OWNER))): return db.scalars(select(m.AuditLog).where(m.AuditLog.organization_id==user.organization_id).order_by(m.AuditLog.created_at.desc()).limit(100)).all()
@app.get("/api/v1/dashboard",response_model=s.DashboardOut)
def dashboard(db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    org=user.organization_id
    total=lambda stmt: Decimal(db.scalar(stmt) or 0)
    sales=total(select(func.sum(m.Invoice.total)).where(m.Invoice.organization_id==org,m.Invoice.kind=="sales",m.Invoice.status==m.DocStatus.POSTED))-total(select(func.sum(m.ReturnDocument.total)).where(m.ReturnDocument.organization_id==org,m.ReturnDocument.kind=="sales",m.ReturnDocument.status=="posted")); purchases=total(select(func.sum(m.Invoice.total)).where(m.Invoice.organization_id==org,m.Invoice.kind=="purchase",m.Invoice.status==m.DocStatus.POSTED))-total(select(func.sum(m.ReturnDocument.total)).where(m.ReturnDocument.organization_id==org,m.ReturnDocument.kind=="purchase",m.ReturnDocument.status=="posted"))
    inventory_value=total(select(func.sum(m.StockBalance.physical_qty*m.StockBalance.average_cost)).where(m.StockBalance.organization_id==org))+total(select(func.sum(m.StockTransferItem.quantity*m.StockTransferItem.unit_cost)).join(m.StockTransfer,m.StockTransfer.id==m.StockTransferItem.transfer_id).where(m.StockTransfer.organization_id==org,m.StockTransfer.status=="in_transit")); receivables=total(select(func.sum(m.Invoice.outstanding)).where(m.Invoice.organization_id==org,m.Invoice.kind=="sales",m.Invoice.status==m.DocStatus.POSTED)); payables=total(select(func.sum(m.Invoice.outstanding)).where(m.Invoice.organization_id==org,m.Invoice.kind=="purchase",m.Invoice.status==m.DocStatus.POSTED))
    cash_in=total(select(func.sum(m.Payment.amount)).where(m.Payment.organization_id==org,m.Payment.direction==m.PaymentDirection.RECEIPT))-total(select(func.sum(m.Payment.amount)).join(m.FinancialReversal,m.FinancialReversal.source_id==m.Payment.id).where(m.FinancialReversal.organization_id==org,m.FinancialReversal.source_type=="payment",m.Payment.direction==m.PaymentDirection.RECEIPT)); cash_out=total(select(func.sum(m.Payment.amount)).where(m.Payment.organization_id==org,m.Payment.direction==m.PaymentDirection.PAYMENT))-total(select(func.sum(m.Payment.amount)).join(m.FinancialReversal,m.FinancialReversal.source_id==m.Payment.id).where(m.FinancialReversal.organization_id==org,m.FinancialReversal.source_type=="payment",m.Payment.direction==m.PaymentDirection.PAYMENT))+total(select(func.sum(m.CustomerRefund.amount)).where(m.CustomerRefund.organization_id==org)); cogs=total(select(func.coalesce(func.sum(m.JournalLine.debit-m.JournalLine.credit),0)).join(m.Account,m.Account.id==m.JournalLine.account_id).join(m.JournalEntry,m.JournalEntry.id==m.JournalLine.journal_entry_id).where(m.JournalEntry.organization_id==org,m.Account.code=="COGS")); low=total(select(func.count()).select_from(m.StockBalance).join(m.Product).where(m.StockBalance.organization_id==org,(m.StockBalance.physical_qty-m.StockBalance.reserved_qty-m.StockBalance.blocked_qty)<=m.Product.reorder_point)); pending=total(select(func.count()).select_from(m.SalesOrder).where(m.SalesOrder.organization_id==org,m.SalesOrder.status.in_([m.DocStatus.DRAFT,m.DocStatus.CONFIRMED,m.DocStatus.PARTIAL])))
    audits=db.scalars(select(m.AuditLog).where(m.AuditLog.organization_id==org).order_by(m.AuditLog.created_at.desc()).limit(8)).all(); recent=[{"action":a.action,"entity":a.entity_type,"at":a.created_at.isoformat()} for a in audits]
    return s.DashboardOut(sales=sales,purchases=purchases,gross_margin=sales-cogs,inventory_value=inventory_value,receivables=receivables,payables=payables,cash_in=cash_in,cash_out=cash_out,low_stock=int(low),pending_orders=int(pending),recent=recent)

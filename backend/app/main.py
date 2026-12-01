import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID
from fastapi import Cookie, Depends, FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from app import models as m, schemas as s, services as svc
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

@app.post("/api/v1/invoices/purchase",status_code=201)
def purchase_invoice(data:s.InvoiceIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT,m.Role.PURCHASE))):
    po=db.get(m.PurchaseOrder,data.source_id)
    if not po or po.organization_id!=user.organization_id or po.status not in (m.DocStatus.PARTIAL,m.DocStatus.COMPLETE): raise HTTPException(409,"Purchase order has no approved receipt")
    if db.scalar(select(m.Invoice).where(m.Invoice.organization_id==user.organization_id,m.Invoice.kind=="purchase",m.Invoice.source_id==po.id).limit(1)): raise HTTPException(409,"Purchase invoice already posted")
    party=db.get(m.Party,po.supplier_id); row=m.Invoice(organization_id=user.organization_id,number=svc.sequence(db,user.organization_id,"PI"),kind="purchase",party_id=po.supplier_id,source_id=po.id,invoice_date=data.invoice_date,due_date=data.invoice_date+timedelta(days=party.credit_days),total=po.total,outstanding=0,created_by=user.id); db.add(row); db.flush(); svc.post_invoice(db,user,row); db.commit(); return row
@app.post("/api/v1/invoices/sales",status_code=201)
def sales_invoice(data:s.InvoiceIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT,m.Role.SALES))):
    so=db.get(m.SalesOrder,data.source_id)
    if not so or so.organization_id!=user.organization_id or so.status not in (m.DocStatus.CONFIRMED,m.DocStatus.PARTIAL,m.DocStatus.COMPLETE): raise HTTPException(409,"Sales order is not confirmed")
    if db.scalar(select(m.Invoice).where(m.Invoice.organization_id==user.organization_id,m.Invoice.kind=="sales",m.Invoice.source_id==so.id).limit(1)): raise HTTPException(409,"Sales invoice already posted")
    party=db.get(m.Party,so.customer_id); row=m.Invoice(organization_id=user.organization_id,number=svc.sequence(db,user.organization_id,"SI"),kind="sales",party_id=so.customer_id,source_id=so.id,invoice_date=data.invoice_date,due_date=data.invoice_date+timedelta(days=party.credit_days),total=so.total,outstanding=0,created_by=user.id); db.add(row); db.flush(); svc.post_invoice(db,user,row); db.commit(); return row
@app.get("/api/v1/invoices")
def invoices(kind:str|None=None,db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    stmt=select(m.Invoice).where(m.Invoice.organization_id==user.organization_id)
    if kind: stmt=stmt.where(m.Invoice.kind==kind)
    return db.scalars(stmt.order_by(m.Invoice.invoice_date.desc(),m.Invoice.id.desc())).all()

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
@app.post("/api/v1/deliveries/{id}/dispatch")
def dispatch(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.WAREHOUSE))):
    row=db.scalar(select(m.Delivery).where(m.Delivery.id==id,m.Delivery.organization_id==user.organization_id).with_for_update())
    if not row: raise HTTPException(404,"Delivery not found")
    svc.dispatch(db,user,row); db.commit(); return row
@app.post("/api/v1/deliveries/{id}/complete")
def complete_delivery(id:UUID,data:s.CompleteDelivery,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.DELIVERY,m.Role.WAREHOUSE))):
    row=db.scalar(select(m.Delivery).where(m.Delivery.id==id,m.Delivery.organization_id==user.organization_id).with_for_update())
    if not row or row.status!="dispatched": raise HTTPException(409,"Delivery is not dispatched")
    row.status="delivered"; row.delivered_at=m.now(); row.recipient_name=data.recipient_name; svc.audit(db,user,"delivery.complete",row); db.commit(); return row

@app.post("/api/v1/payments",status_code=201)
def payment(data:s.PaymentIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    prefix="REC" if data.direction==m.PaymentDirection.RECEIPT else "PAY"
    row=m.Payment(organization_id=user.organization_id,number=svc.sequence(db,user.organization_id,prefix),direction=data.direction,party_id=data.party_id,amount=data.amount,method=data.method,reference=data.reference,payment_date=data.payment_date,created_by=user.id)
    for x in data.allocations: row.allocations.append(m.PaymentAllocation(invoice_id=x.invoice_id,amount=x.amount))
    db.add(row); db.flush(); svc.post_payment(db,user,row); db.commit(); return row
@app.get("/api/v1/payments")
def payments(db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    return db.scalars(select(m.Payment).where(m.Payment.organization_id==user.organization_id).order_by(m.Payment.payment_date.desc(),m.Payment.id.desc())).all()
@app.post("/api/v1/payments/{id}/allocations",status_code=201)
def allocate_payment(id:UUID,data:s.PaymentAllocationsIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    row=db.scalar(select(m.Payment).where(m.Payment.id==id,m.Payment.organization_id==user.organization_id).with_for_update())
    if not row: raise HTTPException(404,"Payment not found")
    svc.allocate_payment(db,user,row,data.allocations); db.commit(); return row

@app.get("/api/v1/inventory/balances")
def inventory(db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    rows=db.execute(select(m.StockBalance,m.Product,m.Warehouse).join(m.Product,m.Product.id==m.StockBalance.product_id).join(m.Warehouse,m.Warehouse.id==m.StockBalance.warehouse_id).where(m.StockBalance.organization_id==user.organization_id).order_by(m.Product.name)).all()
    return [{"id":str(b.id),"sku":p.sku,"product":p.name,"warehouse":w.name,"physical":b.physical_qty,"reserved":b.reserved_qty,"available":b.physical_qty-b.reserved_qty-b.blocked_qty,"average_cost":b.average_cost,"value":svc.money(b.physical_qty*b.average_cost),"reorder_point":p.reorder_point} for b,p,w in rows]
@app.get("/api/v1/inventory/movements")
def stock_movements(product_id:UUID|None=None,warehouse_id:UUID|None=None,page_no:int=Query(1,alias="page",ge=1),size:int=Query(50,le=200),db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    stmt=select(m.StockMovement).where(m.StockMovement.organization_id==user.organization_id)
    if product_id: stmt=stmt.where(m.StockMovement.product_id==product_id)
    if warehouse_id: stmt=stmt.where(m.StockMovement.warehouse_id==warehouse_id)
    return page(stmt.order_by(m.StockMovement.created_at.desc(),m.StockMovement.id.desc()),db,page_no,size)
@app.get("/api/v1/reports/ageing")
def ageing(kind:str=Query(pattern="^(sales|purchase)$"),db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    today=__import__('datetime').date.today(); rows=db.execute(select(m.Invoice,m.Party).join(m.Party).where(m.Invoice.organization_id==user.organization_id,m.Invoice.kind==kind,m.Invoice.status==m.DocStatus.POSTED,m.Invoice.outstanding>0).order_by(m.Invoice.due_date)).all()
    out=[]
    for inv,party in rows:
        days=(today-inv.due_date).days; bucket="Not due" if days<=0 else "1–30" if days<=30 else "31–60" if days<=60 else "61–90" if days<=90 else "90+"
        out.append({"invoice":inv.number,"party":party.name,"due_date":inv.due_date,"outstanding":inv.outstanding,"days_overdue":max(0,days),"bucket":bucket})
    return out
@app.get("/api/v1/audit")
def audits(db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.OWNER))): return db.scalars(select(m.AuditLog).where(m.AuditLog.organization_id==user.organization_id).order_by(m.AuditLog.created_at.desc()).limit(100)).all()
@app.get("/api/v1/dashboard",response_model=s.DashboardOut)
def dashboard(db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    org=user.organization_id
    total=lambda stmt: Decimal(db.scalar(stmt) or 0)
    sales=total(select(func.sum(m.Invoice.total)).where(m.Invoice.organization_id==org,m.Invoice.kind=="sales",m.Invoice.status==m.DocStatus.POSTED)); purchases=total(select(func.sum(m.Invoice.total)).where(m.Invoice.organization_id==org,m.Invoice.kind=="purchase",m.Invoice.status==m.DocStatus.POSTED))
    inventory_value=total(select(func.sum(m.StockBalance.physical_qty*m.StockBalance.average_cost)).where(m.StockBalance.organization_id==org)); receivables=total(select(func.sum(m.Invoice.outstanding)).where(m.Invoice.organization_id==org,m.Invoice.kind=="sales",m.Invoice.status==m.DocStatus.POSTED)); payables=total(select(func.sum(m.Invoice.outstanding)).where(m.Invoice.organization_id==org,m.Invoice.kind=="purchase",m.Invoice.status==m.DocStatus.POSTED))
    cash_in=total(select(func.sum(m.Payment.amount)).where(m.Payment.organization_id==org,m.Payment.direction==m.PaymentDirection.RECEIPT)); cash_out=total(select(func.sum(m.Payment.amount)).where(m.Payment.organization_id==org,m.Payment.direction==m.PaymentDirection.PAYMENT)); low=total(select(func.count()).select_from(m.StockBalance).join(m.Product).where(m.StockBalance.organization_id==org,(m.StockBalance.physical_qty-m.StockBalance.reserved_qty)<=m.Product.reorder_point)); pending=total(select(func.count()).select_from(m.SalesOrder).where(m.SalesOrder.organization_id==org,m.SalesOrder.status.in_([m.DocStatus.DRAFT,m.DocStatus.CONFIRMED,m.DocStatus.PARTIAL])))
    audits=db.scalars(select(m.AuditLog).where(m.AuditLog.organization_id==org).order_by(m.AuditLog.created_at.desc()).limit(8)).all(); recent=[{"action":a.action,"entity":a.entity_type,"at":a.created_at.isoformat()} for a in audits]
    return s.DashboardOut(sales=sales,purchases=purchases,gross_margin=sales-purchases,inventory_value=inventory_value,receivables=receivables,payables=payables,cash_in=cash_in,cash_out=cash_out,low_stock=int(low),pending_orders=int(pending),recent=recent)

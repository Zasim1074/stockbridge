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
from app.repositories.common import paginate

router = APIRouter()

@router.get("/api/v1/parties")
def parties(search:str="",kind:m.PartyKind|None=None,page_no:int=Query(1,alias="page",ge=1),size:int=Query(20,le=100),db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    stmt=select(m.Party).where(m.Party.organization_id==user.organization_id)
    if search: stmt=stmt.where(or_(m.Party.name.ilike(f"%{search}%"),m.Party.code.ilike(f"%{search}%")))
    if kind: stmt=stmt.where(or_(m.Party.kind==kind,m.Party.kind==m.PartyKind.BOTH))
    return paginate(db,stmt.order_by(m.Party.name,m.Party.id),page_no,size)
@router.post("/api/v1/parties",response_model=s.PartyOut,status_code=201)
def create_party(data:s.PartyIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.SALES,m.Role.PURCHASE))):
    row=m.Party(organization_id=user.organization_id,**data.model_dump()); db.add(row); db.flush(); svc.audit(db,user,"party.create",row); db.commit(); return row
@router.get("/api/v1/parties/{id}",response_model=s.PartyOut)
def party_detail(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    row=db.scalar(select(m.Party).where(m.Party.id==id,m.Party.organization_id==user.organization_id))
    if not row: raise HTTPException(404,"Party not found")
    return row
@router.put("/api/v1/parties/{id}",response_model=s.PartyOut)
def update_party(id:UUID,data:s.PartyIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.SALES,m.Role.PURCHASE))):
    row=db.scalar(select(m.Party).where(m.Party.id==id,m.Party.organization_id==user.organization_id).with_for_update())
    if not row: raise HTTPException(404,"Party not found")
    for key,value in data.model_dump().items(): setattr(row,key,value)
    svc.audit(db,user,"party.update",row); db.commit(); return row
@router.get("/api/v1/products")
def products(search:str="",page_no:int=Query(1,alias="page",ge=1),size:int=Query(20,le=100),db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    stmt=select(m.Product).where(m.Product.organization_id==user.organization_id)
    if search: stmt=stmt.where(or_(m.Product.name.ilike(f"%{search}%"),m.Product.sku.ilike(f"%{search}%")))
    return paginate(db,stmt.order_by(m.Product.name,m.Product.id),page_no,size)
@router.post("/api/v1/products",response_model=s.ProductOut,status_code=201)
def create_product(data:s.ProductIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.INVENTORY))):
    row=m.Product(organization_id=user.organization_id,**data.model_dump()); db.add(row); db.flush(); svc.audit(db,user,"product.create",row); db.commit(); return row
@router.get("/api/v1/products/{id}",response_model=s.ProductOut)
def product_detail(id:UUID,db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    row=db.scalar(select(m.Product).where(m.Product.id==id,m.Product.organization_id==user.organization_id))
    if not row: raise HTTPException(404,"Product not found")
    return row
@router.put("/api/v1/products/{id}",response_model=s.ProductOut)
def update_product(id:UUID,data:s.ProductIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.INVENTORY))):
    row=db.scalar(select(m.Product).where(m.Product.id==id,m.Product.organization_id==user.organization_id).with_for_update())
    if not row: raise HTTPException(404,"Product not found")
    for key,value in data.model_dump().items(): setattr(row,key,value)
    svc.audit(db,user,"product.update",row); db.commit(); return row
@router.get("/api/v1/warehouses",response_model=list[s.WarehouseOut])
def warehouses(db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    return db.scalars(select(m.Warehouse).where(m.Warehouse.organization_id==user.organization_id).order_by(m.Warehouse.name)).all()
@router.post("/api/v1/warehouses",response_model=s.WarehouseOut,status_code=201)
def create_warehouse(data:s.WarehouseIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.INVENTORY))):
    row=m.Warehouse(organization_id=user.organization_id,**data.model_dump()); db.add(row); db.flush(); svc.audit(db,user,"warehouse.create",row); db.commit(); return row
@router.put("/api/v1/warehouses/{id}",response_model=s.WarehouseOut)
def update_warehouse(id:UUID,data:s.WarehouseIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.INVENTORY))):
    row=db.scalar(select(m.Warehouse).where(m.Warehouse.id==id,m.Warehouse.organization_id==user.organization_id).with_for_update())
    if not row: raise HTTPException(404,"Warehouse not found")
    for key,value in data.model_dump().items(): setattr(row,key,value)
    svc.audit(db,user,"warehouse.update",row); db.commit(); return row
@router.get("/api/v1/parties/{id}/ledger")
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


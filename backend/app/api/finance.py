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
@router.post("/api/v1/payments",status_code=201)
def payment(data:s.PaymentIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    prefix="REC" if data.direction==m.PaymentDirection.RECEIPT else "PAY"
    row=m.Payment(organization_id=user.organization_id,number=svc.sequence(db,user.organization_id,prefix),direction=data.direction,party_id=data.party_id,amount=data.amount,method=data.method,reference=data.reference,payment_date=data.payment_date,created_by=user.id)
    for x in data.allocations: row.allocations.append(m.PaymentAllocation(invoice_id=x.invoice_id,amount=x.amount))
    db.add(row); db.flush(); svc.post_payment(db,user,row); db.commit(); return row
@router.get("/api/v1/payments")
def payments(db:Session=Depends(get_db),user:m.User=Depends(staff_user)):
    rows=db.scalars(select(m.Payment).where(m.Payment.organization_id==user.organization_id).order_by(m.Payment.payment_date.desc(),m.Payment.id.desc())).all()
    reversed_ids=set(db.scalars(select(m.FinancialReversal.source_id).where(
        m.FinancialReversal.organization_id==user.organization_id,
        m.FinancialReversal.source_type=="payment",
    )).all())
    return [{**s.PaymentOut.model_validate(row).model_dump(mode="json"),"is_reversed":row.id in reversed_ids} for row in rows]
@router.post("/api/v1/payments/{id}/allocations",status_code=201)
def allocate_payment(id:UUID,data:s.PaymentAllocationsIn,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    row=db.scalar(select(m.Payment).where(m.Payment.id==id,m.Payment.organization_id==user.organization_id).with_for_update())
    if not row: raise HTTPException(404,"Payment not found")
    svc.allocate_payment(db,user,row,data.allocations); db.commit(); return row
@router.post("/api/v1/payments/{id}/reverse",response_model=s.ReversalOut,status_code=201)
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

@router.get("/api/v1/expense-categories",response_model=list[s.ExpenseCategoryOut])
def expense_categories(db:Session=Depends(get_db),user:m.User=Depends(staff_user)):
    return db.scalars(select(m.ExpenseCategory).where(
        m.ExpenseCategory.organization_id==user.organization_id,
        m.ExpenseCategory.is_active.is_(True),
    ).order_by(m.ExpenseCategory.name)).all()

@router.post("/api/v1/expense-categories",response_model=s.ExpenseCategoryOut,status_code=201)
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

@router.get("/api/v1/expenses",response_model=list[s.ExpenseOut])
def expenses(db:Session=Depends(get_db),user:m.User=Depends(staff_user)):
    return db.scalars(select(m.Expense).where(
        m.Expense.organization_id==user.organization_id,
    ).order_by(m.Expense.expense_date.desc(),m.Expense.created_at.desc())).all()

@router.post("/api/v1/expenses",response_model=s.ExpenseOut,status_code=201)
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

@router.post("/api/v1/expenses/{id}/approve",response_model=s.ExpenseOut)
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

@router.get("/api/v1/approvals")
def approval_queue(db:Session=Depends(get_db),user:m.User=Depends(staff_user)):
    pending=[]
    for row in db.scalars(select(m.Expense).where(
        m.Expense.organization_id==user.organization_id,m.Expense.status=="submitted",
    )).all():
        pending.append({
            "id":row.id,"kind":"expense","number":row.number,"amount":row.amount,
            "created_at":row.created_at,"status":row.status,"created_by":row.created_by,
        })
    for row in db.scalars(select(m.StockAdjustment).where(
        m.StockAdjustment.organization_id==user.organization_id,m.StockAdjustment.status=="submitted",
    )).all():
        pending.append({
            "id":row.id,"kind":"stock_adjustment","number":row.number,"amount":None,
            "created_at":row.created_at,"status":row.status,"created_by":row.created_by,
        })
    for row in db.scalars(select(m.ReturnDocument).where(
        m.ReturnDocument.organization_id==user.organization_id,m.ReturnDocument.status=="inspected",
    )).all():
        pending.append({
            "id":row.id,"kind":f"{row.kind}_return","number":row.number,"amount":row.total,
            "created_at":row.inspected_at or row.created_at,"status":row.status,"created_by":row.created_by,
        })
    return sorted(pending,key=lambda item:item["created_at"],reverse=True)


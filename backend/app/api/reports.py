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
@router.get("/api/v1/reports/ageing")
def ageing(kind:str=Query(pattern="^(sales|purchase)$"),db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    today=__import__('datetime').date.today(); rows=db.execute(select(m.Invoice,m.Party).join(m.Party).where(m.Invoice.organization_id==user.organization_id,m.Invoice.kind==kind,m.Invoice.status==m.DocStatus.POSTED,m.Invoice.outstanding>0).order_by(m.Invoice.due_date)).all()
    out=[]
    for inv,party in rows:
        days=(today-inv.due_date).days; bucket="Not due" if days<=0 else "1–30" if days<=30 else "31–60" if days<=60 else "61–90" if days<=90 else "90+"
        out.append({"invoice":inv.number,"party":party.name,"due_date":inv.due_date,"outstanding":inv.outstanding,"days_overdue":max(0,days),"bucket":bucket})
    return out

@router.get("/api/v1/accounts")
def chart_of_accounts(db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    return db.scalars(select(m.Account).where(m.Account.organization_id==user.organization_id).order_by(m.Account.code)).all()

@router.get("/api/v1/reports/general-ledger")
def general_ledger(account_code:str|None=None,from_date:date|None=None,to_date:date|None=None,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    if from_date and to_date and from_date>to_date: raise HTTPException(422,"from_date must not be after to_date")
    if account_code and not db.scalar(select(m.Account.id).where(m.Account.organization_id==user.organization_id,m.Account.code==account_code)):
        raise HTTPException(404,"Account not found")
    return reporting.general_ledger(db,user.organization_id,account_code,from_date,to_date)

@router.get("/api/v1/reports/trial-balance")
def trial_balance(as_of:date|None=None,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    return reporting.trial_balance(db,user.organization_id,as_of)

@router.get("/api/v1/reports/profit-and-loss")
def profit_and_loss(from_date:date|None=None,to_date:date|None=None,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    if from_date and to_date and from_date>to_date: raise HTTPException(422,"from_date must not be after to_date")
    return reporting.profit_and_loss(db,user.organization_id,from_date,to_date)

@router.get("/api/v1/reports/balance-sheet")
def balance_sheet(as_of:date|None=None,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    return reporting.balance_sheet(db,user.organization_id,as_of)

@router.get("/api/v1/reports/cash-book")
def cash_book(from_date:date|None=None,to_date:date|None=None,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    if from_date and to_date and from_date>to_date: raise HTTPException(422,"from_date must not be after to_date")
    return reporting.cash_book(db,user.organization_id,"CASH",from_date,to_date)

@router.get("/api/v1/reports/bank-book")
def bank_book(from_date:date|None=None,to_date:date|None=None,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    if from_date and to_date and from_date>to_date: raise HTTPException(422,"from_date must not be after to_date")
    return reporting.cash_book(db,user.organization_id,"BANK",from_date,to_date)

@router.get("/api/v1/reports/gst-summary")
def gst_summary(from_date:date|None=None,to_date:date|None=None,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.ACCOUNTANT))):
    if from_date and to_date and from_date>to_date: raise HTTPException(422,"from_date must not be after to_date")
    return reporting.gst_summary(db,user.organization_id,from_date,to_date)

@router.get("/api/v1/reports/export.csv")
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

@router.get("/api/v1/audit")
def audits(db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.OWNER))): return db.scalars(select(m.AuditLog).where(m.AuditLog.organization_id==user.organization_id).order_by(m.AuditLog.created_at.desc()).limit(100)).all()
@router.get("/api/v1/dashboard",response_model=s.DashboardOut)
def dashboard(db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    org=user.organization_id
    total=lambda stmt: Decimal(db.scalar(stmt) or 0)
    sales=total(select(func.sum(m.Invoice.total)).where(m.Invoice.organization_id==org,m.Invoice.kind=="sales",m.Invoice.status==m.DocStatus.POSTED))-total(select(func.sum(m.ReturnDocument.total)).where(m.ReturnDocument.organization_id==org,m.ReturnDocument.kind=="sales",m.ReturnDocument.status=="posted")); purchases=total(select(func.sum(m.Invoice.total)).where(m.Invoice.organization_id==org,m.Invoice.kind=="purchase",m.Invoice.status==m.DocStatus.POSTED))-total(select(func.sum(m.ReturnDocument.total)).where(m.ReturnDocument.organization_id==org,m.ReturnDocument.kind=="purchase",m.ReturnDocument.status=="posted"))
    inventory_value=total(select(func.sum(m.StockBalance.physical_qty*m.StockBalance.average_cost)).where(m.StockBalance.organization_id==org))+total(select(func.sum(m.StockTransferItem.quantity*m.StockTransferItem.unit_cost)).join(m.StockTransfer,m.StockTransfer.id==m.StockTransferItem.transfer_id).where(m.StockTransfer.organization_id==org,m.StockTransfer.status=="in_transit")); receivables=total(select(func.sum(m.Invoice.outstanding)).where(m.Invoice.organization_id==org,m.Invoice.kind=="sales",m.Invoice.status==m.DocStatus.POSTED)); payables=total(select(func.sum(m.Invoice.outstanding)).where(m.Invoice.organization_id==org,m.Invoice.kind=="purchase",m.Invoice.status==m.DocStatus.POSTED))
    cash_in=total(select(func.sum(m.Payment.amount)).where(m.Payment.organization_id==org,m.Payment.direction==m.PaymentDirection.RECEIPT))-total(select(func.sum(m.Payment.amount)).join(m.FinancialReversal,m.FinancialReversal.source_id==m.Payment.id).where(m.FinancialReversal.organization_id==org,m.FinancialReversal.source_type=="payment",m.Payment.direction==m.PaymentDirection.RECEIPT)); cash_out=total(select(func.sum(m.Payment.amount)).where(m.Payment.organization_id==org,m.Payment.direction==m.PaymentDirection.PAYMENT))-total(select(func.sum(m.Payment.amount)).join(m.FinancialReversal,m.FinancialReversal.source_id==m.Payment.id).where(m.FinancialReversal.organization_id==org,m.FinancialReversal.source_type=="payment",m.Payment.direction==m.PaymentDirection.PAYMENT))+total(select(func.sum(m.CustomerRefund.amount)).where(m.CustomerRefund.organization_id==org)); cogs=total(select(func.coalesce(func.sum(m.JournalLine.debit-m.JournalLine.credit),0)).join(m.Account,m.Account.id==m.JournalLine.account_id).join(m.JournalEntry,m.JournalEntry.id==m.JournalLine.journal_entry_id).where(m.JournalEntry.organization_id==org,m.Account.code=="COGS")); low=total(select(func.count()).select_from(m.StockBalance).join(m.Product).where(m.StockBalance.organization_id==org,(m.StockBalance.physical_qty-m.StockBalance.reserved_qty-m.StockBalance.blocked_qty)<=m.Product.reorder_point)); pending=total(select(func.count()).select_from(m.SalesOrder).where(m.SalesOrder.organization_id==org,m.SalesOrder.status.in_([m.DocStatus.DRAFT,m.DocStatus.CONFIRMED,m.DocStatus.PARTIAL])))
    audits=db.scalars(select(m.AuditLog).where(m.AuditLog.organization_id==org).order_by(m.AuditLog.created_at.desc()).limit(8)).all(); recent=[{"action":a.action,"entity":a.entity_type,"at":a.created_at.isoformat()} for a in audits]
    return s.DashboardOut(sales=sales,purchases=purchases,gross_margin=sales-cogs,inventory_value=inventory_value,receivables=receivables,payables=payables,cash_in=cash_in,cash_out=cash_out,low_stock=int(low),pending_orders=int(pending),recent=recent)

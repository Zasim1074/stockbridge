import csv
from datetime import date
from decimal import Decimal
from io import StringIO

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import models as m


ZERO = Decimal("0")


def _journal_query(db: Session, organization_id, account_code=None, start_date=None, end_date=None):
    statement = (
        select(m.JournalEntry, m.JournalLine, m.Account)
        .join(m.JournalLine, m.JournalLine.journal_entry_id == m.JournalEntry.id)
        .join(m.Account, m.Account.id == m.JournalLine.account_id)
        .where(m.JournalEntry.organization_id == organization_id)
    )
    if account_code:
        statement = statement.where(m.Account.code == account_code)
    if start_date:
        statement = statement.where(m.JournalEntry.entry_date >= start_date)
    if end_date:
        statement = statement.where(m.JournalEntry.entry_date <= end_date)
    return statement.order_by(m.JournalEntry.entry_date, m.JournalEntry.id, m.JournalLine.id)


def general_ledger(db: Session, organization_id, account_code=None, start_date=None, end_date=None):
    opening = {}
    accounts = {}
    entries = []
    statement = _journal_query(db, organization_id, account_code, end_date=end_date)
    for entry, line, account in db.execute(statement):
        accounts[account.id] = account
        normal_balance = line.debit - line.credit if account.account_type in ("asset", "expense") else line.credit - line.debit
        if start_date and entry.entry_date < start_date:
            opening[account.id] = opening.get(account.id, ZERO) + normal_balance
            continue
        entries.append((entry, line, account, normal_balance))

    balances = {account_id: amount for account_id, amount in opening.items()}
    rows = []
    for entry, line, account, normal_balance in entries:
        balance = balances.get(account.id, ZERO) + normal_balance
        balances[account.id] = balance
        rows.append({
            "account_code": account.code,
            "account_name": account.name,
            "date": entry.entry_date,
            "journal_number": entry.number,
            "description": entry.description,
            "debit": line.debit,
            "credit": line.credit,
            "balance": balance,
        })
    return {
        "opening_balances": [
            {"account_code": accounts[account_id].code, "balance": amount}
            for account_id, amount in opening.items()
        ],
        "items": rows,
        "closing_balances": [
            {
                "account_code": accounts[account_id].code,
                "account_name": accounts[account_id].name,
                "balance": balances.get(account_id, opening.get(account_id, ZERO)),
            }
            for account_id in accounts
        ],
    }


def trial_balance(db: Session, organization_id, as_of: date | None = None):
    journal_totals = (
        select(
            m.JournalLine.account_id.label("account_id"),
            func.sum(m.JournalLine.debit).label("debit"),
            func.sum(m.JournalLine.credit).label("credit"),
        )
        .join(m.JournalEntry, m.JournalEntry.id == m.JournalLine.journal_entry_id)
        .where(m.JournalEntry.organization_id == organization_id)
    )
    if as_of:
        journal_totals = journal_totals.where(m.JournalEntry.entry_date <= as_of)
    journal_totals = journal_totals.group_by(m.JournalLine.account_id).subquery()
    statement = (
        select(
            m.Account.code,
            m.Account.name,
            m.Account.account_type,
            func.coalesce(journal_totals.c.debit, 0),
            func.coalesce(journal_totals.c.credit, 0),
        )
        .outerjoin(journal_totals, journal_totals.c.account_id == m.Account.id)
        .where(m.Account.organization_id == organization_id)
        .order_by(m.Account.code)
    )
    items = []
    for code, name, account_type, debit, credit in db.execute(statement):
        debit, credit = Decimal(debit), Decimal(credit)
        items.append({
            "account_code": code,
            "account_name": name,
            "account_type": account_type,
            "debit": debit,
            "credit": credit,
            "debit_balance": max(debit - credit, ZERO),
            "credit_balance": max(credit - debit, ZERO),
        })
    return {
        "items": items,
        "total_debits": sum((item["debit"] for item in items), ZERO),
        "total_credits": sum((item["credit"] for item in items), ZERO),
        "as_of": as_of,
    }


def _account_totals(db: Session, organization_id, account_types, start_date=None, end_date=None):
    statement = (
        select(
            m.Account.code,
            m.Account.name,
            m.Account.account_type,
            func.coalesce(func.sum(m.JournalLine.debit), 0),
            func.coalesce(func.sum(m.JournalLine.credit), 0),
        )
        .join(m.JournalLine, m.JournalLine.account_id == m.Account.id)
        .join(m.JournalEntry, m.JournalEntry.id == m.JournalLine.journal_entry_id)
        .where(
            m.JournalEntry.organization_id == organization_id,
            m.Account.account_type.in_(account_types),
        )
    )
    if start_date:
        statement = statement.where(m.JournalEntry.entry_date >= start_date)
    if end_date:
        statement = statement.where(m.JournalEntry.entry_date <= end_date)
    statement = statement.group_by(m.Account.id).order_by(m.Account.code)
    return [
        {
            "account_code": code,
            "account_name": name,
            "account_type": account_type,
            "debits": Decimal(debits),
            "credits": Decimal(credits),
            "balance": Decimal(credits) - Decimal(debits)
            if account_type == "income" or account_type == "liability"
            else Decimal(debits) - Decimal(credits),
        }
        for code, name, account_type, debits, credits in db.execute(statement)
    ]


def profit_and_loss(db: Session, organization_id, start_date=None, end_date=None):
    totals = _account_totals(db, organization_id, ("income", "expense"), start_date, end_date)
    income = [item for item in totals if item["account_type"] == "income"]
    expenses = [item for item in totals if item["account_type"] == "expense"]
    income_total = sum((item["balance"] for item in income), ZERO)
    expense_total = sum((item["balance"] for item in expenses), ZERO)
    return {
        "income": income,
        "income_total": income_total,
        "expenses": expenses,
        "expense_total": expense_total,
        "net_profit": income_total - expense_total,
        "start_date": start_date,
        "end_date": end_date,
    }


def balance_sheet(db: Session, organization_id, as_of: date | None = None):
    totals = _account_totals(db, organization_id, ("asset", "liability", "equity"), end_date=as_of)
    assets = [item for item in totals if item["account_type"] == "asset"]
    liabilities = [item for item in totals if item["account_type"] == "liability"]
    equity = [item for item in totals if item["account_type"] == "equity"]
    earnings = profit_and_loss(db, organization_id, end_date=as_of)["net_profit"]
    asset_total = sum((item["balance"] for item in assets), ZERO)
    liability_total = sum((item["balance"] for item in liabilities), ZERO)
    equity_total = sum((item["balance"] for item in equity), ZERO) + earnings
    return {
        "assets": assets,
        "asset_total": asset_total,
        "liabilities": liabilities,
        "liability_total": liability_total,
        "equity": equity,
        "retained_earnings": earnings,
        "equity_total": equity_total,
        "liabilities_and_equity": liability_total + equity_total,
        "difference": asset_total - liability_total - equity_total,
        "as_of": as_of,
    }


def cash_book(db: Session, organization_id, account_code="CASH", start_date=None, end_date=None):
    return general_ledger(db, organization_id, account_code, start_date, end_date)


def gst_summary(db: Session, organization_id, start_date=None, end_date=None):
    statement = (
        select(
            m.Invoice.kind,
            m.InvoiceItem.tax_rate,
            func.sum(m.InvoiceItem.quantity * m.InvoiceItem.unit_price),
            func.sum(m.InvoiceItem.line_total - m.InvoiceItem.quantity * m.InvoiceItem.unit_price),
        )
        .join(m.Invoice, m.Invoice.id == m.InvoiceItem.invoice_id)
        .where(
            m.Invoice.organization_id == organization_id,
            m.Invoice.status == m.DocStatus.POSTED,
        )
    )
    if start_date:
        statement = statement.where(m.Invoice.invoice_date >= start_date)
    if end_date:
        statement = statement.where(m.Invoice.invoice_date <= end_date)
    statement = statement.group_by(m.Invoice.kind, m.InvoiceItem.tax_rate).order_by(m.Invoice.kind, m.InvoiceItem.tax_rate)
    return [
        {
            "kind": kind,
            "tax_rate": Decimal(rate),
            "taxable_value": Decimal(taxable or 0),
            "tax_amount": Decimal(tax or 0),
        }
        for kind, rate, taxable, tax in db.execute(statement)
    ]


def to_csv(items):
    output = StringIO()
    if not items:
        output.write("No records\n")
    else:
        writer = csv.DictWriter(output, fieldnames=list(items[0].keys()))
        writer.writeheader()
        writer.writerows(items)
    return output.getvalue()

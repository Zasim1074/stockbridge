from decimal import Decimal
from sqlalchemy import select
from app.db import SessionLocal
from app import models as m
from app.security import hash_password


def seed() -> None:
    db = SessionLocal()
    try:
        org = db.scalar(select(m.Organization).where(m.Organization.name == "Apps4Growth Demo"))
        if not org:
            org = m.Organization(name="Apps4Growth Demo", gstin="27AAAAA0000A1Z5")
            db.add(org)
            db.flush()

        if not db.scalar(select(m.User).where(m.User.email == "owner@distribuerp.test")):
            db.add(m.User(
                organization_id=org.id,
                email="owner@distribuerp.test",
                full_name="Demo Owner",
                password_hash=hash_password("Owner@123"),
                role=m.Role.OWNER,
            ))

        accounts = [
            ("CASH", "Cash and Bank", "asset"),
            ("AR", "Accounts Receivable", "asset"),
            ("INVENTORY", "Inventory", "asset"),
            ("GRNI", "Goods Received Not Invoiced", "asset"),
            ("AP", "Accounts Payable", "liability"),
            ("CUSTOMER_ADVANCES", "Customer Advances", "liability"),
            ("SUPPLIER_ADVANCES", "Supplier Advances", "asset"),
            ("SALES", "Sales Revenue", "income"),
            ("COGS", "Cost of Goods Sold", "expense"),
        ]
        for code, name, kind in accounts:
            if not db.scalar(select(m.Account).where(m.Account.organization_id == org.id, m.Account.code == code)):
                db.add(m.Account(organization_id=org.id, code=code, name=name, account_type=kind))

        warehouse = db.scalar(select(m.Warehouse).where(m.Warehouse.organization_id == org.id))
        if not warehouse:
            warehouse = m.Warehouse(organization_id=org.id, code="MAIN", name="Main Warehouse", address="Mumbai")
            db.add(warehouse)
            db.flush()

        parties = [
            ("CUST-001", "Metro Retail", m.PartyKind.CUSTOMER, Decimal("500000"), 30),
            ("CUST-002", "City Stores", m.PartyKind.CUSTOMER, Decimal("300000"), 15),
            ("SUP-001", "National Distributors", m.PartyKind.SUPPLIER, Decimal("1000000"), 45),
        ]
        for code, name, kind, limit, days in parties:
            if not db.scalar(select(m.Party).where(m.Party.organization_id == org.id, m.Party.code == code)):
                db.add(m.Party(
                    organization_id=org.id, code=code, name=name, kind=kind,
                    credit_limit=limit, credit_days=days,
                ))

        products = [
            ("SKU-1001", "Premium Rice 25kg", "FMCG", "bag", Decimal("1250"), Decimal("1450")),
            ("SKU-1002", "Cooking Oil 15kg", "FMCG", "tin", Decimal("2100"), Decimal("2380")),
            ("SKU-1003", "Whole Wheat Flour 10kg", "FMCG", "bag", Decimal("360"), Decimal("420")),
        ]
        for sku, name, category, unit, cost, price in products:
            if not db.scalar(select(m.Product).where(m.Product.organization_id == org.id, m.Product.sku == sku)):
                db.add(m.Product(
                    organization_id=org.id, sku=sku, name=name, category=category, unit=unit,
                    standard_cost=cost, selling_price=price, reorder_point=Decimal("10"),
                ))

        db.commit()
        print("Seeded demo organization and credentials.")
    finally:
        db.close()


if __name__ == "__main__":
    seed()

from datetime import date, timedelta
from decimal import Decimal
from sqlalchemy import select
from app.db.session import SessionLocal
from app import models as m, services as svc
from app.core.security import hash_password
from app.core.config import settings


def seed(*,include_transactions:bool=True) -> None:
    if settings.environment=="production":
        raise RuntimeError("Demo seed is disabled in production")
    db = SessionLocal()
    try:
        org = db.scalar(select(m.Organization).where(m.Organization.name == "Apps4Growth Demo"))
        if not org:
            org = m.Organization(name="Apps4Growth Demo", gstin="27AAAAA0000A1Z5")
            db.add(org)
            db.flush()

        owner=db.scalar(select(m.User).where(m.User.email == "owner@stockbridge.test"))
        if not owner:
            owner=m.User(
                organization_id=org.id,
                email="owner@stockbridge.test",
                full_name="Demo Owner",
                password_hash=hash_password("Owner@123"),
                role=m.Role.OWNER,
            )
            db.add(owner)

        accounts = [
            ("CASH", "Cash and Bank", "asset"),
            ("BANK", "Bank", "asset"),
            ("AR", "Accounts Receivable", "asset"),
            ("INVENTORY", "Inventory", "asset"),
            ("GRNI", "Goods Received Not Invoiced", "asset"),
            ("AP", "Accounts Payable", "liability"),
            ("CUSTOMER_ADVANCES", "Customer Advances", "liability"),
            ("SUPPLIER_ADVANCES", "Supplier Advances", "asset"),
            ("SALES", "Sales Revenue", "income"),
            ("SALES_RETURNS", "Sales Returns", "expense"),
            ("PURCHASE_RETURNS", "Purchase Returns", "expense"),
            ("COGS", "Cost of Goods Sold", "expense"),
            ("INVENTORY_TRANSIT", "Inventory in Transit", "asset"),
            ("STOCK_ADJUSTMENTS", "Stock Adjustments", "expense"),
            ("GENERAL_EXPENSES", "General Expenses", "expense"),
        ]
        for code, name, kind in accounts:
            if not db.scalar(select(m.Account).where(m.Account.organization_id == org.id, m.Account.code == code)):
                db.add(m.Account(organization_id=org.id, code=code, name=name, account_type=kind))
        db.flush()
        if not db.scalar(select(m.ExpenseCategory.id).where(
            m.ExpenseCategory.organization_id==org.id,
            m.ExpenseCategory.name=="General",
        )):
            expense_account=db.scalar(select(m.Account).where(
                m.Account.organization_id==org.id,m.Account.code=="GENERAL_EXPENSES",
            ))
            db.add(m.ExpenseCategory(
                organization_id=org.id,name="General",account_id=expense_account.id,
            ))

        warehouse = db.scalar(select(m.Warehouse).where(m.Warehouse.organization_id == org.id))
        if not warehouse:
            warehouse = m.Warehouse(organization_id=org.id, code="MAIN", name="Main Warehouse", address="Mumbai")
            db.add(warehouse)
            db.flush()
        if not db.scalar(select(m.Warehouse).where(m.Warehouse.organization_id==org.id,m.Warehouse.code=="EAST")):
            db.add(m.Warehouse(organization_id=org.id,code="EAST",name="East Warehouse",address="Pune"))

        parties = [
            ("CUST-001", "Metro Retail", m.PartyKind.CUSTOMER, Decimal("500000"), 30),
            ("CUST-002", "City Stores", m.PartyKind.CUSTOMER, Decimal("300000"), 15),
            ("SUP-001", "National Distributors", m.PartyKind.SUPPLIER, Decimal("1000000"), 45),
            ("SUP-002", "Western Wholesale", m.PartyKind.SUPPLIER, Decimal("500000"), 30),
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

        for email,name,role,password in [
            ("sales@stockbridge.test","Demo Salesperson",m.Role.SALESPERSON,"Sales-Demo@123"),
            ("warehouse@stockbridge.test","Demo Warehouse",m.Role.WAREHOUSE,"Warehouse-Demo@123"),
            ("delivery@stockbridge.test","Demo Delivery",m.Role.DELIVERY,"Delivery-Demo@123"),
            ("accountant@stockbridge.test","Demo Accountant",m.Role.ACCOUNTANT,"Account-Demo@123"),
            ("inventory@stockbridge.test","Demo Inventory Manager",m.Role.INVENTORY,"Inventory-Demo@123"),
            ("purchasing@stockbridge.test","Demo Purchase Manager",m.Role.PURCHASE,"Purchase-Demo@123"),
        ]:
            if not db.scalar(select(m.User.id).where(m.User.email==email)):
                db.add(m.User(organization_id=org.id,email=email,full_name=name,password_hash=hash_password(password),role=role))
        db.flush()
        if include_transactions:
            _seed_demo_transactions(db,org,owner)
        db.commit()
        print("Seeded idempotent demo transactions and development credentials.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _seed_demo_transactions(db,org,owner):
    if db.scalar(select(m.AuditLog.id).where(
        m.AuditLog.organization_id==org.id,
        m.AuditLog.action=="demo.transactions.seeded",
    )):
        return
    if db.scalar(select(m.PurchaseOrder.id).where(
        m.PurchaseOrder.organization_id==org.id,
    ).limit(1)):
        print("Existing purchase history found; demo transactions were not added.")
        return
    supplier=db.scalar(select(m.Party).where(m.Party.organization_id==org.id,m.Party.code=="SUP-001"))
    secondary_supplier=db.scalar(select(m.Party).where(m.Party.organization_id==org.id,m.Party.code=="SUP-002"))
    customer=db.scalar(select(m.Party).where(m.Party.organization_id==org.id,m.Party.code=="CUST-001"))
    secondary_customer=db.scalar(select(m.Party).where(m.Party.organization_id==org.id,m.Party.code=="CUST-002"))
    warehouse=db.scalar(select(m.Warehouse).where(m.Warehouse.organization_id==org.id,m.Warehouse.code=="MAIN"))
    product=db.scalar(select(m.Product).where(m.Product.organization_id==org.id,m.Product.sku=="SKU-1001"))
    secondary_product=db.scalar(select(m.Product).where(m.Product.organization_id==org.id,m.Product.sku=="SKU-1003"))

    purchase=m.PurchaseOrder(
        organization_id=org.id,number=svc.sequence(db,org.id,"PO"),supplier_id=supplier.id,
        warehouse_id=warehouse.id,status=m.DocStatus.APPROVED,total=Decimal("100000"),created_by=owner.id,
    )
    purchase_line=m.PurchaseOrderItem(
        product_id=product.id,quantity=Decimal("100"),unit_price=Decimal("1000"),
        tax_rate=Decimal("0"),line_total=Decimal("100000"),
    )
    purchase.items.append(purchase_line)
    db.add(purchase); db.flush()
    grn=m.GoodsReceipt(
        organization_id=org.id,number=svc.sequence(db,org.id,"GRN"),
        purchase_order_id=purchase.id,created_by=owner.id,
    )
    grn.items.append(m.GoodsReceiptItem(
        purchase_order_item_id=purchase_line.id,product_id=product.id,
        received_qty=Decimal("100"),accepted_qty=Decimal("100"),rejected_qty=Decimal("0"),
        unit_cost=Decimal("1000"),
    ))
    db.add(grn); db.flush(); svc.approve_grn(db,owner,grn)
    purchase_invoice=m.Invoice(
        organization_id=org.id,number=svc.sequence(db,org.id,"PI"),kind="purchase",
        party_id=supplier.id,source_id=purchase.id,invoice_date=date.today(),
        due_date=date.today()+timedelta(days=supplier.credit_days),total=Decimal("100000"),
        outstanding=Decimal("0"),created_by=owner.id,
    )
    purchase_invoice.items.append(m.InvoiceItem(
        purchase_order_item_id=purchase_line.id,product_id=product.id,quantity=Decimal("100"),
        unit_price=Decimal("1000"),tax_rate=Decimal("0"),line_total=Decimal("100000"),
    ))
    db.add(purchase_invoice); db.flush(); svc.post_invoice(db,owner,purchase_invoice)

    sales=m.SalesOrder(
        organization_id=org.id,number=svc.sequence(db,org.id,"SO"),customer_id=customer.id,
        warehouse_id=warehouse.id,status=m.DocStatus.DRAFT,total=Decimal("130000"),created_by=owner.id,
    )
    sales_line=m.SalesOrderItem(
        product_id=product.id,quantity=Decimal("100"),unit_price=Decimal("1300"),
        tax_rate=Decimal("0"),line_total=Decimal("130000"),
    )
    sales.items.append(sales_line); db.add(sales); db.flush(); svc.confirm_sales(db,owner,sales)
    sales_invoice=m.Invoice(
        organization_id=org.id,number=svc.sequence(db,org.id,"SI"),kind="sales",
        party_id=customer.id,source_id=sales.id,invoice_date=date.today(),
        due_date=date.today()+timedelta(days=customer.credit_days),total=Decimal("130000"),
        outstanding=Decimal("0"),created_by=owner.id,
    )
    sales_invoice.items.append(m.InvoiceItem(
        sales_order_item_id=sales_line.id,product_id=product.id,quantity=Decimal("100"),
        unit_price=Decimal("1300"),tax_rate=Decimal("0"),line_total=Decimal("130000"),
    ))
    db.add(sales_invoice); db.flush(); svc.post_invoice(db,owner,sales_invoice)
    delivery=m.Delivery(
        organization_id=org.id,number=svc.sequence(db,org.id,"DEL"),
        sales_order_id=sales.id,created_by=owner.id,
    )
    delivery.items.append(m.DeliveryItem(
        sales_order_item_id=sales_line.id,product_id=product.id,quantity=Decimal("100"),
    ))
    db.add(delivery); db.flush(); svc.pick_delivery(db,owner,delivery); svc.pack_delivery(db,owner,delivery); svc.dispatch(db,owner,delivery)
    delivery.status="delivered"; delivery.recipient_name="Demo Customer"; delivery.delivered_at=m.now()
    svc.audit(db,owner,"delivery.complete",delivery,{"recipient_name":"Demo Customer"})
    receipt=m.Payment(
        organization_id=org.id,number=svc.sequence(db,org.id,"REC"),
        direction=m.PaymentDirection.RECEIPT,party_id=customer.id,amount=Decimal("80000"),
        method="bank",reference="DEMO-RECEIPT-001",payment_date=date.today(),created_by=owner.id,
    )
    receipt.allocations.append(m.PaymentAllocation(invoice_id=sales_invoice.id,amount=Decimal("80000")))
    db.add(receipt); db.flush(); svc.post_payment(db,owner,receipt)
    supplier_payment=m.Payment(
        organization_id=org.id,number=svc.sequence(db,org.id,"PAY"),
        direction=m.PaymentDirection.PAYMENT,party_id=supplier.id,amount=Decimal("60000"),
        method="bank",reference="DEMO-PAYMENT-001",payment_date=date.today(),created_by=owner.id,
    )
    supplier_payment.allocations.append(m.PaymentAllocation(invoice_id=purchase_invoice.id,amount=Decimal("60000")))
    db.add(supplier_payment); db.flush(); svc.post_payment(db,owner,supplier_payment)

    _seed_secondary_demo_flow(db,org,owner,secondary_supplier,secondary_customer,warehouse,secondary_product)
    pending=m.SalesOrder(
        organization_id=org.id,number=svc.sequence(db,org.id,"SO"),customer_id=secondary_customer.id,
        warehouse_id=warehouse.id,total=Decimal("420"),created_by=owner.id,
    )
    pending.items.append(m.SalesOrderItem(
        product_id=secondary_product.id,quantity=Decimal("1"),unit_price=Decimal("420"),
        tax_rate=Decimal("0"),line_total=Decimal("420"),
    ))
    db.add(pending); db.flush(); svc.audit(db,owner,"sales_order.create",pending,{"demo_pending_approval":True})
    approval=m.StockAdjustment(
        organization_id=org.id,number=svc.sequence(db,org.id,"ADJ"),
        warehouse_id=warehouse.id,status="submitted",reason="Demo stock variance awaiting approval",
        created_by=owner.id,
    )
    approval.items.append(m.StockAdjustmentItem(
        product_id=secondary_product.id,quantity_delta=Decimal("1"),
        blocked_delta=Decimal("0"),disposition="resalable",reason="Pending demo count review",
    ))
    db.add(approval); db.flush(); svc.audit(db,owner,"stock_adjustment.create",approval,{"demo_pending_approval":True})
    svc.audit(db,owner,"demo.transactions.seeded",org,{"scenario":"mandatory-cycle-plus-overdue-return"})


def _seed_secondary_demo_flow(db,org,owner,supplier,customer,warehouse,product):
    purchase=m.PurchaseOrder(
        organization_id=org.id,number=svc.sequence(db,org.id,"PO"),supplier_id=supplier.id,
        warehouse_id=warehouse.id,status=m.DocStatus.APPROVED,total=Decimal("1080"),created_by=owner.id,
    )
    purchase_line=m.PurchaseOrderItem(
        product_id=product.id,quantity=Decimal("3"),unit_price=Decimal("360"),
        tax_rate=Decimal("0"),line_total=Decimal("1080"),
    )
    purchase.items.append(purchase_line); db.add(purchase); db.flush()
    receipt=m.GoodsReceipt(organization_id=org.id,number=svc.sequence(db,org.id,"GRN"),purchase_order_id=purchase.id,created_by=owner.id)
    receipt.items.append(m.GoodsReceiptItem(
        purchase_order_item_id=purchase_line.id,product_id=product.id,received_qty=Decimal("3"),
        accepted_qty=Decimal("3"),rejected_qty=Decimal("0"),unit_cost=Decimal("360"),
    ))
    db.add(receipt); db.flush(); svc.approve_grn(db,owner,receipt)
    purchase_invoice=m.Invoice(
        organization_id=org.id,number=svc.sequence(db,org.id,"PI"),kind="purchase",
        party_id=supplier.id,source_id=purchase.id,invoice_date=date.today(),
        due_date=date.today()+timedelta(days=supplier.credit_days),total=Decimal("1080"),
        outstanding=Decimal("0"),created_by=owner.id,
    )
    purchase_invoice.items.append(m.InvoiceItem(
        purchase_order_item_id=purchase_line.id,product_id=product.id,quantity=Decimal("3"),
        unit_price=Decimal("360"),tax_rate=Decimal("0"),line_total=Decimal("1080"),
    ))
    db.add(purchase_invoice); db.flush(); svc.post_invoice(db,owner,purchase_invoice)
    sales=m.SalesOrder(
        organization_id=org.id,number=svc.sequence(db,org.id,"SO"),customer_id=customer.id,
        warehouse_id=warehouse.id,status=m.DocStatus.DRAFT,total=Decimal("420"),created_by=owner.id,
    )
    sales_line=m.SalesOrderItem(
        product_id=product.id,quantity=Decimal("1"),unit_price=Decimal("420"),
        tax_rate=Decimal("0"),line_total=Decimal("420"),
    )
    sales.items.append(sales_line); db.add(sales); db.flush(); svc.confirm_sales(db,owner,sales)
    invoice_date=date.today()-timedelta(days=75)
    sales_invoice=m.Invoice(
        organization_id=org.id,number=svc.sequence(db,org.id,"SI"),kind="sales",
        party_id=customer.id,source_id=sales.id,invoice_date=invoice_date,
        due_date=invoice_date+timedelta(days=customer.credit_days),total=Decimal("420"),
        outstanding=Decimal("0"),created_by=owner.id,
    )
    sales_invoice.items.append(m.InvoiceItem(
        sales_order_item_id=sales_line.id,product_id=product.id,quantity=Decimal("1"),
        unit_price=Decimal("420"),tax_rate=Decimal("0"),line_total=Decimal("420"),
    ))
    db.add(sales_invoice); db.flush(); svc.post_invoice(db,owner,sales_invoice)
    delivery=m.Delivery(organization_id=org.id,number=svc.sequence(db,org.id,"DEL"),sales_order_id=sales.id,created_by=owner.id)
    delivery.items.append(m.DeliveryItem(sales_order_item_id=sales_line.id,product_id=product.id,quantity=Decimal("1")))
    db.add(delivery); db.flush(); svc.pick_delivery(db,owner,delivery); svc.pack_delivery(db,owner,delivery); svc.dispatch(db,owner,delivery)
    return_doc=m.ReturnDocument(
        organization_id=org.id,number=svc.sequence(db,org.id,"CN"),kind="sales",
        invoice_id=sales_invoice.id,party_id=customer.id,warehouse_id=warehouse.id,
        status="inspected",reason="Demo damaged return",total=Decimal("210"),
        created_by=owner.id,inspected_by=owner.id,inspected_at=m.now(),
    )
    return_doc.items.append(m.ReturnDocumentItem(
        invoice_item_id=sales_invoice.items[0].id,product_id=product.id,
        quantity=Decimal("0.5"),unit_price=Decimal("420"),tax_rate=Decimal("0"),
        line_total=Decimal("210"),disposition="damaged",inspection_note="Packaging damaged",
    ))
    db.add(return_doc); db.flush(); svc.post_return(db,owner,return_doc)
    purchase_return=m.ReturnDocument(
        organization_id=org.id,number=svc.sequence(db,org.id,"DN"),kind="purchase",
        invoice_id=purchase_invoice.id,party_id=supplier.id,warehouse_id=warehouse.id,
        status="inspected",reason="Demo supplier return",total=Decimal("180"),
        created_by=owner.id,inspected_by=owner.id,inspected_at=m.now(),
    )
    purchase_return.items.append(m.ReturnDocumentItem(
        invoice_item_id=purchase_invoice.items[0].id,product_id=product.id,
        quantity=Decimal("0.5"),unit_price=Decimal("360"),tax_rate=Decimal("0"),
        line_total=Decimal("180"),disposition="resalable",inspection_note="Returned to supplier",
    ))
    db.add(purchase_return); db.flush(); svc.post_return(db,owner,purchase_return)
    payment=m.Payment(
        organization_id=org.id,number=svc.sequence(db,org.id,"REC"),
        direction=m.PaymentDirection.RECEIPT,party_id=customer.id,amount=Decimal("100"),
        method="bank",reference="DEMO-OVERDUE-PARTIAL",payment_date=date.today(),created_by=owner.id,
    )
    payment.allocations.append(m.PaymentAllocation(invoice_id=sales_invoice.id,amount=Decimal("100")))
    db.add(payment); db.flush(); svc.post_payment(db,owner,payment)


if __name__ == "__main__":
    seed()

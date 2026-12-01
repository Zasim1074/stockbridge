from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select

from app import models as m
from app.seed import seed
from app.security import hash_password


pytestmark = pytest.mark.integration


def login_owner(client):
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@distribuerp.test", "password": "Owner@123"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def demo_data(test_session_factory):
    seed()
    with test_session_factory() as session:
        return {
            "organization": session.scalar(select(m.Organization)),
            "supplier": session.scalar(select(m.Party).where(m.Party.code == "SUP-001")),
            "customer": session.scalar(select(m.Party).where(m.Party.code == "CUST-001")),
            "warehouse": session.scalar(select(m.Warehouse).where(m.Warehouse.code == "MAIN")),
            "product": session.scalar(select(m.Product).where(m.Product.sku == "SKU-1001")),
        }


def test_login_refresh_logout_and_protected_access(api_client, demo_data):
    unauthorized = api_client.get("/api/v1/dashboard")
    assert unauthorized.status_code == 401
    invalid_login = api_client.post(
        "/api/v1/auth/login",
        json={"email": "owner@distribuerp.test", "password": "incorrect"},
    )
    assert invalid_login.status_code == 401

    headers = login_owner(api_client)
    assert api_client.get("/api/v1/auth/me", headers=headers).json()["email"] == "owner@distribuerp.test"
    assert api_client.get("/health").json()["status"] == "ok"

    created_party = api_client.post(
        "/api/v1/parties",
        headers=headers,
        json={"code": "CUST-TEST", "name": "Test Customer", "kind": "customer"},
    )
    assert created_party.status_code == 201
    party_id = created_party.json()["id"]
    party_update = api_client.put(
        f"/api/v1/parties/{party_id}",
        headers=headers,
        json={"code": "CUST-TEST", "name": "Updated Test Customer", "kind": "customer"},
    )
    assert party_update.status_code == 200
    assert api_client.get(f"/api/v1/parties/{party_id}", headers=headers).json()["name"] == "Updated Test Customer"
    assert api_client.get(f"/api/v1/parties/{party_id}/ledger", headers=headers).json() == []
    created_product = api_client.post(
        "/api/v1/products",
        headers=headers,
        json={"sku": "SKU-TEST", "name": "Test Product"},
    )
    assert created_product.status_code == 201
    product_id = created_product.json()["id"]
    product_update = api_client.put(
        f"/api/v1/products/{product_id}",
        headers=headers,
        json={"sku": "SKU-TEST", "name": "Updated Test Product"},
    )
    assert product_update.status_code == 200
    assert api_client.get(f"/api/v1/products/{product_id}", headers=headers).json()["name"] == "Updated Test Product"
    created_warehouse = api_client.post(
        "/api/v1/warehouses",
        headers=headers,
        json={"code": "TEST-WH", "name": "Test Warehouse"},
    )
    assert created_warehouse.status_code == 201
    warehouse_update = api_client.put(
        f"/api/v1/warehouses/{created_warehouse.json()['id']}",
        headers=headers,
        json={"code": "TEST-WH", "name": "Updated Test Warehouse"},
    )
    assert warehouse_update.status_code == 200
    assert api_client.get("/api/v1/parties?search=Test", headers=headers).json()["total"] == 1
    assert api_client.get("/api/v1/products?search=Test", headers=headers).json()["total"] == 1
    assert api_client.get("/api/v1/warehouses", headers=headers).status_code == 200
    assert api_client.get("/api/v1/inventory/movements", headers=headers).json()["total"] == 0
    assert api_client.get("/api/v1/audit", headers=headers).status_code == 200

    invalid_order = api_client.post(
        "/api/v1/purchase-orders",
        headers=headers,
        json={"party_id": str(demo_data["supplier"].id), "warehouse_id": str(demo_data["warehouse"].id), "items": []},
    )
    assert invalid_order.status_code == 422

    refreshed = api_client.post("/api/v1/auth/refresh")
    assert refreshed.status_code == 200
    assert refreshed.json()["access_token"]

    logged_out = api_client.post("/api/v1/auth/logout")
    assert logged_out.status_code == 204
    assert api_client.post("/api/v1/auth/refresh").status_code == 401
    assert api_client.get("/api/v1/auth/me", headers=headers).status_code == 200


def test_purchase_sales_delivery_and_payment_lifecycle(api_client, demo_data, test_session_factory):
    headers = login_owner(api_client)
    supplier = demo_data["supplier"]
    customer = demo_data["customer"]
    product = demo_data["product"]
    warehouse = demo_data["warehouse"]

    purchase_order_response = api_client.post(
        "/api/v1/purchase-orders",
        headers=headers,
        json={
            "party_id": str(supplier.id), "warehouse_id": str(warehouse.id),
            "items": [{"product_id": str(product.id), "quantity": 5, "unit_price": 100, "tax_rate": 0}],
        },
    )
    assert purchase_order_response.status_code == 201
    purchase_order = purchase_order_response.json()
    assert purchase_order["total"] == 500
    assert api_client.post(f"/api/v1/purchase-orders/{purchase_order['id']}/approve", headers=headers).status_code == 200

    receipt_response = api_client.post(
        "/api/v1/goods-receipts",
        headers=headers,
        json={
            "purchase_order_id": purchase_order["id"],
            "items": [{
                "purchase_order_item_id": purchase_order["items"][0]["id"],
                "accepted_qty": 5, "rejected_qty": 0,
            }],
        },
    )
    assert receipt_response.status_code == 201
    receipt = receipt_response.json()
    assert api_client.post(f"/api/v1/goods-receipts/{receipt['id']}/approve", headers=headers).status_code == 200
    assert api_client.post(f"/api/v1/goods-receipts/{receipt['id']}/approve", headers=headers).status_code == 409

    purchase_invoice_response = api_client.post(
        "/api/v1/invoices/purchase", headers=headers,
        json={"source_id": purchase_order["id"]},
    )
    assert purchase_invoice_response.status_code == 201
    purchase_invoice = purchase_invoice_response.json()
    assert purchase_invoice["outstanding"] == 500
    duplicate_purchase = api_client.post(
        "/api/v1/invoices/purchase", headers=headers,
        json={"source_id": purchase_order["id"]},
    )
    assert duplicate_purchase.status_code == 409

    sales_order_response = api_client.post(
        "/api/v1/sales-orders",
        headers=headers,
        json={
            "party_id": str(customer.id), "warehouse_id": str(warehouse.id),
            "items": [{"product_id": str(product.id), "quantity": 2, "unit_price": 150, "tax_rate": 0}],
        },
    )
    assert sales_order_response.status_code == 201
    sales_order = sales_order_response.json()
    confirmed = api_client.post(
        f"/api/v1/sales-orders/{sales_order['id']}/confirm", headers=headers, json={},
    )
    assert confirmed.status_code == 200

    sales_invoice_response = api_client.post(
        "/api/v1/invoices/sales", headers=headers,
        json={"source_id": sales_order["id"]},
    )
    assert sales_invoice_response.status_code == 201
    sales_invoice = sales_invoice_response.json()
    assert sales_invoice["outstanding"] == 300

    delivery_response = api_client.post(
        "/api/v1/deliveries",
        headers=headers,
        json={
            "sales_order_id": sales_order["id"],
            "items": [{
                "sales_order_item_id": sales_order["items"][0]["id"],
                "quantity": 2,
            }],
        },
    )
    assert delivery_response.status_code == 201
    delivery = delivery_response.json()
    assert api_client.post(f"/api/v1/deliveries/{delivery['id']}/dispatch", headers=headers).status_code == 200
    completed = api_client.post(
        f"/api/v1/deliveries/{delivery['id']}/complete",
        headers=headers,
        json={"recipient_name": "A. Customer"},
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "delivered"
    assert api_client.post(f"/api/v1/deliveries/{delivery['id']}/dispatch", headers=headers).status_code == 409

    receipt_payment = api_client.post(
        "/api/v1/payments",
        headers=headers,
        json={
            "direction": "receipt", "party_id": str(customer.id), "amount": 300,
            "method": "bank_transfer",
            "allocations": [{"invoice_id": sales_invoice["id"], "amount": 300}],
        },
    )
    assert receipt_payment.status_code == 201
    supplier_payment = api_client.post(
        "/api/v1/payments",
        headers=headers,
        json={
            "direction": "payment", "party_id": str(supplier.id), "amount": 500,
            "method": "bank_transfer",
            "allocations": [{"invoice_id": purchase_invoice["id"], "amount": 500}],
        },
    )
    assert supplier_payment.status_code == 201

    balances = api_client.get("/api/v1/inventory/balances", headers=headers).json()
    product_balance = next(row for row in balances if row["sku"] == product.sku)
    assert Decimal(str(product_balance["physical"])) == Decimal("3")
    assert Decimal(str(product_balance["reserved"])) == Decimal("0")
    assert api_client.get("/api/v1/reports/ageing?kind=sales", headers=headers).json() == []
    assert api_client.get("/api/v1/invoices?kind=sales", headers=headers).status_code == 200
    assert api_client.get("/api/v1/deliveries", headers=headers).status_code == 200
    assert api_client.get("/api/v1/payments", headers=headers).status_code == 200
    dashboard = api_client.get("/api/v1/dashboard", headers=headers)
    assert dashboard.status_code == 200
    assert Decimal(str(dashboard.json()["receivables"])) == Decimal("0")
    assert Decimal(str(dashboard.json()["payables"])) == Decimal("0")

    with test_session_factory() as session:
        entries = session.scalars(
            select(m.JournalEntry).where(m.JournalEntry.organization_id == demo_data["organization"].id)
        ).all()
        assert len(entries) == 5
        for entry in entries:
            assert sum((line.debit for line in entry.lines), Decimal("0")) == sum(
                (line.credit for line in entry.lines), Decimal("0"),
            )


def test_credit_hold_and_override_and_role_permissions(api_client, demo_data, test_session_factory):
    headers = login_owner(api_client)
    customer = demo_data["customer"]
    product = demo_data["product"]
    warehouse = demo_data["warehouse"]

    with test_session_factory() as session:
        customer_row = session.get(m.Party, customer.id)
        customer_row.credit_limit = Decimal("1")
        session.add(m.StockBalance(
            organization_id=customer_row.organization_id, warehouse_id=warehouse.id,
            product_id=product.id, physical_qty=10, reserved_qty=0,
        ))
        session.add(m.User(
            organization_id=customer_row.organization_id,
            email="salesperson@distribuerp.test",
            full_name="Sales Person",
            password_hash=hash_password("Sales@123"),
            role=m.Role.SALESPERSON,
        ))
        session.commit()

    order = api_client.post(
        "/api/v1/sales-orders",
        headers=headers,
        json={
            "party_id": str(customer.id), "warehouse_id": str(warehouse.id),
            "items": [{"product_id": str(product.id), "quantity": 2, "unit_price": 10, "tax_rate": 0}],
        },
    ).json()
    held = api_client.post(f"/api/v1/sales-orders/{order['id']}/confirm", headers=headers, json={})
    assert held.status_code == 409

    approved = api_client.post(
        f"/api/v1/sales-orders/{order['id']}/confirm",
        headers=headers,
        json={"override_reason": "Owner approval"},
    )
    assert approved.status_code == 200

    salesperson_login = api_client.post(
        "/api/v1/auth/login",
        json={"email": "salesperson@distribuerp.test", "password": "Sales@123"},
    )
    salesperson_headers = {"Authorization": f"Bearer {salesperson_login.json()['access_token']}"}
    denied = api_client.post(
        "/api/v1/products",
        headers=salesperson_headers,
        json={"sku": "DENIED", "name": "Unauthorized product"},
    )
    assert denied.status_code == 403


def test_unallocated_customer_advance_can_be_allocated_later(api_client, demo_data, test_session_factory):
    headers = login_owner(api_client)
    with test_session_factory() as session:
        owner = session.scalar(select(m.User).where(m.User.email == "owner@distribuerp.test"))
        invoices = [
            m.Invoice(
                organization_id=demo_data["organization"].id,
                number=f"SI-ADV-{index}",
                kind="sales",
                party_id=demo_data["customer"].id,
                source_id=uuid4(),
                invoice_date=date.today(),
                due_date=date.today(),
                total=100,
                outstanding=100,
                status=m.DocStatus.POSTED,
                posted_at=m.now(),
                created_by=owner.id,
            )
            for index in (1, 2)
        ]
        session.add_all(invoices)
        session.commit()

    payment_response = api_client.post(
        "/api/v1/payments",
        headers=headers,
        json={
            "direction": "receipt",
            "party_id": str(demo_data["customer"].id),
            "amount": 150,
            "method": "bank_transfer",
            "allocations": [{"invoice_id": str(invoices[0].id), "amount": 50}],
        },
    )
    assert payment_response.status_code == 201
    payment = payment_response.json()
    assert payment["allocated_amount"] == 50

    later_allocation = api_client.post(
        f"/api/v1/payments/{payment['id']}/allocations",
        headers=headers,
        json={"allocations": [{"invoice_id": str(invoices[1].id), "amount": 50}]},
    )
    assert later_allocation.status_code == 201
    assert later_allocation.json()["allocated_amount"] == 100

    duplicate = api_client.post(
        f"/api/v1/payments/{payment['id']}/allocations",
        headers=headers,
        json={"allocations": [{"invoice_id": str(invoices[1].id), "amount": 10}]},
    )
    assert duplicate.status_code == 409

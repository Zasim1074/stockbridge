from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select

from app import models as m
from app.seed import seed
from app.core.security import hash_password


pytestmark = pytest.mark.integration


def login_owner(client):
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@stockbridge.test", "password": "Owner@123", "captcha_token": "test-token"},
    )
    assert response.status_code == 200
    assert "refresh_token" not in response.json()
    assert "httponly" in response.headers["set-cookie"].lower()
    assert "path=/api/v1/auth" in response.headers["set-cookie"].lower()
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def demo_data(test_session_factory):
    seed(include_transactions=False)
    with test_session_factory() as session:
        return {
            "organization": session.scalar(select(m.Organization)),
            "supplier": session.scalar(select(m.Party).where(m.Party.code == "SUP-001")),
            "customer": session.scalar(select(m.Party).where(m.Party.code == "CUST-001")),
            "warehouse": session.scalar(select(m.Warehouse).where(m.Warehouse.code == "MAIN")),
            "product": session.scalar(select(m.Product).where(m.Product.sku == "SKU-1001")),
        }


def test_demo_seed_posts_reconcilable_trade_cycle(api_client,demo_data,test_session_factory):
    seed()
    headers=login_owner(api_client)
    dashboard=api_client.get("/api/v1/dashboard",headers=headers)
    assert dashboard.status_code==200
    metrics=dashboard.json()
    assert Decimal(str(metrics["sales"]))==Decimal("130210")
    assert Decimal(str(metrics["purchases"]))==Decimal("100900")
    assert Decimal(str(metrics["receivables"]))==Decimal("50110")
    assert Decimal(str(metrics["payables"]))==Decimal("40900")
    assert Decimal(str(metrics["gross_margin"]))==Decimal("30030")
    assert Decimal(str(metrics["cash_in"]))==Decimal("80100")
    assert Decimal(str(metrics["cash_out"]))==Decimal("60000")
    with test_session_factory() as session:
        product=session.scalar(select(m.Product).where(m.Product.sku=="SKU-1001"))
        main=session.scalar(select(m.Warehouse).where(m.Warehouse.code=="MAIN"))
        main_stock=session.scalar(select(m.StockBalance).where(
            m.StockBalance.warehouse_id==main.id,m.StockBalance.product_id==product.id,
        ))
        assert main_stock.physical_qty==0
        assert main_stock.reserved_qty==0
        entries=session.scalars(select(m.JournalEntry)).all()
        for entry in entries:
            assert sum((line.debit for line in entry.lines),Decimal("0"))==sum(
                (line.credit for line in entry.lines),Decimal("0"),
            )
    trial_balance=api_client.get("/api/v1/reports/trial-balance",headers=headers).json()
    assert Decimal(str(trial_balance["total_debits"]))==Decimal(str(trial_balance["total_credits"]))


def test_login_refresh_logout_and_protected_access(api_client, demo_data):
    unauthorized = api_client.get("/api/v1/dashboard")
    assert unauthorized.status_code == 401
    invalid_login = api_client.post(
        "/api/v1/auth/login",
        json={"email": "owner@stockbridge.test", "password": "incorrect", "captcha_token": "test-token"},
    )
    assert invalid_login.status_code == 401

    headers = login_owner(api_client)
    assert api_client.get("/api/v1/auth/me", headers=headers).json()["email"] == "owner@stockbridge.test"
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
    assert set(refreshed.json()) == {"access_token"}
    assert "refresh_token=" in refreshed.headers["set-cookie"]
    assert "httponly" in refreshed.headers["set-cookie"].lower()

    logged_out = api_client.post("/api/v1/auth/logout")
    assert logged_out.status_code == 204
    assert "max-age=0" in logged_out.headers["set-cookie"].lower()
    assert api_client.post("/api/v1/auth/refresh").status_code == 401
    assert api_client.get("/api/v1/auth/me", headers=headers).status_code == 200


def test_owner_can_manage_users_and_deactivation_revokes_sessions(api_client, demo_data):
    owner_headers = login_owner(api_client)
    created = api_client.post(
        "/api/v1/users",
        headers=owner_headers,
        json={
            "email": "warehouse.staff@example.test",
            "full_name": "Warehouse Staff",
            "password": "Temporary-Password-123",
            "role": "warehouse_staff",
        },
    )
    assert created.status_code == 201
    staff_id = created.json()["id"]
    assert api_client.get("/api/v1/users", headers=owner_headers).status_code == 200

    staff_login = api_client.post(
        "/api/v1/auth/login",
        json={"email": "warehouse.staff@example.test", "password": "Temporary-Password-123"},
    )
    assert staff_login.status_code == 200
    staff_headers = {"Authorization": f"Bearer {staff_login.json()['access_token']}"}
    assert api_client.get("/api/v1/users", headers=staff_headers).status_code == 403

    deactivated = api_client.put(
        f"/api/v1/users/{staff_id}",
        headers=owner_headers,
        json={"full_name": "Warehouse Staff", "role": "warehouse_staff", "is_active": False},
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False
    assert api_client.get("/api/v1/auth/me", headers=staff_headers).status_code == 401
    assert api_client.post("/api/v1/auth/refresh").status_code == 401
    assert any(event["action"] == "user.update" for event in api_client.get("/api/v1/audit", headers=owner_headers).json())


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
    assert api_client.post(f"/api/v1/deliveries/{delivery['id']}/pick", headers=headers).status_code == 200
    assert api_client.post(f"/api/v1/deliveries/{delivery['id']}/pack", headers=headers).status_code == 200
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
    assert Decimal(str(dashboard.json()["gross_margin"])) == Decimal("100")

    trial_balance = api_client.get("/api/v1/reports/trial-balance", headers=headers)
    assert trial_balance.status_code == 200
    assert Decimal(str(trial_balance.json()["total_debits"])) == Decimal(str(trial_balance.json()["total_credits"]))
    income_statement = api_client.get("/api/v1/reports/profit-and-loss", headers=headers)
    assert Decimal(str(income_statement.json()["net_profit"])) == Decimal("100")
    balance_sheet = api_client.get("/api/v1/reports/balance-sheet", headers=headers)
    assert Decimal(str(balance_sheet.json()["difference"])) == Decimal("0")
    assert api_client.get("/api/v1/reports/bank-book", headers=headers).status_code == 200
    assert api_client.get("/api/v1/reports/export.csv?report=trial-balance", headers=headers).headers["content-type"].startswith("text/csv")

    with test_session_factory() as session:
        entries = session.scalars(
            select(m.JournalEntry).where(m.JournalEntry.organization_id == demo_data["organization"].id)
        ).all()
        assert len(entries) == 6
        for entry in entries:
            assert sum((line.debit for line in entry.lines), Decimal("0")) == sum(
                (line.credit for line in entry.lines), Decimal("0"),
            )


def test_returns_refunds_and_payment_reversal_are_posted_once(api_client, demo_data, test_session_factory):
    headers = login_owner(api_client)
    supplier, customer = demo_data["supplier"], demo_data["customer"]
    product, warehouse = demo_data["product"], demo_data["warehouse"]
    purchase = api_client.post("/api/v1/purchase-orders", headers=headers, json={
        "party_id": str(supplier.id), "warehouse_id": str(warehouse.id),
        "items": [{"product_id": str(product.id), "quantity": 5, "unit_price": 1250, "tax_rate": 0}],
    }).json()
    assert api_client.post(f"/api/v1/purchase-orders/{purchase['id']}/approve", headers=headers).status_code == 200
    receipt = api_client.post("/api/v1/goods-receipts", headers=headers, json={
        "purchase_order_id": purchase["id"],
        "items": [{"purchase_order_item_id": purchase["items"][0]["id"], "accepted_qty": 5, "rejected_qty": 0}],
    }).json()
    assert api_client.post(f"/api/v1/goods-receipts/{receipt['id']}/approve", headers=headers).status_code == 200
    purchase_invoice = api_client.post("/api/v1/invoices/purchase", headers=headers, json={
        "source_id": purchase["id"],
    }).json()
    purchase_return = api_client.post("/api/v1/returns/purchase", headers=headers, json={
        "invoice_id": purchase_invoice["id"], "reason": "Supplier quality issue",
        "items": [{"invoice_item_id": purchase_invoice["items"][0]["id"], "quantity": 1}],
    })
    assert purchase_return.status_code == 201
    purchase_return_id = purchase_return.json()["id"]
    purchase_return_items = purchase_return.json()["items"]
    assert api_client.post(f"/api/v1/returns/{purchase_return_id}/inspect", headers=headers, json={
        "items": [{"return_item_id": purchase_return_items[0]["id"], "disposition": "resalable"}],
    }).status_code == 200
    posted_purchase_return = api_client.post(f"/api/v1/returns/{purchase_return_id}/approve", headers=headers)
    assert posted_purchase_return.status_code == 200
    assert posted_purchase_return.json()["number"].startswith("DN-")
    assert api_client.post(f"/api/v1/returns/{purchase_return_id}/approve", headers=headers).status_code == 409

    sales_order = api_client.post("/api/v1/sales-orders", headers=headers, json={
        "party_id": str(customer.id), "warehouse_id": str(warehouse.id),
        "items": [{"product_id": str(product.id), "quantity": 2, "unit_price": 1500, "tax_rate": 0}],
    }).json()
    assert api_client.post(f"/api/v1/sales-orders/{sales_order['id']}/confirm", headers=headers, json={}).status_code == 200
    sales_invoice = api_client.post("/api/v1/invoices/sales", headers=headers, json={
        "source_id": sales_order["id"],
    }).json()
    delivery = api_client.post("/api/v1/deliveries", headers=headers, json={
        "sales_order_id": sales_order["id"],
        "items": [{"sales_order_item_id": sales_order["items"][0]["id"], "quantity": 2}],
    }).json()
    assert api_client.post(f"/api/v1/deliveries/{delivery['id']}/pick", headers=headers).status_code == 200
    assert api_client.post(f"/api/v1/deliveries/{delivery['id']}/pack", headers=headers).status_code == 200
    assert api_client.post(f"/api/v1/deliveries/{delivery['id']}/dispatch", headers=headers).status_code == 200
    payment = api_client.post("/api/v1/payments", headers=headers, json={
        "direction": "receipt", "party_id": str(customer.id), "amount": 3000, "method": "bank",
        "allocations": [{"invoice_id": sales_invoice["id"], "amount": 3000}],
    })
    assert payment.status_code == 201
    payment_id = payment.json()["id"]

    sales_return = api_client.post("/api/v1/returns/sales", headers=headers, json={
        "invoice_id": sales_invoice["id"], "reason": "Customer returned one damaged unit",
        "items": [{"invoice_item_id": sales_invoice["items"][0]["id"], "quantity": 1}],
    })
    assert sales_return.status_code == 201
    sales_return_id = sales_return.json()["id"]
    sales_return_item = sales_return.json()["items"][0]
    assert api_client.post(f"/api/v1/returns/{sales_return_id}/inspect", headers=headers, json={
        "items": [{"return_item_id": sales_return_item["id"], "disposition": "damaged", "inspection_note": "Packaging damaged"}],
    }).status_code == 200
    posted_sales_return = api_client.post(f"/api/v1/returns/{sales_return_id}/approve", headers=headers)
    assert posted_sales_return.status_code == 200
    assert posted_sales_return.json()["number"].startswith("CN-")
    assert api_client.post(f"/api/v1/returns/{sales_return_id}/approve", headers=headers).status_code == 409
    refund = api_client.post(f"/api/v1/returns/{sales_return_id}/refund", headers=headers, json={
        "amount": 50, "method": "bank",
    })
    assert refund.status_code == 201
    assert api_client.post(f"/api/v1/returns/{sales_return_id}/refund", headers=headers, json={
        "amount": 1500, "method": "bank",
    }).status_code == 422

    reversed_payment = api_client.post(f"/api/v1/payments/{payment_id}/reverse", headers=headers, json={
        "reason": "Duplicate bank receipt",
    })
    assert reversed_payment.status_code == 201
    assert api_client.post(f"/api/v1/payments/{payment_id}/reverse", headers=headers, json={
        "reason": "Duplicate bank receipt",
    }).status_code == 409
    assert api_client.get("/api/v1/payments", headers=headers).json()[0]["is_reversed"] is True
    balances = api_client.get("/api/v1/inventory/balances", headers=headers).json()
    product_balance = next(row for row in balances if row["sku"] == product.sku)
    assert Decimal(str(product_balance["physical"])) == Decimal("3")
    assert Decimal(str(product_balance["reserved"])) == Decimal("0")
    assert Decimal(str(product_balance["available"])) == Decimal("2")
    dashboard = api_client.get("/api/v1/dashboard", headers=headers).json()
    assert Decimal(str(dashboard["receivables"])) == Decimal("3000")
    assert Decimal(str(dashboard["payables"])) == Decimal("5000")
    assert Decimal(str(dashboard["cash_in"])) == Decimal("0")
    assert Decimal(str(dashboard["cash_out"])) == Decimal("50")
    with test_session_factory() as session:
        entries = session.scalars(select(m.JournalEntry).where(
            m.JournalEntry.organization_id == demo_data["organization"].id,
        )).all()
        for entry in entries:
            assert sum((line.debit for line in entry.lines), Decimal("0")) == sum(
                (line.credit for line in entry.lines), Decimal("0"),
            )


def test_transfers_adjustments_and_count_reconciliation_preserve_inventory_value(api_client, demo_data):
    headers = login_owner(api_client)
    supplier, product, source_warehouse = demo_data["supplier"], demo_data["product"], demo_data["warehouse"]
    destination = api_client.post("/api/v1/warehouses", headers=headers, json={
        "code": "TEST-DEST", "name": "Test Destination",
    }).json()
    purchase = api_client.post("/api/v1/purchase-orders", headers=headers, json={
        "party_id": str(supplier.id), "warehouse_id": str(source_warehouse.id),
        "items": [{"product_id": str(product.id), "quantity": 5, "unit_price": 1250, "tax_rate": 0}],
    }).json()
    assert api_client.post(f"/api/v1/purchase-orders/{purchase['id']}/approve", headers=headers).status_code == 200
    receipt = api_client.post("/api/v1/goods-receipts", headers=headers, json={
        "purchase_order_id": purchase["id"],
        "items": [{"purchase_order_item_id": purchase["items"][0]["id"], "accepted_qty": 5, "rejected_qty": 0}],
    }).json()
    assert api_client.post(f"/api/v1/goods-receipts/{receipt['id']}/approve", headers=headers).status_code == 200

    transfer = api_client.post("/api/v1/inventory/transfers", headers=headers, json={
        "from_warehouse_id": str(source_warehouse.id),
        "to_warehouse_id": destination["id"],
        "items": [{"product_id": str(product.id), "quantity": 2}],
    })
    assert transfer.status_code == 201
    transfer_id = transfer.json()["id"]
    assert api_client.post(f"/api/v1/inventory/transfers/{transfer_id}/dispatch", headers=headers).json()["status"] == "in_transit"
    assert api_client.post(f"/api/v1/inventory/transfers/{transfer_id}/dispatch", headers=headers).status_code == 409
    assert Decimal(str(api_client.get("/api/v1/dashboard", headers=headers).json()["inventory_value"])) == Decimal("6250.00")
    transfer_item_id = transfer.json()["items"][0]["id"]
    partial_receipt = api_client.post(
        f"/api/v1/inventory/transfers/{transfer_id}/receive",
        headers=headers,
        json={"items": [{"transfer_item_id": transfer_item_id, "quantity": 1}]},
    )
    assert partial_receipt.status_code == 200
    assert partial_receipt.json()["status"] == "partially_received"
    assert Decimal(str(partial_receipt.json()["items"][0]["received_qty"])) == Decimal("1")
    received = api_client.post(
        f"/api/v1/inventory/transfers/{transfer_id}/receive",
        headers=headers,
        json={"items": [{"transfer_item_id": transfer_item_id, "quantity": 1}]},
    )
    assert received.status_code == 200
    assert received.json()["status"] == "received"
    assert Decimal(str(received.json()["items"][0]["received_qty"])) == Decimal("2")
    assert len(received.json()["receipts"]) == 2
    assert api_client.post(f"/api/v1/inventory/transfers/{transfer_id}/receive", headers=headers).status_code == 409

    adjustment = api_client.post("/api/v1/inventory/adjustments", headers=headers, json={
        "warehouse_id": destination["id"], "reason": "Damaged stock found during inspection",
        "items": [{
            "product_id": str(product.id), "quantity_delta": 1,
            "disposition": "damaged",
        }],
    })
    assert adjustment.status_code == 201
    adjustment_id = adjustment.json()["id"]
    approved_adjustment = api_client.post(
        f"/api/v1/inventory/adjustments/{adjustment_id}/approve", headers=headers,
    )
    assert approved_adjustment.status_code == 200
    assert api_client.post(
        f"/api/v1/inventory/adjustments/{adjustment_id}/approve", headers=headers,
    ).status_code == 409

    stock_count = api_client.post("/api/v1/inventory/counts", headers=headers, json={
        "warehouse_id": destination["id"], "reason": "Cycle count at receiving bay",
        "items": [{"product_id": str(product.id), "counted_qty": 4}],
    })
    assert stock_count.status_code == 201
    count_id = stock_count.json()["id"]
    assert api_client.post(f"/api/v1/inventory/counts/{count_id}/reconcile", headers=headers).status_code == 200
    assert api_client.post(f"/api/v1/inventory/counts/{count_id}/reconcile", headers=headers).status_code == 409

    inventory = api_client.get("/api/v1/inventory/balances", headers=headers).json()
    destination_balance = next(row for row in inventory if row["warehouse"] == "Test Destination")
    assert Decimal(str(destination_balance["physical"])) == Decimal("4")
    assert Decimal(str(destination_balance["blocked"])) == Decimal("1")
    assert Decimal(str(destination_balance["available"])) == Decimal("3")
    assert api_client.get("/api/v1/inventory/reorder-suggestions", headers=headers).status_code == 200


def test_partial_invoicing_is_limited_to_received_or_unbilled_order_quantities(api_client, demo_data):
    headers = login_owner(api_client)
    supplier = demo_data["supplier"]
    customer = demo_data["customer"]
    product = demo_data["product"]
    warehouse = demo_data["warehouse"]
    purchase_order = api_client.post(
        "/api/v1/purchase-orders",
        headers=headers,
        json={
            "party_id": str(supplier.id), "warehouse_id": str(warehouse.id),
            "items": [{"product_id": str(product.id), "quantity": 10, "unit_price": 100, "tax_rate": 0}],
        },
    ).json()
    assert api_client.post(f"/api/v1/purchase-orders/{purchase_order['id']}/approve", headers=headers).status_code == 200
    receipt = api_client.post(
        "/api/v1/goods-receipts",
        headers=headers,
        json={"purchase_order_id": purchase_order["id"], "items": [{
            "purchase_order_item_id": purchase_order["items"][0]["id"],
            "accepted_qty": 5, "rejected_qty": 0,
        }]},
    ).json()
    assert api_client.post(f"/api/v1/goods-receipts/{receipt['id']}/approve", headers=headers).status_code == 200

    first_purchase = api_client.post(
        "/api/v1/invoices/purchase",
        headers=headers,
        json={"source_id": purchase_order["id"], "items": [{
            "source_item_id": purchase_order["items"][0]["id"], "quantity": 3,
        }]},
    )
    second_purchase = api_client.post(
        "/api/v1/invoices/purchase", headers=headers, json={"source_id": purchase_order["id"]},
    )
    assert first_purchase.status_code == 201
    assert Decimal(str(first_purchase.json()["total"])) == Decimal("300")
    assert second_purchase.status_code == 201
    assert Decimal(str(second_purchase.json()["total"])) == Decimal("200")
    exhausted_purchase = api_client.post(
        "/api/v1/invoices/purchase", headers=headers, json={"source_id": purchase_order["id"]},
    )
    assert exhausted_purchase.status_code == 409

    with test_session_factory() as session:
        stock = m.StockBalance(
            organization_id=demo_data["organization"].id,
            warehouse_id=warehouse.id, product_id=product.id, physical_qty=10,
        )
        session.add(stock)
        session.commit()
    sales_order = api_client.post(
        "/api/v1/sales-orders",
        headers=headers,
        json={
            "party_id": str(customer.id), "warehouse_id": str(warehouse.id),
            "items": [{"product_id": str(product.id), "quantity": 10, "unit_price": 130, "tax_rate": 0}],
        },
    ).json()
    assert api_client.post(f"/api/v1/sales-orders/{sales_order['id']}/confirm", headers=headers, json={}).status_code == 200
    first_sales = api_client.post(
        "/api/v1/invoices/sales",
        headers=headers,
        json={"source_id": sales_order["id"], "items": [{
            "source_item_id": sales_order["items"][0]["id"], "quantity": 4,
        }]},
    )
    second_sales = api_client.post(
        "/api/v1/invoices/sales",
        headers=headers,
        json={"source_id": sales_order["id"], "items": [{
            "source_item_id": sales_order["items"][0]["id"], "quantity": 6,
        }]},
    )
    assert first_sales.status_code == 201
    assert Decimal(str(first_sales.json()["total"])) == Decimal("520")
    assert second_sales.status_code == 201
    assert Decimal(str(second_sales.json()["total"])) == Decimal("780")
    overbilled = api_client.post(
        "/api/v1/invoices/sales", headers=headers,
        json={"source_id": sales_order["id"], "items": [{
            "source_item_id": sales_order["items"][0]["id"], "quantity": 1,
        }]},
    )
    assert overbilled.status_code == 422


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
            email="salesperson@stockbridge.test",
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
        json={"email": "salesperson@stockbridge.test", "password": "Sales@123", "captcha_token": "test-token"},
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
        owner = session.scalar(select(m.User).where(m.User.email == "owner@stockbridge.test"))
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

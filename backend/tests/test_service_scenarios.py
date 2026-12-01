from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app import models as m
from app import services as svc
from app.services import finance as finance_services
from app.services import inventory as inventory_services
from app.services import purchasing as purchasing_services
from app.services import sales as sales_services


def test_grn_approval_adds_accepted_stock_and_tracks_rejected_quantity(monkeypatch):
    source = SimpleNamespace(quantity=Decimal("10"), received_qty=Decimal("0"))
    po = SimpleNamespace(
        id=uuid4(), organization_id=uuid4(), status=m.DocStatus.APPROVED,
        warehouse_id=uuid4(), items=[source],
    )
    stock = SimpleNamespace(physical_qty=Decimal("0"), average_cost=Decimal("0"), version=0)
    item = SimpleNamespace(
        purchase_order_item_id=uuid4(), product_id=uuid4(), accepted_qty=Decimal("3"),
        rejected_qty=Decimal("1"), unit_cost=Decimal("12"), id=uuid4(),
    )
    source.id = item.purchase_order_item_id
    receipt = SimpleNamespace(
        id=uuid4(), status=m.DocStatus.DRAFT, purchase_order_id=po.id,
        items=[item], number="GRN-000001",
    )
    user = SimpleNamespace(organization_id=po.organization_id, id=uuid4())
    db = SimpleNamespace(scalar=lambda *_args, **_kwargs: po, add=lambda _row: None)
    monkeypatch.setattr(purchasing_services, "balance", lambda *_args, **_kwargs: stock)
    monkeypatch.setattr(purchasing_services, "audit", lambda *_args, **_kwargs: None)
    journals=[]
    monkeypatch.setattr(purchasing_services, "journal", lambda *_args, **_kwargs: journals.append(_args))

    svc.approve_grn(db, user, receipt)

    assert stock.physical_qty == Decimal("3")
    assert stock.average_cost == Decimal("12")
    assert source.received_qty == Decimal("4")
    assert po.status == m.DocStatus.PARTIAL
    assert receipt.status == m.DocStatus.POSTED
    assert journals[0][2] == "goods_receipt"
    assert journals[0][5] == [
        ("INVENTORY", None, Decimal("36"), 0),
        ("GRNI", None, 0, Decimal("36")),
    ]


def test_grn_rejects_receipt_above_remaining_purchase_quantity(monkeypatch):
    source = SimpleNamespace(id=uuid4(), quantity=Decimal("3"), received_qty=Decimal("0"))
    po = SimpleNamespace(
        id=uuid4(), organization_id=uuid4(), status=m.DocStatus.APPROVED,
        warehouse_id=uuid4(), items=[source],
    )
    item = SimpleNamespace(
        purchase_order_item_id=source.id, product_id=uuid4(), accepted_qty=Decimal("3"),
        rejected_qty=Decimal("1"), unit_cost=Decimal("12"), id=uuid4(),
    )
    receipt = SimpleNamespace(
        id=uuid4(), status=m.DocStatus.DRAFT, purchase_order_id=po.id, items=[item],
    )
    user = SimpleNamespace(organization_id=po.organization_id, id=uuid4())
    db = SimpleNamespace(scalar=lambda *_args, **_kwargs: po)
    monkeypatch.setattr(purchasing_services, "balance", lambda *_args, **_kwargs: pytest.fail("stock must not be changed"))
    monkeypatch.setattr(purchasing_services, "audit", lambda *_args, **_kwargs: None)

    with pytest.raises(HTTPException) as error:
        svc.approve_grn(db, user, receipt)
    assert error.value.status_code == 422
    assert source.received_qty == Decimal("0")


def test_transfer_receipts_can_be_partial_and_complete_with_distinct_journals(monkeypatch):
    organization_id = uuid4()
    user = SimpleNamespace(organization_id=organization_id, id=uuid4())
    items = [
        SimpleNamespace(id=uuid4(), product_id=uuid4(), quantity=Decimal("10"),
                        received_qty=Decimal("0"), unit_cost=Decimal("2")),
        SimpleNamespace(id=uuid4(), product_id=uuid4(), quantity=Decimal("5"),
                        received_qty=Decimal("0"), unit_cost=Decimal("4")),
    ]
    transfer = SimpleNamespace(
        id=uuid4(), number="TRF-000001", organization_id=organization_id,
        to_warehouse_id=uuid4(), status="in_transit", items=items,
        received_at=None, receipts=[],
    )
    stocks = {
        item.product_id: SimpleNamespace(
            physical_qty=Decimal("0"), average_cost=Decimal("0"), version=0,
        )
        for item in items
    }
    db = Mock()
    journal_calls = []
    audit_calls = []
    receipt_numbers = iter(("TRR-000001", "TRR-000002"))
    monkeypatch.setattr(inventory_services, "balance", lambda _db, _org, _warehouse, product: stocks[product])
    monkeypatch.setattr(inventory_services, "sequence", lambda *_args: next(receipt_numbers))
    monkeypatch.setattr(inventory_services, "journal", lambda *_args: journal_calls.append(_args))
    monkeypatch.setattr(inventory_services, "audit", lambda *_args: audit_calls.append(_args))

    first_receipt = inventory_services.receive_stock_transfer(
        db, user, transfer, {items[0].id: Decimal("3")},
    )

    assert transfer.status == "partially_received"
    assert transfer.received_at is None
    assert items[0].received_qty == Decimal("3")
    assert items[1].received_qty == Decimal("0")
    assert stocks[items[0].product_id].physical_qty == Decimal("3")
    assert len(first_receipt.items) == 1
    assert journal_calls[0][2] == "warehouse_transfer_receipt"
    assert journal_calls[0][3] == first_receipt.id

    second_receipt = inventory_services.receive_stock_transfer(
        db,
        user,
        transfer,
        {items[0].id: Decimal("7"), items[1].id: Decimal("5")},
    )

    assert transfer.status == "received"
    assert transfer.received_at is not None
    assert [item.received_qty for item in items] == [Decimal("10"), Decimal("5")]
    assert stocks[items[0].product_id].physical_qty == Decimal("10")
    assert stocks[items[1].product_id].physical_qty == Decimal("5")
    assert second_receipt.id != first_receipt.id
    assert len(journal_calls) == 2
    assert journal_calls[1][3] == second_receipt.id
    assert len(audit_calls) == 2


def test_transfer_receipt_rejects_quantity_above_outstanding_before_stock_changes(monkeypatch):
    item = SimpleNamespace(
        id=uuid4(), product_id=uuid4(), quantity=Decimal("2"),
        received_qty=Decimal("1"), unit_cost=Decimal("2"),
    )
    transfer = SimpleNamespace(
        id=uuid4(), organization_id=uuid4(), to_warehouse_id=uuid4(),
        status="partially_received", items=[item],
    )
    db = Mock()
    monkeypatch.setattr(
        inventory_services,
        "balance",
        lambda *_args: pytest.fail("Stock must not change for an invalid receipt"),
    )

    with pytest.raises(HTTPException) as error:
        inventory_services.receive_stock_transfer(
            db, SimpleNamespace(organization_id=transfer.organization_id, id=uuid4()),
            transfer, {item.id: Decimal("2")},
        )

    assert error.value.status_code == 422
    assert item.received_qty == Decimal("1")
    db.add.assert_not_called()


def sales_order(*, total="150", quantity="4", status=m.DocStatus.DRAFT):
    return SimpleNamespace(
        id=uuid4(), organization_id=uuid4(), customer_id=uuid4(), warehouse_id=uuid4(),
        status=status, total=Decimal(total), items=[
            SimpleNamespace(product_id=uuid4(), quantity=Decimal(quantity)),
        ],
        override_reason=None, confirmed_at=None,
    )


def test_sales_confirmation_holds_orders_over_credit_limit(monkeypatch):
    order = sales_order()
    customer = SimpleNamespace(credit_limit=Decimal("100"))
    db = SimpleNamespace(get=lambda *_args: customer, scalar=lambda *_args, **_kwargs: Decimal("0"))
    user = SimpleNamespace(organization_id=order.organization_id, id=uuid4())
    monkeypatch.setattr(sales_services, "audit", lambda *_args, **_kwargs: None)

    with pytest.raises(HTTPException) as error:
        svc.confirm_sales(db, user, order)

    assert error.value.status_code == 409
    assert order.status == m.DocStatus.CREDIT_HOLD


def test_expense_requires_a_distinct_approver_and_posts_to_category_account(monkeypatch):
    org_id=uuid4()
    creator_id=uuid4()
    category=SimpleNamespace(id=uuid4(),account_id=uuid4())
    expense=SimpleNamespace(
        id=uuid4(),organization_id=org_id,category_id=category.id,created_by=creator_id,
        status="submitted",method="bank",amount=Decimal("125.50"),number="EXP-000001",
    )
    manager=SimpleNamespace(organization_id=org_id,id=creator_id,role=m.Role.ACCOUNTANT)
    db=SimpleNamespace(scalar=lambda *_args,**_kwargs:category)
    with pytest.raises(HTTPException) as error:
        svc.approve_expense(db,manager,expense)
    assert error.value.status_code==409
    assert expense.status=="submitted"

    manager.id=uuid4()
    account=SimpleNamespace(code="OFFICE",account_type="expense")
    results=iter((category,account))
    db.scalar=lambda *_args,**_kwargs:next(results)
    journals=[]
    monkeypatch.setattr(finance_services,"journal",lambda *_args,**_kwargs:journals.append(_args))
    monkeypatch.setattr(finance_services,"audit",lambda *_args,**_kwargs:None)
    svc.approve_expense(db,manager,expense)

    assert expense.status=="approved"
    assert expense.approved_by==manager.id
    assert journals[0][2]=="expense"
    assert journals[0][5]==[
        ("OFFICE",None,Decimal("125.50"),0),
        ("BANK",None,0,Decimal("125.50")),
    ]


def test_sales_confirmation_reserves_stock_when_override_is_authorized(monkeypatch):
    order = sales_order()
    customer = SimpleNamespace(credit_limit=Decimal("100"))
    stock = SimpleNamespace(
        physical_qty=Decimal("10"), reserved_qty=Decimal("1"),
        blocked_qty=Decimal("0"), version=0,
    )
    db = SimpleNamespace(get=lambda *_args: customer, scalar=lambda *_args, **_kwargs: Decimal("0"))
    user = SimpleNamespace(organization_id=order.organization_id, id=uuid4())
    monkeypatch.setattr(sales_services, "balance", lambda *_args, **_kwargs: stock)
    monkeypatch.setattr(sales_services, "audit", lambda *_args, **_kwargs: None)

    svc.confirm_sales(db, user, order, "Approved by owner")

    assert order.status == m.DocStatus.CONFIRMED
    assert order.override_reason == "Approved by owner"
    assert stock.reserved_qty == Decimal("5")


def test_sales_confirmation_rejects_unavailable_stock(monkeypatch):
    order = sales_order(quantity="7")
    customer = SimpleNamespace(credit_limit=Decimal("1000"))
    stock = SimpleNamespace(
        physical_qty=Decimal("10"), reserved_qty=Decimal("2"),
        blocked_qty=Decimal("2"), version=0,
    )
    db = SimpleNamespace(get=lambda *_args: customer, scalar=lambda *_args, **_kwargs: Decimal("0"))
    user = SimpleNamespace(organization_id=order.organization_id, id=uuid4())
    monkeypatch.setattr(sales_services, "balance", lambda *_args, **_kwargs: stock)

    with pytest.raises(HTTPException) as error:
        svc.confirm_sales(db, user, order)

    assert error.value.status_code == 409
    assert stock.reserved_qty == Decimal("2")
    assert order.status == m.DocStatus.DRAFT


def test_cancelling_confirmed_sales_order_releases_only_undispatched_reservation(monkeypatch):
    product_id = uuid4()
    line = SimpleNamespace(
        product_id=product_id, quantity=Decimal("10"), dispatched_qty=Decimal("4"),
    )
    order = SimpleNamespace(
        id=uuid4(), organization_id=uuid4(), warehouse_id=uuid4(),
        status=m.DocStatus.PARTIAL, items=[line],
    )
    stock = SimpleNamespace(reserved_qty=Decimal("6"), version=1)
    user = SimpleNamespace(organization_id=order.organization_id, id=uuid4())
    db = SimpleNamespace(scalar=lambda *_args, **_kwargs: None)
    monkeypatch.setattr(sales_services, "balance", lambda *_args, **_kwargs: stock)
    monkeypatch.setattr(sales_services, "audit", lambda *_args, **_kwargs: None)

    svc.cancel_sales_order(db, user, order)

    assert order.status == m.DocStatus.CANCELLED
    assert stock.reserved_qty == Decimal("0")
    assert stock.version == 2


def test_cancelling_sales_order_rejects_when_reservation_is_missing(monkeypatch):
    order = SimpleNamespace(
        id=uuid4(), organization_id=uuid4(), warehouse_id=uuid4(),
        status=m.DocStatus.CONFIRMED, items=[
            SimpleNamespace(product_id=uuid4(), quantity=Decimal("5"), dispatched_qty=Decimal("0")),
        ],
    )
    stock = SimpleNamespace(reserved_qty=Decimal("4"), version=1)
    db = SimpleNamespace(scalar=lambda *_args, **_kwargs: None)
    monkeypatch.setattr(sales_services, "balance", lambda *_args, **_kwargs: stock)

    with pytest.raises(HTTPException) as error:
        svc.cancel_sales_order(db, SimpleNamespace(organization_id=order.organization_id), order)

    assert error.value.status_code == 409
    assert stock.reserved_qty == Decimal("4")
    assert order.status == m.DocStatus.CONFIRMED


def test_cancelling_invoiced_sales_order_is_rejected(monkeypatch):
    order = SimpleNamespace(
        id=uuid4(), organization_id=uuid4(), warehouse_id=uuid4(),
        status=m.DocStatus.CONFIRMED, items=[],
    )
    db = SimpleNamespace(scalar=lambda *_args, **_kwargs: uuid4())

    with pytest.raises(HTTPException) as error:
        svc.cancel_sales_order(db, SimpleNamespace(organization_id=order.organization_id), order)

    assert error.value.status_code == 409
    assert order.status == m.DocStatus.CONFIRMED


def test_dispatch_deducts_physical_stock_and_releases_reservation(monkeypatch):
    order_item = SimpleNamespace(
        id=uuid4(), product_id=uuid4(), quantity=Decimal("4"),
        dispatched_qty=Decimal("0"),
    )
    order = SimpleNamespace(
        id=uuid4(), organization_id=uuid4(), warehouse_id=uuid4(),
        status=m.DocStatus.CONFIRMED, items=[order_item],
    )
    delivery_item = SimpleNamespace(
        id=uuid4(), sales_order_item_id=order_item.id, product_id=order_item.product_id,
        quantity=Decimal("2"),
    )
    delivery = SimpleNamespace(
        id=uuid4(), number="DEL-000001", sales_order_id=order.id,
        status="packed", items=[delivery_item], dispatched_at=None,
    )
    stock = SimpleNamespace(
        physical_qty=Decimal("5"), reserved_qty=Decimal("4"),
        average_cost=Decimal("10"), version=0,
    )
    db = SimpleNamespace(scalar=lambda *_args, **_kwargs: order, add=lambda _row: None)
    user = SimpleNamespace(organization_id=order.organization_id, id=uuid4())
    journal = []
    monkeypatch.setattr(sales_services, "balance", lambda *_args, **_kwargs: stock)
    monkeypatch.setattr(sales_services, "journal", lambda *_args, **_kwargs: journal.append(_args))
    monkeypatch.setattr(sales_services, "audit", lambda *_args, **_kwargs: None)

    svc.dispatch(db, user, delivery)

    assert stock.physical_qty == Decimal("3")
    assert stock.reserved_qty == Decimal("2")
    assert order_item.dispatched_qty == Decimal("2")
    assert order.status == m.DocStatus.PARTIAL
    assert delivery.status == "dispatched"
    assert journal


def test_delivery_must_be_picked_and_packed_before_dispatch(monkeypatch):
    user=SimpleNamespace(id=uuid4(),organization_id=uuid4())
    delivery=SimpleNamespace(status="pending",picked_at=None,packed_at=None)
    monkeypatch.setattr(sales_services,"audit",lambda *_args,**_kwargs:None)
    svc.pick_delivery(SimpleNamespace(),user,delivery)
    assert delivery.status=="picked"
    svc.pack_delivery(SimpleNamespace(),user,delivery)
    assert delivery.status=="packed"
    with pytest.raises(HTTPException) as error:
        svc.pack_delivery(SimpleNamespace(),user,delivery)
    assert error.value.status_code==409


def test_failed_delivery_return_reinstates_reserved_stock_and_reverses_cogs(monkeypatch):
    org_id=uuid4()
    product_id=uuid4()
    source=SimpleNamespace(id=uuid4(),dispatched_qty=Decimal("2"))
    order=SimpleNamespace(
        id=uuid4(),organization_id=org_id,warehouse_id=uuid4(),
        status=m.DocStatus.COMPLETE,items=[source],
    )
    item=SimpleNamespace(
        id=uuid4(),sales_order_item_id=source.id,product_id=product_id,
        quantity=Decimal("2"),
    )
    delivery=SimpleNamespace(
        id=uuid4(),number="DEL-1",sales_order_id=order.id,status="failed",
        items=[item],returned_at=None,
    )
    movement=SimpleNamespace(unit_cost=Decimal("10"))
    stock=SimpleNamespace(
        physical_qty=Decimal("0"),reserved_qty=Decimal("0"),
        average_cost=Decimal("10"),version=1,
    )
    responses=iter((None,order,movement))
    db=SimpleNamespace(scalar=lambda *_args,**_kwargs:next(responses),add=lambda _row:None)
    user=SimpleNamespace(id=uuid4(),organization_id=org_id)
    journals=[]
    monkeypatch.setattr(sales_services,"balance",lambda *_args,**_kwargs:stock)
    monkeypatch.setattr(sales_services,"journal",lambda *_args,**_kwargs:journals.append(_args))
    monkeypatch.setattr(sales_services,"audit",lambda *_args,**_kwargs:None)

    svc.return_failed_delivery(db,user,delivery)

    assert delivery.status=="returned"
    assert stock.physical_qty==Decimal("2")
    assert stock.reserved_qty==Decimal("2")
    assert source.dispatched_qty==Decimal("0")
    assert order.status==m.DocStatus.CONFIRMED
    assert journals[0][2]=="delivery_return"
    assert journals[0][5]==[
        ("INVENTORY",None,Decimal("20"),0),
        ("COGS",None,0,Decimal("20")),
    ]


def test_dispatch_rejects_duplicate_dispatch():
    db = SimpleNamespace()
    user = SimpleNamespace()
    delivery = SimpleNamespace(status="dispatched")

    with pytest.raises(HTTPException) as error:
        svc.dispatch(db, user, delivery)

    assert error.value.status_code == 409


def test_dispatch_rejects_quantity_above_order_remainder(monkeypatch):
    source = SimpleNamespace(id=uuid4(), product_id=uuid4(), quantity=Decimal("2"), dispatched_qty=Decimal("0"))
    order = SimpleNamespace(
        id=uuid4(), organization_id=uuid4(), warehouse_id=uuid4(),
        status=m.DocStatus.CONFIRMED, items=[source],
    )
    delivery = SimpleNamespace(
        id=uuid4(), sales_order_id=order.id, status="packed",
        items=[SimpleNamespace(sales_order_item_id=source.id, quantity=Decimal("3"))],
    )
    db = SimpleNamespace(scalar=lambda *_args, **_kwargs: order)

    with pytest.raises(HTTPException) as error:
        svc.dispatch(db, SimpleNamespace(organization_id=order.organization_id), delivery)

    assert error.value.status_code == 422
    assert source.dispatched_qty == Decimal("0")


def test_journal_rejects_unbalanced_entry():
    db = SimpleNamespace(scalar=lambda *_args, **_kwargs: None)

    with pytest.raises(HTTPException) as error:
        svc.journal(
            db, SimpleNamespace(organization_id=uuid4()),
            "test", uuid4(), "unbalanced",
            [("CASH", None, Decimal("10"), Decimal("0"))],
        )

    assert error.value.status_code == 422


def test_journal_rejects_duplicate_source():
    db = SimpleNamespace(scalar=lambda *_args, **_kwargs: object())

    with pytest.raises(HTTPException) as error:
        svc.journal(
            db, SimpleNamespace(organization_id=uuid4()),
            "test", uuid4(), "duplicate", [],
        )

    assert error.value.status_code == 409


def test_document_sequence_increments_existing_counter():
    counter = SimpleNamespace(next_value=7)
    db = SimpleNamespace(scalar=lambda *_args, **_kwargs: counter)

    assert svc.sequence(db, uuid4(), "PO") == "PO-000007"
    assert counter.next_value == 8


@pytest.mark.parametrize(
    ("kind", "expected_source"),
    [("sales", "sales_invoice"), ("purchase", "purchase_invoice")],
)
def test_invoice_posting_posts_balance_and_journal(monkeypatch, kind, expected_source):
    invoice = SimpleNamespace(
        id=uuid4(), kind=kind, total=Decimal("80"), party_id=uuid4(),
        status=m.DocStatus.DRAFT, number="INV-000001", outstanding=Decimal("0"),
        posted_at=None,
    )
    user = SimpleNamespace(organization_id=uuid4(), id=uuid4())
    posted = []
    monkeypatch.setattr(finance_services, "journal", lambda *_args, **_kwargs: posted.append(_args))
    monkeypatch.setattr(finance_services, "audit", lambda *_args, **_kwargs: None)

    svc.post_invoice(SimpleNamespace(), user, invoice)

    assert invoice.status == m.DocStatus.POSTED
    assert invoice.outstanding == Decimal("80")
    assert posted[0][2] == expected_source


def test_invoice_posting_rejects_already_posted_invoice():
    invoice = SimpleNamespace(status=m.DocStatus.POSTED)

    with pytest.raises(HTTPException) as error:
        svc.post_invoice(SimpleNamespace(), SimpleNamespace(), invoice)

    assert error.value.status_code == 409


def test_invoice_lines_allow_multiple_partial_sales_invoices_without_overbilling():
    source_id = uuid4()
    source = SimpleNamespace(
        id=source_id, product_id=uuid4(), quantity=Decimal("10"),
        unit_price=Decimal("100"), tax_rate=Decimal("5"),
    )

    first = svc.build_invoice_items(
        "sales", [source],
        [SimpleNamespace(source_item_id=source_id, quantity=Decimal("4"))],
    )
    second = svc.build_invoice_items(
        "sales", [source],
        [SimpleNamespace(source_item_id=source_id, quantity=Decimal("6"))],
        previously_invoiced={source_id: Decimal("4")},
    )

    assert first[0].line_total == Decimal("420.00")
    assert second[0].quantity == Decimal("6")
    with pytest.raises(HTTPException) as error:
        svc.build_invoice_items(
            "sales", [source],
            [SimpleNamespace(source_item_id=source_id, quantity=Decimal("1"))],
            previously_invoiced={source_id: Decimal("10")},
        )
    assert error.value.status_code == 422


def test_purchase_invoice_default_only_includes_accepted_unbilled_receipt_quantity():
    source_id = uuid4()
    source = SimpleNamespace(
        id=source_id, product_id=uuid4(), quantity=Decimal("10"),
        unit_price=Decimal("25"), tax_rate=Decimal("0"),
    )

    lines = svc.build_invoice_items(
        "purchase", [source], None,
        previously_invoiced={source_id: Decimal("2")},
        invoiceable_quantities={source_id: Decimal("5")},
    )

    assert lines[0].purchase_order_item_id == source_id
    assert lines[0].quantity == Decimal("3")
    assert lines[0].line_total == Decimal("75.00")


def test_purchase_invoice_never_defaults_unreceived_lines_to_invoiceable():
    source_id = uuid4()
    source = SimpleNamespace(
        id=source_id, product_id=uuid4(), quantity=Decimal("10"),
        unit_price=Decimal("25"), tax_rate=Decimal("0"),
    )

    with pytest.raises(HTTPException) as error:
        svc.build_invoice_items("purchase", [source], None, invoiceable_quantities={})

    assert error.value.status_code == 409


def test_invoice_lines_reject_duplicate_source_line_and_unrelated_line():
    source_id = uuid4()
    source = SimpleNamespace(
        id=source_id, product_id=uuid4(), quantity=Decimal("10"),
        unit_price=Decimal("25"), tax_rate=Decimal("0"),
    )
    request = SimpleNamespace(source_item_id=source_id, quantity=Decimal("2"))

    with pytest.raises(HTTPException) as duplicate:
        svc.build_invoice_items("sales", [source], [request, request])
    assert duplicate.value.status_code == 422

    with pytest.raises(HTTPException) as unrelated:
        svc.build_invoice_items(
            "sales", [source],
            [SimpleNamespace(source_item_id=uuid4(), quantity=Decimal("2"))],
        )
    assert unrelated.value.status_code == 422


def test_payment_allocation_reduces_invoice_and_posts_journal(monkeypatch):
    invoice = SimpleNamespace(
        id=uuid4(), party_id=uuid4(), kind="sales",
        outstanding=Decimal("50"), status=m.DocStatus.POSTED,
    )
    allocation = SimpleNamespace(invoice_id=invoice.id, amount=Decimal("50"))
    payment = SimpleNamespace(
        id=uuid4(), direction=m.PaymentDirection.RECEIPT, party_id=invoice.party_id,
        amount=Decimal("50"), allocations=[allocation], number="REC-000001",
        allocated_amount=Decimal("0"),
    )
    user = SimpleNamespace(organization_id=uuid4(), id=uuid4())
    db = SimpleNamespace(scalar=lambda *_args, **_kwargs: invoice)
    posted = []
    monkeypatch.setattr(finance_services, "journal", lambda *_args, **_kwargs: posted.append(_args))
    monkeypatch.setattr(finance_services, "audit", lambda *_args, **_kwargs: None)

    svc.post_payment(db, user, payment)

    assert invoice.outstanding == Decimal("0")
    assert payment.allocated_amount == Decimal("50")
    assert posted[0][2] == "payment"


def test_payment_posts_unallocated_remainder_as_customer_advance(monkeypatch):
    invoice = SimpleNamespace(
        id=uuid4(), party_id=uuid4(), kind="sales", outstanding=Decimal("50"),
    )
    payment = SimpleNamespace(
        id=uuid4(), direction=m.PaymentDirection.RECEIPT, party_id=invoice.party_id,
        number="REC-000001", amount=Decimal("60"), allocations=[
            SimpleNamespace(invoice_id=invoice.id, amount=Decimal("50")),
        ],
    )
    db = SimpleNamespace(scalar=lambda *_args, **_kwargs: invoice)
    posted = []
    monkeypatch.setattr(finance_services, "journal", lambda *_args, **_kwargs: posted.append(_args))
    monkeypatch.setattr(finance_services, "audit", lambda *_args, **_kwargs: None)

    svc.post_payment(db, SimpleNamespace(organization_id=uuid4()), payment)

    assert payment.allocated_amount == Decimal("50")
    assert invoice.outstanding == Decimal("0")
    assert ("CUSTOMER_ADVANCES", invoice.party_id, 0, Decimal("10.00")) in posted[0][5]


def test_unallocated_supplier_payment_posts_supplier_advance(monkeypatch):
    payment = SimpleNamespace(
        id=uuid4(), direction=m.PaymentDirection.PAYMENT, party_id=uuid4(),
        number="PAY-000001", amount=Decimal("60"), allocations=[],
    )
    posted = []
    monkeypatch.setattr(finance_services, "journal", lambda *_args, **_kwargs: posted.append(_args))
    monkeypatch.setattr(finance_services, "audit", lambda *_args, **_kwargs: None)

    svc.post_payment(
        SimpleNamespace(),
        SimpleNamespace(organization_id=uuid4()),
        payment,
    )

    assert payment.allocated_amount == Decimal("0")
    assert ("SUPPLIER_ADVANCES", payment.party_id, Decimal("60"), 0) in posted[0][5]


@pytest.mark.parametrize(("method", "expected_account"), [("cash", "CASH"), ("bank_transfer", "BANK")])
def test_payment_posts_to_cash_or_bank_book_according_to_method(monkeypatch, method, expected_account):
    payment = SimpleNamespace(
        id=uuid4(), direction=m.PaymentDirection.RECEIPT, party_id=uuid4(),
        number="REC-BOOK", amount=Decimal("10"), allocations=[], method=method,
    )
    posted = []
    monkeypatch.setattr(finance_services, "journal", lambda *_args, **_kwargs: posted.append(_args))
    monkeypatch.setattr(finance_services, "audit", lambda *_args, **_kwargs: None)

    svc.post_payment(
        SimpleNamespace(),
        SimpleNamespace(organization_id=uuid4()),
        payment,
    )

    assert posted[0][5][0][0] == expected_account


def test_unallocated_payment_can_later_be_allocated_to_invoice(monkeypatch):
    org_id = uuid4()
    party_id = uuid4()
    invoice = SimpleNamespace(
        id=uuid4(), party_id=party_id, kind="sales",
        status=m.DocStatus.POSTED, outstanding=Decimal("70"),
    )
    payment = SimpleNamespace(
        id=uuid4(), organization_id=org_id, direction=m.PaymentDirection.RECEIPT,
        party_id=party_id, number="REC-000002", amount=Decimal("100"),
        allocated_amount=Decimal("30"),
    )
    db = SimpleNamespace(
        scalar=lambda *_args, **_kwargs: next(db_results),
        add=lambda row: setattr(row, "id", uuid4()),
        flush=lambda: None,
    )
    db_results = iter([None, invoice])
    user = SimpleNamespace(organization_id=org_id, id=uuid4())
    journal = []
    monkeypatch.setattr(finance_services, "journal", lambda *_args, **_kwargs: journal.append(_args))
    monkeypatch.setattr(finance_services, "audit", lambda *_args, **_kwargs: None)

    svc.allocate_payment(
        db, user, payment,
        [SimpleNamespace(invoice_id=invoice.id, amount=Decimal("50"))],
    )

    assert payment.allocated_amount == Decimal("80")
    assert invoice.outstanding == Decimal("20")
    assert journal[0][2] == "payment_allocation"
    assert journal[0][5] == [
        ("CUSTOMER_ADVANCES", party_id, Decimal("50"), 0),
        ("AR", party_id, 0, Decimal("50")),
    ]


@pytest.mark.parametrize(
    ("invoice_kind", "invoice_party", "expected_status"),
    [
        ("purchase", "same-party", 422),
        ("sales", "different-party", 422),
    ],
)
def test_payment_rejects_ineligible_invoice(invoice_kind, invoice_party, expected_status):
    party_id = uuid4()
    invoice = SimpleNamespace(
        id=uuid4(), party_id=party_id if invoice_party == "same-party" else uuid4(),
        kind=invoice_kind, outstanding=Decimal("50"),
    )
    payment = SimpleNamespace(
        id=uuid4(), direction=m.PaymentDirection.RECEIPT, party_id=party_id,
        amount=Decimal("50"),
        allocations=[SimpleNamespace(invoice_id=invoice.id, amount=Decimal("50"))],
    )
    db = SimpleNamespace(scalar=lambda *_args, **_kwargs: invoice)

    with pytest.raises(HTTPException) as error:
        svc.post_payment(db, SimpleNamespace(organization_id=uuid4()), payment)

    assert error.value.status_code == expected_status

from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app import models as m
from app import services as svc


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
    monkeypatch.setattr(svc, "balance", lambda *_args, **_kwargs: stock)
    monkeypatch.setattr(svc, "audit", lambda *_args, **_kwargs: None)

    svc.approve_grn(db, user, receipt)

    assert stock.physical_qty == Decimal("3")
    assert stock.average_cost == Decimal("12")
    assert source.received_qty == Decimal("4")
    assert po.status == m.DocStatus.PARTIAL
    assert receipt.status == m.DocStatus.POSTED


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
    monkeypatch.setattr(svc, "balance", lambda *_args, **_kwargs: pytest.fail("stock must not be changed"))
    monkeypatch.setattr(svc, "audit", lambda *_args, **_kwargs: None)

    with pytest.raises(HTTPException) as error:
        svc.approve_grn(db, user, receipt)
    assert error.value.status_code == 422
    assert source.received_qty == Decimal("0")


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
    monkeypatch.setattr(svc, "audit", lambda *_args, **_kwargs: None)

    with pytest.raises(HTTPException) as error:
        svc.confirm_sales(db, user, order)

    assert error.value.status_code == 409
    assert order.status == m.DocStatus.CREDIT_HOLD


def test_sales_confirmation_reserves_stock_when_override_is_authorized(monkeypatch):
    order = sales_order()
    customer = SimpleNamespace(credit_limit=Decimal("100"))
    stock = SimpleNamespace(
        physical_qty=Decimal("10"), reserved_qty=Decimal("1"),
        blocked_qty=Decimal("0"), version=0,
    )
    db = SimpleNamespace(get=lambda *_args: customer, scalar=lambda *_args, **_kwargs: Decimal("0"))
    user = SimpleNamespace(organization_id=order.organization_id, id=uuid4())
    monkeypatch.setattr(svc, "balance", lambda *_args, **_kwargs: stock)
    monkeypatch.setattr(svc, "audit", lambda *_args, **_kwargs: None)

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
    monkeypatch.setattr(svc, "balance", lambda *_args, **_kwargs: stock)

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
    monkeypatch.setattr(svc, "balance", lambda *_args, **_kwargs: stock)
    monkeypatch.setattr(svc, "audit", lambda *_args, **_kwargs: None)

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
    monkeypatch.setattr(svc, "balance", lambda *_args, **_kwargs: stock)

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
        status="pending", items=[delivery_item], dispatched_at=None,
    )
    stock = SimpleNamespace(
        physical_qty=Decimal("5"), reserved_qty=Decimal("4"),
        average_cost=Decimal("10"), version=0,
    )
    db = SimpleNamespace(scalar=lambda *_args, **_kwargs: order, add=lambda _row: None)
    user = SimpleNamespace(organization_id=order.organization_id, id=uuid4())
    journal = []
    monkeypatch.setattr(svc, "balance", lambda *_args, **_kwargs: stock)
    monkeypatch.setattr(svc, "journal", lambda *_args, **_kwargs: journal.append(_args))
    monkeypatch.setattr(svc, "audit", lambda *_args, **_kwargs: None)

    svc.dispatch(db, user, delivery)

    assert stock.physical_qty == Decimal("3")
    assert stock.reserved_qty == Decimal("2")
    assert order_item.dispatched_qty == Decimal("2")
    assert order.status == m.DocStatus.PARTIAL
    assert delivery.status == "dispatched"
    assert journal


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
        id=uuid4(), sales_order_id=order.id, status="pending",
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
    monkeypatch.setattr(svc, "journal", lambda *_args, **_kwargs: posted.append(_args))
    monkeypatch.setattr(svc, "audit", lambda *_args, **_kwargs: None)

    svc.post_invoice(SimpleNamespace(), user, invoice)

    assert invoice.status == m.DocStatus.POSTED
    assert invoice.outstanding == Decimal("80")
    assert posted[0][2] == expected_source


def test_invoice_posting_rejects_already_posted_invoice():
    invoice = SimpleNamespace(status=m.DocStatus.POSTED)

    with pytest.raises(HTTPException) as error:
        svc.post_invoice(SimpleNamespace(), SimpleNamespace(), invoice)

    assert error.value.status_code == 409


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
    monkeypatch.setattr(svc, "journal", lambda *_args, **_kwargs: posted.append(_args))
    monkeypatch.setattr(svc, "audit", lambda *_args, **_kwargs: None)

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
    monkeypatch.setattr(svc, "journal", lambda *_args, **_kwargs: posted.append(_args))
    monkeypatch.setattr(svc, "audit", lambda *_args, **_kwargs: None)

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
    monkeypatch.setattr(svc, "journal", lambda *_args, **_kwargs: posted.append(_args))
    monkeypatch.setattr(svc, "audit", lambda *_args, **_kwargs: None)

    svc.post_payment(
        SimpleNamespace(),
        SimpleNamespace(organization_id=uuid4()),
        payment,
    )

    assert payment.allocated_amount == Decimal("0")
    assert ("SUPPLIER_ADVANCES", payment.party_id, Decimal("60"), 0) in posted[0][5]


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
    monkeypatch.setattr(svc, "journal", lambda *_args, **_kwargs: journal.append(_args))
    monkeypatch.setattr(svc, "audit", lambda *_args, **_kwargs: None)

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

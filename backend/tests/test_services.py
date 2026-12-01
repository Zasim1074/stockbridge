from decimal import Decimal
from types import SimpleNamespace

from app.services import money, order_total


def test_money_rounds_to_two_decimal_places():
    assert money(Decimal("12.345")) == Decimal("12.35")


def test_order_total_includes_tax():
    lines = [
        SimpleNamespace(quantity=Decimal("2"), unit_price=Decimal("100"), tax_rate=Decimal("18")),
    ]
    assert order_total(lines) == Decimal("236.00")

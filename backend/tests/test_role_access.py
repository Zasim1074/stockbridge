from types import SimpleNamespace

from fastapi.testclient import TestClient

from app import models as m
from app.core.dependencies import current_user
from app.main import app


def test_customer_cannot_read_organization_operational_data_but_can_use_support():
    customer = SimpleNamespace(role=m.Role.CUSTOMER, organization_id="customer-org")
    app.dependency_overrides[current_user] = lambda: customer
    try:
        with TestClient(app) as client:
            products = client.get("/api/v1/products")
            faqs = client.get("/api/v1/support/faqs")
            organization = client.get("/api/v1/organization")
    finally:
        app.dependency_overrides.pop(current_user, None)

    assert products.status_code == 403
    assert faqs.status_code == 200
    assert organization.status_code == 403

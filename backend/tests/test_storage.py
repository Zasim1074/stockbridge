import httpx
import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.services import storage


def test_supabase_storage_round_trip_uses_private_download(monkeypatch):
    monkeypatch.setattr(settings, "storage_backend", "supabase")
    monkeypatch.setattr(settings, "supabase_url", "https://project.supabase.co")
    monkeypatch.setattr(settings, "supabase_service_role_key", "test-service-role-key")
    requests = []
    key = "org/deliveries/document/proof.pdf"

    def response(method, url, **kwargs):
        requests.append((method, url, kwargs))
        return httpx.Response(200, content=b"%PDF-test", request=httpx.Request(method, url))

    monkeypatch.setattr(storage.httpx, "post", lambda url, **kwargs: response("POST", url, **kwargs))
    monkeypatch.setattr(storage.httpx, "get", lambda url, **kwargs: response("GET", url, **kwargs))
    monkeypatch.setattr(storage.httpx, "delete", lambda url, **kwargs: response("DELETE", url, **kwargs))

    storage.store(key, b"%PDF-test", "application/pdf")
    assert storage.load(key) == b"%PDF-test"
    storage.remove(key)
    assert requests[0][0:2] == ("POST", "https://project.supabase.co/storage/v1/object/stockbridge-documents/org/deliveries/document/proof.pdf")
    assert requests[0][2]["headers"]["x-upsert"] == "false"
    assert requests[1][1] == "https://project.supabase.co/storage/v1/object/authenticated/stockbridge-documents/org/deliveries/document/proof.pdf"
    assert requests[1][2]["headers"]["Authorization"] == "Bearer test-service-role-key"
    assert requests[2][0] == "DELETE"


@pytest.mark.parametrize("operation", ["store", "load", "remove"])
def test_supabase_storage_failures_are_reported(monkeypatch, operation):
    def unavailable(*_args, **_kwargs):
        request = httpx.Request("GET", "https://project.supabase.co")
        raise httpx.ConnectError("unavailable", request=request)

    monkeypatch.setattr(storage.httpx, {"store": "post", "load": "get", "remove": "delete"}[operation], unavailable)

    with pytest.raises(HTTPException) as error:
        getattr(storage, operation)("org/file.pdf", b"data", "application/pdf") if operation == "store" else getattr(storage, operation)("org/file.pdf")
    assert error.value.status_code == 503

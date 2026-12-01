from fastapi import HTTPException, Response
from pydantic import ValidationError
from starlette.requests import Request

import pytest

from app.api.auth import _assert_trusted_auth_origin, _delete_refresh_cookie, _set_refresh_cookie
from app.core.config import Settings, settings


def _request_with_origin(origin: str | None) -> Request:
    headers = [] if origin is None else [(b"origin", origin.encode())]
    return Request({"type": "http", "headers": headers})


def test_auth_origin_allows_configured_frontend(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "cors_origins", "https://frontend.example/")

    _assert_trusted_auth_origin(_request_with_origin("https://frontend.example"))


@pytest.mark.parametrize("origin", ["https://attacker.example", None])
def test_auth_origin_rejects_untrusted_or_missing_production_origin(monkeypatch, origin):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "cors_origins", "https://frontend.example")

    with pytest.raises(HTTPException) as error:
        _assert_trusted_auth_origin(_request_with_origin(origin))

    assert error.value.status_code == 403


def test_development_cookie_originless_requests_remain_supported(monkeypatch):
    monkeypatch.setattr(settings, "environment", "development")
    _assert_trusted_auth_origin(_request_with_origin(None))


def test_production_refresh_cookie_is_cross_site_secure_and_http_only(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    response = Response()

    _set_refresh_cookie(response, "test-refresh-token")

    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "secure" in cookie
    assert "samesite=none" in cookie
    assert "path=/api/v1/auth" in cookie


def test_logout_deletes_refresh_cookie_with_matching_attributes(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    response = Response()

    _delete_refresh_cookie(response)

    cookie = response.headers["set-cookie"].lower()
    assert "max-age=0" in cookie
    assert "httponly" in cookie
    assert "secure" in cookie
    assert "samesite=none" in cookie
    assert "path=/api/v1/auth" in cookie


def _production_settings(
    cors_origins: str,
    database_url: str = "postgresql://postgres.project@aws-0-region.pooler.supabase.com:5432/postgres?sslmode=require",
) -> Settings:
    return Settings(
        environment="production",
        database_url=database_url,
        jwt_secret="p" * 40,
        recaptcha_secret="test-recaptcha-secret",
        cors_origins=cors_origins,
        storage_backend="supabase",
        supabase_url="https://project.supabase.co",
        supabase_service_role_key="test-service-role-key",
    )


def test_production_requires_https_cors_origin():
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        _production_settings("http://localhost:5173")

    _production_settings("https://frontend.example")


def test_production_rejects_local_database_hosts():
    with pytest.raises(ValidationError, match="Supabase PostgreSQL"):
        _production_settings(
            "https://frontend.example",
            "postgresql://user:password@localhost/stockbridge?sslmode=require",
        )

from unittest.mock import Mock

import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.services import recaptcha


def test_recaptcha_accepts_success(monkeypatch):
    response = Mock()
    response.raise_for_status.return_value = None
    response.json.return_value = {"success": True}
    monkeypatch.setattr(recaptcha.httpx, "post", Mock(return_value=response))

    recaptcha.verify_recaptcha("valid-token")


def test_recaptcha_rejects_failure(monkeypatch):
    response = Mock()
    response.raise_for_status.return_value = None
    response.json.return_value = {"success": False}
    monkeypatch.setattr(recaptcha.httpx, "post", Mock(return_value=response))

    with pytest.raises(HTTPException) as error:
        recaptcha.verify_recaptcha("invalid-token")

    assert error.value.status_code == 422


def test_recaptcha_failure_reports_google_error_codes_without_tokens(monkeypatch, caplog):
    response = Mock()
    response.raise_for_status.return_value = None
    response.json.return_value = {
        "success": False,
        "error-codes": ["invalid-input-secret"],
    }
    monkeypatch.setattr(recaptcha.httpx, "post", Mock(return_value=response))
    monkeypatch.setattr(settings, "environment", "development")
    response_token = "do-not-log-this-token"

    with pytest.raises(HTTPException) as error:
        recaptcha.verify_recaptcha(response_token)

    assert error.value.detail == "reCAPTCHA verification failed: invalid-input-secret"
    assert "invalid-input-secret" in caplog.text
    assert response_token not in caplog.text

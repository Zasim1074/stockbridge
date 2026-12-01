from unittest.mock import Mock

import pytest
from fastapi import HTTPException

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

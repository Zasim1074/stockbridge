from pathlib import Path

import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.services import storage


def test_local_storage_round_trip(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(settings, "storage_backend", "local")
    monkeypatch.setattr(settings, "storage_dir", str(tmp_path))
    key = "org/deliveries/document/proof.pdf"

    storage.store(key, b"%PDF-test", "application/pdf")

    assert storage.load(key) == b"%PDF-test"
    storage.remove(key)
    with pytest.raises(HTTPException) as error:
        storage.load(key)
    assert error.value.status_code == 404


def test_local_storage_rejects_path_escape(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(settings, "storage_backend", "local")
    monkeypatch.setattr(settings, "storage_dir", str(tmp_path))

    with pytest.raises(HTTPException) as error:
        storage.load("../secret.pdf")
    assert error.value.status_code == 404

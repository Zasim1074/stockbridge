from pathlib import Path
from urllib.parse import quote

import httpx
from fastapi import HTTPException

from app.core.config import settings


def _headers(content_type: str | None = None):
    headers = {
        "apikey": settings.supabase_service_role_key,
        "Authorization": f"Bearer {settings.supabase_service_role_key}",
    }
    if content_type:
        headers["Content-Type"] = content_type
    return headers


def _object_url(storage_key: str, *, authenticated: bool = False):
    endpoint = "object/authenticated" if authenticated else "object"
    bucket = quote(settings.supabase_storage_bucket, safe="")
    key = quote(storage_key, safe="/")
    return f"{settings.supabase_url.rstrip('/')}/storage/v1/{endpoint}/{bucket}/{key}"


def store(storage_key: str, content: bytes, content_type: str) -> None:
    if settings.storage_backend == "local":
        target = Path(settings.storage_dir).expanduser().resolve() / storage_key
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        return
    try:
        response = httpx.post(_object_url(storage_key), headers=_headers(content_type), content=content, timeout=15)
        response.raise_for_status()
    except httpx.HTTPError as error:
        raise HTTPException(503, "File storage is temporarily unavailable") from error


def load(storage_key: str) -> bytes:
    if settings.storage_backend == "local":
        root = Path(settings.storage_dir).expanduser().resolve()
        target = (root / storage_key).resolve()
        if root not in target.parents or not target.is_file():
            raise HTTPException(404, "Attachment file is missing")
        return target.read_bytes()
    try:
        response = httpx.get(_object_url(storage_key, authenticated=True), headers=_headers(), timeout=15)
        if response.status_code == 404:
            raise HTTPException(404, "Attachment file is missing")
        response.raise_for_status()
        return response.content
    except HTTPException:
        raise
    except httpx.HTTPError as error:
        raise HTTPException(503, "File storage is temporarily unavailable") from error


def remove(storage_key: str) -> None:
    if settings.storage_backend == "local":
        root = Path(settings.storage_dir).expanduser().resolve()
        target = (root / storage_key).resolve()
        if root in target.parents:
            target.unlink(missing_ok=True)
        return
    try:
        httpx.delete(_object_url(storage_key), headers=_headers(), timeout=15).raise_for_status()
    except httpx.HTTPError:
        pass

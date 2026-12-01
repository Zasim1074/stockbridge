import httpx
from fastapi import HTTPException

from app.core.config import settings

VERIFY_URL = "https://www.google.com/recaptcha/api/siteverify"


def verify_recaptcha(response_token: str, remote_ip: str | None = None) -> None:
    try:
        response = httpx.post(
            VERIFY_URL,
            data={"secret": settings.recaptcha_secret, "response": response_token, "remoteip": remote_ip},
            timeout=5,
        )
        response.raise_for_status()
    except httpx.HTTPError as error:
        raise HTTPException(503, "reCAPTCHA verification is temporarily unavailable") from error
    if not response.json().get("success"):
        raise HTTPException(422, "reCAPTCHA verification failed")

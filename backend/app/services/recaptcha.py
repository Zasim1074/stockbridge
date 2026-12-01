import logging

import httpx
from fastapi import HTTPException

from app.core.config import settings

VERIFY_URL = "https://www.google.com/recaptcha/api/siteverify"
logger = logging.getLogger(__name__)


def verify_recaptcha(response_token: str) -> None:
    try:
        response = httpx.post(
            VERIFY_URL,
            data={"secret": settings.recaptcha_secret, "response": response_token},
            timeout=5,
        )
        response.raise_for_status()
    except httpx.HTTPError as error:
        raise HTTPException(503, "reCAPTCHA verification is temporarily unavailable") from error
    verification = response.json()
    if not isinstance(verification, dict):
        logger.warning("Google reCAPTCHA returned an invalid verification response")
        raise HTTPException(503, "reCAPTCHA verification is temporarily unavailable")
    if not verification.get("success"):
        error_codes = verification.get("error-codes", [])
        error_codes = [code for code in error_codes if isinstance(code, str)] if isinstance(error_codes, list) else []
        logger.warning("Google reCAPTCHA verification rejected: %s", ", ".join(error_codes) or "unspecified")
        detail = "reCAPTCHA verification failed"
        if settings.environment != "production" and error_codes:
            detail = f"{detail}: {', '.join(error_codes)}"
        raise HTTPException(422, detail)

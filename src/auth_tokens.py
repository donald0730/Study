from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from typing import Optional

REMEMBER_DAYS = 30
_TOKEN_LIFETIME_SECONDS = REMEMBER_DAYS * 24 * 60 * 60


def create_remember_token(secret: str, now: Optional[int] = None) -> str:
    if not secret:
        raise ValueError("An app password is required to create a remember token.")

    expires_at = (int(time.time()) if now is None else now) + _TOKEN_LIFETIME_SECONDS
    payload = f"{expires_at}.{secrets.token_urlsafe(18)}"
    signature = hmac.new(
        secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return f"{payload}.{signature}"


def validate_remember_token(
    token: str, secret: str, now: Optional[int] = None
) -> bool:
    if not token or not secret:
        return False

    try:
        expires_text, nonce, signature = token.split(".", 2)
        expires_at = int(expires_text)
    except (AttributeError, ValueError):
        return False

    current_time = int(time.time()) if now is None else now
    payload = f"{expires_text}.{nonce}"
    expected_signature = hmac.new(
        secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256
    ).hexdigest()

    return (
        expires_at > current_time
        and expires_at <= current_time + _TOKEN_LIFETIME_SECONDS
        and hmac.compare_digest(signature, expected_signature)
    )

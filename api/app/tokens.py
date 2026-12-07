"""Encrypted 'unlock token' so the server never stores resumes.

After a roast, the redacted resume + contact mapping are encrypted with a server-only key
and handed to the browser. To unlock the rewrite, the browser sends the token back with
the payment ID. Tokens expire after TOKEN_TTL_HOURS.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os

from cryptography.fernet import Fernet, InvalidToken


def _fernet() -> Fernet:
    secret = os.getenv("TOKEN_SECRET", "")
    if len(secret) < 32:
        raise RuntimeError("TOKEN_SECRET must be set (32+ random characters)")
    key = base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest())
    return Fernet(key)


def make_token(payload: dict) -> str:
    return _fernet().encrypt(json.dumps(payload).encode()).decode()


def read_token(token: str) -> dict:
    ttl = int(float(os.getenv("TOKEN_TTL_HOURS", "48")) * 3600)
    try:
        return json.loads(_fernet().decrypt(token.encode(), ttl=ttl))
    except InvalidToken:
        raise ValueError("This roast has expired. Please roast your resume again.")


def ref_for(token: str) -> str:
    """Short reference that ties a payment to one specific roast."""
    return hashlib.sha256(token.encode()).hexdigest()[:20]

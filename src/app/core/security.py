from __future__ import annotations

import base64
import hashlib
from datetime import timedelta

import jwt

from app.config import settings
from app.db.base import utcnow
from remote.crypto import CredentialCipher


def create_access_token(user_id: int) -> str:
    now = utcnow()
    payload = {
        "sub": str(user_id),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> int | None:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
        sub = payload.get("sub")
        return int(sub) if sub is not None else None
    except (jwt.PyJWTError, ValueError, TypeError):
        return None


def get_credential_cipher() -> CredentialCipher:
    """Return configured CredentialCipher, deriving a deterministic dev key if unset."""
    key = settings.credential_encryption_key.strip()
    if not key:
        digest = hashlib.sha256(f"sbs-dev-cipher:{settings.jwt_secret}".encode()).digest()
        key = base64.urlsafe_b64encode(digest).decode("ascii")
    return CredentialCipher(key)

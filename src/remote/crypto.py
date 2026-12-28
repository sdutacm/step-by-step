from __future__ import annotations

import json
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from pydantic import TypeAdapter

from remote.exceptions import ConfigurationError
from remote.models import Credentials

_CREDENTIALS_ADAPTER: TypeAdapter[Credentials] = TypeAdapter(Credentials)


def _dump_credentials_with_secrets(credentials: Credentials) -> str:
    """Serialize Credentials including SecretStr plaintext for encryption."""
    data: dict[str, Any] = credentials.model_dump(mode="json")
    for field_name in ("password", "raw_curl", "api_key", "api_secret"):
        val = getattr(credentials, field_name, None)
        if val is not None:
            data[field_name] = val.get_secret_value()
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


class CredentialCipher:
    """Symmetric Fernet encryption wrapper for persisted credentials."""

    def __init__(self, key: str | bytes) -> None:
        raw_key = key.encode("utf-8") if isinstance(key, str) else key
        try:
            self._fernet = Fernet(raw_key)
        except Exception as exc:
            raise ConfigurationError("Invalid Fernet encryption key", detail=str(exc)) from exc

    @staticmethod
    def generate_key() -> str:
        """Generate a new URL-safe base64-encoded 32-byte Fernet key."""
        return Fernet.generate_key().decode("ascii")

    def encrypt_credentials(self, credentials: Credentials) -> str:
        plaintext = _dump_credentials_with_secrets(credentials).encode("utf-8")
        return self._fernet.encrypt(plaintext).decode("ascii")

    def decrypt_credentials(self, token: str) -> Credentials:
        try:
            plaintext = self._fernet.decrypt(token.encode("ascii"))
        except InvalidToken as exc:
            raise ConfigurationError(
                "Failed to decrypt stored credentials (wrong key or corrupted token)"
            ) from exc
        return _CREDENTIALS_ADAPTER.validate_json(plaintext)

from __future__ import annotations

from pathlib import Path

import pytest

from remote.crypto import CredentialCipher
from remote.exceptions import ConfigurationError
from remote.models import (
    CodeforcesApiCredentials,
    PasswordCredentials,
    Platform,
    SessionKey,
    SessionState,
)
from remote.store import InMemorySessionStore, LocalSQLiteSessionStore


def test_credential_cipher_roundtrip() -> None:
    key = CredentialCipher.generate_key()
    cipher = CredentialCipher(key)

    pwd_creds = PasswordCredentials(username="alice", password="s3cr3t-password")
    token = cipher.encrypt_credentials(pwd_creds)
    assert "s3cr3t-password" not in token

    restored = cipher.decrypt_credentials(token)
    assert isinstance(restored, PasswordCredentials)
    assert restored.username == "alice"
    assert restored.password.get_secret_value() == "s3cr3t-password"

    cf_creds = CodeforcesApiCredentials(handle="bob", api_key="k123", api_secret="sec456")
    cf_token = cipher.encrypt_credentials(cf_creds)
    assert "sec456" not in cf_token
    restored_cf = cipher.decrypt_credentials(cf_token)
    assert isinstance(restored_cf, CodeforcesApiCredentials)
    assert restored_cf.api_key.get_secret_value() == "k123"
    assert restored_cf.api_secret.get_secret_value() == "sec456"


def test_credential_cipher_wrong_key_raises() -> None:
    c1 = CredentialCipher(CredentialCipher.generate_key())
    c2 = CredentialCipher(CredentialCipher.generate_key())
    token = c1.encrypt_credentials(PasswordCredentials(username="a", password="b"))

    with pytest.raises(ConfigurationError):
        c2.decrypt_credentials(token)

    with pytest.raises(ConfigurationError):
        CredentialCipher("not-a-valid-fernet-key")


@pytest.mark.asyncio
async def test_in_memory_session_store_crud() -> None:
    store = InMemorySessionStore()
    key = SessionKey(user_id="u1", platform=Platform.SDUT)
    assert await store.load(key) is None

    state = SessionState(
        key=key,
        auth_mode="password",
        handle="alice",
        cookies={"sid": "abc"},
    )
    await store.save(state)
    loaded = await store.load(key)
    assert loaded is not None
    assert loaded.handle == "alice"
    assert loaded.cookies == {"sid": "abc"}

    await store.delete(key)
    assert await store.load(key) is None


@pytest.mark.asyncio
async def test_sqlite_session_store_persistence_and_upsert(tmp_path: Path) -> None:
    db_file = tmp_path / "sessions.db"
    store = LocalSQLiteSessionStore(db_file)
    key = SessionKey(user_id="u1", platform=Platform.LIGHTOJ)

    assert await store.load(key) is None

    s1 = SessionState(key=key, auth_mode="cookie", cookies={"lightoj-session": "v1"})
    await store.save(s1)

    s2 = SessionState(
        key=key, auth_mode="cookie", cookies={"lightoj-session": "v2"}, handle="team01"
    )
    await store.save(s2)

    # Re-open with a fresh store instance to confirm disk persistence
    store2 = LocalSQLiteSessionStore(db_file)
    loaded = await store2.load(key)
    assert loaded is not None
    assert loaded.cookies == {"lightoj-session": "v2"}
    assert loaded.handle == "team01"

    await store2.delete(key)
    assert await store2.load(key) is None

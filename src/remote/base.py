from __future__ import annotations

import asyncio
import inspect
import logging
import time
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import ClassVar, Self, TypeVar

import httpx2

from remote.config import PlatformConfig
from remote.crypto import CredentialCipher
from remote.exceptions import (
    ConfigurationError,
    SessionExpiredError,
    SubmitError,
    UnsupportedOperationError,
)
from remote.http import AsyncHttpClient, parse_curl
from remote.models import (
    Capability,
    CookieCredentials,
    Credentials,
    LanguageOption,
    Platform,
    ProblemRef,
    ProblemStatement,
    SessionKey,
    SessionState,
    SubmissionReceipt,
    SubmissionRequest,
    SubmissionResult,
    utcnow,
)
from remote.store import CredentialProvider, SessionStore

T = TypeVar("T")

logger = logging.getLogger(__name__)


class BaseAdapter(ABC):
    """Abstract base class for all remote OJ platform adapters."""

    platform: ClassVar[Platform]
    capabilities: ClassVar[frozenset[Capability]]

    def __init__(
        self,
        *,
        store: SessionStore,
        config: PlatformConfig | None = None,
        cipher: CredentialCipher | None = None,
        credential_provider: CredentialProvider | None = None,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        self._store = store
        self._config = config or PlatformConfig()
        self._cipher = cipher
        self._credential_provider = credential_provider
        self._http = AsyncHttpClient(self.platform, self._config, transport=transport)
        self._relogin_locks: dict[SessionKey, asyncio.Lock] = {}

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    def _key(self, user_id: str) -> SessionKey:
        return SessionKey(user_id=user_id, platform=self.platform)

    def _get_lock(self, key: SessionKey) -> asyncio.Lock:
        lock = self._relogin_locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._relogin_locks[key] = lock
        return lock

    # ------------------------------------------------------------------
    # Public authentication & session lifecycle
    # ------------------------------------------------------------------

    async def login(
        self,
        user_id: str,
        credentials: Credentials,
        *,
        persist_credentials: bool = False,
    ) -> SessionState:
        if persist_credentials and self._cipher is None:
            raise ConfigurationError(
                "CredentialCipher is required when persist_credentials=True",
                platform=self.platform,
            )

        key = self._key(user_id)
        state = await self._do_login(key, credentials)
        if persist_credentials:
            assert self._cipher is not None
            state.encrypted_credentials = self._cipher.encrypt_credentials(credentials)
        state.updated_at = utcnow()
        await self._store.save(state)
        return state

    async def import_session(
        self,
        user_id: str,
        credentials: CookieCredentials,
    ) -> SessionState:
        if Capability.COOKIE_IMPORT not in self.capabilities:
            raise UnsupportedOperationError(
                "Cookie import is not supported on this platform",
                platform=self.platform,
            )

        cookies: dict[str, str] = {}
        headers: dict[str, str] = {}
        if credentials.raw_curl is not None:
            parsed_cookies, parsed_headers = parse_curl(credentials.raw_curl.get_secret_value())
            cookies.update(parsed_cookies)
            headers.update(parsed_headers)
        cookies.update(credentials.cookies)
        headers.update(credentials.headers)

        key = self._key(user_id)
        state = SessionState(
            key=key,
            auth_mode="cookie",
            cookies=cookies,
            headers=headers,
        )
        state = await self._validate_imported_session(state)
        state.updated_at = utcnow()
        await self._store.save(state)
        return state

    async def check_session(self, user_id: str) -> bool:
        key = self._key(user_id)
        state = await self._store.load(key)
        if state is None:
            return False
        valid = await self._do_check_session(state)
        if valid:
            state.updated_at = utcnow()
            await self._store.save(state)
        return valid

    # ------------------------------------------------------------------
    # Auto-relogin helper
    # ------------------------------------------------------------------

    async def _resolve_refresh_credentials(
        self,
        key: SessionKey,
        state: SessionState | None,
    ) -> tuple[Credentials | None, str | None]:
        """Return (credentials, existing_encrypted_token) if refresh is possible."""
        if state is not None and state.encrypted_credentials is not None:
            if self._cipher is None:
                raise ConfigurationError(
                    "Stored encrypted credentials require CredentialCipher to decrypt",
                    platform=self.platform,
                )
            creds = self._cipher.decrypt_credentials(state.encrypted_credentials)
            return creds, state.encrypted_credentials

        if self._credential_provider is not None:
            creds = await self._credential_provider.get_credentials(key)
            return creds, None

        return None, None

    async def _refresh_session(
        self,
        key: SessionKey,
        failed_state: SessionState | None,
    ) -> SessionState:
        lock = self._get_lock(key)
        async with lock:
            latest = await self._store.load(key)
            if (
                latest is not None
                and failed_state is not None
                and latest.updated_at > failed_state.updated_at
            ):
                return latest

            creds, existing_token = await self._resolve_refresh_credentials(
                key, latest or failed_state
            )
            if creds is None or isinstance(creds, CookieCredentials):
                raise SessionExpiredError(
                    "Session expired and no auto-refresh credentials are available",
                    platform=self.platform,
                )

            refreshed = await self._do_login(key, creds)
            if existing_token is not None:
                refreshed.encrypted_credentials = existing_token
            elif self._cipher is not None and latest is not None and latest.encrypted_credentials:
                refreshed.encrypted_credentials = latest.encrypted_credentials
            refreshed.updated_at = utcnow()
            await self._store.save(refreshed)
            return refreshed

    async def _run_with_session(
        self,
        user_id: str,
        operation: Callable[[SessionState], Awaitable[T]],
    ) -> T:
        key = self._key(user_id)
        state = await self._store.load(key)
        if state is None:
            state = await self._refresh_session(key, None)

        try:
            result = await operation(state)
        except SessionExpiredError:
            logger.warning(
                "[%s] session expired for user=%s, attempting re-login",
                self.platform.value,
                user_id,
            )
            refreshed = await self._refresh_session(key, state)
            result = await operation(refreshed)
            refreshed.updated_at = utcnow()
            await self._store.save(refreshed)
            logger.info("[%s] session refreshed for user=%s", self.platform.value, user_id)
            return result

        state.updated_at = utcnow()
        await self._store.save(state)
        return result

    # ------------------------------------------------------------------
    # Public submission, query, language, and polling APIs
    # ------------------------------------------------------------------

    async def submit(
        self,
        user_id: str,
        req: SubmissionRequest,
    ) -> SubmissionReceipt:
        if Capability.DIRECT_SUBMIT not in self.capabilities:
            raise UnsupportedOperationError(
                "Direct submission is not supported on this platform",
                platform=self.platform,
            )
        if req.problem.platform != self.platform:
            raise SubmitError(
                f"Problem platform {req.problem.platform.value!r} does not match adapter "
                f"{self.platform.value!r}",
                platform=self.platform,
            )
        return await self._run_with_session(user_id, lambda state: self._do_submit(state, req))

    async def get_submission(
        self,
        user_id: str,
        run_id: str,
        *,
        problem: ProblemRef | None = None,
    ) -> SubmissionResult:
        return await self._run_with_session(
            user_id,
            lambda state: self._do_get_submission(state, run_id, problem=problem),
        )

    async def list_submissions(
        self,
        user_id: str,
        *,
        problem: ProblemRef | None = None,
        since: datetime | None = None,
        limit: int = 20,
    ) -> list[SubmissionResult]:
        return await self._run_with_session(
            user_id,
            lambda state: self._do_list_submissions(
                state,
                problem=problem,
                since=since,
                limit=limit,
            ),
        )

    async def list_languages(
        self,
        user_id: str | None = None,
        *,
        problem: ProblemRef | None = None,
    ) -> list[LanguageOption]:
        if user_id is None:
            return await self._do_list_languages(None, problem=problem)
        return await self._run_with_session(
            user_id,
            lambda state: self._do_list_languages(state, problem=problem),
        )

    async def fetch_problem(
        self,
        problem: ProblemRef,
        *,
        user_id: str | None = None,
    ) -> ProblemStatement:
        if Capability.FETCH_PROBLEM not in self.capabilities:
            raise UnsupportedOperationError(
                "Fetching problem statement is not supported on this platform",
                platform=self.platform,
            )
        if problem.platform != self.platform:
            raise SubmitError(
                f"Problem platform {problem.platform.value!r} does not match adapter "
                f"{self.platform.value!r}",
                platform=self.platform,
            )
        if user_id is None:
            return await self._do_fetch_problem(None, problem)
        return await self._run_with_session(
            user_id,
            lambda state: self._do_fetch_problem(state, problem),
        )

    async def wait_for_verdict(
        self,
        user_id: str,
        run_id: str,
        *,
        problem: ProblemRef | None = None,
        initial_interval: float = 1.5,
        max_interval: float = 8.0,
        backoff_factor: float = 1.5,
        timeout: float = 120.0,
        on_update: Callable[[SubmissionResult], Awaitable[None] | None] | None = None,
    ) -> SubmissionResult:
        deadline = time.monotonic() + timeout
        interval = max(0.0, initial_interval)

        while True:
            result = await self.get_submission(user_id, run_id, problem=problem)
            if on_update is not None:
                maybe_coro = on_update(result)
                if inspect.isawaitable(maybe_coro):
                    await maybe_coro

            if result.verdict.is_final:
                return result

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(
                    f"[{self.platform.value}] Timed out waiting for verdict on run_id={run_id} "
                    f"(last verdict={result.verdict.value})"
                )

            await asyncio.sleep(min(interval, remaining))
            interval = min(interval * backoff_factor, max_interval)

    # ------------------------------------------------------------------
    # Subclass hooks
    # ------------------------------------------------------------------

    @abstractmethod
    async def _do_login(self, key: SessionKey, credentials: Credentials) -> SessionState: ...

    async def _validate_imported_session(self, state: SessionState) -> SessionState:
        valid = await self._do_check_session(state)
        if not valid:
            raise SessionExpiredError(
                "Imported cookie session is invalid or expired",
                platform=self.platform,
            )
        return state

    @abstractmethod
    async def _do_check_session(self, state: SessionState) -> bool: ...

    async def _do_submit(
        self,
        state: SessionState,
        req: SubmissionRequest,
    ) -> SubmissionReceipt:
        raise UnsupportedOperationError(
            "Direct submission is not implemented for this platform",
            platform=self.platform,
        )

    @abstractmethod
    async def _do_get_submission(
        self,
        state: SessionState,
        run_id: str,
        *,
        problem: ProblemRef | None = None,
    ) -> SubmissionResult: ...

    @abstractmethod
    async def _do_list_submissions(
        self,
        state: SessionState,
        *,
        problem: ProblemRef | None = None,
        since: datetime | None = None,
        limit: int = 20,
    ) -> list[SubmissionResult]: ...

    @abstractmethod
    async def _do_list_languages(
        self,
        state: SessionState | None,
        *,
        problem: ProblemRef | None = None,
    ) -> list[LanguageOption]: ...

    async def _do_fetch_problem(
        self,
        state: SessionState | None,
        problem: ProblemRef,
    ) -> ProblemStatement:
        raise UnsupportedOperationError(
            "Fetching problem statement is not implemented for this platform",
            platform=self.platform,
        )

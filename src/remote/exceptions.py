from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from remote.models import Platform


class RemoteError(Exception):
    """Base exception for all remote OJ SDK errors."""

    def __init__(
        self,
        message: str,
        *,
        platform: Platform | str | None = None,
        detail: str | None = None,
    ) -> None:
        self.platform = platform
        self.detail = detail
        prefix = f"[{platform}] " if platform is not None else ""
        full_msg = f"{prefix}{message}"
        if detail:
            full_msg = f"{full_msg}: {detail}"
        super().__init__(full_msg)


class ConfigurationError(RemoteError):
    """Invalid or incomplete SDK configuration (e.g., missing encryption key)."""


# ---------------------------------------------------------------------------
# Auth errors
# ---------------------------------------------------------------------------


class AuthError(RemoteError):
    """Base class for authentication and session errors."""


class InvalidCredentialsError(AuthError):
    """Username/password or API key/secret rejected by the target platform."""


class SessionExpiredError(AuthError):
    """Persisted session is no longer valid and cannot be refreshed automatically."""


class ChallengeRequiredError(AuthError):
    """Target platform presented a CAPTCHA, slider, or anti-bot challenge."""


# ---------------------------------------------------------------------------
# Submission errors
# ---------------------------------------------------------------------------


class SubmitError(RemoteError):
    """Base class for code submission errors."""


class UnsupportedOperationError(SubmitError):
    """Operation not supported by this platform (e.g., submit on TRACK_ONLY)."""


class SubmissionRejectedError(SubmitError):
    """Submission rejected by the OJ (duplicate code, too frequent, invalid length, etc.)."""


class ProblemNotFoundError(SubmitError):
    """Requested problem does not exist or is inaccessible."""


class InvalidLanguageError(SubmitError):
    """Language ID is not supported for this platform or problem."""


# ---------------------------------------------------------------------------
# Transport & parsing errors
# ---------------------------------------------------------------------------


class TransportError(RemoteError):
    """Base class for network, HTTP, and response parsing errors."""


class NetworkError(TransportError):
    """Connection failure, DNS error, timeout, or proxy error."""


class RateLimitedError(TransportError):
    """Target platform rate-limited the request (HTTP 429 or explicit throttle)."""

    def __init__(
        self,
        message: str = "Rate limited by upstream platform",
        *,
        platform: Platform | str | None = None,
        detail: str | None = None,
        retry_after: float | None = None,
    ) -> None:
        self.retry_after = retry_after
        super().__init__(message, platform=platform, detail=detail)


class UpstreamServerError(TransportError):
    """Target platform returned HTTP 5xx or is under maintenance."""

    def __init__(
        self,
        message: str = "Upstream server error",
        *,
        platform: Platform | str | None = None,
        detail: str | None = None,
        status_code: int | None = None,
    ) -> None:
        self.status_code = status_code
        super().__init__(message, platform=platform, detail=detail)


class ParseError(TransportError):
    """Failed to parse HTML/JSON response from the target platform."""

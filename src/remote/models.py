from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, SecretStr


def utcnow() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------------------
# Core enums
# ---------------------------------------------------------------------------


class Platform(StrEnum):
    SDUT = "sdut"
    HDU = "hdu"
    OPENJUDGE = "openjudge"
    LIGHTOJ = "lightoj"
    CODEFORCES = "codeforces"


class Capability(StrEnum):
    PASSWORD_LOGIN = "password_login"
    COOKIE_IMPORT = "cookie_import"
    DIRECT_SUBMIT = "direct_submit"
    TRACK_ONLY = "track_only"
    FETCH_PROBLEM = "fetch_problem"


class Verdict(StrEnum):
    PENDING = "PENDING"
    JUDGING = "JUDGING"
    AC = "AC"
    WA = "WA"
    TLE = "TLE"
    MLE = "MLE"
    RE = "RE"
    CE = "CE"
    PE = "PE"
    OLE = "OLE"
    PA = "PA"
    SYSTEM_ERROR = "SYSTEM_ERROR"
    UNKNOWN = "UNKNOWN"

    @property
    def is_final(self) -> bool:
        return self not in (Verdict.PENDING, Verdict.JUDGING)


# ---------------------------------------------------------------------------
# Native problem references
# ---------------------------------------------------------------------------


class SDUTProblemRef(BaseModel):
    platform: Literal[Platform.SDUT] = Platform.SDUT
    problem_id: int


class HDUProblemRef(BaseModel):
    platform: Literal[Platform.HDU] = Platform.HDU
    pid: int


class OpenJudgeProblemRef(BaseModel):
    platform: Literal[Platform.OPENJUDGE] = Platform.OPENJUDGE
    group: str = "practice"
    problem_id: str


class LightOJProblemRef(BaseModel):
    platform: Literal[Platform.LIGHTOJ] = Platform.LIGHTOJ
    slug: str


class CodeforcesProblemRef(BaseModel):
    platform: Literal[Platform.CODEFORCES] = Platform.CODEFORCES
    contest_id: int
    index: str


ProblemRef = Annotated[
    SDUTProblemRef
    | HDUProblemRef
    | OpenJudgeProblemRef
    | LightOJProblemRef
    | CodeforcesProblemRef,
    Field(discriminator="platform"),
]


# ---------------------------------------------------------------------------
# Credentials & session state
# ---------------------------------------------------------------------------


class PasswordCredentials(BaseModel):
    kind: Literal["password"] = "password"
    username: str
    password: SecretStr


class CookieCredentials(BaseModel):
    kind: Literal["cookie"] = "cookie"
    cookies: dict[str, str] = Field(default_factory=dict)
    headers: dict[str, str] = Field(default_factory=dict)
    raw_curl: SecretStr | None = None


class CodeforcesApiCredentials(BaseModel):
    """Codeforces requires handle + api_key + api_secret for all API requests."""

    kind: Literal["cf_api"] = "cf_api"
    handle: str
    api_key: SecretStr
    api_secret: SecretStr


Credentials = Annotated[
    PasswordCredentials | CookieCredentials | CodeforcesApiCredentials,
    Field(discriminator="kind"),
]


class SessionKey(BaseModel, frozen=True):
    user_id: str
    platform: Platform


class SessionState(BaseModel):
    """Serializable persisted login state snapshot."""

    key: SessionKey
    auth_mode: Literal["password", "cookie", "cf_api"]
    handle: str | None = None
    cookies: dict[str, str] = Field(default_factory=dict)
    headers: dict[str, str] = Field(default_factory=dict)
    extra: dict[str, Any] = Field(default_factory=dict)
    encrypted_credentials: str | None = None
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
    expires_at: datetime | None = None


# ---------------------------------------------------------------------------
# Submission, verdict, and language models
# ---------------------------------------------------------------------------


class LanguageOption(BaseModel):
    id: str
    name: str
    compiler: str | None = None


class SubmissionRequest(BaseModel):
    problem: ProblemRef
    language_id: str
    code: str


class SubmissionReceipt(BaseModel):
    platform: Platform
    run_id: str
    problem: ProblemRef
    submitted_at: datetime = Field(default_factory=utcnow)
    url: str | None = None


class SampleCase(BaseModel):
    input: str = ""
    output: str = ""


class ProblemStatement(BaseModel):
    platform: Platform
    problem: ProblemRef
    title: str
    time_limit_ms: int | None = None
    memory_limit_kb: int | None = None
    description_html: str = ""
    input_html: str = ""
    output_html: str = ""
    samples: list[SampleCase] = Field(default_factory=list)
    hint_html: str = ""
    source_url: str
    fetched_at: datetime = Field(default_factory=utcnow)


class SubmissionResult(BaseModel):
    platform: Platform
    run_id: str
    problem: ProblemRef | None = None
    handle: str | None = None
    verdict: Verdict
    raw_verdict: str
    time_ms: int | None = None
    memory_kb: int | None = None
    score: float | None = None
    language: str | None = None
    compile_info: str | None = None
    submitted_at: datetime | None = None
    url: str | None = None
    raw_payload: dict[str, Any] | None = None

from __future__ import annotations

import pytest
from pydantic import TypeAdapter, ValidationError

from remote.models import (
    CodeforcesApiCredentials,
    CodeforcesProblemRef,
    CookieCredentials,
    Credentials,
    HDUProblemRef,
    LightOJProblemRef,
    OpenJudgeProblemRef,
    PasswordCredentials,
    Platform,
    ProblemRef,
    SDUTProblemRef,
    Verdict,
)


def test_verdict_is_final() -> None:
    assert not Verdict.PENDING.is_final
    assert not Verdict.JUDGING.is_final
    for v in (
        Verdict.AC,
        Verdict.WA,
        Verdict.TLE,
        Verdict.MLE,
        Verdict.RE,
        Verdict.CE,
        Verdict.PE,
        Verdict.OLE,
        Verdict.PA,
        Verdict.SYSTEM_ERROR,
        Verdict.UNKNOWN,
    ):
        assert v.is_final


@pytest.mark.parametrize(
    ("payload", "expected_cls"),
    [
        ({"platform": "sdut", "problem_id": 1000}, SDUTProblemRef),
        ({"platform": "hdu", "pid": 2089}, HDUProblemRef),
        ({"platform": "openjudge", "problem_id": "1000"}, OpenJudgeProblemRef),
        ({"platform": "lightoj", "slug": "greetings-from-lightoj"}, LightOJProblemRef),
        ({"platform": "codeforces", "contest_id": 101242, "index": "E"}, CodeforcesProblemRef),
    ],
)
def test_problem_ref_discriminated_union(payload: dict, expected_cls: type) -> None:
    adapter = TypeAdapter(ProblemRef)
    parsed = adapter.validate_python(payload)
    assert isinstance(parsed, expected_cls)
    assert parsed.platform == Platform(payload["platform"])


def test_codeforces_credentials_require_key_and_secret() -> None:
    with pytest.raises(ValidationError):
        CodeforcesApiCredentials(handle="tourist")  # type: ignore[call-arg]

    creds = CodeforcesApiCredentials(
        handle="tourist",
        api_key="my_key",
        api_secret="my_secret",
    )
    assert "my_key" not in repr(creds)
    assert "my_secret" not in repr(creds)
    assert creds.api_key.get_secret_value() == "my_key"
    assert creds.api_secret.get_secret_value() == "my_secret"


def test_credentials_union_and_secret_redaction() -> None:
    adapter = TypeAdapter(Credentials)
    pwd = adapter.validate_python({"kind": "password", "username": "u1", "password": "secret"})
    assert isinstance(pwd, PasswordCredentials)
    assert "secret" not in repr(pwd)

    ck = adapter.validate_python({"kind": "cookie", "raw_curl": "curl -b 'a=1'"})
    assert isinstance(ck, CookieCredentials)
    assert "a=1" not in repr(ck)

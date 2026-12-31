"""Local issuer checks, independent of Postgres or external identity services."""

import secrets
import time

import jwt
import pytest
from pydantic import SecretStr

from pilot.api.identity import Identity, verify_identity
from pilot.application.errors import Problem
from pilot.config import Settings


def claims() -> dict[str, object]:
    now = int(time.time())
    return dict(
        iss="opportunity-pilot",
        aud="pilot-api",
        tenant_id="t_demo",
        sub="sales_1",
        iat=now - 5,
        exp=now + 120,
    )


def test_identity_has_no_role_or_owner_authority() -> None:
    key = secrets.token_hex(32)
    token = jwt.encode(
        claims() | {"role": "finance", "owner_id": "sales_2"}, key, algorithm="HS256"
    )
    assert verify_identity(token, Settings(jwt_secret=SecretStr(key))) == Identity(
        "t_demo", "sales_1"
    )


@pytest.mark.parametrize(
    "change",
    [
        {"aud": "other-api"},
        {"iss": "other-issuer"},
        {"exp": 1},
        {"tenant_id": None},
        {"sub": ""},
        {"iat": None},
    ],
)
def test_reject_invalid_claims(change: dict[str, object]) -> None:
    key = secrets.token_hex(32)
    token = jwt.encode(claims() | change, key, algorithm="HS256")
    with pytest.raises(Problem) as error:
        verify_identity(token, Settings(jwt_secret=SecretStr(key)))
    assert error.value.status == 401


def test_unconfigured_identity_provider_fails_closed() -> None:
    with pytest.raises(Problem) as error:
        verify_identity("unconfigured", Settings(jwt_secret=None))
    assert error.value.status == 503

"""Validate the local issuer. All authorization decisions use live membership data."""

from dataclasses import dataclass
from typing import Annotated

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from pilot.application.errors import Problem, unavailable
from pilot.config import Settings

ISSUER = "opportunity-pilot"
AUDIENCE = "pilot-api"
bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Identity:
    tenant_id: str
    user_id: str


def unauthorized() -> Problem:
    return Problem(401, "unauthorized", "请使用有效的登录身份。")


def verify_identity(token: str, settings: Settings) -> Identity:
    secret = settings.jwt_secret
    if secret is None or len(secret.get_secret_value().strip().encode()) < 32:
        raise unavailable()
    try:
        claims = jwt.decode(
            token,
            secret.get_secret_value(),
            algorithms=["HS256"],
            audience=AUDIENCE,
            issuer=ISSUER,
            options={"require": ["iss", "aud", "iat", "exp", "tenant_id", "sub"]},
        )
    except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError):
        raise unauthorized() from None
    for key in ("tenant_id", "sub"):
        value = claims[key]
        if (
            not isinstance(value, str)
            or not 1 <= len(value) <= 128
            or not value.isprintable()
            or not value.strip()
        ):
            raise unauthorized()
    return Identity(claims["tenant_id"], claims["sub"])


def current_identity(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Identity:
    if credentials is None:
        raise unauthorized()
    return verify_identity(credentials.credentials, request.app.state.settings)

"""Web authentication, CSRF double-submit and transaction helpers for /web routes."""

import hmac
import re
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from fastapi import Request
from sqlalchemy import Connection, Engine

from pilot.api.identity import Identity, unauthorized, verify_identity
from pilot.application import opportunities as opportunity_service
from pilot.application.context import Member
from pilot.application.errors import unavailable
from pilot.config import Settings

ACCESS_COOKIE = "pilot_access_token"
CSRF_COOKIE = "pilot_csrf"
_CSRF_PATTERN = re.compile(r"^[!-~]{1,256}$")
_IDEMPOTENCY_PATTERN = re.compile(r"^[!-~]{1,128}$")


@dataclass(frozen=True)
class AuthResult:
    identity: Identity
    used_bearer: bool


def extract_token(request: Request) -> tuple[str | None, bool]:
    """Prefer Authorization: Bearer, then the pilot_access_token cookie."""
    header = request.headers.get("authorization")
    if header is not None and header.strip():
        scheme, separator, value = header.strip().partition(" ")
        if scheme.lower() == "bearer" and separator:
            return (value.strip() or None), True
        return None, False
    cookie_token = request.cookies.get(ACCESS_COOKIE)
    return (cookie_token or None), False


def authenticate_request(request: Request) -> AuthResult:
    token, used_bearer = extract_token(request)
    if token is None:
        raise unauthorized()
    settings: Settings = request.app.state.settings
    return AuthResult(verify_identity(token, settings), used_bearer)


@contextmanager
def web_transaction(request: Request, identity: Identity) -> Iterator[tuple[Connection, Member]]:
    """Open one transaction and resolve the live membership inside it."""
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise unavailable()
    with engine.begin() as conn:
        yield conn, opportunity_service.member(conn, identity.tenant_id, identity.user_id)


def valid_csrf_token(value: str | None) -> str | None:
    if value is not None and _CSRF_PATTERN.fullmatch(value):
        return value
    return None


def resolve_csrf(request: Request) -> tuple[str, bool]:
    """Return the double-submit token and whether a new cookie must be set."""
    existing = valid_csrf_token(request.cookies.get(CSRF_COOKIE))
    if existing is not None:
        return existing, False
    return secrets.token_urlsafe(32), True


def csrf_matches(request: Request, form_token: str | None) -> bool:
    cookie_token = valid_csrf_token(request.cookies.get(CSRF_COOKIE))
    candidate = valid_csrf_token(form_token)
    if cookie_token is None or candidate is None:
        return False
    return hmac.compare_digest(candidate.encode("utf-8"), cookie_token.encode("utf-8"))


def validate_idempotency_key(value: str | None) -> str | None:
    if value is not None and _IDEMPOTENCY_PATTERN.fullmatch(value):
        return value
    return None

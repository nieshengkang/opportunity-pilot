"""Trusted actor context resolved from live membership data."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Member:
    tenant_id: str
    user_id: str
    role: str

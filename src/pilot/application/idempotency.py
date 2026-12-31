"""Tenant- and actor-scoped idempotency records shared by P2 write use cases."""

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Connection, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from pilot.adapters.tables import idempotency_records
from pilot.application.context import Member
from pilot.application.errors import idempotency_conflict, unavailable


@dataclass(frozen=True)
class CachedResponse:
    status_code: int
    body: dict[str, Any]


def request_hash(body: Mapping[str, Any]) -> str:
    encoded = json.dumps(dict(body), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _scope(actor: Member, operation: str, route: str, resource_id: str, key: str) -> dict[str, str]:
    return {
        "tenant_id": actor.tenant_id,
        "actor_id": actor.user_id,
        "operation": operation,
        "route": route,
        "resource_id": resource_id,
        "key": key,
    }


def reserve(
    conn: Connection,
    actor: Member,
    *,
    operation: str,
    route: str,
    resource_id: str,
    key: str,
    digest: str,
) -> CachedResponse | None:
    """Claim the scope or return the previously stored successful response."""
    scope = _scope(actor, operation, route, resource_id, key)
    inserted = conn.scalar(
        pg_insert(idempotency_records)
        .values(**scope, request_hash=digest)
        .on_conflict_do_nothing()
        .returning(idempotency_records.c.key)
    )
    if inserted is not None:
        return None
    replay = conn.execute(select(idempotency_records).filter_by(**scope)).mappings().one()
    if replay["request_hash"] != digest:
        raise idempotency_conflict()
    cached = replay["response_json"]
    status_code = replay["status_code"]
    if not isinstance(cached, dict) or status_code is None:
        raise unavailable()
    return CachedResponse(status_code=int(status_code), body=dict(cached))


def store(
    conn: Connection,
    actor: Member,
    *,
    operation: str,
    route: str,
    resource_id: str,
    key: str,
    status_code: int,
    body: Mapping[str, Any],
) -> None:
    scope = _scope(actor, operation, route, resource_id, key)
    conn.execute(
        update(idempotency_records)
        .filter_by(**scope)
        .values(status_code=status_code, response_json=dict(body))
    )

"""Tenant-scoped reads and atomic, retry-safe registration of an opportunity."""

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from uuid import uuid4

from sqlalchemy import Connection, and_, false, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.sql.elements import ColumnElement

from pilot.adapters.tables import (
    accounts,
    audit_events,
    idempotency_records,
    memberships,
    opportunities,
    review_tasks,
)
from pilot.application.errors import Problem, forbidden, not_found, unavailable


@dataclass(frozen=True)
class Member:
    tenant_id: str
    user_id: str
    role: str


def member(conn: Connection, tenant_id: str, user_id: str) -> Member:
    m = memberships.c
    role = conn.scalar(
        select(m.role)
        .where(m.tenant_id == tenant_id, m.user_id == user_id, m.active.is_(True))
        .with_for_update(read=True)
    )
    if not role:
        raise forbidden()
    return Member(tenant_id, user_id, role)


def visible(actor: Member) -> ColumnElement[bool]:
    o, t = opportunities.c, review_tasks.c
    if actor.role == "sales":
        return and_(o.tenant_id == actor.tenant_id, o.owner_id == actor.user_id)
    if actor.role in {"technical", "finance"}:
        granted = (
            select(t.id)
            .where(
                t.tenant_id == o.tenant_id,
                t.opportunity_id == o.id,
                t.assignee_id == actor.user_id,
                t.status == "PENDING",
            )
            .exists()
        )
        return and_(o.tenant_id == actor.tenant_id, granted)
    return false()


def projection(row: Any) -> dict[str, Any]:
    return {
        **row,
        "budget_incl_tax": format(row["budget_incl_tax"], ".2f"),
        "created_at": row["created_at"].isoformat(),
    }


def fetch_one(conn: Connection, actor: Member, resource: str) -> dict[str, Any]:
    query = select(opportunities).where(visible(actor), opportunities.c.id == resource)
    row = conn.execute(query).mappings().first()
    if row is None:
        raise not_found()
    return projection(row)


def list_visible(conn: Connection, actor: Member, limit: int, offset: int) -> list[dict[str, Any]]:
    query = (
        select(opportunities)
        .where(visible(actor))
        .order_by(opportunities.c.created_at.desc(), opportunities.c.id)
        .limit(limit)
        .offset(offset)
    )
    return [projection(row) for row in conn.execute(query).mappings()]


def assigned_task(conn: Connection, actor: Member, task_id: str) -> dict[str, Any]:
    if actor.role not in {"technical", "finance"}:
        raise not_found()
    t = review_tasks.c
    row = (
        conn.execute(
            select(review_tasks).where(
                t.tenant_id == actor.tenant_id,
                t.id == task_id,
                t.assignee_id == actor.user_id,
                t.status == "PENDING",
            )
        )
        .mappings()
        .first()
    )
    if row is None:
        raise not_found()
    return dict(row)


def record_audit(conn: Connection, actor: Member, resource: str, trace_id: str) -> None:
    conn.execute(
        insert(audit_events).values(
            tenant_id=actor.tenant_id,
            actor_id=actor.user_id,
            action="opportunity.create",
            resource_id=resource,
            trace_id=trace_id,
        )
    )


def register(
    conn: Connection,
    actor: Member,
    key: str,
    trace_id: str,
    *,
    account_id: str,
    title: str,
    budget_incl_tax: Decimal,
    currency: str,
) -> dict[str, Any]:
    if actor.role != "sales":
        raise forbidden()
    a = accounts.c
    if (
        conn.scalar(
            select(a.id)
            .where(a.tenant_id == actor.tenant_id, a.id == account_id)
            .with_for_update(read=True)
        )
        is None
    ):
        raise not_found()

    body = dict(
        account_id=account_id,
        title=title,
        budget_incl_tax=format(budget_incl_tax, ".2f"),
        currency=currency,
    )
    digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    scope = dict(
        tenant_id=actor.tenant_id, actor_id=actor.user_id, operation="opportunity.create", key=key
    )
    # The unique constraint waits for a concurrent writer to commit or roll back.
    # READ COMMITTED then sees its completed response in the following SELECT.
    inserted = conn.scalar(
        pg_insert(idempotency_records)
        .values(**scope, request_hash=digest)
        .on_conflict_do_nothing()
        .returning(idempotency_records.c.key)
    )
    if inserted is None:
        replay = conn.execute(select(idempotency_records).filter_by(**scope)).mappings().one()
        if replay["request_hash"] != digest:
            raise Problem(409, "idempotency_conflict", "该请求编号已用于其他内容。")
        cached = replay["response_json"]
        if not isinstance(cached, dict) or replay["status_code"] != 201:
            raise unavailable()
        fetch_one(conn, actor, cached["id"])
        return cached

    resource = str(uuid4())
    conn.execute(
        insert(opportunities).values(
            tenant_id=actor.tenant_id, id=resource, owner_id=actor.user_id, **body
        )
    )
    result = fetch_one(conn, actor, resource)
    record_audit(conn, actor, resource, trace_id)
    conn.execute(
        update(idempotency_records).filter_by(**scope).values(status_code=201, response_json=result)
    )
    return result

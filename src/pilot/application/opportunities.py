"""Tenant-scoped reads and atomic, retry-safe registration of an opportunity."""

import hashlib
import json
from collections.abc import Mapping
from decimal import Decimal
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import Connection, and_, false, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.sql.elements import ColumnElement

from pilot.adapters.tables import (
    accounts,
    idempotency_records,
    memberships,
    opportunities,
    opportunity_messages,
    quotes,
    requirements,
    review_tasks,
)
from pilot.application import audit
from pilot.application.context import Member
from pilot.application.errors import (
    forbidden,
    idempotency_conflict,
    invalid_request,
    not_found,
    unavailable,
)
from pilot.application.serialization import iso_z
from pilot.application.validation import parse_model

__all__ = [
    "CreateOpportunity",
    "Member",
    "account_if_visible",
    "assigned_task",
    "create_opportunity",
    "fetch_one",
    "latest_message",
    "latest_quote_summary",
    "list_for_account",
    "list_visible",
    "member",
    "opportunity_messages_for_owner",
    "record_audit",
    "register",
    "require_owned_opportunity",
    "require_sales_owner",
    "visible",
]


class CreateOpportunity(BaseModel):
    """E01 request shape shared by the API and the Jinja form use case."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    account_id: str = Field(min_length=1, max_length=128, pattern=r"^[^\x00-\x1f]+$")
    title: str = Field(min_length=1, max_length=200, pattern=r"^[^\x00-\x1f]+$")
    budget_incl_tax: str = Field(pattern=r"^(0|[1-9][0-9]{0,15})(\.[0-9]{1,2})?$")
    currency: Literal["CNY"]
    raw_request: str | None = Field(default=None, min_length=1, max_length=4000)
    message_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_.:-]{1,128}$")

    @field_validator("raw_request")
    @classmethod
    def _reject_nul(cls, value: str | None) -> str | None:
        if value is not None and "\x00" in value:
            raise ValueError("raw_request contains NUL")
        return value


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


def _summary_query() -> Any:
    r, m = requirements.c, opportunity_messages.c
    latest_rev = (
        select(func.coalesce(func.max(r.rev), 0))
        .where(r.tenant_id == opportunities.c.tenant_id, r.opportunity_id == opportunities.c.id)
        .scalar_subquery()
        .label("revision")
    )
    first_message = (
        select(m.id)
        .where(m.tenant_id == opportunities.c.tenant_id, m.opportunity_id == opportunities.c.id)
        .order_by(m.created_at.asc(), m.id.asc())
        .limit(1)
        .scalar_subquery()
        .label("message_id")
    )
    return select(opportunities, latest_rev, first_message)


def _summary(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "tenant_id": row["tenant_id"],
        "account_id": row["account_id"],
        "owner_id": row["owner_id"],
        "title": row["title"],
        "budget_incl_tax": format(row["budget_incl_tax"], ".2f"),
        "currency": row["currency"],
        "status": row["status"],
        "row_version": row["row_version"],
        "revision": int(row["revision"]),
        "message_id": row["message_id"],
        "created_at": iso_z(row["created_at"]),
    }


def _created(conn: Connection, tenant_id: str, resource: str) -> dict[str, Any]:
    row = (
        conn.execute(
            _summary_query().where(
                opportunities.c.tenant_id == tenant_id, opportunities.c.id == resource
            )
        )
        .mappings()
        .first()
    )
    if row is None:
        raise not_found()
    data = _summary(row)
    data["updated_at"] = iso_z(row["updated_at"])
    return data


def fetch_one(conn: Connection, actor: Member, resource: str) -> dict[str, Any]:
    row = (
        conn.execute(_summary_query().where(visible(actor), opportunities.c.id == resource))
        .mappings()
        .first()
    )
    if row is None:
        raise not_found()
    data = _summary(row)
    data["updated_at"] = iso_z(row["updated_at"])
    is_owner = actor.role == "sales" and row["owner_id"] == actor.user_id
    raw_request = None
    if is_owner and row["message_id"] is not None:
        raw_request = conn.scalar(
            select(opportunity_messages.c.body).where(
                opportunity_messages.c.tenant_id == row["tenant_id"],
                opportunity_messages.c.id == row["message_id"],
            )
        )
    data["raw_request"] = raw_request
    latest = (
        conn.execute(
            select(quotes.c.id, quotes.c.rev, quotes.c.status)
            .where(
                quotes.c.tenant_id == row["tenant_id"],
                quotes.c.opportunity_id == row["id"],
            )
            .order_by(quotes.c.rev.desc())
            .limit(1)
        )
        .mappings()
        .first()
    )
    data["latest_quote_id"] = latest["id"] if latest else None
    data["latest_quote_rev"] = latest["rev"] if latest else None
    data["quote_status"] = latest["status"] if latest else None
    data["latest_quote_summary"] = latest_quote_summary(conn, actor, resource) if is_owner else None
    return data


def list_visible(
    conn: Connection, actor: Member, limit: int, offset: int, account_id: str | None = None
) -> list[dict[str, Any]]:
    query = _summary_query().where(visible(actor))
    if account_id is not None:
        query = query.where(opportunities.c.account_id == account_id)
    query = (
        query.order_by(opportunities.c.created_at.desc(), opportunities.c.id)
        .limit(limit)
        .offset(offset)
    )
    return [_summary(row) for row in conn.execute(query).mappings()]


def list_for_account(
    conn: Connection, actor: Member, account_id: str, limit: int, offset: int
) -> dict[str, Any]:
    """Customer history page query: visible scope AND account filter (no existence leak)."""
    return {
        "items": list_visible(conn, actor, limit, offset, account_id=account_id),
        "limit": limit,
        "offset": offset,
    }


def account_if_visible(conn: Connection, actor: Member, account_id: str) -> dict[str, str] | None:
    """Return the account row only inside the caller's own tenant for sales members."""
    if actor.role != "sales":
        return None
    a = accounts.c
    row = (
        conn.execute(select(a.id, a.name).where(a.tenant_id == actor.tenant_id, a.id == account_id))
        .mappings()
        .first()
    )
    if row is None:
        return None
    return {"id": row["id"], "name": row["name"]}


def require_owned_opportunity(conn: Connection, actor: Member, opportunity_id: str) -> Any:
    """Sales owner only; every other role or owner gets the same hidden 404."""
    if actor.role != "sales":
        raise not_found()
    o = opportunities.c
    row = (
        conn.execute(
            select(opportunities).where(
                o.tenant_id == actor.tenant_id,
                o.id == opportunity_id,
                o.owner_id == actor.user_id,
            )
        )
        .mappings()
        .first()
    )
    if row is None:
        raise not_found()
    return row


def require_sales_owner(
    conn: Connection, actor: Member, opportunity_id: str, *, lock: bool = False
) -> Any:
    """R1 sales-owner gate for P2 write endpoints: non-sales 403, invisible 404."""
    if actor.role != "sales":
        raise forbidden()
    o = opportunities.c
    query = select(opportunities).where(
        o.tenant_id == actor.tenant_id,
        o.id == opportunity_id,
        o.owner_id == actor.user_id,
    )
    if lock:
        query = query.with_for_update()
    row = conn.execute(query).mappings().first()
    if row is None:
        raise not_found()
    return row


def opportunity_messages_for_owner(
    conn: Connection, actor: Member, opportunity_id: str
) -> list[dict[str, Any]]:
    """Read-only customer messages for the sales owner's requirement page (W06)."""
    require_owned_opportunity(conn, actor, opportunity_id)
    m = opportunity_messages.c
    rows = conn.execute(
        select(m.id, m.body, m.created_at)
        .where(m.tenant_id == actor.tenant_id, m.opportunity_id == opportunity_id)
        .order_by(m.created_at.asc(), m.id.asc())
    ).mappings()
    return [
        {"message_id": row["id"], "body": row["body"], "created_at": iso_z(row["created_at"])}
        for row in rows
    ]


def latest_message(conn: Connection, actor: Member, opportunity_id: str) -> dict[str, Any] | None:
    messages = opportunity_messages_for_owner(conn, actor, opportunity_id)
    return messages[-1] if messages else None


def latest_quote_summary(
    conn: Connection, actor: Member, opportunity_id: str
) -> dict[str, Any] | None:
    """Sales-owner read for the detail page (W04); hidden for every other caller."""
    if actor.role != "sales":
        return None
    owned = conn.scalar(
        select(opportunities.c.id).where(
            opportunities.c.tenant_id == actor.tenant_id,
            opportunities.c.id == opportunity_id,
            opportunities.c.owner_id == actor.user_id,
        )
    )
    if owned is None:
        return None
    q = quotes.c
    row = (
        conn.execute(
            select(quotes)
            .where(q.tenant_id == actor.tenant_id, q.opportunity_id == opportunity_id)
            .order_by(q.rev.desc())
            .limit(1)
        )
        .mappings()
        .first()
    )
    if row is None:
        return None
    return {
        "quote_id": row["id"],
        "revision": row["rev"],
        "status": row["status"],
        "gross_total": format(row["gross_total"], ".2f"),
        "discount_rate": format(row["discount_rate"], ".6f"),
        "can_submit": row["can_submit"],
        "valid_until": iso_z(row["valid_until"]),
    }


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
    """P1 audit entry kept patchable at this module path; delegates to the single writer."""
    audit.record_audit(conn, actor, "opportunity.create", resource, trace_id, {})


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
    raw_request: str | None = None,
    message_id: str | None = None,
) -> dict[str, Any]:
    if actor.role != "sales":
        raise forbidden()
    if message_id is not None and raw_request is None:
        raise invalid_request(("message_id",))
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

    fields: dict[str, Any] = dict(
        account_id=account_id,
        title=title,
        budget_incl_tax=format(budget_incl_tax, ".2f"),
        currency=currency,
    )
    body: dict[str, Any] = dict(fields)
    if raw_request is not None:
        body["raw_request"] = raw_request
    if message_id is not None:
        body["message_id"] = message_id
    digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    scope = dict(
        tenant_id=actor.tenant_id,
        actor_id=actor.user_id,
        operation="opportunity.create",
        route="/v1/opportunities",
        resource_id="-",
        key=key,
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
            raise idempotency_conflict()
        cached = replay["response_json"]
        if not isinstance(cached, dict) or replay["status_code"] != 201:
            raise unavailable()
        fetch_one(conn, actor, cached["id"])
        return cached

    resource = str(uuid4())
    conn.execute(
        insert(opportunities).values(
            tenant_id=actor.tenant_id, id=resource, owner_id=actor.user_id, **fields
        )
    )
    if raw_request is not None:
        chosen_message = message_id if message_id is not None else f"m-{uuid4().hex}"
        exists = conn.scalar(
            select(opportunity_messages.c.id).where(
                opportunity_messages.c.tenant_id == actor.tenant_id,
                opportunity_messages.c.id == chosen_message,
            )
        )
        if exists is not None:
            raise invalid_request(("message_id",))
        conn.execute(
            insert(opportunity_messages).values(
                tenant_id=actor.tenant_id,
                id=chosen_message,
                opportunity_id=resource,
                body=raw_request,
                created_by=actor.user_id,
            )
        )
    result = _created(conn, actor.tenant_id, resource)
    record_audit(conn, actor, resource, trace_id)
    conn.execute(
        update(idempotency_records).filter_by(**scope).values(status_code=201, response_json=result)
    )
    return result


def create_opportunity(
    conn: Connection,
    actor: Member,
    key: str,
    trace_id: str,
    *,
    payload: Mapping[str, Any] | CreateOpportunity,
) -> dict[str, Any]:
    """Validated E01 entry point for the web form (same rules as the JSON API)."""
    data = parse_model(CreateOpportunity, payload)
    return register(
        conn,
        actor,
        key,
        trace_id,
        account_id=data.account_id,
        title=data.title,
        budget_incl_tax=Decimal(data.budget_incl_tax),
        currency=data.currency,
        raw_request=data.raw_request,
        message_id=data.message_id,
    )

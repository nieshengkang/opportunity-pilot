"""E02/E03 requirement drafts, confirmation and C03 missing-field detection."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal
from uuid import uuid4

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    field_validator,
)
from sqlalchemy import Connection, func, insert, select, update

from pilot.adapters.tables import opportunities, opportunity_messages, requirements
from pilot.application import audit, idempotency
from pilot.application.context import Member
from pilot.application.errors import (
    discount_out_of_range,
    invalid_request,
    not_found,
    site_total_mismatch,
    version_mismatch,
)
from pilot.application.opportunities import require_owned_opportunity
from pilot.application.serialization import iso_z
from pilot.application.validation import parse_model

FIELD_ORDER = (
    "site_readers",
    "readers_total",
    "budget_incl_tax",
    "currency",
    "needs_platform",
    "needs_install",
    "discount_requested",
)
REQUIRED_FIELDS = (
    "site_readers",
    "budget_incl_tax",
    "currency",
    "needs_platform",
    "needs_install",
    "discount_requested",
)
MAX_DISCOUNT = Decimal("0.10")
_IF_MATCH_PATTERN = re.compile(r'^"(0|[1-9][0-9]*)"$')
_DRAFT_ROUTE = "/v1/opportunities/{opportunity_id}/requirements/drafts"
_CONFIRM_ROUTE = "/v1/opportunities/{opportunity_id}/requirements"


class RequirementFields(BaseModel):
    """The fixed seven-key requirement payload; missing keys behave as null."""

    model_config = ConfigDict(extra="forbid")

    site_readers: list[StrictInt] | None = None
    readers_total: StrictInt | None = None
    budget_incl_tax: str | None = Field(
        default=None, pattern=r"^(0|[1-9][0-9]{0,15})(\.[0-9]{1,2})?$"
    )
    currency: Literal["CNY"] | None = None
    needs_platform: StrictBool | None = None
    needs_install: StrictBool | None = None
    discount_requested: str | None = Field(
        default=None, pattern=r"^(0|[1-9][0-9]{0,5})(\.[0-9]{1,6})?$"
    )

    @field_validator("site_readers")
    @classmethod
    def _check_site_readers(cls, value: list[int] | None) -> list[int] | None:
        if value is None:
            return None
        if not 1 <= len(value) <= 100:
            raise ValueError("site_readers must contain 1..100 items")
        if any(not 1 <= item <= 1_000_000 for item in value):
            raise ValueError("site_readers items must be 1..1000000")
        return value

    @field_validator("readers_total")
    @classmethod
    def _check_readers_total(cls, value: int | None) -> int | None:
        if value is not None and not 1 <= value <= 100_000_000:
            raise ValueError("readers_total must be 1..100000000")
        return value


class SourceRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message_id: str = Field(min_length=1, max_length=128)
    field: str = Field(min_length=1, max_length=128)
    span: str | None = None


class DraftInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fields: RequirementFields
    source_refs: list[SourceRef] = Field(default_factory=list)


class ConfirmInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fields: RequirementFields
    source_refs: list[SourceRef] = Field(default_factory=list)
    confirm: bool = True


@dataclass(frozen=True)
class RequirementResponse:
    status_code: int
    body: dict[str, Any]
    etag: str


def parse_if_match(value: str | None) -> int:
    """Strong ETag only: a quoted non-negative decimal integer such as "0" or "3"."""
    if value is None:
        raise invalid_request(("if-match",))
    matched = _IF_MATCH_PATTERN.fullmatch(value.strip())
    if matched is None:
        raise invalid_request(("if-match",))
    return int(matched.group(1))


def _canonical_fields(fields: RequirementFields) -> dict[str, Any]:
    site_readers = fields.site_readers
    readers_total = fields.readers_total
    if (
        site_readers is not None
        and readers_total is not None
        and sum(site_readers) != readers_total
    ):
        raise site_total_mismatch()
    budget = fields.budget_incl_tax
    budget_text = format(Decimal(budget), ".2f") if budget is not None else None
    discount = fields.discount_requested
    discount_text: str | None = None
    if discount is not None:
        value = Decimal(discount)
        if value > MAX_DISCOUNT:
            raise discount_out_of_range()
        discount_text = format(value, ".6f")
    return {
        "site_readers": list(site_readers) if site_readers is not None else None,
        "readers_total": readers_total,
        "budget_incl_tax": budget_text,
        "currency": fields.currency,
        "needs_platform": fields.needs_platform,
        "needs_install": fields.needs_install,
        "discount_requested": discount_text,
    }


def _canonical_refs(
    conn: Connection,
    tenant_id: str,
    opportunity_id: str,
    refs: list[SourceRef],
) -> list[dict[str, Any]]:
    if not refs:
        return []
    message_ids = {ref.message_id for ref in refs}
    m = opportunity_messages.c
    found = set(
        conn.scalars(
            select(m.id).where(
                m.tenant_id == tenant_id,
                m.opportunity_id == opportunity_id,
                m.id.in_(message_ids),
            )
        ).all()
    )
    if found != message_ids:
        raise invalid_request(("source_refs",))
    return [{"message_id": ref.message_id, "field": ref.field, "span": ref.span} for ref in refs]


def _missing(fields: Mapping[str, Any]) -> list[str]:
    return [name for name in REQUIRED_FIELDS if fields.get(name) is None]


def _row_response(row: Mapping[Any, Any]) -> dict[str, Any]:
    raw_fields = row["fields"]
    stored = raw_fields if isinstance(raw_fields, dict) else {}
    fields = {name: stored.get(name) for name in FIELD_ORDER}
    missing = _missing(fields)
    raw_refs = row["source_refs"]
    source_refs = raw_refs if isinstance(raw_refs, list) else []
    confirmed_at = row["confirmed_at"]
    return {
        "requirement_id": row["id"],
        "opportunity_id": row["opportunity_id"],
        "revision": row["rev"],
        "base_revision": row["base_rev"],
        "status": row["status"],
        "confirmed": row["status"] == "CONFIRMED",
        "fields": fields,
        "missing": missing,
        "ask_for": list(missing),
        "source_refs": source_refs,
        "confirmed_by": row["confirmed_by"],
        "confirmed_at": iso_z(confirmed_at) if confirmed_at is not None else None,
        "created_by": row["created_by"],
        "created_at": iso_z(row["created_at"]),
    }


def _latest_row(conn: Connection, actor: Member, opportunity_id: str) -> Mapping[Any, Any] | None:
    r = requirements.c
    return (
        conn.execute(
            select(requirements)
            .where(r.tenant_id == actor.tenant_id, r.opportunity_id == opportunity_id)
            .order_by(r.rev.desc())
            .limit(1)
        )
        .mappings()
        .first()
    )


def _insert_version(
    conn: Connection,
    actor: Member,
    opportunity_id: str,
    *,
    rev: int,
    base_rev: int | None,
    status: str,
    fields: Mapping[str, Any],
    missing: list[str],
    source_refs: list[dict[str, Any]],
) -> Mapping[Any, Any]:
    confirmed = status == "CONFIRMED"
    values: dict[str, Any] = {
        "tenant_id": actor.tenant_id,
        "id": f"REQ-{uuid4().hex}",
        "opportunity_id": opportunity_id,
        "rev": rev,
        "base_rev": base_rev,
        "status": status,
        "fields": dict(fields),
        "missing": list(missing),
        "source_refs": list(source_refs),
        "confirmed_by": actor.user_id if confirmed else None,
        "created_by": actor.user_id,
    }
    if confirmed:
        values["confirmed_at"] = func.now()
    return (
        conn.execute(insert(requirements).values(**values).returning(requirements)).mappings().one()
    )


def _touch_opportunity(conn: Connection, actor: Member, opportunity_id: str) -> None:
    conn.execute(
        update(opportunities)
        .where(
            opportunities.c.tenant_id == actor.tenant_id,
            opportunities.c.id == opportunity_id,
        )
        .values(updated_at=func.now())
    )


def _same_content(
    row: Mapping[Any, Any], fields: Mapping[str, Any], source_refs: list[dict[str, Any]]
) -> bool:
    raw_fields = row["fields"] if isinstance(row["fields"], dict) else {}
    current = {name: raw_fields.get(name) for name in FIELD_ORDER}
    if current != dict(fields):
        return False
    raw_refs = row["source_refs"] if isinstance(row["source_refs"], list) else []
    stored = [
        {
            "message_id": item.get("message_id") if isinstance(item, dict) else None,
            "field": item.get("field") if isinstance(item, dict) else None,
            "span": item.get("span") if isinstance(item, dict) else None,
        }
        for item in raw_refs
    ]
    return stored == source_refs


def get_requirement(
    conn: Connection, actor: Member, opportunity_id: str, rev: int | None = None
) -> dict[str, Any]:
    """Read one requirement version; only the sales owner can ever see it."""
    require_owned_opportunity(conn, actor, opportunity_id)
    r = requirements.c
    query = select(requirements).where(
        r.tenant_id == actor.tenant_id, r.opportunity_id == opportunity_id
    )
    if rev is not None:
        query = query.where(r.rev == rev)
    row = conn.execute(query.order_by(r.rev.desc()).limit(1)).mappings().first()
    if row is None:
        raise not_found()
    return _row_response(row)


def find_latest_requirement(
    conn: Connection, actor: Member, opportunity_id: str
) -> dict[str, Any] | None:
    """Latest requirement for the owner, or None when no version exists yet."""
    require_owned_opportunity(conn, actor, opportunity_id)
    row = _latest_row(conn, actor, opportunity_id)
    return _row_response(row) if row is not None else None


def save_draft(
    conn: Connection,
    actor: Member,
    opportunity_id: str,
    *,
    payload: Mapping[str, Any] | DraftInput,
    idempotency_key: str,
    if_match: str | None,
    trace_id: str,
) -> RequirementResponse:
    data = parse_model(DraftInput, payload)
    require_owned_opportunity(conn, actor, opportunity_id)
    fields = _canonical_fields(data.fields)
    source_refs = _canonical_refs(conn, actor.tenant_id, opportunity_id, data.source_refs)
    expected_rev = parse_if_match(if_match)
    digest = idempotency.request_hash({"fields": fields, "source_refs": source_refs})
    cached = idempotency.reserve(
        conn,
        actor,
        operation="requirement.draft.create",
        route=_DRAFT_ROUTE,
        resource_id=opportunity_id,
        key=idempotency_key,
        digest=digest,
    )
    if cached is not None:
        return RequirementResponse(cached.status_code, cached.body, f'"{cached.body["revision"]}"')
    latest = _latest_row(conn, actor, opportunity_id)
    latest_rev = int(latest["rev"]) if latest is not None else 0
    if expected_rev != latest_rev:
        raise version_mismatch()
    new_rev = latest_rev + 1
    row = _insert_version(
        conn,
        actor,
        opportunity_id,
        rev=new_rev,
        base_rev=latest_rev if latest_rev >= 1 else None,
        status="DRAFT",
        fields=fields,
        missing=_missing(fields),
        source_refs=source_refs,
    )
    _touch_opportunity(conn, actor, opportunity_id)
    body = _row_response(row)
    audit.record_audit(
        conn,
        actor,
        "requirement.draft_saved",
        str(row["id"]),
        trace_id,
        {"opportunity_id": opportunity_id, "rev": new_rev},
    )
    idempotency.store(
        conn,
        actor,
        operation="requirement.draft.create",
        route=_DRAFT_ROUTE,
        resource_id=opportunity_id,
        key=idempotency_key,
        status_code=201,
        body=body,
    )
    return RequirementResponse(201, body, f'"{new_rev}"')


def confirm_requirement(
    conn: Connection,
    actor: Member,
    opportunity_id: str,
    *,
    payload: Mapping[str, Any] | ConfirmInput,
    idempotency_key: str,
    if_match: str | None,
    trace_id: str,
) -> RequirementResponse:
    data = parse_model(ConfirmInput, payload)
    require_owned_opportunity(conn, actor, opportunity_id)
    fields = _canonical_fields(data.fields)
    source_refs = _canonical_refs(conn, actor.tenant_id, opportunity_id, data.source_refs)
    expected_rev = parse_if_match(if_match)
    digest = idempotency.request_hash(
        {"fields": fields, "source_refs": source_refs, "confirm": data.confirm}
    )
    cached = idempotency.reserve(
        conn,
        actor,
        operation="requirement.confirm",
        route=_CONFIRM_ROUTE,
        resource_id=opportunity_id,
        key=idempotency_key,
        digest=digest,
    )
    if cached is not None:
        return RequirementResponse(cached.status_code, cached.body, f'"{cached.body["revision"]}"')
    latest = _latest_row(conn, actor, opportunity_id)
    latest_rev = int(latest["rev"]) if latest is not None else 0
    if expected_rev != latest_rev:
        raise version_mismatch()
    missing = _missing(fields)

    if missing:
        # C03: missing required fields stay a successful 200 DRAFT outcome.
        if (
            latest is not None
            and latest["status"] == "DRAFT"
            and _same_content(latest, fields, source_refs)
        ):
            body = _row_response(latest)
            rev = int(latest["rev"])
        else:
            new_rev = latest_rev + 1
            row = _insert_version(
                conn,
                actor,
                opportunity_id,
                rev=new_rev,
                base_rev=latest_rev if latest_rev >= 1 else None,
                status="DRAFT",
                fields=fields,
                missing=missing,
                source_refs=source_refs,
            )
            _touch_opportunity(conn, actor, opportunity_id)
            body = _row_response(row)
            rev = new_rev
            audit.record_audit(
                conn,
                actor,
                "requirement.draft_saved",
                str(row["id"]),
                trace_id,
                {"opportunity_id": opportunity_id, "rev": new_rev},
            )
        idempotency.store(
            conn,
            actor,
            operation="requirement.confirm",
            route=_CONFIRM_ROUTE,
            resource_id=opportunity_id,
            key=idempotency_key,
            status_code=200,
            body=body,
        )
        return RequirementResponse(200, body, f'"{rev}"')

    if not data.confirm:
        new_rev = latest_rev + 1
        row = _insert_version(
            conn,
            actor,
            opportunity_id,
            rev=new_rev,
            base_rev=latest_rev if latest_rev >= 1 else None,
            status="DRAFT",
            fields=fields,
            missing=[],
            source_refs=source_refs,
        )
        _touch_opportunity(conn, actor, opportunity_id)
        body = _row_response(row)
        audit.record_audit(
            conn,
            actor,
            "requirement.draft_saved",
            str(row["id"]),
            trace_id,
            {"opportunity_id": opportunity_id, "rev": new_rev},
        )
        idempotency.store(
            conn,
            actor,
            operation="requirement.confirm",
            route=_CONFIRM_ROUTE,
            resource_id=opportunity_id,
            key=idempotency_key,
            status_code=200,
            body=body,
        )
        return RequirementResponse(200, body, f'"{new_rev}"')

    if (
        latest is not None
        and latest["status"] == "CONFIRMED"
        and _same_content(latest, fields, source_refs)
    ):
        body = _row_response(latest)
        rev = int(latest["rev"])
    else:
        new_rev = latest_rev + 1
        row = _insert_version(
            conn,
            actor,
            opportunity_id,
            rev=new_rev,
            base_rev=latest_rev if latest_rev >= 1 else None,
            status="CONFIRMED",
            fields=fields,
            missing=[],
            source_refs=source_refs,
        )
        _touch_opportunity(conn, actor, opportunity_id)
        body = _row_response(row)
        rev = new_rev
        audit.record_audit(
            conn,
            actor,
            "requirement.confirmed",
            str(row["id"]),
            trace_id,
            {"opportunity_id": opportunity_id, "rev": new_rev},
        )
    idempotency.store(
        conn,
        actor,
        operation="requirement.confirm",
        route=_CONFIRM_ROUTE,
        resource_id=opportunity_id,
        key=idempotency_key,
        status_code=200,
        body=body,
    )
    return RequirementResponse(200, body, f'"{rev}"')

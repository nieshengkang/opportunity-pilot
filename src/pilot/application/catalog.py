"""E04 product matching and E05 K1 template proposals over the fixed catalog."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, StrictInt
from sqlalchemy import Connection, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from pilot.adapters.tables import product_matches, products, proposals, requirements
from pilot.application import audit, idempotency
from pilot.application.context import Member
from pilot.application.errors import (
    not_found,
    requirement_not_confirmed,
    unavailable,
    version_mismatch,
)
from pilot.application.opportunities import require_sales_owner
from pilot.application.serialization import iso_z
from pilot.application.validation import parse_model
from pilot.domain import pricing, reference_data

__all__ = [
    "MatchCreate",
    "MatchResult",
    "ProposalCreate",
    "ProposalResult",
    "confirmed_site_readers",
    "create_match",
    "create_proposal",
    "find_match",
    "find_match_by_id",
    "latest_confirmed_requirement",
    "load_catalog",
    "requirement_fields",
]

_MATCH_ROUTE = "/v1/opportunities/{opportunity_id}/matches"
_PROPOSAL_ROUTE = "/v1/opportunities/{opportunity_id}/proposals"


class MatchCreate(BaseModel):
    """E04 request body; the client never supplies unit prices, tax or capacity."""

    model_config = ConfigDict(extra="forbid")
    requirement_rev: StrictInt = Field(ge=1)


class ProposalCreate(BaseModel):
    """E05 request body referencing the latest confirmed requirement and match."""

    model_config = ConfigDict(extra="forbid")
    match_id: str = Field(min_length=1, max_length=128)
    requirement_rev: StrictInt = Field(ge=1)


@dataclass(frozen=True)
class MatchResult:
    status_code: int
    body: dict[str, Any]


@dataclass(frozen=True)
class ProposalResult:
    status_code: int
    body: dict[str, Any]


def load_catalog(conn: Connection, tenant_id: str) -> dict[str, Any]:
    """Load the tenant's four active catalog SKUs; missing seed rows fail closed."""
    p = products.c
    rows = (
        conn.execute(
            select(products).where(
                p.tenant_id == tenant_id,
                p.sku.in_(reference_data.CATALOG_SKUS),
                p.active.is_(True),
            )
        )
        .mappings()
        .all()
    )
    catalog: dict[str, Any] = {str(row["sku"]): row for row in rows}
    if set(catalog) != set(reference_data.CATALOG_SKUS):
        raise unavailable()
    return catalog


def requirement_fields(row: Mapping[Any, Any]) -> dict[str, Any]:
    raw = row["fields"]
    return raw if isinstance(raw, dict) else {}


def confirmed_site_readers(fields: Mapping[str, Any]) -> list[int]:
    """Per-site reader counts from a confirmed requirement; totals alone never price."""
    readers = fields.get("site_readers")
    if not isinstance(readers, list) or not readers:
        raise requirement_not_confirmed()
    result: list[int] = []
    for item in readers:
        if type(item) is not int or item <= 0:
            raise requirement_not_confirmed()
        result.append(item)
    return result


def latest_confirmed_requirement(
    conn: Connection, tenant_id: str, opportunity_id: str
) -> Mapping[Any, Any]:
    r = requirements.c
    latest = (
        conn.execute(
            select(requirements)
            .where(r.tenant_id == tenant_id, r.opportunity_id == opportunity_id)
            .order_by(r.rev.desc())
            .limit(1)
        )
        .mappings()
        .first()
    )
    if latest is None or latest["status"] != "CONFIRMED":
        raise requirement_not_confirmed()
    return latest


def find_match(
    conn: Connection, tenant_id: str, opportunity_id: str, requirement_rev: int
) -> Mapping[Any, Any] | None:
    m = product_matches.c
    return (
        conn.execute(
            select(product_matches).where(
                m.tenant_id == tenant_id,
                m.opportunity_id == opportunity_id,
                m.requirement_rev == requirement_rev,
            )
        )
        .mappings()
        .first()
    )


def find_match_by_id(conn: Connection, tenant_id: str, match_id: str) -> Mapping[Any, Any] | None:
    m = product_matches.c
    return (
        conn.execute(select(product_matches).where(m.tenant_id == tenant_id, m.id == match_id))
        .mappings()
        .first()
    )


def _find_proposal(
    conn: Connection, tenant_id: str, opportunity_id: str, requirement_rev: int
) -> Mapping[Any, Any] | None:
    p = proposals.c
    return (
        conn.execute(
            select(proposals).where(
                p.tenant_id == tenant_id,
                p.opportunity_id == opportunity_id,
                p.requirement_rev == requirement_rev,
            )
        )
        .mappings()
        .first()
    )


def _store(
    conn: Connection,
    actor: Member,
    *,
    operation: str,
    route: str,
    opportunity_id: str,
    key: str,
    status_code: int,
    body: Mapping[str, Any],
) -> None:
    idempotency.store(
        conn,
        actor,
        operation=operation,
        route=route,
        resource_id=opportunity_id,
        key=key,
        status_code=status_code,
        body=body,
    )


def _match_response(
    row: Mapping[Any, Any],
    *,
    catalog: dict[str, Any],
    needs_platform: bool,
    needs_install: bool,
) -> dict[str, Any]:
    raw_capacity = row["capacity_result"]
    capacity: dict[str, Any] = raw_capacity if isinstance(raw_capacity, dict) else {}
    site_readers = capacity.get("site_readers")
    readers_total = sum(site_readers) if isinstance(site_readers, list) else 0
    controllers_total = int(capacity.get("controllers_total", 0))
    items: list[dict[str, Any]] = [
        {
            "sku": "READER",
            "name": catalog["READER"]["name"],
            "qty": readers_total,
            "unit": catalog["READER"]["unit"],
        },
        {
            "sku": "CTRL",
            "name": catalog["CTRL"]["name"],
            "qty": controllers_total,
            "unit": catalog["CTRL"]["unit"],
        },
    ]
    if needs_platform:
        items.append(
            {
                "sku": "PLATFORM",
                "name": catalog["PLATFORM"]["name"],
                "qty": 1,
                "unit": catalog["PLATFORM"]["unit"],
            }
        )
    if needs_install:
        items.append(
            {
                "sku": "INSTALL",
                "name": catalog["INSTALL"]["name"],
                "qty": 1,
                "unit": catalog["INSTALL"]["unit"],
            }
        )
    return {
        "id": row["id"],
        "opportunity_id": row["opportunity_id"],
        "requirement_rev": int(row["requirement_rev"]),
        "release_id": row["release_id"],
        "capacity_result": capacity,
        "dependency_path": row["dependency_path"],
        "items": items,
        "unknowns": row["unknowns"],
        "created_at": iso_z(row["created_at"]),
    }


def create_match(
    conn: Connection,
    actor: Member,
    opportunity_id: str,
    *,
    payload: Mapping[str, Any] | MatchCreate,
    idempotency_key: str,
    trace_id: str,
) -> MatchResult:
    """E04 deterministic capacity match: 201 on insert, 200 on existing natural key."""
    data = parse_model(MatchCreate, payload)
    require_sales_owner(conn, actor, opportunity_id)
    digest = idempotency.request_hash({"requirement_rev": data.requirement_rev})
    cached = idempotency.reserve(
        conn,
        actor,
        operation="match.create",
        route=_MATCH_ROUTE,
        resource_id=opportunity_id,
        key=idempotency_key,
        digest=digest,
    )
    if cached is not None:
        return MatchResult(cached.status_code, cached.body)

    latest = latest_confirmed_requirement(conn, actor.tenant_id, opportunity_id)
    if data.requirement_rev != int(latest["rev"]):
        raise version_mismatch()
    fields = requirement_fields(latest)
    needs_platform = fields.get("needs_platform") is True
    needs_install = fields.get("needs_install") is True

    existing = find_match(conn, actor.tenant_id, opportunity_id, data.requirement_rev)
    if existing is not None:
        catalog = load_catalog(conn, actor.tenant_id)
        body = _match_response(
            existing,
            catalog=catalog,
            needs_platform=needs_platform,
            needs_install=needs_install,
        )
        _store(
            conn,
            actor,
            operation="match.create",
            route=_MATCH_ROUTE,
            opportunity_id=opportunity_id,
            key=idempotency_key,
            status_code=200,
            body=body,
        )
        return MatchResult(200, body)

    catalog = load_catalog(conn, actor.tenant_id)
    capacity_per_controller = catalog["CTRL"]["capacity_per_controller"]
    if type(capacity_per_controller) is not int or capacity_per_controller <= 0:
        raise unavailable()
    site_readers = confirmed_site_readers(fields)
    capacity = pricing.capacity_result(site_readers, capacity_per_controller)
    match_id = f"M-{uuid4().hex}"
    statement = (
        pg_insert(product_matches)
        .values(
            tenant_id=actor.tenant_id,
            id=match_id,
            opportunity_id=opportunity_id,
            requirement_rev=data.requirement_rev,
            release_id=reference_data.RELEASE_ID,
            capacity_result=capacity,
            dependency_path=reference_data.dependency_path(),
            unknowns=[],
            created_by=actor.user_id,
        )
        .on_conflict_do_nothing(constraint="uq_product_matches_requirement")
        .returning(product_matches)
    )
    inserted = conn.execute(statement).mappings().first()
    if inserted is None:
        existing = find_match(conn, actor.tenant_id, opportunity_id, data.requirement_rev)
        if existing is None:
            raise unavailable()
        body = _match_response(
            existing,
            catalog=catalog,
            needs_platform=needs_platform,
            needs_install=needs_install,
        )
        _store(
            conn,
            actor,
            operation="match.create",
            route=_MATCH_ROUTE,
            opportunity_id=opportunity_id,
            key=idempotency_key,
            status_code=200,
            body=body,
        )
        return MatchResult(200, body)

    body = _match_response(
        inserted,
        catalog=catalog,
        needs_platform=needs_platform,
        needs_install=needs_install,
    )
    audit.record_audit(
        conn,
        actor,
        "match.created",
        match_id,
        trace_id,
        {
            "opportunity_id": opportunity_id,
            "requirement_rev": data.requirement_rev,
            "release_id": reference_data.RELEASE_ID,
        },
    )
    _store(
        conn,
        actor,
        operation="match.create",
        route=_MATCH_ROUTE,
        opportunity_id=opportunity_id,
        key=idempotency_key,
        status_code=201,
        body=body,
    )
    return MatchResult(201, body)


def _proposal_lines(
    catalog: dict[str, Any], fields: Mapping[str, Any], capacity_per_controller: int
) -> list[dict[str, Any]]:
    site_readers = confirmed_site_readers(fields)
    controllers = pricing.controllers_by_site(site_readers, capacity_per_controller)
    raw: list[tuple[str, int, str]] = [
        ("READER", sum(site_readers), "sum(site_readers)"),
        ("CTRL", sum(controllers), "sum(ceil(site_readers/20))"),
    ]
    if fields.get("needs_platform") is True:
        raw.append(("PLATFORM", 1, "needs_platform"))
    if fields.get("needs_install") is True:
        raw.append(("INSTALL", 1, "needs_install"))
    lines: list[dict[str, Any]] = []
    for line_no, (sku, qty, basis) in enumerate(raw, start=1):
        lines.append(
            {
                "line_no": line_no,
                "sku": sku,
                "name": catalog[sku]["name"],
                "qty": qty,
                "unit": catalog[sku]["unit"],
                "basis": basis,
                "source_refs": reference_data.source_refs_for(sku),
            }
        )
    return lines


def _proposal_response(row: Mapping[Any, Any]) -> dict[str, Any]:
    lines = row["lines"]
    citations = row["citations"]
    return {
        "proposal_id": row["id"],
        "opportunity_id": row["opportunity_id"],
        "revision": int(row["rev"]),
        "match_id": row["match_id"],
        "requirement_rev": int(row["requirement_rev"]),
        "release_id": row["release_id"],
        "lines": lines if isinstance(lines, list) else [],
        "citations": citations if isinstance(citations, list) else [],
        "created_by": row["created_by"],
        "created_at": iso_z(row["created_at"]),
    }


def create_proposal(
    conn: Connection,
    actor: Member,
    opportunity_id: str,
    *,
    payload: Mapping[str, Any] | ProposalCreate,
    idempotency_key: str,
    trace_id: str,
) -> ProposalResult:
    """E05 fixed-structure template proposal with only K1 whitelist citations."""
    data = parse_model(ProposalCreate, payload)
    require_sales_owner(conn, actor, opportunity_id)
    digest = idempotency.request_hash(
        {"match_id": data.match_id, "requirement_rev": data.requirement_rev}
    )
    cached = idempotency.reserve(
        conn,
        actor,
        operation="proposal.create",
        route=_PROPOSAL_ROUTE,
        resource_id=opportunity_id,
        key=idempotency_key,
        digest=digest,
    )
    if cached is not None:
        return ProposalResult(cached.status_code, cached.body)

    latest = latest_confirmed_requirement(conn, actor.tenant_id, opportunity_id)
    requirement_rev = int(latest["rev"])
    if data.requirement_rev != requirement_rev:
        raise version_mismatch()
    match = find_match_by_id(conn, actor.tenant_id, data.match_id)
    if match is None or match["opportunity_id"] != opportunity_id:
        raise not_found()
    if int(match["requirement_rev"]) != requirement_rev:
        raise version_mismatch()

    existing = _find_proposal(conn, actor.tenant_id, opportunity_id, requirement_rev)
    if existing is not None:
        if existing["match_id"] != data.match_id:
            raise version_mismatch()
        body = _proposal_response(existing)
        _store(
            conn,
            actor,
            operation="proposal.create",
            route=_PROPOSAL_ROUTE,
            opportunity_id=opportunity_id,
            key=idempotency_key,
            status_code=200,
            body=body,
        )
        return ProposalResult(200, body)

    catalog = load_catalog(conn, actor.tenant_id)
    capacity_per_controller = catalog["CTRL"]["capacity_per_controller"]
    if type(capacity_per_controller) is not int or capacity_per_controller <= 0:
        raise unavailable()
    fields = requirement_fields(latest)
    lines = _proposal_lines(catalog, fields, capacity_per_controller)
    citations = reference_data.k1_citations()
    proposal_id = f"P-{uuid4().hex}"
    statement = (
        pg_insert(proposals)
        .values(
            tenant_id=actor.tenant_id,
            id=proposal_id,
            opportunity_id=opportunity_id,
            rev=1,
            match_id=data.match_id,
            requirement_rev=requirement_rev,
            release_id=reference_data.RELEASE_ID,
            lines=lines,
            citations=citations,
            created_by=actor.user_id,
        )
        .on_conflict_do_nothing()
        .returning(proposals)
    )
    inserted = conn.execute(statement).mappings().first()
    if inserted is None:
        existing = _find_proposal(conn, actor.tenant_id, opportunity_id, requirement_rev)
        if existing is None or existing["match_id"] != data.match_id:
            raise version_mismatch()
        body = _proposal_response(existing)
        _store(
            conn,
            actor,
            operation="proposal.create",
            route=_PROPOSAL_ROUTE,
            opportunity_id=opportunity_id,
            key=idempotency_key,
            status_code=200,
            body=body,
        )
        return ProposalResult(200, body)

    body = _proposal_response(inserted)
    audit.record_audit(
        conn,
        actor,
        "proposal.created",
        proposal_id,
        trace_id,
        {
            "opportunity_id": opportunity_id,
            "requirement_rev": requirement_rev,
            "match_id": data.match_id,
            "release_id": reference_data.RELEASE_ID,
            "rev": 1,
        },
    )
    _store(
        conn,
        actor,
        operation="proposal.create",
        route=_PROPOSAL_ROUTE,
        opportunity_id=opportunity_id,
        key=idempotency_key,
        status_code=201,
        body=body,
    )
    return ProposalResult(201, body)

"""E06 quote creation, E07 revisions/compare and sales quote detail reads over PL-01."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, cast
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StringConstraints
from sqlalchemy import Connection, func, insert, select, text, update
from sqlalchemy import case as sa_case

from pilot.adapters.tables import (
    opportunities,
    price_items,
    proposals,
    quote_lines,
    quotes,
    requirements,
    review_decisions,
    review_rounds,
    review_tasks,
)
from pilot.application import audit, errors, expiry, idempotency, lifecycle
from pilot.application.catalog import (
    confirmed_site_readers,
    find_match_by_id,
    latest_confirmed_requirement,
    load_catalog,
    requirement_fields,
)
from pilot.application.context import Member
from pilot.application.errors import (
    discount_out_of_range,
    forbidden,
    invalid_request,
    not_found,
    price_expired,
    quote_exists,
    requirement_not_confirmed,
    state_conflict,
    unavailable,
    version_mismatch,
)
from pilot.application.lifecycle import (
    assert_quote_submittable,
    validate_quote_for_submission,
)
from pilot.application.opportunities import require_sales_owner
from pilot.application.requirements import parse_if_match
from pilot.application.serialization import iso_z
from pilot.application.validation import parse_model
from pilot.domain import approval, comparison, content_hash, pricing, reference_data, states

__all__ = [
    "CompareResult",
    "QuoteCreate",
    "QuoteResult",
    "QuoteRevision",
    "RevisionChanges",
    "assert_quote_submittable",
    "compare_quotes",
    "create_quote",
    "get_quote",
    "revise_quote",
    "validate_quote_for_submission",
]

_QUOTE_CREATE_ROUTE = "/v1/opportunities/{opportunity_id}/quotes"
_QUOTE_REVISION_ROUTE = "/v1/quotes/{quote_id}/revisions"
_DISCOUNT_PATTERN = r"^(0|[1-9][0-9]{0,5})(\.[0-9]{1,6})?$"
_Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class QuoteCreate(BaseModel):
    """E06 request body; unit prices, totals and lines are server-owned only."""

    model_config = ConfigDict(extra="forbid")
    proposal_rev: StrictInt = Field(ge=1)
    match_id: str = Field(min_length=1, max_length=128)
    discount_requested: str = Field(pattern=_DISCOUNT_PATTERN)


class RevisionChanges(BaseModel):
    """E07 mutable set: only discount and frozen reference pointers may change."""

    model_config = ConfigDict(extra="forbid")
    discount_requested: str | None = Field(default=None, pattern=_DISCOUNT_PATTERN)
    requirement_rev: StrictInt | None = Field(default=None, ge=1)
    proposal_rev: StrictInt | None = Field(default=None, ge=1)
    match_id: str | None = Field(default=None, min_length=1, max_length=128)


class QuoteRevision(BaseModel):
    """E07 request body; base revision, changes and an audit-worthy reason."""

    model_config = ConfigDict(extra="forbid")
    base_rev: StrictInt = Field(ge=1)
    changes: RevisionChanges
    reason: _Reason


@dataclass(frozen=True)
class QuoteResult:
    status_code: int
    body: dict[str, Any]
    etag: str


@dataclass(frozen=True)
class CompareResult:
    status_code: int
    body: dict[str, Any]


@dataclass(frozen=True)
class _QuoteSnapshot:
    requirement_rev: int
    proposal_rev: int
    budget: Decimal
    discount: Decimal
    tax_rate: Decimal
    quantum: Decimal
    rounding: str
    currency: str
    price_book_id: str
    priced: pricing.PricedQuote
    content_hash: str
    citations: list[Any]


def _mapping(row: Mapping[Any, Any]) -> dict[str, Any]:
    return {str(key): value for key, value in row.items()}


def _citation_mappings(citations: list[Any]) -> list[Mapping[str, Any]]:
    result: list[Mapping[str, Any]] = []
    for item in citations:
        if isinstance(item, Mapping):
            result.append(_mapping(item))
    return result


def _price_book(conn: Connection, tenant_id: str) -> Mapping[Any, Any] | None:
    return lifecycle.load_price_book(conn, tenant_id)


def _unit_prices(conn: Connection, tenant_id: str, price_book_id: str) -> dict[str, Decimal]:
    i = price_items.c
    rows = (
        conn.execute(
            select(i.sku, i.unit_price_excl_tax).where(
                i.tenant_id == tenant_id,
                i.price_book_id == price_book_id,
                i.sku.in_(reference_data.CATALOG_SKUS),
            )
        )
        .mappings()
        .all()
    )
    prices = {str(row["sku"]): Decimal(row["unit_price_excl_tax"]) for row in rows}
    if set(prices) != set(reference_data.CATALOG_SKUS):
        raise unavailable()
    return prices


def _db_window(conn: Connection, quote_valid_days: int) -> tuple[datetime, datetime]:
    """Check expiry at wall time, keeping valid_until anchored to created_at (now())."""
    row = (
        conn.execute(
            text(
                "SELECT clock_timestamp() db_now, now() + make_interval(days => :days) valid_until"
            ).bindparams(days=quote_valid_days)
        )
        .mappings()
        .one()
    )
    return cast(datetime, row["db_now"]), cast(datetime, row["valid_until"])


def _priced_line_payload(line: pricing.PricedLine) -> dict[str, Any]:
    return {
        "line_no": line.line_no,
        "sku": line.sku,
        "name": line.name,
        "qty": line.qty,
        "unit_price_excl_tax": pricing.format_money(line.unit_price_excl_tax),
        "line_subtotal_excl_tax": pricing.format_money(line.line_subtotal_excl_tax),
        "net": pricing.format_money(line.net),
        "tax": pricing.format_money(line.tax),
        "gross": pricing.format_money(line.gross),
    }


def _stored_line_payload(row: Mapping[Any, Any]) -> dict[str, Any]:
    return {
        "line_no": int(row["line_no"]),
        "sku": row["sku"],
        "name": row["name"],
        "qty": int(row["qty"]),
        "unit_price_excl_tax": pricing.format_money(row["unit_price_excl_tax"]),
        "line_subtotal_excl_tax": pricing.format_money(row["line_subtotal_excl_tax"]),
        "net": pricing.format_money(row["net"]),
        "tax": pricing.format_money(row["tax"]),
        "gross": pricing.format_money(row["gross"]),
    }


def _quote_detail(
    row: Mapping[Any, Any],
    *,
    lines: list[dict[str, Any]],
    citations: list[Any],
) -> dict[str, Any]:
    submitted_at = row["submitted_at"]
    blockers = row["blockers"]
    roles = row["required_roles"]
    return {
        "quote_id": row["id"],
        "opportunity_id": row["opportunity_id"],
        "revision": int(row["rev"]),
        "base_revision": row["base_rev"],
        "status": row["status"],
        "requirement_rev": int(row["requirement_rev"]),
        "proposal_rev": int(row["proposal_rev"]),
        "match_id": row["match_id"],
        "price_version": row["price_book_id"],
        "release_id": row["release_id"],
        "approval_policy_version": row["approval_policy_version"],
        "template_version": row["template_version"],
        "currency": row["currency"],
        "budget_incl_tax": pricing.format_money(row["budget_incl_tax"]),
        "discount_rate": pricing.format_rate(row["discount_rate"]),
        "tax_rate": pricing.format_rate(row["tax_rate"]),
        "rounding": row["rounding"],
        "quantum": pricing.format_rate(row["quantum"]),
        "subtotal_excl_tax": pricing.format_money(row["subtotal_excl_tax"]),
        "net_total": pricing.format_money(row["net_total"]),
        "tax_total": pricing.format_money(row["tax_total"]),
        "gross_total": pricing.format_money(row["gross_total"]),
        "over_budget_by": pricing.format_money(row["over_budget_by"]),
        "can_submit": bool(row["can_submit"]),
        "blockers": list(blockers) if isinstance(blockers, list) else [],
        "required_roles": list(roles) if isinstance(roles, list) else [],
        "content_hash": row["content_hash"],
        "valid_until": iso_z(row["valid_until"]),
        "change_reason": row["change_reason"],
        "submitted_by": row["submitted_by"],
        "submitted_at": iso_z(submitted_at) if submitted_at is not None else None,
        "superseded_by_rev": row["superseded_by_rev"],
        "row_version": int(row["row_version"]),
        "created_by": row["created_by"],
        "created_at": iso_z(row["created_at"]),
        "updated_at": iso_z(row["updated_at"]),
        "lines": lines,
        "citations": citations,
        "review_progress": None,
    }


def _build_snapshot(
    conn: Connection,
    actor: Member,
    opportunity: Mapping[Any, Any],
    requirement_row: Mapping[Any, Any],
    proposal_row: Mapping[Any, Any],
    book: Mapping[Any, Any],
    discount: Decimal,
) -> _QuoteSnapshot:
    """Price frozen requirement/proposal snapshots and build the canonical content hash."""
    prices = _unit_prices(conn, actor.tenant_id, str(book["id"]))
    catalog = load_catalog(conn, actor.tenant_id)
    capacity_per_controller = catalog["CTRL"]["capacity_per_controller"]
    if type(capacity_per_controller) is not int or capacity_per_controller <= 0:
        raise unavailable()
    fields = requirement_fields(requirement_row)
    site_readers = confirmed_site_readers(fields)
    budget_raw = fields.get("budget_incl_tax")
    budget = (
        Decimal(str(budget_raw))
        if budget_raw is not None
        else Decimal(opportunity["budget_incl_tax"])
    )
    needs_platform = fields.get("needs_platform") is True
    needs_install = fields.get("needs_install") is True
    controllers = pricing.controllers_by_site(site_readers, capacity_per_controller)
    quantity_rows: list[tuple[str, int]] = [
        ("READER", sum(site_readers)),
        ("CTRL", sum(controllers)),
    ]
    if needs_platform:
        quantity_rows.append(("PLATFORM", 1))
    if needs_install:
        quantity_rows.append(("INSTALL", 1))
    line_inputs = [
        pricing.LineInput(
            sku=sku,
            name=str(catalog[sku]["name"]),
            qty=qty,
            unit_price_excl_tax=prices[sku],
        )
        for sku, qty in quantity_rows
    ]
    tax_rate = Decimal(book["tax_rate"])
    quantum = Decimal(book["quantum"])
    rounding = str(book["rounding"])
    currency = str(book["currency"])
    priced = pricing.price_lines(
        line_inputs,
        discount_rate=discount,
        tax_rate=tax_rate,
        budget_incl_tax=budget,
    )
    raw_citations = proposal_row["citations"]
    citations: list[Any] = raw_citations if isinstance(raw_citations, list) else []
    requirement_rev = int(requirement_row["rev"])
    proposal_rev = int(proposal_row["rev"])
    payout = content_hash.build_quote_hash_payload(
        requirement_rev=requirement_rev,
        proposal_rev=proposal_rev,
        price_version=str(book["id"]),
        release_id=reference_data.RELEASE_ID,
        approval_policy_version=reference_data.APPROVAL_POLICY_VERSION,
        template_version=reference_data.TEMPLATE_VERSION,
        currency=currency,
        budget_incl_tax=budget,
        discount_rate=discount,
        tax_rate=tax_rate,
        rounding=rounding,
        quantum=quantum,
        required_roles=list(priced.required_roles),
        lines=[
            {
                "sku": line.sku,
                "qty": line.qty,
                "unit_price_excl_tax": line.unit_price_excl_tax,
                "net": line.net,
                "tax": line.tax,
                "gross": line.gross,
            }
            for line in priced.lines
        ],
        subtotal_excl_tax=priced.subtotal_excl_tax,
        net_total=priced.net_total,
        tax_total=priced.tax_total,
        gross_total=priced.gross_total,
        citations=[
            {
                "document_id": str(item["document_id"]),
                "release_id": str(item["release_id"]),
                "page": int(item["page"]),
                "paragraph": int(item["paragraph"]),
            }
            for item in citations
            if isinstance(item, Mapping)
        ],
    )
    return _QuoteSnapshot(
        requirement_rev=requirement_rev,
        proposal_rev=proposal_rev,
        budget=budget,
        discount=discount,
        tax_rate=tax_rate,
        quantum=quantum,
        rounding=rounding,
        currency=currency,
        price_book_id=str(book["id"]),
        priced=priced,
        content_hash=content_hash.quote_content_hash(payout),
        citations=citations,
    )


def _insert_quote_lines(
    conn: Connection,
    actor: Member,
    quote_id: str,
    quote_rev: int,
    priced: pricing.PricedQuote,
) -> None:
    conn.execute(
        insert(quote_lines),
        [
            {
                "tenant_id": actor.tenant_id,
                "quote_id": quote_id,
                "quote_rev": quote_rev,
                "line_no": line.line_no,
                "sku": line.sku,
                "name": line.name,
                "qty": line.qty,
                "unit_price_excl_tax": line.unit_price_excl_tax,
                "line_subtotal_excl_tax": line.line_subtotal_excl_tax,
                "net": line.net,
                "tax": line.tax,
                "gross": line.gross,
            }
            for line in priced.lines
        ],
    )


def create_quote(
    conn: Connection,
    actor: Member,
    opportunity_id: str,
    *,
    payload: Mapping[str, Any] | QuoteCreate,
    idempotency_key: str,
    trace_id: str,
    quote_valid_days: int,
) -> QuoteResult:
    """E06: validate, check PL-01 validity with database time, price and persist DRAFT."""
    data = parse_model(QuoteCreate, payload)
    opportunity = require_sales_owner(conn, actor, opportunity_id, lock=True)
    discount = Decimal(data.discount_requested)
    if approval.discount_out_of_range(discount):
        raise discount_out_of_range()
    discount_text = pricing.format_rate(discount)
    digest = idempotency.request_hash(
        {
            "proposal_rev": data.proposal_rev,
            "match_id": data.match_id,
            "discount_requested": discount_text,
        }
    )
    cached = idempotency.reserve(
        conn,
        actor,
        operation="quote.create",
        route=_QUOTE_CREATE_ROUTE,
        resource_id=opportunity_id,
        key=idempotency_key,
        digest=digest,
    )
    if cached is not None:
        return QuoteResult(cached.status_code, cached.body, f'"{cached.body["row_version"]}"')

    q = quotes.c
    existing_quote = conn.scalar(
        select(q.id)
        .where(q.tenant_id == actor.tenant_id, q.opportunity_id == opportunity_id)
        .limit(1)
    )
    if existing_quote is not None:
        raise quote_exists()

    latest_req = latest_confirmed_requirement(conn, actor.tenant_id, opportunity_id)
    requirement_rev = int(latest_req["rev"])
    match = find_match_by_id(conn, actor.tenant_id, data.match_id)
    if match is None or match["opportunity_id"] != opportunity_id:
        raise not_found()
    if int(match["requirement_rev"]) != requirement_rev:
        raise version_mismatch()
    p = proposals.c
    proposal = (
        conn.execute(
            select(proposals)
            .where(p.tenant_id == actor.tenant_id, p.opportunity_id == opportunity_id)
            .order_by(p.rev.desc())
            .limit(1)
        )
        .mappings()
        .first()
    )
    if proposal is None:
        raise not_found()
    if (
        data.proposal_rev != int(proposal["rev"])
        or int(proposal["requirement_rev"]) != requirement_rev
        or proposal["match_id"] != data.match_id
    ):
        raise version_mismatch()

    book = _price_book(conn, actor.tenant_id)
    if book is None:
        raise price_expired()
    db_now, valid_until = _db_window(conn, quote_valid_days)
    if not lifecycle.price_book_valid(book, db_now):
        raise price_expired()
    snapshot = _build_snapshot(conn, actor, opportunity, latest_req, proposal, book, discount)

    quote_id = f"Q-{uuid4().hex}"
    quote_row = (
        conn.execute(
            insert(quotes)
            .values(
                tenant_id=actor.tenant_id,
                id=quote_id,
                rev=1,
                base_rev=None,
                opportunity_id=opportunity_id,
                status=states.QuoteStatus.DRAFT.value,
                requirement_rev=snapshot.requirement_rev,
                proposal_rev=snapshot.proposal_rev,
                match_id=data.match_id,
                price_book_id=snapshot.price_book_id,
                release_id=reference_data.RELEASE_ID,
                approval_policy_version=reference_data.APPROVAL_POLICY_VERSION,
                template_version=reference_data.TEMPLATE_VERSION,
                currency=snapshot.currency,
                budget_incl_tax=snapshot.budget,
                discount_rate=snapshot.discount,
                tax_rate=snapshot.tax_rate,
                rounding=snapshot.rounding,
                quantum=snapshot.quantum,
                subtotal_excl_tax=snapshot.priced.subtotal_excl_tax,
                net_total=snapshot.priced.net_total,
                tax_total=snapshot.priced.tax_total,
                gross_total=snapshot.priced.gross_total,
                over_budget_by=snapshot.priced.over_budget_by,
                can_submit=snapshot.priced.can_submit,
                blockers=[dict(item) for item in snapshot.priced.blockers],
                required_roles=list(snapshot.priced.required_roles),
                content_hash=snapshot.content_hash,
                valid_until=valid_until,
                change_reason=None,
                submitted_by=None,
                submitted_at=None,
                superseded_by_rev=None,
                created_by=actor.user_id,
                row_version=1,
            )
            .returning(quotes)
        )
        .mappings()
        .one()
    )
    _insert_quote_lines(conn, actor, quote_id, 1, snapshot.priced)
    conn.execute(
        update(opportunities)
        .where(
            opportunities.c.tenant_id == actor.tenant_id,
            opportunities.c.id == opportunity_id,
        )
        .values(updated_at=func.now())
    )
    body = _quote_detail(
        quote_row,
        lines=[_priced_line_payload(line) for line in snapshot.priced.lines],
        citations=snapshot.citations,
    )
    audit.record_audit(
        conn,
        actor,
        "quote.created",
        quote_id,
        trace_id,
        {
            "opportunity_id": opportunity_id,
            "revision": 1,
            "content_hash": snapshot.content_hash,
            "discount_rate": pricing.format_rate(snapshot.discount),
            "gross_total": pricing.format_money(snapshot.priced.gross_total),
            "required_roles": list(snapshot.priced.required_roles),
            "can_submit": snapshot.priced.can_submit,
        },
    )
    idempotency.store(
        conn,
        actor,
        operation="quote.create",
        route=_QUOTE_CREATE_ROUTE,
        resource_id=opportunity_id,
        key=idempotency_key,
        status_code=201,
        body=body,
    )
    return QuoteResult(201, body, f'"{body["row_version"]}"')


def _reject_explicit_null_changes(changes: RevisionChanges) -> None:
    for name in ("discount_requested", "requirement_rev", "proposal_rev", "match_id"):
        if name in changes.model_fields_set and getattr(changes, name) is None:
            raise invalid_request((name,))


def _resolve_revision_refs(
    conn: Connection,
    actor: Member,
    opportunity_id: str,
    latest_row: Mapping[Any, Any],
    changes: RevisionChanges,
) -> tuple[Mapping[Any, Any], Mapping[Any, Any], str]:
    """Validate effective requirement/proposal/match pointers against the latest state."""
    provided_req = "requirement_rev" in changes.model_fields_set
    provided_prop = "proposal_rev" in changes.model_fields_set
    provided_match = "match_id" in changes.model_fields_set
    base_req_rev = int(latest_row["requirement_rev"])
    base_prop_rev = int(latest_row["proposal_rev"])
    base_match_id = str(latest_row["match_id"])
    r = requirements.c
    p = proposals.c
    if not (provided_req or provided_prop or provided_match):
        req_row = (
            conn.execute(
                select(requirements).where(
                    r.tenant_id == actor.tenant_id,
                    r.opportunity_id == opportunity_id,
                    r.rev == base_req_rev,
                )
            )
            .mappings()
            .first()
        )
        if req_row is None or req_row["status"] != states.RequirementStatus.CONFIRMED.value:
            raise requirement_not_confirmed()
        prop_row = (
            conn.execute(
                select(proposals).where(
                    p.tenant_id == actor.tenant_id,
                    p.opportunity_id == opportunity_id,
                    p.rev == base_prop_rev,
                )
            )
            .mappings()
            .first()
        )
        if prop_row is None:
            raise not_found()
        match = find_match_by_id(conn, actor.tenant_id, base_match_id)
        if match is None or match["opportunity_id"] != opportunity_id:
            raise not_found()
        return req_row, prop_row, base_match_id

    latest_req = (
        conn.execute(
            select(requirements)
            .where(
                r.tenant_id == actor.tenant_id,
                r.opportunity_id == opportunity_id,
            )
            .order_by(r.rev.desc())
            .limit(1)
        )
        .mappings()
        .first()
    )
    if latest_req is None or latest_req["status"] != states.RequirementStatus.CONFIRMED.value:
        raise requirement_not_confirmed()
    if provided_req:
        assert changes.requirement_rev is not None
        if changes.requirement_rev != int(latest_req["rev"]):
            raise version_mismatch()
        req_row = latest_req
    else:
        req_row = (
            conn.execute(
                select(requirements).where(
                    r.tenant_id == actor.tenant_id,
                    r.opportunity_id == opportunity_id,
                    r.rev == base_req_rev,
                )
            )
            .mappings()
            .first()
        )
        if req_row is None or req_row["status"] != states.RequirementStatus.CONFIRMED.value:
            raise requirement_not_confirmed()
    effective_req_rev = int(req_row["rev"])
    latest_prop = (
        conn.execute(
            select(proposals)
            .where(p.tenant_id == actor.tenant_id, p.opportunity_id == opportunity_id)
            .order_by(p.rev.desc())
            .limit(1)
        )
        .mappings()
        .first()
    )
    if latest_prop is None:
        raise not_found()
    if provided_prop:
        assert changes.proposal_rev is not None
        if changes.proposal_rev != int(latest_prop["rev"]):
            raise version_mismatch()
        prop_row = latest_prop
    else:
        prop_row = (
            conn.execute(
                select(proposals).where(
                    p.tenant_id == actor.tenant_id,
                    p.opportunity_id == opportunity_id,
                    p.rev == base_prop_rev,
                )
            )
            .mappings()
            .first()
        )
        if prop_row is None:
            raise not_found()
    if int(prop_row["requirement_rev"]) != effective_req_rev:
        raise version_mismatch()
    if provided_match:
        assert changes.match_id is not None
        match = find_match_by_id(conn, actor.tenant_id, changes.match_id)
        if match is None or match["opportunity_id"] != opportunity_id:
            raise not_found()
        if (
            match["id"] != prop_row["match_id"]
            or int(match["requirement_rev"]) != effective_req_rev
        ):
            raise version_mismatch()
        effective_match_id = changes.match_id
    else:
        effective_match_id = base_match_id
        if effective_match_id != str(prop_row["match_id"]):
            raise version_mismatch()
        match = find_match_by_id(conn, actor.tenant_id, effective_match_id)
        if match is None or match["opportunity_id"] != opportunity_id:
            raise not_found()
        if int(match["requirement_rev"]) != effective_req_rev:
            raise version_mismatch()
    return req_row, prop_row, effective_match_id


def _stored_line_rows(
    conn: Connection, tenant_id: str, quote_id: str, quote_rev: int
) -> list[Mapping[Any, Any]]:
    ql = quote_lines.c
    rows = (
        conn.execute(
            select(quote_lines)
            .where(
                ql.tenant_id == tenant_id,
                ql.quote_id == quote_id,
                ql.quote_rev == quote_rev,
            )
            .order_by(ql.line_no.asc())
        )
        .mappings()
        .all()
    )
    return list(rows)


def _citations_for_row(conn: Connection, tenant_id: str, row: Mapping[Any, Any]) -> list[Any]:
    p = proposals.c
    raw = conn.scalar(
        select(p.citations).where(
            p.tenant_id == tenant_id,
            p.opportunity_id == row["opportunity_id"],
            p.rev == row["proposal_rev"],
        )
    )
    return raw if isinstance(raw, list) else []


def _cancel_pending_rounds(
    conn: Connection,
    actor: Member,
    quote_id: str,
    quote_rev: int,
    *,
    db_now: datetime,
    trace_id: str,
) -> None:
    rr = review_rounds.c
    rows = (
        conn.execute(
            select(review_rounds)
            .where(
                rr.tenant_id == actor.tenant_id,
                rr.quote_id == quote_id,
                rr.quote_rev == quote_rev,
                rr.status == states.ReviewRoundStatus.PENDING.value,
            )
            .order_by(rr.round_no.asc())
            .with_for_update()
        )
        .mappings()
        .all()
    )
    rt = review_tasks.c
    for round_row in rows:
        round_id = str(round_row["id"])
        conn.execute(
            update(review_rounds)
            .where(rr.tenant_id == actor.tenant_id, rr.id == round_id)
            .values(
                status=states.ReviewRoundStatus.CANCELLED.value,
                resolved_at=db_now,
                row_version=rr.row_version + 1,
                updated_at=db_now,
            )
        )
        conn.execute(
            update(review_tasks)
            .where(
                rt.tenant_id == actor.tenant_id,
                rt.round_id == round_id,
                rt.status == states.ReviewTaskStatus.PENDING.value,
            )
            .values(
                status=states.ReviewTaskStatus.CANCELLED.value,
                row_version=rt.row_version + 1,
            )
        )
        audit.record_audit(
            conn,
            actor,
            "review.round_cancelled",
            round_id,
            trace_id,
            {
                "quote_id": quote_id,
                "quote_rev": quote_rev,
                "round_no": int(round_row["round_no"]),
                "cause": "superseded",
                "cancelled_at": iso_z(db_now),
            },
        )


def _revision_approval_invalidated(
    conn: Connection, tenant_id: str, quote_id: str, quote_rev: int
) -> bool:
    r = review_rounds.c
    found = conn.scalar(
        select(r.id)
        .where(
            r.tenant_id == tenant_id,
            r.quote_id == quote_id,
            r.quote_rev == quote_rev,
            r.status.in_(
                (
                    states.ReviewRoundStatus.CANCELLED.value,
                    states.ReviewRoundStatus.APPROVED.value,
                )
            ),
        )
        .limit(1)
    )
    return found is not None


def revise_quote(
    conn: Connection,
    actor: Member,
    quote_id: str,
    *,
    payload: Mapping[str, Any] | QuoteRevision,
    idempotency_key: str,
    if_match: str | None,
    trace_id: str,
    quote_valid_days: int,
) -> QuoteResult:
    """E07: create rev=base+1 on the same quote_id, superseding the source revision."""
    data = parse_model(QuoteRevision, payload)
    _reject_explicit_null_changes(data.changes)
    q = quotes.c
    first = (
        conn.execute(
            select(quotes)
            .where(q.tenant_id == actor.tenant_id, q.id == quote_id)
            .order_by(q.rev.desc())
            .limit(1)
        )
        .mappings()
        .first()
    )
    if actor.role != "sales":
        if actor.role in states.REVIEWER_ROLES:
            assigned = conn.scalar(
                select(review_tasks.c.id)
                .where(
                    review_tasks.c.tenant_id == actor.tenant_id,
                    review_tasks.c.assignee_id == actor.user_id,
                    review_tasks.c.quote_id == quote_id,
                )
                .limit(1)
            )
            if assigned is not None:
                raise forbidden()
        raise not_found()
    if first is None:
        raise not_found()
    opportunity_id = str(first["opportunity_id"])
    require_sales_owner(conn, actor, opportunity_id)
    expected_row_version = parse_if_match(if_match)

    changes = data.changes
    provided_discount = "discount_requested" in changes.model_fields_set
    normalized_changes: dict[str, Any] = {}
    discount_value: Decimal | None = None
    if provided_discount:
        assert changes.discount_requested is not None
        discount_value = Decimal(changes.discount_requested)
        if approval.discount_out_of_range(discount_value):
            raise discount_out_of_range()
        normalized_changes["discount_requested"] = pricing.format_rate(discount_value)
    if "requirement_rev" in changes.model_fields_set:
        normalized_changes["requirement_rev"] = changes.requirement_rev
    if "proposal_rev" in changes.model_fields_set:
        normalized_changes["proposal_rev"] = changes.proposal_rev
    if "match_id" in changes.model_fields_set:
        normalized_changes["match_id"] = changes.match_id
    digest = idempotency.request_hash(
        {"base_rev": data.base_rev, "changes": normalized_changes, "reason": data.reason}
    )
    opportunity = require_sales_owner(conn, actor, opportunity_id, lock=True)
    latest = (
        conn.execute(
            select(quotes)
            .where(q.tenant_id == actor.tenant_id, q.id == quote_id)
            .order_by(q.rev.desc())
            .limit(1)
            .with_for_update()
        )
        .mappings()
        .first()
    )
    if latest is None:
        raise not_found()
    cached = idempotency.reserve(
        conn,
        actor,
        operation="quote.revise",
        route=_QUOTE_REVISION_ROUTE,
        resource_id=quote_id,
        key=idempotency_key,
        digest=digest,
    )
    if cached is not None:
        return QuoteResult(
            cached.status_code,
            cached.body,
            f'"{cached.body["quote"]["row_version"]}"',
        )
    if expected_row_version != int(latest["row_version"]):
        raise version_mismatch()
    if data.base_rev != int(latest["rev"]):
        raise version_mismatch()

    db_now, valid_until = _db_window(conn, quote_valid_days)
    source_row = expiry.expire_quote_if_needed(
        conn, actor, latest, db_now=db_now, trace_id=trace_id
    )
    source_status = str(source_row["status"])
    source_error = states.quote_revision_error(source_status)
    if source_error is not None:
        raise errors.for_code(source_error)
    if provided_discount:
        assert discount_value is not None
        effective_discount = discount_value
    else:
        effective_discount = Decimal(source_row["discount_rate"])
        if approval.discount_out_of_range(effective_discount):
            raise discount_out_of_range()

    req_row, prop_row, effective_match_id = _resolve_revision_refs(
        conn, actor, opportunity_id, latest, changes
    )
    book = _price_book(conn, actor.tenant_id)
    if book is None or not lifecycle.price_book_valid(book, db_now):
        raise price_expired()
    snapshot = _build_snapshot(
        conn, actor, opportunity, req_row, prop_row, book, effective_discount
    )

    new_rev = data.base_rev + 1
    approval_invalidated = states.approval_invalidated_status(source_status)
    from_rev = int(latest["rev"])
    if source_status in states.REVISABLE_ACTIVE_STATUSES:
        conn.execute(
            update(quotes)
            .where(q.tenant_id == actor.tenant_id, q.id == quote_id, q.rev == from_rev)
            .values(
                status=states.QuoteStatus.SUPERSEDED.value,
                superseded_by_rev=new_rev,
                row_version=q.row_version + 1,
                updated_at=db_now,
            )
        )
        if source_status == states.QuoteStatus.IN_REVIEW.value:
            _cancel_pending_rounds(
                conn, actor, quote_id, from_rev, db_now=db_now, trace_id=trace_id
            )
    elif source_status in states.REVISABLE_TERMINAL_STATUSES:
        conn.execute(
            update(quotes)
            .where(q.tenant_id == actor.tenant_id, q.id == quote_id, q.rev == from_rev)
            .values(
                superseded_by_rev=new_rev,
                row_version=q.row_version + 1,
                updated_at=db_now,
            )
        )
    else:
        raise state_conflict()

    new_row = (
        conn.execute(
            insert(quotes)
            .values(
                tenant_id=actor.tenant_id,
                id=quote_id,
                rev=new_rev,
                base_rev=data.base_rev,
                opportunity_id=opportunity_id,
                status=states.QuoteStatus.DRAFT.value,
                requirement_rev=snapshot.requirement_rev,
                proposal_rev=snapshot.proposal_rev,
                match_id=effective_match_id,
                price_book_id=snapshot.price_book_id,
                release_id=reference_data.RELEASE_ID,
                approval_policy_version=reference_data.APPROVAL_POLICY_VERSION,
                template_version=reference_data.TEMPLATE_VERSION,
                currency=snapshot.currency,
                budget_incl_tax=snapshot.budget,
                discount_rate=snapshot.discount,
                tax_rate=snapshot.tax_rate,
                rounding=snapshot.rounding,
                quantum=snapshot.quantum,
                subtotal_excl_tax=snapshot.priced.subtotal_excl_tax,
                net_total=snapshot.priced.net_total,
                tax_total=snapshot.priced.tax_total,
                gross_total=snapshot.priced.gross_total,
                over_budget_by=snapshot.priced.over_budget_by,
                can_submit=snapshot.priced.can_submit,
                blockers=[dict(item) for item in snapshot.priced.blockers],
                required_roles=list(snapshot.priced.required_roles),
                content_hash=snapshot.content_hash,
                valid_until=valid_until,
                change_reason=data.reason,
                submitted_by=None,
                submitted_at=None,
                superseded_by_rev=None,
                created_by=actor.user_id,
                row_version=1,
            )
            .returning(quotes)
        )
        .mappings()
        .one()
    )
    _insert_quote_lines(conn, actor, quote_id, new_rev, snapshot.priced)
    conn.execute(
        update(opportunities)
        .where(
            opportunities.c.tenant_id == actor.tenant_id,
            opportunities.c.id == opportunity_id,
        )
        .values(updated_at=db_now)
    )

    new_lines_payload = [_priced_line_payload(line) for line in snapshot.priced.lines]
    source_lines = _stored_line_rows(conn, actor.tenant_id, quote_id, from_rev)
    comparison_body = comparison.build_comparison(
        quote_id=quote_id,
        opportunity_id=opportunity_id,
        from_row=_mapping(source_row),
        to_row=_mapping(new_row),
        from_lines=[_mapping(line) for line in source_lines],
        to_lines=new_lines_payload,
        from_citations=_citation_mappings(_citations_for_row(conn, actor.tenant_id, latest)),
        to_citations=_citation_mappings(snapshot.citations),
        old_status=source_status,
        new_status=states.QuoteStatus.DRAFT.value,
        approval_invalidated=approval_invalidated,
    )
    quote_detail = _quote_detail(new_row, lines=new_lines_payload, citations=snapshot.citations)
    response_body: dict[str, Any] = {
        "quote": quote_detail,
        "comparison": comparison_body,
        "approval_invalidated": approval_invalidated,
    }
    audit.record_audit(
        conn,
        actor,
        "quote.revised",
        quote_id,
        trace_id,
        {
            "opportunity_id": opportunity_id,
            "base_revision": from_rev,
            "revision": new_rev,
            "content_hash": snapshot.content_hash,
            "discount_rate": pricing.format_rate(snapshot.discount),
            "gross_total": pricing.format_money(snapshot.priced.gross_total),
            "approval_invalidated": approval_invalidated,
        },
    )
    idempotency.store(
        conn,
        actor,
        operation="quote.revise",
        route=_QUOTE_REVISION_ROUTE,
        resource_id=quote_id,
        key=idempotency_key,
        status_code=201,
        body=response_body,
    )
    return QuoteResult(201, response_body, f'"{new_row["row_version"]}"')


def compare_quotes(
    conn: Connection,
    actor: Member,
    quote_id: str,
    *,
    from_rev: int | None = None,
    to_rev: int | None = None,
    trace_id: str = "",
) -> CompareResult:
    """E07 line comparison with strict sales/finance/technical role cropping."""
    q = quotes.c
    if actor.role == "sales":
        found = conn.execute(
            select(q.opportunity_id)
            .where(q.tenant_id == actor.tenant_id, q.id == quote_id)
            .order_by(q.rev.desc())
            .limit(1)
        ).first()
        if found is None:
            raise not_found()
        opportunity_id = str(found[0])
        owner_id = conn.scalar(
            select(opportunities.c.owner_id).where(
                opportunities.c.tenant_id == actor.tenant_id,
                opportunities.c.id == opportunity_id,
            )
        )
        if owner_id != actor.user_id:
            raise not_found()
        view_role = "sales"
    elif actor.role in states.REVIEWER_ROLES:
        assigned = conn.scalar(
            select(review_tasks.c.id)
            .where(
                review_tasks.c.tenant_id == actor.tenant_id,
                review_tasks.c.assignee_id == actor.user_id,
                review_tasks.c.quote_id == quote_id,
            )
            .limit(1)
        )
        if assigned is None:
            raise not_found()
        view_role = actor.role
    else:
        raise not_found()

    if from_rev is None and to_rev is None:
        max_rev = conn.scalar(
            select(func.max(q.rev)).where(q.tenant_id == actor.tenant_id, q.id == quote_id)
        )
        if max_rev is None:
            raise not_found()
        if int(max_rev) < 2:
            raise state_conflict()
        target_from = int(max_rev) - 1
        target_to = int(max_rev)
    elif from_rev is None:
        raise invalid_request(("from_rev",))
    elif to_rev is None:
        raise invalid_request(("to_rev",))
    else:
        if from_rev < 1:
            raise invalid_request(("from_rev",))
        if to_rev < 1:
            raise invalid_request(("to_rev",))
        if from_rev >= to_rev:
            raise invalid_request(("from_rev", "to_rev"))
        target_from = from_rev
        target_to = to_rev

    rows: dict[int, dict[str, Any]] = {}
    for rev in sorted({target_from, target_to}, reverse=True):
        row = (
            conn.execute(
                select(quotes)
                .where(
                    q.tenant_id == actor.tenant_id,
                    q.id == quote_id,
                    q.rev == rev,
                )
                .with_for_update()
            )
            .mappings()
            .first()
        )
        if row is None:
            raise not_found()
        rows[rev] = dict(row)
    db_now = expiry.database_now(conn)
    for rev in sorted(rows):
        rows[rev] = expiry.expire_quote_if_needed(
            conn, actor, rows[rev], db_now=db_now, trace_id=trace_id
        )
    from_row = rows[target_from]
    to_row = rows[target_to]
    from_lines = _stored_line_rows(conn, actor.tenant_id, quote_id, target_from)
    to_lines = _stored_line_rows(conn, actor.tenant_id, quote_id, target_to)
    # EXPIRED and REJECTED retain their terminal status even when a new revision
    # exists. A historical approval did not end because of that revision.
    superseded = from_row["status"] == states.QuoteStatus.SUPERSEDED.value
    approval_invalidated = superseded and _revision_approval_invalidated(
        conn, actor.tenant_id, quote_id, target_from
    )
    full = comparison.build_comparison(
        quote_id=quote_id,
        opportunity_id=str(to_row["opportunity_id"]),
        from_row=_mapping(from_row),
        to_row=_mapping(to_row),
        from_lines=[_mapping(line) for line in from_lines],
        to_lines=[_mapping(line) for line in to_lines],
        from_citations=_citation_mappings(_citations_for_row(conn, actor.tenant_id, from_row)),
        to_citations=_citation_mappings(_citations_for_row(conn, actor.tenant_id, to_row)),
        old_status=str(from_row["status"]),
        new_status=str(to_row["status"]),
        approval_invalidated=approval_invalidated,
    )
    return CompareResult(200, comparison.crop_comparison(full, view_role))


def _round_progress(
    conn: Connection, tenant_id: str, quote_id: str, quote_rev: int, *, status: str
) -> dict[str, Any] | None:
    """Sales progress view filled per quote status (contract §2.2.7).

    DRAFT/EXPIRED/SUPERSEDED/APPROVED quotes carry no activity round, so the
    field stays null for them; IN_REVIEW reports the PENDING round and
    REJECTED reports the effective rejection. Internal approval notes and
    passing comments never appear anywhere in the payload.
    """
    if status not in {states.QuoteStatus.IN_REVIEW.value, states.QuoteStatus.REJECTED.value}:
        return None
    rr = review_rounds.c
    rt = review_tasks.c
    rd = review_decisions.c
    pending = (
        conn.execute(
            select(review_rounds)
            .where(
                rr.tenant_id == tenant_id,
                rr.quote_id == quote_id,
                rr.quote_rev == quote_rev,
                rr.status == states.ReviewRoundStatus.PENDING.value,
            )
            .order_by(rr.round_no.desc())
            .limit(1)
        )
        .mappings()
        .first()
    )
    if pending is not None:
        tasks = conn.execute(
            select(
                rt.id,
                rt.required_role,
                rt.assignee_id,
                rt.status,
                rt.decided_at,
            )
            .where(rt.tenant_id == tenant_id, rt.round_id == str(pending["id"]))
            .order_by(
                sa_case(
                    (rt.required_role == "technical", 0),
                    (rt.required_role == "finance", 1),
                    else_=2,
                ),
                rt.id.asc(),
            )
        ).mappings()
        return {
            "current_round": {
                "round_id": str(pending["id"]),
                "round_no": int(pending["round_no"]),
                "status": str(pending["status"]),
                "required_roles": list(pending["required_roles"]),
                "deadline_at": iso_z(pending["deadline_at"]),
                "resolved_at": None,
                "tasks": [
                    {
                        "task_id": str(task["id"]),
                        "required_role": str(task["required_role"]),
                        "assignee_id": str(task["assignee_id"]),
                        "status": str(task["status"]),
                        "decided_at": (
                            iso_z(task["decided_at"]) if task["decided_at"] is not None else None
                        ),
                    }
                    for task in tasks
                ],
                "rejection": None,
            },
            "history": [],
        }
    latest_resolved = (
        conn.execute(
            select(review_rounds)
            .where(
                rr.tenant_id == tenant_id,
                rr.quote_id == quote_id,
                rr.quote_rev == quote_rev,
                rr.status == states.ReviewRoundStatus.REJECTED.value,
            )
            .order_by(rr.round_no.desc())
            .limit(1)
        )
        .mappings()
        .first()
    )
    if latest_resolved is None:
        return None
    decision = (
        conn.execute(
            select(rd.role, rd.reason, rd.decided_at)
            .where(
                rd.tenant_id == tenant_id,
                rd.round_id == str(latest_resolved["id"]),
                rd.verdict == states.ReviewVerdict.REJECT.value,
            )
            .order_by(rd.decided_at.asc(), rd.id.asc())
            .limit(1)
        )
        .mappings()
        .first()
    )
    rejection = None
    if decision is not None:
        rejection = {
            "role": str(decision["role"]),
            "reason": str(decision["reason"]),
            "decided_at": iso_z(decision["decided_at"]),
        }
    history = conn.execute(
        select(
            rt.id,
            rt.required_role,
            rt.assignee_id,
            rt.status,
            rt.decided_at,
        )
        .where(rt.tenant_id == tenant_id, rt.round_id == str(latest_resolved["id"]))
        .order_by(
            sa_case(
                (rt.required_role == "technical", 0),
                (rt.required_role == "finance", 1),
                else_=2,
            ),
            rt.id.asc(),
        )
    ).mappings()
    return {
        "current_round": {
            "round_id": str(latest_resolved["id"]),
            "round_no": int(latest_resolved["round_no"]),
            "status": str(latest_resolved["status"]),
            "required_roles": list(latest_resolved["required_roles"]),
            "deadline_at": iso_z(latest_resolved["deadline_at"]),
            "resolved_at": (
                iso_z(latest_resolved["resolved_at"])
                if latest_resolved["resolved_at"] is not None
                else None
            ),
            "tasks": [
                {
                    "task_id": str(task["id"]),
                    "required_role": str(task["required_role"]),
                    "assignee_id": str(task["assignee_id"]),
                    "status": str(task["status"]),
                    "decided_at": (
                        iso_z(task["decided_at"]) if task["decided_at"] is not None else None
                    ),
                }
                for task in history
            ],
            "rejection": rejection,
        },
        "history": [],
    }


def get_quote(
    conn: Connection,
    actor: Member,
    quote_id: str,
    revision: int | None = None,
    *,
    trace_id: str = "",
) -> QuoteResult:
    """GET /v1/quotes/{quote_id}: sales owner 200; assigned reviewers 403; others 404."""
    if actor.role != "sales":
        if actor.role in states.REVIEWER_ROLES:
            assigned = conn.scalar(
                select(review_tasks.c.id)
                .where(
                    review_tasks.c.tenant_id == actor.tenant_id,
                    review_tasks.c.assignee_id == actor.user_id,
                    review_tasks.c.quote_id == quote_id,
                )
                .limit(1)
            )
            if assigned is not None:
                raise forbidden()
        raise not_found()
    q = quotes.c
    query = select(quotes).where(q.tenant_id == actor.tenant_id, q.id == quote_id)
    if revision is not None:
        query = query.where(q.rev == revision)
    row = conn.execute(query.order_by(q.rev.desc()).limit(1)).mappings().first()
    if row is None:
        raise not_found()
    owner_id = conn.scalar(
        select(opportunities.c.owner_id).where(
            opportunities.c.tenant_id == actor.tenant_id,
            opportunities.c.id == row["opportunity_id"],
        )
    )
    if owner_id != actor.user_id:
        raise not_found()
    db_now = expiry.database_now(conn)
    current: Mapping[Any, Any] = row
    if expiry.quote_will_expire(conn, row, db_now):
        lock_query = select(quotes).where(q.tenant_id == actor.tenant_id, q.id == quote_id)
        if revision is not None:
            lock_query = lock_query.where(q.rev == revision)
        locked = (
            conn.execute(lock_query.order_by(q.rev.desc()).limit(1).with_for_update())
            .mappings()
            .first()
        )
        if locked is None:
            raise not_found()
        locked_now = expiry.database_now(conn)
        current = expiry.expire_quote_if_needed(
            conn, actor, locked, db_now=locked_now, trace_id=trace_id
        )
    line_rows = _stored_line_rows(conn, actor.tenant_id, quote_id, int(current["rev"]))
    body = _quote_detail(
        current,
        lines=[_stored_line_payload(line) for line in line_rows],
        citations=_citations_for_row(conn, actor.tenant_id, current),
    )
    body["review_progress"] = _round_progress(
        conn, actor.tenant_id, quote_id, int(current["rev"]), status=str(current["status"])
    )
    return QuoteResult(200, body, f'"{current["row_version"]}"')

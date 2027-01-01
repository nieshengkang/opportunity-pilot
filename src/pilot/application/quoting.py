"""E06 quote creation and sales quote detail reads over frozen PL-01 snapshots."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, cast
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, StrictInt
from sqlalchemy import Connection, func, insert, select, text, update

from pilot.adapters.tables import (
    opportunities,
    price_books,
    price_items,
    proposals,
    quote_lines,
    quotes,
    review_tasks,
)
from pilot.application import audit, idempotency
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
    not_found,
    price_expired,
    quote_exists,
    unavailable,
    version_mismatch,
)
from pilot.application.opportunities import require_sales_owner
from pilot.application.serialization import iso_z
from pilot.application.validation import parse_model
from pilot.domain import approval, content_hash, pricing, reference_data, states

__all__ = ["QuoteCreate", "QuoteResult", "create_quote", "get_quote"]

_QUOTE_CREATE_ROUTE = "/v1/opportunities/{opportunity_id}/quotes"
_DISCOUNT_PATTERN = r"^(0|[1-9][0-9]{0,5})(\.[0-9]{1,6})?$"


class QuoteCreate(BaseModel):
    """E06 request body; unit prices, totals and lines are server-owned only."""

    model_config = ConfigDict(extra="forbid")
    proposal_rev: StrictInt = Field(ge=1)
    match_id: str = Field(min_length=1, max_length=128)
    discount_requested: str = Field(pattern=_DISCOUNT_PATTERN)


@dataclass(frozen=True)
class QuoteResult:
    status_code: int
    body: dict[str, Any]
    etag: str


def _price_book(conn: Connection, tenant_id: str) -> Mapping[Any, Any] | None:
    b = price_books.c
    return (
        conn.execute(
            select(price_books).where(
                b.tenant_id == tenant_id, b.id == reference_data.PRICE_BOOK_ID
            )
        )
        .mappings()
        .first()
    )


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
    """Read the database UTC clock plus the configured demo quote validity."""
    row = (
        conn.execute(
            text(
                "SELECT now() AS db_now, now() + make_interval(days => :days) AS valid_until"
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
    if not (book["effective_from"] <= db_now < book["effective_to"]):
        raise price_expired()
    prices = _unit_prices(conn, actor.tenant_id, reference_data.PRICE_BOOK_ID)
    catalog = load_catalog(conn, actor.tenant_id)
    capacity_per_controller = catalog["CTRL"]["capacity_per_controller"]
    if type(capacity_per_controller) is not int or capacity_per_controller <= 0:
        raise unavailable()

    fields = requirement_fields(latest_req)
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
    raw_citations = proposal["citations"]
    citations: list[Any] = raw_citations if isinstance(raw_citations, list) else []
    payout = content_hash.build_quote_hash_payload(
        requirement_rev=requirement_rev,
        proposal_rev=int(proposal["rev"]),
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
    content_hash_hex = content_hash.quote_content_hash(payout)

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
                requirement_rev=requirement_rev,
                proposal_rev=int(proposal["rev"]),
                match_id=data.match_id,
                price_book_id=str(book["id"]),
                release_id=reference_data.RELEASE_ID,
                approval_policy_version=reference_data.APPROVAL_POLICY_VERSION,
                template_version=reference_data.TEMPLATE_VERSION,
                currency=currency,
                budget_incl_tax=budget,
                discount_rate=discount,
                tax_rate=tax_rate,
                rounding=rounding,
                quantum=quantum,
                subtotal_excl_tax=priced.subtotal_excl_tax,
                net_total=priced.net_total,
                tax_total=priced.tax_total,
                gross_total=priced.gross_total,
                over_budget_by=priced.over_budget_by,
                can_submit=priced.can_submit,
                blockers=[dict(item) for item in priced.blockers],
                required_roles=list(priced.required_roles),
                content_hash=content_hash_hex,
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
    conn.execute(
        insert(quote_lines),
        [
            {
                "tenant_id": actor.tenant_id,
                "quote_id": quote_id,
                "quote_rev": 1,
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
    conn.execute(
        update(opportunities)
        .where(opportunities.c.tenant_id == actor.tenant_id, opportunities.c.id == opportunity_id)
        .values(updated_at=func.now())
    )
    body = _quote_detail(
        quote_row,
        lines=[_priced_line_payload(line) for line in priced.lines],
        citations=citations,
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
            "content_hash": content_hash_hex,
            "discount_rate": pricing.format_rate(discount),
            "gross_total": pricing.format_money(priced.gross_total),
            "required_roles": list(priced.required_roles),
            "can_submit": priced.can_submit,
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


def get_quote(
    conn: Connection, actor: Member, quote_id: str, revision: int | None = None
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
    ql = quote_lines.c
    line_rows = (
        conn.execute(
            select(quote_lines)
            .where(
                ql.tenant_id == actor.tenant_id,
                ql.quote_id == quote_id,
                ql.quote_rev == row["rev"],
            )
            .order_by(ql.line_no.asc())
        )
        .mappings()
        .all()
    )
    p = proposals.c
    raw_citations = conn.scalar(
        select(p.citations).where(
            p.tenant_id == actor.tenant_id,
            p.opportunity_id == row["opportunity_id"],
            p.rev == row["proposal_rev"],
        )
    )
    citations: list[Any] = raw_citations if isinstance(raw_citations, list) else []
    body = _quote_detail(
        row,
        lines=[_stored_line_payload(line) for line in line_rows],
        citations=citations,
    )
    return QuoteResult(200, body, f'"{row["row_version"]}"')

"""E06 quote creation, E07 revisions/compare and GET /v1/quotes/{quote_id}."""

from typing import Annotated, Any

from fastapi import APIRouter, Header, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from pilot.api.catalog import Citation
from pilot.api.opportunities import Key, Principal, transaction
from pilot.application import quoting as service
from pilot.application.quoting import QuoteCreate, QuoteRevision
from pilot.config import Settings

router = APIRouter(prefix="/v1", tags=["报价"])


class BlockerOut(BaseModel):
    code: str
    message: str
    over_budget_by: str


class QuoteLineOut(BaseModel):
    line_no: int
    sku: str
    name: str
    qty: int
    unit_price_excl_tax: str
    line_subtotal_excl_tax: str
    net: str
    tax: str
    gross: str


class QuoteDetailOut(BaseModel):
    quote_id: str
    opportunity_id: str
    revision: int
    base_revision: int | None
    status: str
    requirement_rev: int
    proposal_rev: int
    match_id: str
    price_version: str
    release_id: str
    approval_policy_version: str
    template_version: str
    currency: str
    budget_incl_tax: str
    discount_rate: str
    tax_rate: str
    rounding: str
    quantum: str
    subtotal_excl_tax: str
    net_total: str
    tax_total: str
    gross_total: str
    over_budget_by: str
    can_submit: bool
    blockers: list[BlockerOut]
    required_roles: list[str]
    content_hash: str
    valid_until: str
    change_reason: str | None
    submitted_by: str | None
    submitted_at: str | None
    superseded_by_rev: int | None
    row_version: int
    created_by: str
    created_at: str
    updated_at: str
    lines: list[QuoteLineOut]
    citations: list[Citation]
    review_progress: dict[str, Any] | None


class MoneyDeltaOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    from_value: str | None = Field(alias="from")
    to: str | None
    delta: str | None


class QtyDeltaOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    from_value: int | None = Field(alias="from")
    to: int | None
    delta: int | None


class BoolPairOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    from_value: bool = Field(alias="from")
    to: bool


class RolesPairOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    from_value: list[str] = Field(alias="from")
    to: list[str]


class RevisionPairOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    from_value: int = Field(alias="from")
    to: int


class TotalsOut(BaseModel):
    budget_incl_tax: str | None
    subtotal_excl_tax: MoneyDeltaOut | None
    net_total: MoneyDeltaOut | None
    tax_total: MoneyDeltaOut | None
    gross_total: MoneyDeltaOut | None
    over_budget_by: MoneyDeltaOut | None
    can_submit: BoolPairOut


class ComparedLineOut(BaseModel):
    line_no: int
    sku: str
    name: str
    change: str
    qty: QtyDeltaOut
    unit_price_excl_tax: MoneyDeltaOut | None
    line_subtotal_excl_tax: MoneyDeltaOut | None
    net: MoneyDeltaOut | None
    tax: MoneyDeltaOut | None
    gross: MoneyDeltaOut | None


class FlatLineOut(BaseModel):
    line_no: int
    sku: str
    name: str
    qty: int
    unit_price_excl_tax: str | None
    line_subtotal_excl_tax: str | None
    net: str | None
    tax: str | None
    gross: str | None


class ComparisonOut(BaseModel):
    quote_id: str
    opportunity_id: str
    from_revision: int
    to_revision: int
    old_status: str
    new_status: str
    approval_invalidated: bool
    currency: str
    discount_rate: MoneyDeltaOut | None
    required_roles: RolesPairOut
    totals: TotalsOut
    lines: list[ComparedLineOut]
    added_lines: list[FlatLineOut]
    removed_lines: list[FlatLineOut]
    requirement_rev: RevisionPairOut
    proposal_rev: RevisionPairOut
    evidence_changed: bool


class QuoteRevisionOut(BaseModel):
    quote: QuoteDetailOut
    comparison: ComparisonOut
    approval_invalidated: bool


@router.post(
    "/opportunities/{opportunity_id}/quotes", status_code=201, response_model=QuoteDetailOut
)
def create_quote(
    request: Request,
    response: Response,
    identity: Principal,
    opportunity_id: str,
    body: QuoteCreate,
    key: Key,
) -> QuoteDetailOut:
    settings: Settings = request.app.state.settings
    with transaction(request, identity) as (conn, actor):
        result = service.create_quote(
            conn,
            actor,
            opportunity_id,
            payload=body,
            idempotency_key=key,
            trace_id=request.state.trace_id,
            quote_valid_days=settings.quote_valid_days,
        )
        validated = QuoteDetailOut.model_validate(result.body)
        response.status_code = result.status_code
        response.headers["ETag"] = result.etag
        return validated


@router.get("/quotes/{quote_id}", response_model=QuoteDetailOut)
def read_quote(
    request: Request,
    response: Response,
    identity: Principal,
    quote_id: str,
    revision: Annotated[int | None, Query(ge=1)] = None,
) -> QuoteDetailOut:
    with transaction(request, identity) as (conn, actor):
        result = service.get_quote(conn, actor, quote_id, revision, trace_id=request.state.trace_id)
        validated = QuoteDetailOut.model_validate(result.body)
        response.headers["ETag"] = result.etag
        return validated


@router.post("/quotes/{quote_id}/revisions", status_code=201, response_model=QuoteRevisionOut)
def revise_quote(
    request: Request,
    response: Response,
    identity: Principal,
    quote_id: str,
    body: QuoteRevision,
    key: Key,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> QuoteRevisionOut:
    settings: Settings = request.app.state.settings
    with transaction(request, identity) as (conn, actor):
        result = service.revise_quote(
            conn,
            actor,
            quote_id,
            payload=body,
            idempotency_key=key,
            if_match=if_match,
            trace_id=request.state.trace_id,
            quote_valid_days=settings.quote_valid_days,
        )
        validated = QuoteRevisionOut.model_validate(result.body)
        response.status_code = result.status_code
        response.headers["ETag"] = result.etag
        return validated


@router.get("/quotes/{quote_id}/compare", response_model=ComparisonOut)
def compare_quotes(
    request: Request,
    identity: Principal,
    quote_id: str,
    from_rev: Annotated[int | None, Query(ge=1)] = None,
    to_rev: Annotated[int | None, Query(ge=1)] = None,
) -> ComparisonOut:
    with transaction(request, identity) as (conn, actor):
        result = service.compare_quotes(
            conn,
            actor,
            quote_id,
            from_rev=from_rev,
            to_rev=to_rev,
            trace_id=request.state.trace_id,
        )
        return ComparisonOut.model_validate(result.body)

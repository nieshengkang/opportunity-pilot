"""E06 quote creation and GET /v1/quotes/{quote_id} with row-version ETags."""

from typing import Annotated, Any

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel

from pilot.api.catalog import Citation
from pilot.api.opportunities import Key, Principal, transaction
from pilot.application import quoting as service
from pilot.application.quoting import QuoteCreate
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
        result = service.get_quote(conn, actor, quote_id, revision)
        validated = QuoteDetailOut.model_validate(result.body)
        response.headers["ETag"] = result.etag
        return validated

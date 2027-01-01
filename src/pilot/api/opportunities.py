"""Versioned HTTP boundary. No user-supplied ownership or access scope is accepted."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from pydantic import BaseModel
from sqlalchemy import Connection, Engine

from pilot.api.identity import Identity, current_identity
from pilot.application import opportunities as service
from pilot.application.errors import unavailable
from pilot.application.opportunities import CreateOpportunity

router = APIRouter(prefix="/v1", tags=["商机与待办"])
Principal = Annotated[Identity, Depends(current_identity)]
Key = Annotated[str, Header(alias="Idempotency-Key", pattern=r"^[!-~]{1,128}$")]


class OpportunitySummary(BaseModel):
    id: str
    tenant_id: str
    account_id: str
    owner_id: str
    title: str
    budget_incl_tax: str
    currency: str
    status: str
    row_version: int
    revision: int
    message_id: str | None
    created_at: str


class OpportunityCreated(OpportunitySummary):
    updated_at: str


class LatestQuoteSummary(BaseModel):
    quote_id: str
    revision: int
    status: str
    gross_total: str
    discount_rate: str
    can_submit: bool
    valid_until: str


class OpportunityDetail(OpportunityCreated):
    raw_request: str | None
    latest_quote_id: str | None
    latest_quote_rev: int | None
    quote_status: str | None
    latest_quote_summary: LatestQuoteSummary | None


class Page(BaseModel):
    items: list[OpportunitySummary]
    limit: int
    offset: int


class ReviewTask(BaseModel):
    id: str
    tenant_id: str
    opportunity_id: str
    assignee_id: str
    status: str


@contextmanager
def transaction(
    request: Request, identity: Identity
) -> Iterator[tuple[Connection, service.Member]]:
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise unavailable()
    with engine.begin() as conn:
        yield conn, service.member(conn, identity.tenant_id, identity.user_id)


@router.get("/opportunities", response_model=Page)
def index(
    request: Request,
    identity: Principal,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    account_id: Annotated[
        str | None, Query(min_length=1, max_length=128, pattern=r"^[^\x00-\x1f]+$")
    ] = None,
) -> dict[str, Any]:
    with transaction(request, identity) as (conn, actor):
        return {
            "items": service.list_visible(conn, actor, limit, offset, account_id=account_id),
            "limit": limit,
            "offset": offset,
        }


@router.get("/opportunities/{opportunity_id}", response_model=OpportunityDetail)
def read(
    request: Request, response: Response, identity: Principal, opportunity_id: str
) -> dict[str, Any]:
    with transaction(request, identity) as (conn, actor):
        result = service.fetch_one(conn, actor, opportunity_id)
        response.headers["ETag"] = f'"{result["row_version"]}"'
        return result


@router.get("/review-tasks/{task_id}", response_model=ReviewTask)
def task(request: Request, identity: Principal, task_id: str) -> dict[str, Any]:
    with transaction(request, identity) as (conn, actor):
        return service.assigned_task(conn, actor, task_id)


@router.post("/opportunities", status_code=201, response_model=OpportunityCreated)
def create(
    request: Request,
    response: Response,
    identity: Principal,
    body: CreateOpportunity,
    key: Key,
) -> dict[str, Any]:
    with transaction(request, identity) as (conn, actor):
        result = service.create_opportunity(conn, actor, key, request.state.trace_id, payload=body)
        # Validate the response before the database transaction can commit.
        OpportunityCreated.model_validate(result)
        response.headers["ETag"] = f'"{result["row_version"]}"'
        return result

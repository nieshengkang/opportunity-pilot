"""Versioned HTTP boundary. No user-supplied ownership or access scope is accepted."""

from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Connection, Engine

from pilot.api.identity import Identity, current_identity
from pilot.application import opportunities as service
from pilot.application.errors import unavailable

router = APIRouter(prefix="/v1", tags=["商机与待办"])
Principal = Annotated[Identity, Depends(current_identity)]
Key = Annotated[str, Header(alias="Idempotency-Key", pattern=r"^[!-~]{1,128}$")]


class CreateOpportunity(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    account_id: str = Field(min_length=1, max_length=128, pattern=r"^[^\x00-\x1f]+$")
    title: str = Field(min_length=1, max_length=200, pattern=r"^[^\x00-\x1f]+$")
    budget_incl_tax: str = Field(pattern=r"^(0|[1-9][0-9]{0,15})(\.[0-9]{1,2})?$")
    currency: Literal["CNY"]


class Opportunity(BaseModel):
    id: str
    tenant_id: str
    account_id: str
    owner_id: str
    title: str
    budget_incl_tax: str
    currency: str
    status: str
    row_version: int
    created_at: str


class Page(BaseModel):
    items: list[Opportunity]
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
) -> dict[str, Any]:
    with transaction(request, identity) as (conn, actor):
        return {
            "items": service.list_visible(conn, actor, limit, offset),
            "limit": limit,
            "offset": offset,
        }


@router.get("/opportunities/{opportunity_id}", response_model=Opportunity)
def read(request: Request, identity: Principal, opportunity_id: str) -> dict[str, Any]:
    with transaction(request, identity) as (conn, actor):
        return service.fetch_one(conn, actor, opportunity_id)


@router.get("/review-tasks/{task_id}", response_model=ReviewTask)
def task(request: Request, identity: Principal, task_id: str) -> dict[str, Any]:
    with transaction(request, identity) as (conn, actor):
        return service.assigned_task(conn, actor, task_id)


@router.post("/opportunities", status_code=201, response_model=Opportunity)
def create(request: Request, identity: Principal, body: CreateOpportunity, key: Key) -> Opportunity:
    with transaction(request, identity) as (conn, actor):
        result = service.register(
            conn,
            actor,
            key,
            request.state.trace_id,
            account_id=body.account_id,
            title=body.title,
            budget_incl_tax=Decimal(body.budget_incl_tax),
            currency=body.currency,
        )
        # Validate the response before the database transaction can commit.
        return Opportunity.model_validate(result)

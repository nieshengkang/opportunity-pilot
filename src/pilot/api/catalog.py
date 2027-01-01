"""E04/E05 catalog endpoints: product matches and K1 template proposals."""

from typing import Any

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from pilot.api.opportunities import Key, Principal, transaction
from pilot.application import catalog as service
from pilot.application.catalog import MatchCreate, ProposalCreate

router = APIRouter(prefix="/v1", tags=["目录与方案"])


class CapacityResultOut(BaseModel):
    sites: int
    readers_per_controller: int
    site_readers: list[int]
    controllers_by_site: list[int]
    controllers_total: int


class MatchItem(BaseModel):
    sku: str
    name: str
    qty: int
    unit: str


class ProductMatchOut(BaseModel):
    id: str
    opportunity_id: str
    requirement_rev: int
    release_id: str
    capacity_result: CapacityResultOut
    dependency_path: list[list[str]]
    items: list[MatchItem]
    unknowns: list[Any]
    created_at: str


class ProposalSourceRef(BaseModel):
    document_id: str
    page: int
    paragraph: int


class ProposalLine(BaseModel):
    line_no: int
    sku: str
    name: str
    qty: int
    unit: str
    basis: str
    source_refs: list[ProposalSourceRef]


class Citation(BaseModel):
    document_id: str
    release_id: str
    title: str
    page: int
    paragraph: int
    quote: str


class ProposalOut(BaseModel):
    proposal_id: str
    opportunity_id: str
    revision: int
    match_id: str
    requirement_rev: int
    release_id: str
    lines: list[ProposalLine]
    citations: list[Citation]
    created_by: str
    created_at: str


@router.post(
    "/opportunities/{opportunity_id}/matches", status_code=201, response_model=ProductMatchOut
)
def create_match(
    request: Request,
    response: Response,
    identity: Principal,
    opportunity_id: str,
    body: MatchCreate,
    key: Key,
) -> ProductMatchOut:
    with transaction(request, identity) as (conn, actor):
        result = service.create_match(
            conn,
            actor,
            opportunity_id,
            payload=body,
            idempotency_key=key,
            trace_id=request.state.trace_id,
        )
        validated = ProductMatchOut.model_validate(result.body)
        response.status_code = result.status_code
        return validated


@router.post(
    "/opportunities/{opportunity_id}/proposals", status_code=201, response_model=ProposalOut
)
def create_proposal(
    request: Request,
    response: Response,
    identity: Principal,
    opportunity_id: str,
    body: ProposalCreate,
    key: Key,
) -> ProposalOut:
    with transaction(request, identity) as (conn, actor):
        result = service.create_proposal(
            conn,
            actor,
            opportunity_id,
            payload=body,
            idempotency_key=key,
            trace_id=request.state.trace_id,
        )
        validated = ProposalOut.model_validate(result.body)
        response.status_code = result.status_code
        return validated

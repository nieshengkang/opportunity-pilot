"""E02/E03 requirement endpoints: drafts, confirmation and C03 missing fields."""

from typing import Annotated

from fastapi import APIRouter, Header, Query, Request, Response
from pydantic import BaseModel

from pilot.api.opportunities import Key, Principal, transaction
from pilot.application import requirements as service
from pilot.application.requirements import ConfirmInput, DraftInput

router = APIRouter(prefix="/v1", tags=["需求"])


class RequirementFieldsOut(BaseModel):
    site_readers: list[int] | None
    readers_total: int | None
    budget_incl_tax: str | None
    currency: str | None
    needs_platform: bool | None
    needs_install: bool | None
    discount_requested: str | None


class RequirementSourceRef(BaseModel):
    message_id: str
    field: str
    span: str | None


class Requirement(BaseModel):
    requirement_id: str
    opportunity_id: str
    revision: int
    base_revision: int | None
    status: str
    confirmed: bool
    fields: RequirementFieldsOut
    missing: list[str]
    ask_for: list[str]
    source_refs: list[RequirementSourceRef]
    confirmed_by: str | None
    confirmed_at: str | None
    created_by: str
    created_at: str


@router.get("/opportunities/{opportunity_id}/requirements", response_model=Requirement)
def read_requirement(
    request: Request,
    response: Response,
    identity: Principal,
    opportunity_id: str,
    rev: Annotated[int | None, Query(ge=1)] = None,
) -> Requirement:
    with transaction(request, identity) as (conn, actor):
        result = service.get_requirement(conn, actor, opportunity_id, rev)
        response.headers["ETag"] = f'"{result["revision"]}"'
        return Requirement.model_validate(result)


@router.post(
    "/opportunities/{opportunity_id}/requirements/drafts",
    status_code=201,
    response_model=Requirement,
)
def create_draft(
    request: Request,
    response: Response,
    identity: Principal,
    opportunity_id: str,
    body: DraftInput,
    key: Key,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> Requirement:
    with transaction(request, identity) as (conn, actor):
        result = service.save_draft(
            conn,
            actor,
            opportunity_id,
            payload=body,
            idempotency_key=key,
            if_match=if_match,
            trace_id=request.state.trace_id,
        )
        validated = Requirement.model_validate(result.body)
        response.headers["ETag"] = result.etag
        return validated


@router.put("/opportunities/{opportunity_id}/requirements", response_model=Requirement)
def confirm_requirement(
    request: Request,
    response: Response,
    identity: Principal,
    opportunity_id: str,
    body: ConfirmInput,
    key: Key,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> Requirement:
    with transaction(request, identity) as (conn, actor):
        result = service.confirm_requirement(
            conn,
            actor,
            opportunity_id,
            payload=body,
            idempotency_key=key,
            if_match=if_match,
            trace_id=request.state.trace_id,
        )
        validated = Requirement.model_validate(result.body)
        response.headers["ETag"] = result.etag
        return validated

"""E08 HTTP boundary: submit reviews, read tasks and record decisions.

The routes only authenticate, parse headers/query/body and wrap the
application use cases in a transaction; every rule lives in
``pilot.application.reviews`` so the /web pages reuse the same logic.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Header, Query, Request, Response
from pydantic import BaseModel

from pilot.api.opportunities import Key, Principal, transaction
from pilot.application.reviews import (
    DecisionInput,
    ReviewSubmit,
    list_review_tasks,
    read_review_task,
    record_decision,
    submit_review,
)
from pilot.config import Settings

router = APIRouter(prefix="/v1", tags=["审批"])


class SubmitTaskOut(BaseModel):
    task_id: str
    required_role: str
    assignee_id: str
    status: str
    deadline_at: str


class ReviewSubmittedOut(BaseModel):
    round_id: str
    round_no: int
    quote_id: str
    quote_rev: int
    status: str
    content_hash: str
    approval_policy_version: str
    required_roles: list[str]
    deadline_at: str
    resolved_at: str | None
    tasks: list[SubmitTaskOut]
    quote_row_version: int
    run_id: str
    thread_id: str
    run_status: str


class ReviewTaskSummaryOut(BaseModel):
    id: str
    tenant_id: str
    opportunity_id: str
    assignee_id: str
    status: str
    round_id: str | None
    round_no: int | None
    quote_id: str | None
    quote_rev: int | None
    required_role: str | None
    content_hash: str | None
    deadline_at: str | None
    decided_at: str | None
    created_at: str
    row_version: int


class ReviewTaskPageOut(BaseModel):
    items: list[ReviewTaskSummaryOut]
    limit: int
    offset: int


class RoundOut(BaseModel):
    id: str
    quote_id: str
    quote_rev: int
    round_no: int
    status: str
    content_hash: str
    approval_policy_version: str
    required_roles: list[str]
    deadline_at: str
    resolved_at: str | None


class QuoteOut(BaseModel):
    quote_id: str
    revision: int
    status: str
    currency: str
    content_hash: str
    valid_until: str
    row_version: int


class RejectionOut(BaseModel):
    role: str
    reason: str
    decided_at: str


class ResolutionOut(BaseModel):
    outcome: str
    rejection: RejectionOut | None
    resolved_at: str


class ReviewTaskDetailOut(ReviewTaskSummaryOut):
    """§4.2 detail; P1 legacy rows carry null P2 extensions and can_decide=false."""

    round: RoundOut | None
    quote: QuoteOut | None
    snapshot: dict[str, Any] | None
    resolution: ResolutionOut | None
    can_decide: bool


class DecisionTaskOut(BaseModel):
    task_id: str
    required_role: str
    status: str


class DecisionMadeOut(BaseModel):
    task_id: str
    verdict: str
    decided_at: str


class DecisionResultOut(BaseModel):
    round_id: str
    round_no: int
    status: str
    quote_id: str
    quote_rev: int
    quote_status: str
    decision: DecisionMadeOut
    tasks: list[DecisionTaskOut]
    resolved_at: str | None


@router.post("/quotes/{quote_id}/reviews", status_code=201, response_model=ReviewSubmittedOut)
def submit_for_review(
    request: Request,
    response: Response,
    identity: Principal,
    quote_id: str,
    body: ReviewSubmit,
    key: Key,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> ReviewSubmittedOut:
    settings: Settings = request.app.state.settings
    with transaction(request, identity) as (conn, actor):
        result = submit_review(
            conn,
            actor,
            quote_id,
            payload=body,
            idempotency_key=key,
            if_match=if_match,
            trace_id=request.state.trace_id,
            review_deadline_hours=settings.review_deadline_hours,
            job_max_attempts=settings.job_max_attempts,
        )
        validated = ReviewSubmittedOut.model_validate(result.body)
        response.headers["ETag"] = f'"{result.body["quote_row_version"]}"'
        return validated


@router.get("/review-tasks", response_model=ReviewTaskPageOut)
def review_tasks(
    request: Request,
    identity: Principal,
    status: Annotated[
        str,
        Query(pattern=r"^(PENDING|APPROVED|REJECTED|EXPIRED|CANCELLED|ALL)$"),
    ] = "PENDING",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
) -> ReviewTaskPageOut:
    with transaction(request, identity) as (conn, actor):
        result = list_review_tasks(
            conn,
            actor,
            status=status,
            limit=limit,
            offset=offset,
            trace_id=request.state.trace_id,
        )
        return ReviewTaskPageOut.model_validate(result)


@router.get("/review-tasks/{task_id}", response_model=ReviewTaskDetailOut)
def review_task_detail(request: Request, identity: Principal, task_id: str) -> ReviewTaskDetailOut:
    with transaction(request, identity) as (conn, actor):
        result = read_review_task(conn, actor, task_id, trace_id=request.state.trace_id)
        return ReviewTaskDetailOut.model_validate(result)


@router.post("/review-tasks/{task_id}/decisions", response_model=DecisionResultOut)
def decide_review_task(
    request: Request,
    identity: Principal,
    task_id: str,
    body: DecisionInput,
    key: Key,
) -> DecisionResultOut:
    with transaction(request, identity) as (conn, actor):
        result = record_decision(
            conn,
            actor,
            task_id,
            payload=body,
            idempotency_key=key,
            trace_id=request.state.trace_id,
        )
        return DecisionResultOut.model_validate(result.body)

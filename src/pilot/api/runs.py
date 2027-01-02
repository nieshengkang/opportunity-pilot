"""P3 workflow run HTTP boundary: sanitized run detail query (GET /v1/runs/{run_id})."""

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from pilot.api.opportunities import Principal, transaction
from pilot.application.runs import read_run_detail

router = APIRouter(prefix="/v1", tags=["工作流运行"])


class RunDetailOut(BaseModel):
    """Contract §5.1 strictly sanitized run summary (zero raw_request/money/reason fields)."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    thread_id: str
    graph_name: str
    graph_version: str
    status: str
    outcome: str | None
    attempt_no: int
    opportunity_id: str
    quote_id: str
    quote_rev: int
    round_id: str
    round_no: int
    round_status: str
    waiting_roles: list[str]
    last_seq: int
    error_code: str | None
    started_at: str | None
    waiting_since: str | None
    resolved_at: str | None
    created_at: str
    updated_at: str


@router.get("/runs/{run_id}", response_model=RunDetailOut)
def get_run_detail(request: Request, identity: Principal, run_id: str) -> RunDetailOut:
    with transaction(request, identity) as (conn, actor):
        result = read_run_detail(conn, actor, run_id)
        return RunDetailOut.model_validate(result)

"""PostgreSQL Core adapter for P3 workflow runs, events, lease jobs, inbox, outbox and forms."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, cast
from uuid import uuid4

import sqlalchemy as sa
from sqlalchemy import Connection, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from pilot.adapters.tables import (
    inbox,
    jobs,
    outbox,
    review_task_forms,
    run_events,
    workflow_runs,
)
from pilot.domain.states import (
    ACTIVE_WORKFLOW_RUN_STATUSES,
    JobStatus,
    OutboxStatus,
    WorkflowRunStatus,
)
from pilot.domain.workflow import (
    SALES_REVIEW_GRAPH_NAME,
    SALES_REVIEW_GRAPH_VERSION,
    validate_run_event,
)


@dataclass(frozen=True)
class WorkflowRunRow:
    tenant_id: str
    id: str
    thread_id: str
    attempt_no: int
    graph_name: str
    graph_version: str
    subject_type: str
    quote_id: str
    quote_rev: int
    round_id: str
    status: str
    outcome: str | None
    checkpoint_ref: str | None
    live_interrupt_id: str | None
    last_seq: int
    error_code: str | None
    started_at: datetime | None
    waiting_since: datetime | None
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime
    row_version: int


@dataclass(frozen=True)
class RunEventRow:
    id: int
    tenant_id: str
    run_id: str
    seq: int
    event_type: str
    node_name: str | None
    payload: dict[str, Any]
    trace_id: str
    created_at: datetime


@dataclass(frozen=True)
class JobRow:
    tenant_id: str
    id: str
    kind: str
    run_id: str | None
    round_id: str | None
    dedupe_key: str
    payload_ref: dict[str, Any]
    status: str
    attempt: int
    max_attempts: int
    claim_epoch: int
    claimed_by: str | None
    lease_until: datetime | None
    available_at: datetime
    last_error_code: str | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class InboxRow:
    tenant_id: str
    event_key: str
    source: str
    kind: str
    target_type: str
    target_id: str
    actor_id: str
    payload_hash: str
    status: str
    ignore_reason: str | None
    duplicate_count: int
    cached_status: int | None
    cached_response: dict[str, Any] | None
    trace_id: str
    received_at: datetime
    processed_at: datetime


@dataclass(frozen=True)
class OutboxRow:
    tenant_id: str
    id: str
    event_key: str
    kind: str
    run_id: str
    round_id: str
    payload: dict[str, Any]
    status: str
    attempt: int
    available_at: datetime
    dispatched_at: datetime | None
    last_error_code: str | None
    trace_id: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class ReviewTaskFormRow:
    tenant_id: str
    task_id: str
    round_id: str
    required_role: str
    form_schema_version: str
    form_payload: dict[str, Any]
    prepared_by_run_id: str
    created_at: datetime
    updated_at: datetime


def _opt_str(value: Any) -> str | None:
    return str(value) if value is not None else None


def _opt_dt(value: Any) -> datetime | None:
    return cast(datetime, value) if value is not None else None


def _to_workflow_run(row: Mapping[Any, Any]) -> WorkflowRunRow:
    return WorkflowRunRow(
        tenant_id=str(row["tenant_id"]),
        id=str(row["id"]),
        thread_id=str(row["thread_id"]),
        attempt_no=int(row["attempt_no"]),
        graph_name=str(row["graph_name"]),
        graph_version=str(row["graph_version"]),
        subject_type=str(row["subject_type"]),
        quote_id=str(row["quote_id"]),
        quote_rev=int(row["quote_rev"]),
        round_id=str(row["round_id"]),
        status=str(row["status"]),
        outcome=_opt_str(row["outcome"]),
        checkpoint_ref=_opt_str(row["checkpoint_ref"]),
        live_interrupt_id=_opt_str(row["live_interrupt_id"]),
        last_seq=int(row["last_seq"]),
        error_code=_opt_str(row["error_code"]),
        started_at=_opt_dt(row["started_at"]),
        waiting_since=_opt_dt(row["waiting_since"]),
        resolved_at=_opt_dt(row["resolved_at"]),
        created_at=cast(datetime, row["created_at"]),
        updated_at=cast(datetime, row["updated_at"]),
        row_version=int(row["row_version"]),
    )


def _to_run_event(row: Mapping[Any, Any]) -> RunEventRow:
    return RunEventRow(
        id=int(row["id"]),
        tenant_id=str(row["tenant_id"]),
        run_id=str(row["run_id"]),
        seq=int(row["seq"]),
        event_type=str(row["event_type"]),
        node_name=_opt_str(row["node_name"]),
        payload=dict(row["payload"]),
        trace_id=str(row["trace_id"]),
        created_at=cast(datetime, row["created_at"]),
    )


def _to_job(row: Mapping[Any, Any]) -> JobRow:
    return JobRow(
        tenant_id=str(row["tenant_id"]),
        id=str(row["id"]),
        kind=str(row["kind"]),
        run_id=_opt_str(row["run_id"]),
        round_id=_opt_str(row["round_id"]),
        dedupe_key=str(row["dedupe_key"]),
        payload_ref=dict(row["payload_ref"]),
        status=str(row["status"]),
        attempt=int(row["attempt"]),
        max_attempts=int(row["max_attempts"]),
        claim_epoch=int(row["claim_epoch"]),
        claimed_by=_opt_str(row["claimed_by"]),
        lease_until=_opt_dt(row["lease_until"]),
        available_at=cast(datetime, row["available_at"]),
        last_error_code=_opt_str(row["last_error_code"]),
        created_at=cast(datetime, row["created_at"]),
        updated_at=cast(datetime, row["updated_at"]),
    )


def _to_inbox(row: Mapping[Any, Any]) -> InboxRow:
    cached_resp = row["cached_response"]
    return InboxRow(
        tenant_id=str(row["tenant_id"]),
        event_key=str(row["event_key"]),
        source=str(row["source"]),
        kind=str(row["kind"]),
        target_type=str(row["target_type"]),
        target_id=str(row["target_id"]),
        actor_id=str(row["actor_id"]),
        payload_hash=str(row["payload_hash"]),
        status=str(row["status"]),
        ignore_reason=_opt_str(row["ignore_reason"]),
        duplicate_count=int(row["duplicate_count"]),
        cached_status=int(row["cached_status"]) if row["cached_status"] is not None else None,
        cached_response=dict(cached_resp) if isinstance(cached_resp, Mapping) else None,
        trace_id=str(row["trace_id"]),
        received_at=cast(datetime, row["received_at"]),
        processed_at=cast(datetime, row["processed_at"]),
    )


def _to_outbox(row: Mapping[Any, Any]) -> OutboxRow:
    return OutboxRow(
        tenant_id=str(row["tenant_id"]),
        id=str(row["id"]),
        event_key=str(row["event_key"]),
        kind=str(row["kind"]),
        run_id=str(row["run_id"]),
        round_id=str(row["round_id"]),
        payload=dict(row["payload"]),
        status=str(row["status"]),
        attempt=int(row["attempt"]),
        available_at=cast(datetime, row["available_at"]),
        dispatched_at=_opt_dt(row["dispatched_at"]),
        last_error_code=_opt_str(row["last_error_code"]),
        trace_id=str(row["trace_id"]),
        created_at=cast(datetime, row["created_at"]),
        updated_at=cast(datetime, row["updated_at"]),
    )


def _to_review_task_form(row: Mapping[Any, Any]) -> ReviewTaskFormRow:
    return ReviewTaskFormRow(
        tenant_id=str(row["tenant_id"]),
        task_id=str(row["task_id"]),
        round_id=str(row["round_id"]),
        required_role=str(row["required_role"]),
        form_schema_version=str(row["form_schema_version"]),
        form_payload=dict(row["form_payload"]),
        prepared_by_run_id=str(row["prepared_by_run_id"]),
        created_at=cast(datetime, row["created_at"]),
        updated_at=cast(datetime, row["updated_at"]),
    )


def db_clock(conn: Connection) -> datetime:
    """Read PostgreSQL wall clock (CCR-T12: clock_timestamp() instead of transaction now())."""
    return cast(datetime, conn.scalar(text("SELECT clock_timestamp()")))


def new_run_id() -> str:
    return f"RUN-{uuid4().hex}"


def new_thread_id() -> str:
    return f"thr-{uuid4().hex}"


def new_job_id() -> str:
    return f"JOB-{uuid4().hex}"


def new_outbox_id() -> str:
    return f"OUT-{uuid4().hex}"


# ---------------------------------------------------------------------------
# workflow_runs & run_events
# ---------------------------------------------------------------------------


def create_workflow_run(
    conn: Connection,
    *,
    tenant_id: str,
    quote_id: str,
    quote_rev: int,
    round_id: str,
    run_id: str | None = None,
    thread_id: str | None = None,
    graph_name: str = SALES_REVIEW_GRAPH_NAME,
    graph_version: str = SALES_REVIEW_GRAPH_VERSION,
    status: str = WorkflowRunStatus.QUEUED.value,
    last_seq: int = 0,
) -> WorkflowRunRow:
    row = (
        conn.execute(
            sa.insert(workflow_runs)
            .values(
                tenant_id=tenant_id,
                id=run_id or new_run_id(),
                thread_id=thread_id or new_thread_id(),
                graph_name=graph_name,
                graph_version=graph_version,
                quote_id=quote_id,
                quote_rev=quote_rev,
                round_id=round_id,
                status=status,
                last_seq=last_seq,
            )
            .returning(workflow_runs)
        )
        .mappings()
        .one()
    )
    return _to_workflow_run(row)


def get_workflow_run(
    conn: Connection,
    tenant_id: str,
    run_id: str,
    *,
    for_update: bool = False,
) -> WorkflowRunRow | None:
    wr = workflow_runs.c
    stmt = select(workflow_runs).where(wr.tenant_id == tenant_id, wr.id == run_id)
    if for_update:
        stmt = stmt.with_for_update()
    row = conn.execute(stmt).mappings().first()
    return _to_workflow_run(row) if row is not None else None


def get_workflow_run_by_thread(
    conn: Connection,
    tenant_id: str,
    thread_id: str,
    *,
    for_update: bool = False,
) -> WorkflowRunRow | None:
    wr = workflow_runs.c
    stmt = select(workflow_runs).where(wr.tenant_id == tenant_id, wr.thread_id == thread_id)
    if for_update:
        stmt = stmt.with_for_update()
    row = conn.execute(stmt).mappings().first()
    return _to_workflow_run(row) if row is not None else None


def get_active_workflow_run_for_round(
    conn: Connection,
    tenant_id: str,
    round_id: str,
    *,
    for_update: bool = False,
) -> WorkflowRunRow | None:
    wr = workflow_runs.c
    active_values = [item.value for item in ACTIVE_WORKFLOW_RUN_STATUSES]
    stmt = select(workflow_runs).where(
        wr.tenant_id == tenant_id,
        wr.round_id == round_id,
        wr.status.in_(active_values),
    )
    if for_update:
        stmt = stmt.with_for_update()
    row = conn.execute(stmt).mappings().first()
    return _to_workflow_run(row) if row is not None else None


def append_run_event(
    conn: Connection,
    *,
    tenant_id: str,
    run_id: str,
    event_type: str,
    node_name: str | None,
    payload: Mapping[str, object],
    trace_id: str,
    db_now: datetime | None = None,
) -> RunEventRow:
    wr = workflow_runs.c
    run_row = (
        conn.execute(
            select(workflow_runs)
            .where(wr.tenant_id == tenant_id, wr.id == run_id)
            .with_for_update()
        )
        .mappings()
        .one()
    )
    now_ts = db_now or db_clock(conn)
    next_seq = int(run_row["last_seq"]) + 1
    validated = validate_run_event(
        seq=next_seq,
        event_type=event_type,
        node_name=node_name,
        payload=payload,
        trace_id=trace_id,
    )
    conn.execute(
        update(workflow_runs)
        .where(wr.tenant_id == tenant_id, wr.id == run_id)
        .values(last_seq=validated.seq, updated_at=now_ts)
    )
    inserted = (
        conn.execute(
            sa.insert(run_events)
            .values(
                tenant_id=tenant_id,
                run_id=run_id,
                seq=validated.seq,
                event_type=validated.event_type,
                node_name=validated.node_name,
                payload=validated.payload,
                trace_id=validated.trace_id,
                created_at=now_ts,
            )
            .returning(run_events)
        )
        .mappings()
        .one()
    )
    return _to_run_event(inserted)


def list_run_events(
    conn: Connection,
    tenant_id: str,
    run_id: str,
    *,
    after_seq: int = 0,
) -> list[RunEventRow]:
    re_tbl = run_events.c
    rows = (
        conn.execute(
            select(run_events)
            .where(
                re_tbl.tenant_id == tenant_id,
                re_tbl.run_id == run_id,
                re_tbl.seq > after_seq,
            )
            .order_by(re_tbl.seq.asc())
        )
        .mappings()
        .all()
    )
    return [_to_run_event(row) for row in rows]


def mark_workflow_run_running(
    conn: Connection,
    *,
    tenant_id: str,
    run_id: str,
    attempt_no: int,
    set_started: bool = False,
    db_now: datetime | None = None,
) -> WorkflowRunRow | None:
    wr = workflow_runs.c
    now_ts = db_now or db_clock(conn)
    values: dict[str, Any] = {
        "status": WorkflowRunStatus.RUNNING.value,
        "attempt_no": attempt_no,
        "error_code": None,
        "updated_at": now_ts,
        "row_version": wr.row_version + 1,
    }
    if set_started:
        values["started_at"] = sa.func.coalesce(wr.started_at, now_ts)
    row = (
        conn.execute(
            update(workflow_runs)
            .where(wr.tenant_id == tenant_id, wr.id == run_id)
            .values(**values)
            .returning(workflow_runs)
        )
        .mappings()
        .first()
    )
    return _to_workflow_run(row) if row is not None else None


def mark_workflow_run_waiting(
    conn: Connection,
    *,
    tenant_id: str,
    run_id: str,
    checkpoint_ref: str,
    live_interrupt_id: str,
    db_now: datetime | None = None,
) -> WorkflowRunRow | None:
    wr = workflow_runs.c
    now_ts = db_now or db_clock(conn)
    row = (
        conn.execute(
            update(workflow_runs)
            .where(wr.tenant_id == tenant_id, wr.id == run_id)
            .values(
                status=WorkflowRunStatus.WAITING.value,
                checkpoint_ref=checkpoint_ref,
                live_interrupt_id=live_interrupt_id,
                waiting_since=now_ts,
                error_code=None,
                updated_at=now_ts,
                row_version=wr.row_version + 1,
            )
            .returning(workflow_runs)
        )
        .mappings()
        .first()
    )
    return _to_workflow_run(row) if row is not None else None


def mark_workflow_run_succeeded(
    conn: Connection,
    *,
    tenant_id: str,
    run_id: str,
    outcome: str,
    checkpoint_ref: str | None = None,
    db_now: datetime | None = None,
) -> WorkflowRunRow | None:
    wr = workflow_runs.c
    now_ts = db_now or db_clock(conn)
    values: dict[str, Any] = {
        "status": WorkflowRunStatus.SUCCEEDED.value,
        "outcome": outcome,
        "error_code": None,
        "resolved_at": now_ts,
        "updated_at": now_ts,
        "row_version": wr.row_version + 1,
    }
    if checkpoint_ref is not None:
        values["checkpoint_ref"] = checkpoint_ref
    row = (
        conn.execute(
            update(workflow_runs)
            .where(wr.tenant_id == tenant_id, wr.id == run_id)
            .values(**values)
            .returning(workflow_runs)
        )
        .mappings()
        .first()
    )
    return _to_workflow_run(row) if row is not None else None


def mark_workflow_run_retryable(
    conn: Connection,
    *,
    tenant_id: str,
    run_id: str,
    error_code: str,
    db_now: datetime | None = None,
) -> WorkflowRunRow | None:
    wr = workflow_runs.c
    now_ts = db_now or db_clock(conn)
    row = (
        conn.execute(
            update(workflow_runs)
            .where(wr.tenant_id == tenant_id, wr.id == run_id)
            .values(
                status=WorkflowRunStatus.RETRYABLE.value,
                error_code=error_code,
                updated_at=now_ts,
                row_version=wr.row_version + 1,
            )
            .returning(workflow_runs)
        )
        .mappings()
        .first()
    )
    return _to_workflow_run(row) if row is not None else None


def mark_workflow_run_failed(
    conn: Connection,
    *,
    tenant_id: str,
    run_id: str,
    error_code: str,
    db_now: datetime | None = None,
) -> WorkflowRunRow | None:
    wr = workflow_runs.c
    now_ts = db_now or db_clock(conn)
    row = (
        conn.execute(
            update(workflow_runs)
            .where(wr.tenant_id == tenant_id, wr.id == run_id)
            .values(
                status=WorkflowRunStatus.FAILED.value,
                outcome=None,
                error_code=error_code,
                resolved_at=now_ts,
                updated_at=now_ts,
                row_version=wr.row_version + 1,
            )
            .returning(workflow_runs)
        )
        .mappings()
        .first()
    )
    return _to_workflow_run(row) if row is not None else None


def reopen_failed_workflow_run(
    conn: Connection,
    *,
    tenant_id: str,
    run_id: str,
    db_now: datetime | None = None,
) -> WorkflowRunRow | None:
    wr = workflow_runs.c
    now_ts = db_now or db_clock(conn)
    row = (
        conn.execute(
            update(workflow_runs)
            .where(
                wr.tenant_id == tenant_id,
                wr.id == run_id,
                wr.status == WorkflowRunStatus.FAILED.value,
            )
            .values(
                status=WorkflowRunStatus.RETRYABLE.value,
                outcome=None,
                error_code=None,
                resolved_at=None,
                updated_at=now_ts,
                row_version=wr.row_version + 1,
            )
            .returning(workflow_runs)
        )
        .mappings()
        .first()
    )
    return _to_workflow_run(row) if row is not None else None


# ---------------------------------------------------------------------------
# jobs (SKIP LOCKED lease queue + claim_epoch fencing)
# ---------------------------------------------------------------------------


def enqueue_job(
    conn: Connection,
    *,
    tenant_id: str,
    kind: str,
    dedupe_key: str,
    job_id: str | None = None,
    run_id: str | None = None,
    round_id: str | None = None,
    payload_ref: Mapping[str, Any] | None = None,
    max_attempts: int = 3,
    available_at: datetime | None = None,
    on_conflict: str = "ignore",
) -> JobRow | None:
    values: dict[str, Any] = {
        "tenant_id": tenant_id,
        "id": job_id or new_job_id(),
        "kind": kind,
        "run_id": run_id,
        "round_id": round_id,
        "dedupe_key": dedupe_key,
        "payload_ref": dict(payload_ref or {}),
        "status": JobStatus.QUEUED.value,
        "max_attempts": max_attempts,
    }
    if available_at is not None:
        values["available_at"] = available_at

    if on_conflict == "ignore":
        stmt = (
            pg_insert(jobs)
            .values(**values)
            .on_conflict_do_nothing(
                index_elements=["tenant_id", "dedupe_key"],
                index_where=sa.text("status IN ('QUEUED','CLAIMED','RETRYABLE')"),
            )
            .returning(jobs)
        )
        row = conn.execute(stmt).mappings().first()
        return _to_job(row) if row is not None else None
    if on_conflict == "raise":
        row = conn.execute(sa.insert(jobs).values(**values).returning(jobs)).mappings().one()
        return _to_job(row)
    raise ValueError(f"unsupported on_conflict mode: {on_conflict}")


def get_job(
    conn: Connection,
    tenant_id: str,
    job_id: str,
    *,
    for_update: bool = False,
) -> JobRow | None:
    j = jobs.c
    stmt = select(jobs).where(j.tenant_id == tenant_id, j.id == job_id)
    if for_update:
        stmt = stmt.with_for_update()
    row = conn.execute(stmt).mappings().first()
    return _to_job(row) if row is not None else None


def claim_next_job(
    conn: Connection,
    *,
    worker_id: str,
    lease_seconds: int,
    tenant_id: str | None = None,
) -> JobRow | None:
    if not worker_id or len(worker_id) > 128:
        raise ValueError("worker_id must be 1..128 chars")
    if lease_seconds < 1:
        raise ValueError("lease_seconds must be >= 1")

    tenant_filter = "AND tenant_id = :tenant_id" if tenant_id is not None else ""
    sql = text(
        f"""
        WITH candidate AS (
            SELECT tenant_id, id
            FROM jobs
            WHERE (
                (status IN ('QUEUED', 'RETRYABLE') AND available_at <= clock_timestamp())
                OR (status = 'CLAIMED' AND lease_until <= clock_timestamp())
            )
            AND attempt < max_attempts
            {tenant_filter}
            ORDER BY available_at ASC, created_at ASC, id ASC
            FOR UPDATE SKIP LOCKED
            LIMIT 1
        )
        UPDATE jobs AS j
        SET status = 'CLAIMED',
            attempt = j.attempt + 1,
            claim_epoch = j.claim_epoch + 1,
            claimed_by = :worker_id,
            lease_until = clock_timestamp() + make_interval(secs => :lease_seconds),
            updated_at = clock_timestamp()
        FROM candidate
        WHERE j.tenant_id = candidate.tenant_id AND j.id = candidate.id
        RETURNING j.*
        """
    )
    params: dict[str, Any] = {"worker_id": worker_id, "lease_seconds": lease_seconds}
    if tenant_id is not None:
        params["tenant_id"] = tenant_id
    row = conn.execute(sql, params).mappings().first()
    return _to_job(row) if row is not None else None


def renew_job_lease(
    conn: Connection,
    *,
    tenant_id: str,
    job_id: str,
    expected_claim_epoch: int,
    lease_seconds: int,
) -> JobRow | None:
    if lease_seconds < 1:
        raise ValueError("lease_seconds must be >= 1")
    row = (
        conn.execute(
            text(
                """
                UPDATE jobs
                SET lease_until = clock_timestamp() + make_interval(secs => :lease_seconds),
                    updated_at = clock_timestamp()
                WHERE tenant_id = :tenant_id
                  AND id = :job_id
                  AND status = 'CLAIMED'
                  AND claim_epoch = :expected_claim_epoch
                RETURNING *
                """
            ),
            {
                "tenant_id": tenant_id,
                "job_id": job_id,
                "expected_claim_epoch": expected_claim_epoch,
                "lease_seconds": lease_seconds,
            },
        )
        .mappings()
        .first()
    )
    return _to_job(row) if row is not None else None


def complete_job(
    conn: Connection,
    *,
    tenant_id: str,
    job_id: str,
    expected_claim_epoch: int,
) -> JobRow | None:
    row = (
        conn.execute(
            text(
                """
                UPDATE jobs
                SET status = 'SUCCEEDED',
                    claimed_by = NULL,
                    lease_until = NULL,
                    updated_at = clock_timestamp()
                WHERE tenant_id = :tenant_id
                  AND id = :job_id
                  AND status = 'CLAIMED'
                  AND claim_epoch = :expected_claim_epoch
                RETURNING *
                """
            ),
            {
                "tenant_id": tenant_id,
                "job_id": job_id,
                "expected_claim_epoch": expected_claim_epoch,
            },
        )
        .mappings()
        .first()
    )
    return _to_job(row) if row is not None else None


def schedule_job_retry(
    conn: Connection,
    *,
    tenant_id: str,
    job_id: str,
    expected_claim_epoch: int,
    backoff_seconds: int,
    error_code: str,
) -> JobRow | None:
    row = (
        conn.execute(
            text(
                """
                UPDATE jobs
                SET status = 'RETRYABLE',
                    claimed_by = NULL,
                    lease_until = NULL,
                    available_at = clock_timestamp() + make_interval(secs => :backoff_seconds),
                    last_error_code = :error_code,
                    updated_at = clock_timestamp()
                WHERE tenant_id = :tenant_id
                  AND id = :job_id
                  AND status = 'CLAIMED'
                  AND claim_epoch = :expected_claim_epoch
                RETURNING *
                """
            ),
            {
                "tenant_id": tenant_id,
                "job_id": job_id,
                "expected_claim_epoch": expected_claim_epoch,
                "backoff_seconds": backoff_seconds,
                "error_code": error_code,
            },
        )
        .mappings()
        .first()
    )
    return _to_job(row) if row is not None else None


def dead_letter_job(
    conn: Connection,
    *,
    tenant_id: str,
    job_id: str,
    expected_claim_epoch: int,
    error_code: str,
) -> JobRow | None:
    row = (
        conn.execute(
            text(
                """
                UPDATE jobs
                SET status = 'DEAD_LETTER',
                    claimed_by = NULL,
                    lease_until = NULL,
                    last_error_code = :error_code,
                    updated_at = clock_timestamp()
                WHERE tenant_id = :tenant_id
                  AND id = :job_id
                  AND status = 'CLAIMED'
                  AND claim_epoch = :expected_claim_epoch
                RETURNING *
                """
            ),
            {
                "tenant_id": tenant_id,
                "job_id": job_id,
                "expected_claim_epoch": expected_claim_epoch,
                "error_code": error_code,
            },
        )
        .mappings()
        .first()
    )
    return _to_job(row) if row is not None else None


def list_exhausted_expired_lease_refs(
    conn: Connection,
    *,
    tenant_id: str | None = None,
    limit: int = 50,
) -> list[tuple[str, str, str | None]]:
    """Unlocked probe returning (tenant_id, job_id, run_id) for expired max-attempt leases."""
    tenant_filter = "AND tenant_id = :tenant_id" if tenant_id is not None else ""
    params: dict[str, Any] = {"limit": limit}
    if tenant_id is not None:
        params["tenant_id"] = tenant_id
    rows = (
        conn.execute(
            text(
                f"""
                SELECT tenant_id, id, run_id
                FROM jobs
                WHERE status = 'CLAIMED'
                  AND lease_until <= clock_timestamp()
                  AND attempt >= max_attempts
                  {tenant_filter}
                ORDER BY lease_until ASC, id ASC
                LIMIT :limit
                """
            ),
            params,
        )
        .mappings()
        .all()
    )
    return [(str(r["tenant_id"]), str(r["id"]), _opt_str(r["run_id"])) for r in rows]


def is_job_expired_and_exhausted(conn: Connection, job: JobRow) -> bool:
    """Locked check confirming a claimed job is still expired and at/above max_attempts."""
    matched = conn.scalar(
        text(
            """
            SELECT 1
            FROM jobs
            WHERE tenant_id = :tenant_id
              AND id = :job_id
              AND status = 'CLAIMED'
              AND claim_epoch = :claim_epoch
              AND lease_until <= clock_timestamp()
              AND attempt >= max_attempts
            """
        ),
        {
            "tenant_id": job.tenant_id,
            "job_id": job.id,
            "claim_epoch": job.claim_epoch,
        },
    )
    return matched is not None


def has_active_job_for_dedupe_key(
    conn: Connection,
    *,
    tenant_id: str,
    dedupe_key: str,
    exclude_job_id: str | None = None,
) -> bool:
    """Check whether another active job already holds uq_jobs_active_dedupe."""
    j = jobs.c
    stmt = select(j.id).where(
        j.tenant_id == tenant_id,
        j.dedupe_key == dedupe_key,
        j.status.in_([JobStatus.QUEUED.value, JobStatus.CLAIMED.value, JobStatus.RETRYABLE.value]),
    )
    if exclude_job_id is not None:
        stmt = stmt.where(j.id != exclude_job_id)
    return conn.scalar(stmt.limit(1)) is not None


def reset_dlq_job_to_queued(
    conn: Connection,
    *,
    tenant_id: str,
    job_id: str,
) -> JobRow | None:
    row = (
        conn.execute(
            text(
                """
                UPDATE jobs
                SET status = 'QUEUED',
                    max_attempts = attempt + 1,
                    available_at = clock_timestamp(),
                    claimed_by = NULL,
                    lease_until = NULL,
                    last_error_code = NULL,
                    updated_at = clock_timestamp()
                WHERE tenant_id = :tenant_id
                  AND id = :job_id
                  AND status = 'DEAD_LETTER'
                RETURNING *
                """
            ),
            {"tenant_id": tenant_id, "job_id": job_id},
        )
        .mappings()
        .first()
    )
    return _to_job(row) if row is not None else None


# ---------------------------------------------------------------------------
# inbox
# ---------------------------------------------------------------------------


def insert_inbox_event(
    conn: Connection,
    *,
    tenant_id: str,
    event_key: str,
    source: str,
    target_id: str,
    actor_id: str,
    payload_hash: str,
    status: str,
    trace_id: str,
    kind: str = "REVIEW_DECISION",
    target_type: str = "REVIEW_TASK",
    ignore_reason: str | None = None,
    cached_status: int | None = None,
    cached_response: Mapping[str, Any] | None = None,
    on_conflict: str = "ignore",
) -> InboxRow | None:
    values: dict[str, Any] = {
        "tenant_id": tenant_id,
        "event_key": event_key,
        "source": source,
        "kind": kind,
        "target_type": target_type,
        "target_id": target_id,
        "actor_id": actor_id,
        "payload_hash": payload_hash,
        "status": status,
        "ignore_reason": ignore_reason,
        "cached_status": cached_status,
        "cached_response": dict(cached_response) if cached_response is not None else None,
        "trace_id": trace_id,
    }
    if on_conflict == "ignore":
        row = (
            conn.execute(
                pg_insert(inbox)
                .values(**values)
                .on_conflict_do_nothing(index_elements=["tenant_id", "event_key"])
                .returning(inbox)
            )
            .mappings()
            .first()
        )
        return _to_inbox(row) if row is not None else None
    if on_conflict == "raise":
        row = conn.execute(sa.insert(inbox).values(**values).returning(inbox)).mappings().one()
        return _to_inbox(row)
    raise ValueError(f"unsupported on_conflict mode: {on_conflict}")


def get_inbox_event(
    conn: Connection,
    tenant_id: str,
    event_key: str,
    *,
    for_update: bool = False,
) -> InboxRow | None:
    ib = inbox.c
    stmt = select(inbox).where(ib.tenant_id == tenant_id, ib.event_key == event_key)
    if for_update:
        stmt = stmt.with_for_update()
    row = conn.execute(stmt).mappings().first()
    return _to_inbox(row) if row is not None else None


def increment_inbox_duplicate(conn: Connection, tenant_id: str, event_key: str) -> InboxRow | None:
    ib = inbox.c
    row = (
        conn.execute(
            update(inbox)
            .where(ib.tenant_id == tenant_id, ib.event_key == event_key)
            .values(duplicate_count=ib.duplicate_count + 1)
            .returning(inbox)
        )
        .mappings()
        .first()
    )
    return _to_inbox(row) if row is not None else None


# ---------------------------------------------------------------------------
# outbox
# ---------------------------------------------------------------------------


def insert_outbox_event(
    conn: Connection,
    *,
    tenant_id: str,
    event_key: str,
    kind: str,
    run_id: str,
    round_id: str,
    payload: Mapping[str, Any],
    trace_id: str,
    outbox_id: str | None = None,
    available_at: datetime | None = None,
    on_conflict: str = "ignore",
) -> OutboxRow | None:
    values: dict[str, Any] = {
        "tenant_id": tenant_id,
        "id": outbox_id or new_outbox_id(),
        "event_key": event_key,
        "kind": kind,
        "run_id": run_id,
        "round_id": round_id,
        "payload": dict(payload),
        "status": OutboxStatus.PENDING.value,
        "trace_id": trace_id,
    }
    if available_at is not None:
        values["available_at"] = available_at
    if on_conflict == "ignore":
        row = (
            conn.execute(
                pg_insert(outbox)
                .values(**values)
                .on_conflict_do_nothing(index_elements=["tenant_id", "event_key"])
                .returning(outbox)
            )
            .mappings()
            .first()
        )
        return _to_outbox(row) if row is not None else None
    if on_conflict == "raise":
        row = conn.execute(sa.insert(outbox).values(**values).returning(outbox)).mappings().one()
        return _to_outbox(row)
    raise ValueError(f"unsupported on_conflict mode: {on_conflict}")


def get_outbox_event(
    conn: Connection,
    tenant_id: str,
    outbox_id: str,
    *,
    for_update: bool = False,
) -> OutboxRow | None:
    ob = outbox.c
    stmt = select(outbox).where(ob.tenant_id == tenant_id, ob.id == outbox_id)
    if for_update:
        stmt = stmt.with_for_update()
    row = conn.execute(stmt).mappings().first()
    return _to_outbox(row) if row is not None else None


def get_outbox_event_by_key(
    conn: Connection,
    tenant_id: str,
    event_key: str,
    *,
    for_update: bool = False,
) -> OutboxRow | None:
    ob = outbox.c
    stmt = select(outbox).where(ob.tenant_id == tenant_id, ob.event_key == event_key)
    if for_update:
        stmt = stmt.with_for_update()
    row = conn.execute(stmt).mappings().first()
    return _to_outbox(row) if row is not None else None


def list_pending_outbox(
    conn: Connection,
    *,
    tenant_id: str | None = None,
    limit: int = 50,
) -> list[OutboxRow]:
    ob = outbox.c
    stmt = select(outbox).where(
        ob.status == OutboxStatus.PENDING.value,
        ob.available_at <= sa.func.clock_timestamp(),
    )
    if tenant_id is not None:
        stmt = stmt.where(ob.tenant_id == tenant_id)
    stmt = stmt.order_by(ob.available_at.asc(), ob.created_at.asc(), ob.id.asc()).limit(limit)
    rows = conn.execute(stmt).mappings().all()
    return [_to_outbox(row) for row in rows]


def mark_outbox_dispatched(
    conn: Connection,
    *,
    tenant_id: str,
    outbox_id: str,
) -> OutboxRow | None:
    row = (
        conn.execute(
            text(
                """
                UPDATE outbox
                SET status = 'DISPATCHED',
                    attempt = attempt + 1,
                    dispatched_at = clock_timestamp(),
                    updated_at = clock_timestamp()
                WHERE tenant_id = :tenant_id
                  AND id = :outbox_id
                  AND status = 'PENDING'
                RETURNING *
                """
            ),
            {"tenant_id": tenant_id, "outbox_id": outbox_id},
        )
        .mappings()
        .first()
    )
    return _to_outbox(row) if row is not None else None


def mark_outbox_dispatched_by_event_key(
    conn: Connection,
    *,
    tenant_id: str,
    event_key: str,
) -> OutboxRow | None:
    row = (
        conn.execute(
            text(
                """
                UPDATE outbox
                SET status = 'DISPATCHED',
                    attempt = attempt + 1,
                    dispatched_at = clock_timestamp(),
                    updated_at = clock_timestamp()
                WHERE tenant_id = :tenant_id
                  AND event_key = :event_key
                  AND status = 'PENDING'
                RETURNING *
                """
            ),
            {"tenant_id": tenant_id, "event_key": event_key},
        )
        .mappings()
        .first()
    )
    return _to_outbox(row) if row is not None else None


def mark_outbox_failed(
    conn: Connection,
    *,
    tenant_id: str,
    outbox_id: str,
    error_code: str,
) -> OutboxRow | None:
    row = (
        conn.execute(
            text(
                """
                UPDATE outbox
                SET status = 'FAILED',
                    attempt = attempt + 1,
                    last_error_code = :error_code,
                    updated_at = clock_timestamp()
                WHERE tenant_id = :tenant_id
                  AND id = :outbox_id
                RETURNING *
                """
            ),
            {"tenant_id": tenant_id, "outbox_id": outbox_id, "error_code": error_code},
        )
        .mappings()
        .first()
    )
    return _to_outbox(row) if row is not None else None


# ---------------------------------------------------------------------------
# review_task_forms
# ---------------------------------------------------------------------------


def upsert_review_task_form(
    conn: Connection,
    *,
    tenant_id: str,
    task_id: str,
    round_id: str,
    required_role: str,
    form_payload: Mapping[str, Any],
    prepared_by_run_id: str,
    form_schema_version: str = "p3.form.v1",
) -> ReviewTaskFormRow:
    stmt = (
        pg_insert(review_task_forms)
        .values(
            tenant_id=tenant_id,
            task_id=task_id,
            round_id=round_id,
            required_role=required_role,
            form_schema_version=form_schema_version,
            form_payload=dict(form_payload),
            prepared_by_run_id=prepared_by_run_id,
        )
        .on_conflict_do_update(
            index_elements=["tenant_id", "task_id"],
            set_={
                "round_id": round_id,
                "required_role": required_role,
                "form_schema_version": form_schema_version,
                "form_payload": dict(form_payload),
                "prepared_by_run_id": prepared_by_run_id,
                "updated_at": sa.func.clock_timestamp(),
            },
        )
        .returning(review_task_forms)
    )
    row = conn.execute(stmt).mappings().one()
    return _to_review_task_form(row)


def get_review_task_form(
    conn: Connection,
    tenant_id: str,
    task_id: str,
) -> ReviewTaskFormRow | None:
    rtf = review_task_forms.c
    row = (
        conn.execute(
            select(review_task_forms).where(rtf.tenant_id == tenant_id, rtf.task_id == task_id)
        )
        .mappings()
        .first()
    )
    return _to_review_task_form(row) if row is not None else None


def list_review_task_forms_for_round(
    conn: Connection,
    tenant_id: str,
    round_id: str,
) -> list[ReviewTaskFormRow]:
    rtf = review_task_forms.c
    rows = (
        conn.execute(
            select(review_task_forms)
            .where(rtf.tenant_id == tenant_id, rtf.round_id == round_id)
            .order_by(rtf.task_id.asc())
        )
        .mappings()
        .all()
    )
    return [_to_review_task_form(row) for row in rows]

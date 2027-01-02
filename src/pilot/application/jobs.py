"""Application use cases for lease-based jobs, DLQ replay, inbox dedupe and outbox enqueue."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from sqlalchemy import Connection, select
from sqlalchemy.exc import IntegrityError

from pilot.adapters import workflow_store
from pilot.adapters.tables import memberships, opportunities, quotes, review_rounds
from pilot.adapters.workflow_store import InboxRow, JobRow, OutboxRow
from pilot.application import audit, errors
from pilot.application.context import Member
from pilot.application.serialization import iso_z
from pilot.domain.states import (
    ACTIVE_WORKFLOW_RUN_STATUSES,
    JobKind,
    JobStatus,
    ReviewRoundStatus,
    WorkflowRunStatus,
)
from pilot.domain.workflow import transition_job, transition_workflow_run

_WORKFLOW_EXECUTION_JOB_KINDS = frozenset(
    {JobKind.WORKFLOW_START.value, JobKind.WORKFLOW_RESUME.value}
)


class LeaseLostError(Exception):
    """Raised when a stale worker loses claim_epoch fencing during lease renew or commit."""


class JobExecutionError(Exception):
    """Structured worker handler error carrying sanitized short code and retryability."""

    def __init__(self, error_code: str, *, retryable: bool = True) -> None:
        super().__init__(error_code)
        self.error_code = error_code
        self.retryable = retryable


class ReplayJobNotFoundError(Exception):
    """Raised by replay-dlq when the target job does not exist (CLI exit code 2)."""


class ReplayJobRejectedError(Exception):
    """Raised by replay-dlq when status or linked round/run forbids replay (CLI exit code 3)."""


@dataclass(frozen=True)
class JobFailureResult:
    job: JobRow
    dead_lettered: bool


@dataclass(frozen=True)
class ReplayResult:
    job: JobRow
    run_reopened: bool
    trace_id: str


@dataclass(frozen=True)
class InboxRecordResult:
    row: InboxRow
    is_duplicate: bool


def new_trace_id() -> str:
    return f"trace-{uuid4().hex}"


def resolve_audit_actor(
    conn: Connection,
    *,
    tenant_id: str,
    round_id: str | None = None,
    run_id: str | None = None,
    actor_id: str | None = None,
) -> Member:
    """Resolve a valid memberships row for audit_events FK without inventing synthetic IDs."""
    m = memberships.c
    if actor_id is not None:
        row = (
            conn.execute(
                select(m.tenant_id, m.user_id, m.role).where(
                    m.tenant_id == tenant_id, m.user_id == actor_id
                )
            )
            .mappings()
            .first()
        )
        if row is None:
            raise ReplayJobRejectedError("actor is not a member of this tenant")
        return Member(
            tenant_id=str(row["tenant_id"]),
            user_id=str(row["user_id"]),
            role=str(row["role"]),
        )

    effective_round_id = round_id
    if effective_round_id is None and run_id is not None:
        run_row = workflow_store.get_workflow_run(conn, tenant_id, run_id)
        if run_row is not None:
            effective_round_id = run_row.round_id

    if effective_round_id is not None:
        rr = review_rounds.c
        q = quotes.c
        opp = opportunities.c
        round_row = (
            conn.execute(
                select(rr.quote_id, rr.quote_rev, rr.submitted_by).where(
                    rr.tenant_id == tenant_id, rr.id == effective_round_id
                )
            )
            .mappings()
            .first()
        )
        if round_row is not None:
            owner_id = conn.scalar(
                select(opp.owner_id)
                .select_from(
                    quotes.join(
                        opportunities,
                        (q.tenant_id == opp.tenant_id) & (q.opportunity_id == opp.id),
                    )
                )
                .where(
                    q.tenant_id == tenant_id,
                    q.id == str(round_row["quote_id"]),
                    q.rev == int(round_row["quote_rev"]),
                )
            )
            candidate_user = (
                str(owner_id) if owner_id is not None else str(round_row["submitted_by"])
            )
            row = (
                conn.execute(
                    select(m.tenant_id, m.user_id, m.role).where(
                        m.tenant_id == tenant_id, m.user_id == candidate_user
                    )
                )
                .mappings()
                .first()
            )
            if row is not None:
                return Member(
                    tenant_id=str(row["tenant_id"]),
                    user_id=str(row["user_id"]),
                    role=str(row["role"]),
                )

    fallback = (
        conn.execute(
            select(m.tenant_id, m.user_id, m.role)
            .where(m.tenant_id == tenant_id)
            .order_by((m.role == "sales").desc(), m.active.desc(), m.user_id.asc())
            .limit(1)
        )
        .mappings()
        .first()
    )
    if fallback is None:
        raise RuntimeError("tenant has no membership row to anchor audit_events")
    return Member(
        tenant_id=str(fallback["tenant_id"]),
        user_id=str(fallback["user_id"]),
        role=str(fallback["role"]),
    )


def claim_job(
    conn: Connection,
    *,
    worker_id: str,
    lease_seconds: int,
    tenant_id: str | None = None,
) -> JobRow | None:
    return workflow_store.claim_next_job(
        conn,
        worker_id=worker_id,
        lease_seconds=lease_seconds,
        tenant_id=tenant_id,
    )


def renew_lease(
    conn: Connection,
    *,
    job: JobRow,
    lease_seconds: int,
) -> JobRow:
    updated = workflow_store.renew_job_lease(
        conn,
        tenant_id=job.tenant_id,
        job_id=job.id,
        expected_claim_epoch=job.claim_epoch,
        lease_seconds=lease_seconds,
    )
    if updated is None:
        raise LeaseLostError("claim_epoch fencing rejected lease renewal")
    return updated


def finish_job_succeeded(
    conn: Connection,
    *,
    job: JobRow,
) -> JobRow:
    _ = transition_job(
        job.status,
        "complete",
        attempt=job.attempt,
        max_attempts=job.max_attempts,
        claim_epoch=job.claim_epoch,
        expected_claim_epoch=job.claim_epoch,
        kind=job.kind,
    )
    updated = workflow_store.complete_job(
        conn,
        tenant_id=job.tenant_id,
        job_id=job.id,
        expected_claim_epoch=job.claim_epoch,
    )
    if updated is None:
        raise LeaseLostError("claim_epoch fencing rejected job completion")
    return updated


def _apply_dead_letter_run_and_audits(
    conn: Connection,
    *,
    job: JobRow,
    error_code: str,
    trace_id: str,
    event_node_name: str,
) -> None:
    actor = resolve_audit_actor(
        conn, tenant_id=job.tenant_id, round_id=job.round_id, run_id=job.run_id
    )
    db_now = workflow_store.db_clock(conn)
    audit.record_audit(
        conn,
        actor,
        "job.dead_lettered",
        job.id,
        trace_id,
        {
            "kind": job.kind,
            "run_id": job.run_id or "NONE",
            "attempt": job.attempt,
            "error_code": error_code,
        },
    )
    if job.run_id is None:
        return
    run_row = workflow_store.get_workflow_run(conn, job.tenant_id, job.run_id, for_update=True)
    if run_row is None or run_row.status not in {s.value for s in ACTIVE_WORKFLOW_RUN_STATUSES}:
        return
    # Non-workflow outbox dispatch failures must not kill QUEUED or WAITING runs.
    # RUNNING/RETRYABLE remain linked for P3 lease-worker failure semantics and T16 tests.
    if job.kind not in _WORKFLOW_EXECUTION_JOB_KINDS and run_row.status not in {
        WorkflowRunStatus.RUNNING.value,
        WorkflowRunStatus.RETRYABLE.value,
    }:
        return
    _ = transition_workflow_run(
        run_row.status,
        "fail",
        attempt_no=run_row.attempt_no,
        error_code=error_code,
    )
    workflow_store.mark_workflow_run_failed(
        conn,
        tenant_id=job.tenant_id,
        run_id=job.run_id,
        error_code=error_code,
        db_now=db_now,
    )
    workflow_store.append_run_event(
        conn,
        tenant_id=job.tenant_id,
        run_id=job.run_id,
        event_type="run.failed",
        node_name=event_node_name,
        payload={"error_code": error_code, "attempt": job.attempt},
        trace_id=trace_id,
        db_now=db_now,
    )
    audit.record_audit(
        conn,
        actor,
        "workflow.failed",
        job.run_id,
        trace_id,
        {
            "round_id": run_row.round_id,
            "error_code": error_code,
            "attempt": job.attempt,
        },
    )


def fail_claimed_job(
    conn: Connection,
    *,
    job: JobRow,
    error_code: str,
    retryable: bool,
    retry_base_seconds: int,
    trace_id: str | None = None,
) -> JobFailureResult:
    """Handle job execution failure with epoch fencing, exponential backoff or DLQ."""
    effective_trace = trace_id or new_trace_id()
    transition = transition_job(
        job.status,
        "fail",
        attempt=job.attempt,
        max_attempts=job.max_attempts,
        claim_epoch=job.claim_epoch,
        expected_claim_epoch=job.claim_epoch,
        retryable=retryable,
        retry_base_seconds=retry_base_seconds,
        error_code=error_code,
        kind=job.kind,
    )

    # Acquire workflow_runs lock before jobs update to maintain §4.1 lock order.
    run_row = (
        workflow_store.get_workflow_run(conn, job.tenant_id, job.run_id, for_update=True)
        if job.run_id is not None
        else None
    )

    if transition.to_status == JobStatus.RETRYABLE:
        assert transition.backoff_seconds is not None
        updated = workflow_store.schedule_job_retry(
            conn,
            tenant_id=job.tenant_id,
            job_id=job.id,
            expected_claim_epoch=job.claim_epoch,
            backoff_seconds=transition.backoff_seconds,
            error_code=error_code,
        )
        if updated is None:
            raise LeaseLostError("claim_epoch fencing rejected retry scheduling")
        if run_row is not None and run_row.status == WorkflowRunStatus.RUNNING.value:
            db_now = workflow_store.db_clock(conn)
            _ = transition_workflow_run(
                run_row.status,
                "schedule_retry",
                attempt_no=run_row.attempt_no,
                attempt=updated.attempt,
                max_attempts=updated.max_attempts,
                error_code=error_code,
            )
            workflow_store.mark_workflow_run_retryable(
                conn,
                tenant_id=job.tenant_id,
                run_id=run_row.id,
                error_code=error_code,
                db_now=db_now,
            )
            workflow_store.append_run_event(
                conn,
                tenant_id=job.tenant_id,
                run_id=run_row.id,
                event_type="run.retry_scheduled",
                node_name="worker",
                payload={
                    "attempt": updated.attempt,
                    "error_code": error_code,
                    "available_at": iso_z(updated.available_at),
                },
                trace_id=effective_trace,
                db_now=db_now,
            )
        return JobFailureResult(job=updated, dead_lettered=False)

    updated = workflow_store.dead_letter_job(
        conn,
        tenant_id=job.tenant_id,
        job_id=job.id,
        expected_claim_epoch=job.claim_epoch,
        error_code=error_code,
    )
    if updated is None:
        raise LeaseLostError("claim_epoch fencing rejected dead-letter transition")
    _apply_dead_letter_run_and_audits(
        conn,
        job=updated,
        error_code=error_code,
        trace_id=effective_trace,
        event_node_name="worker",
    )
    return JobFailureResult(job=updated, dead_lettered=True)


def reconcile_expired_leases(
    conn: Connection,
    *,
    tenant_id: str | None = None,
    limit: int = 50,
    trace_id: str | None = None,
) -> list[JobRow]:
    """Dead-letter CLAIMED jobs whose lease expired after reaching max_attempts (§2.1)."""
    effective_trace = trace_id or new_trace_id()
    candidates = workflow_store.list_exhausted_expired_lease_refs(
        conn, tenant_id=tenant_id, limit=limit
    )
    dead_lettered: list[JobRow] = []
    for cand_tenant, cand_job_id, cand_run_id in candidates:
        # Lock parent workflow_runs before jobs to strictly respect §4.1 lock order.
        if cand_run_id is not None:
            workflow_store.get_workflow_run(conn, cand_tenant, cand_run_id, for_update=True)
        locked_job = workflow_store.get_job(conn, cand_tenant, cand_job_id, for_update=True)
        if locked_job is None:
            continue
        if not workflow_store.is_job_expired_and_exhausted(conn, locked_job):
            continue
        updated = workflow_store.dead_letter_job(
            conn,
            tenant_id=locked_job.tenant_id,
            job_id=locked_job.id,
            expected_claim_epoch=locked_job.claim_epoch,
            error_code="lease_lost",
        )
        if updated is None:
            continue
        _apply_dead_letter_run_and_audits(
            conn,
            job=updated,
            error_code="lease_lost",
            trace_id=effective_trace,
            event_node_name="reconciler",
        )
        if updated.run_id is not None:
            run_row = workflow_store.get_workflow_run(conn, updated.tenant_id, updated.run_id)
            if run_row is not None:
                actor = resolve_audit_actor(
                    conn,
                    tenant_id=updated.tenant_id,
                    round_id=run_row.round_id,
                    run_id=run_row.id,
                )
                audit.record_audit(
                    conn,
                    actor,
                    "workflow.reconciled",
                    run_row.id,
                    effective_trace,
                    {
                        "round_id": run_row.round_id,
                        "repair_kind": "expired_lease_dead_letter",
                    },
                )
        dead_lettered.append(updated)
    return dead_lettered


def replay_dead_letter_job(
    conn: Connection,
    *,
    tenant_id: str,
    job_id: str,
    actor_id: str | None = None,
    trace_id: str | None = None,
) -> ReplayResult:
    """Replay a DEAD_LETTER job back to QUEUED (exit 2 missing, exit 3 rejected)."""
    effective_trace = trace_id or new_trace_id()
    probe = workflow_store.get_job(conn, tenant_id, job_id, for_update=False)
    if probe is None:
        raise ReplayJobNotFoundError(job_id)

    # Lock in strict §4.1 order: review_rounds -> workflow_runs -> jobs.
    rr = review_rounds.c
    round_status: str = ReviewRoundStatus.PENDING.value
    if probe.round_id is not None:
        round_row = (
            conn.execute(
                select(review_rounds)
                .where(rr.tenant_id == tenant_id, rr.id == probe.round_id)
                .with_for_update()
            )
            .mappings()
            .first()
        )
        if round_row is None:
            raise ReplayJobRejectedError("linked review_round no longer exists")
        round_status = str(round_row["status"])

    run_row = (
        workflow_store.get_workflow_run(conn, tenant_id, probe.run_id, for_update=True)
        if probe.run_id is not None
        else None
    )
    job = workflow_store.get_job(conn, tenant_id, job_id, for_update=True)
    if job is None:
        raise ReplayJobNotFoundError(job_id)
    if job.status != JobStatus.DEAD_LETTER.value:
        raise ReplayJobRejectedError(f"job is {job.status}, expected DEAD_LETTER")
    if probe.round_id is not None and round_status != ReviewRoundStatus.PENDING.value:
        raise ReplayJobRejectedError(f"linked round is {round_status}, cannot replay")
    if run_row is not None and run_row.status in {"SUCCEEDED", "CANCELLED"}:
        raise ReplayJobRejectedError(f"linked workflow_run is {run_row.status}, cannot replay")

    _ = transition_job(
        job.status,
        "replay_dlq",
        attempt=job.attempt,
        max_attempts=job.max_attempts,
        claim_epoch=job.claim_epoch,
        kind=job.kind,
    )
    actor = resolve_audit_actor(
        conn,
        tenant_id=tenant_id,
        round_id=job.round_id,
        run_id=job.run_id,
        actor_id=actor_id,
    )

    if workflow_store.has_active_job_for_dedupe_key(
        conn,
        tenant_id=tenant_id,
        dedupe_key=job.dedupe_key,
        exclude_job_id=job.id,
    ):
        raise ReplayJobRejectedError("an active job with the same dedupe_key already exists")

    try:
        with conn.begin_nested():
            replayed = workflow_store.reset_dlq_job_to_queued(
                conn, tenant_id=tenant_id, job_id=job.id
            )
    except IntegrityError as exc:
        if getattr(exc.orig, "sqlstate", None) == "23505":
            raise ReplayJobRejectedError(
                "an active job with the same dedupe_key already exists"
            ) from exc
        raise
    if replayed is None:
        raise ReplayJobRejectedError("job could not be reset from DEAD_LETTER")

    run_reopened = False
    if run_row is not None and run_row.status == "FAILED":
        _ = transition_workflow_run(
            run_row.status,
            "replay_dlq",
            attempt_no=run_row.attempt_no,
            round_status=round_status,
        )
        workflow_store.reopen_failed_workflow_run(
            conn,
            tenant_id=tenant_id,
            run_id=run_row.id,
        )
        run_reopened = True

    audit.record_audit(
        conn,
        actor,
        "job.replayed",
        replayed.id,
        effective_trace,
        {
            "kind": replayed.kind,
            "run_id": replayed.run_id or "NONE",
            "previous_attempt": job.attempt,
        },
    )
    return ReplayResult(job=replayed, run_reopened=run_reopened, trace_id=effective_trace)


def record_inbox_event(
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
) -> InboxRecordResult:
    """Idempotent inbox write with hash-conflict check and duplicate_count tracking."""
    inserted = workflow_store.insert_inbox_event(
        conn,
        tenant_id=tenant_id,
        event_key=event_key,
        source=source,
        target_id=target_id,
        actor_id=actor_id,
        payload_hash=payload_hash,
        status=status,
        trace_id=trace_id,
        kind=kind,
        target_type=target_type,
        ignore_reason=ignore_reason,
        cached_status=cached_status,
        cached_response=cached_response,
        on_conflict="ignore",
    )
    if inserted is not None:
        return InboxRecordResult(row=inserted, is_duplicate=False)

    existing = workflow_store.get_inbox_event(conn, tenant_id, event_key, for_update=True)
    if existing is None:
        raise errors.unavailable()
    if existing.payload_hash != payload_hash:
        raise errors.idempotency_conflict()
    updated = workflow_store.increment_inbox_duplicate(conn, tenant_id, event_key)
    return InboxRecordResult(row=updated or existing, is_duplicate=True)


def enqueue_outbox_event(
    conn: Connection,
    *,
    tenant_id: str,
    event_key: str,
    kind: str,
    run_id: str,
    round_id: str,
    payload: Mapping[str, Any],
    trace_id: str,
) -> OutboxRow | None:
    """Insert a unique outbox event; duplicate event_key is silently ignored."""
    return workflow_store.insert_outbox_event(
        conn,
        tenant_id=tenant_id,
        event_key=event_key,
        kind=kind,
        run_id=run_id,
        round_id=round_id,
        payload=payload,
        trace_id=trace_id,
        on_conflict="ignore",
    )

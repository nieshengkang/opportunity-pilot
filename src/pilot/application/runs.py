"""Application use cases for P3 workflow runs: start, interrupt/resume and detail reads."""

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.types import Command
from sqlalchemy import Connection, select

from pilot.adapters import checkpointer, workflow_store
from pilot.adapters.checkpointer import CheckpointerParams
from pilot.adapters.tables import memberships, opportunities, quotes, review_rounds, review_tasks
from pilot.adapters.workflow_store import JobRow, OutboxRow, WorkflowRunRow
from pilot.application import audit, errors, jobs
from pilot.application.context import Member
from pilot.application.jobs import JobExecutionError
from pilot.application.serialization import iso_z
from pilot.domain.states import (
    REVIEWER_ROLES,
    JobKind,
    OutboxKind,
    QuoteStatus,
    ReviewRoundStatus,
    ReviewTaskStatus,
    WorkflowRunStatus,
)
from pilot.domain.workflow import (
    SALES_REVIEW_GRAPH_NAME,
    SALES_REVIEW_GRAPH_VERSION,
    SALES_REVIEW_STATE_SCHEMA_VERSION,
    WorkflowContractError,
    card_outbox_key,
    resume_outbox_key,
    start_job_dedupe_key,
    transition_workflow_run,
    validate_sales_review_state,
)
from pilot.workflows.sales_review import build_sales_review_graph, extract_interrupt_ids

__all__ = [
    "enqueue_workflow_resume",
    "enqueue_workflow_start",
    "execute_workflow_resume",
    "execute_workflow_start",
    "read_run_detail",
]

_TERMINAL_ROUND_OUTCOMES = frozenset(
    {
        ReviewRoundStatus.APPROVED.value,
        ReviewRoundStatus.REJECTED.value,
        ReviewRoundStatus.EXPIRED.value,
    }
)


def enqueue_workflow_start(
    conn: Connection,
    *,
    tenant_id: str,
    quote_id: str,
    quote_rev: int,
    round_id: str,
    round_no: int,
    trace_id: str,
    db_now: datetime,
    max_attempts: int = 3,
) -> WorkflowRunRow:
    """Create QUEUED workflow_run, seq=1 run.queued event and WORKFLOW_START job atomically."""
    run_row = workflow_store.create_workflow_run(
        conn,
        tenant_id=tenant_id,
        quote_id=quote_id,
        quote_rev=quote_rev,
        round_id=round_id,
        graph_name=SALES_REVIEW_GRAPH_NAME,
        graph_version=SALES_REVIEW_GRAPH_VERSION,
        status=WorkflowRunStatus.QUEUED.value,
        last_seq=0,
    )
    workflow_store.append_run_event(
        conn,
        tenant_id=tenant_id,
        run_id=run_row.id,
        event_type="run.queued",
        node_name="api",
        payload={
            "quote_id": quote_id,
            "quote_rev": quote_rev,
            "round_id": round_id,
            "round_no": round_no,
        },
        trace_id=trace_id,
        db_now=db_now,
    )
    workflow_store.enqueue_job(
        conn,
        tenant_id=tenant_id,
        kind=JobKind.WORKFLOW_START.value,
        dedupe_key=start_job_dedupe_key(run_row.id),
        run_id=run_row.id,
        round_id=round_id,
        payload_ref={
            "round_id": round_id,
            "quote_id": quote_id,
            "quote_rev": quote_rev,
        },
        max_attempts=max_attempts,
        on_conflict="raise",
    )
    refreshed = workflow_store.get_workflow_run(conn, tenant_id, run_row.id)
    return refreshed or run_row


def enqueue_workflow_resume(
    conn: Connection,
    *,
    tenant_id: str,
    run_id: str,
    round_id: str,
    outcome: str,
    trace_id: str,
    interrupt_id: str | None = None,
    max_attempts: int = 3,
) -> tuple[OutboxRow | None, JobRow | None]:
    """Idempotently record unique resume outbox event and enqueue WORKFLOW_RESUME job."""
    event_key = resume_outbox_key(tenant_id, round_id)
    outbox_row = workflow_store.insert_outbox_event(
        conn,
        tenant_id=tenant_id,
        event_key=event_key,
        kind=OutboxKind.WORKFLOW_RESUME.value,
        run_id=run_id,
        round_id=round_id,
        payload={"round_id": round_id, "outcome": outcome},
        trace_id=trace_id,
        on_conflict="ignore",
    )
    payload_ref: dict[str, Any] = {"round_id": round_id, "outcome": outcome}
    if interrupt_id is not None:
        payload_ref["interrupt_id"] = interrupt_id
    job_row = workflow_store.enqueue_job(
        conn,
        tenant_id=tenant_id,
        kind=JobKind.WORKFLOW_RESUME.value,
        dedupe_key=event_key,
        run_id=run_id,
        round_id=round_id,
        payload_ref=payload_ref,
        max_attempts=max_attempts,
        on_conflict="ignore",
    )
    return outbox_row, job_row


def _lock_run_hierarchy(
    conn: Connection,
    *,
    tenant_id: str,
    quote_id: str,
    quote_rev: int,
    round_id: str,
    run_id: str,
) -> tuple[Mapping[Any, Any], Mapping[Any, Any], Sequence[Mapping[Any, Any]], WorkflowRunRow]:
    """Acquire locks in frozen §4.1 order: quotes -> review_rounds -> review_tasks -> runs."""
    q = quotes.c
    quote_row = (
        conn.execute(
            select(quotes)
            .where(q.tenant_id == tenant_id, q.id == quote_id, q.rev == quote_rev)
            .with_for_update()
        )
        .mappings()
        .first()
    )
    if quote_row is None:
        raise JobExecutionError("quote_missing", retryable=False)

    rr = review_rounds.c
    round_row = (
        conn.execute(
            select(review_rounds)
            .where(rr.tenant_id == tenant_id, rr.id == round_id)
            .with_for_update()
        )
        .mappings()
        .first()
    )
    if round_row is None:
        raise JobExecutionError("round_missing", retryable=False)

    rt = review_tasks.c
    task_rows = list(
        conn.execute(
            select(review_tasks)
            .where(rt.tenant_id == tenant_id, rt.round_id == round_id)
            .order_by(rt.id.asc())
            .with_for_update()
        )
        .mappings()
        .all()
    )

    run_row = workflow_store.get_workflow_run(conn, tenant_id, run_id, for_update=True)
    if run_row is None:
        raise JobExecutionError("run_not_found", retryable=False)

    return quote_row, round_row, task_rows, run_row


def _verify_c1_live_memberships(
    conn: Connection,
    *,
    tenant_id: str,
    opportunity_id: str,
    submitted_by: str,
    task_rows: Sequence[Mapping[Any, Any]],
) -> None:
    """C1 worker re-check: verify owner, submitter and assignees are active with valid roles."""
    o = opportunities.c
    owner_id = conn.scalar(
        select(o.owner_id).where(o.tenant_id == tenant_id, o.id == opportunity_id).limit(1)
    )
    if owner_id is None:
        raise JobExecutionError("member_inactive_or_conflict", retryable=False)
    owner_str = str(owner_id)

    user_ids = {owner_str, submitted_by}
    for task in task_rows:
        user_ids.add(str(task["assignee_id"]))

    m = memberships.c
    rows = (
        conn.execute(
            select(m.user_id, m.role, m.active).where(
                m.tenant_id == tenant_id, m.user_id.in_(sorted(user_ids))
            )
        )
        .mappings()
        .all()
    )
    by_user = {str(r["user_id"]): (str(r["role"]), bool(r["active"])) for r in rows}

    owner_info = by_user.get(owner_str)
    submitter_info = by_user.get(submitted_by)
    if (
        owner_info is None
        or not owner_info[1]
        or owner_info[0] != "sales"
        or submitter_info is None
        or not submitter_info[1]
        or submitter_info[0] != "sales"
    ):
        raise JobExecutionError("member_inactive_or_conflict", retryable=False)

    for task in task_rows:
        if str(task["status"]) != ReviewTaskStatus.PENDING.value:
            continue
        assignee = str(task["assignee_id"])
        required_role = str(task["required_role"])
        info = by_user.get(assignee)
        if (
            info is None
            or not info[1]
            or info[0] != required_role
            or assignee in {owner_str, submitted_by}
        ):
            raise JobExecutionError("member_inactive_or_conflict", retryable=False)


def _validate_checkpoint_ownership(
    checkpoint: Mapping[str, Any],
    *,
    run_row: WorkflowRunRow,
) -> None:
    """Defense-in-depth check on langgraph_ckpt state (keyed by thread_id only)."""
    channel_values = checkpoint.get("channel_values")
    if not isinstance(channel_values, Mapping):
        raise JobExecutionError("graph_version_mismatch", retryable=False)
    if channel_values.get("graph_version") != SALES_REVIEW_GRAPH_VERSION:
        raise JobExecutionError("graph_version_mismatch", retryable=False)
    if (
        channel_values.get("tenant_id") != run_row.tenant_id
        or channel_values.get("run_id") != run_row.id
        or channel_values.get("round_id") != run_row.round_id
    ):
        raise JobExecutionError("interrupt_mismatch", retryable=False)


def _round_outcome_loader(conn: Connection) -> Any:
    def _load(tenant_id: str, round_id: str) -> str:
        rr = review_rounds.c
        status = conn.scalar(
            select(rr.status).where(rr.tenant_id == tenant_id, rr.id == round_id).limit(1)
        )
        if status is None:
            raise WorkflowContractError("C6", "round_not_resolved", "round missing")
        return str(status)

    return _load


def _project_succeeded(
    conn: Connection,
    *,
    run_row: WorkflowRunRow,
    outcome: str,
    checkpoint_ref: str | None,
    trace_id: str,
    emit_resumed: bool,
) -> None:
    db_now = workflow_store.db_clock(conn)
    workflow_store.mark_workflow_run_succeeded(
        conn,
        tenant_id=run_row.tenant_id,
        run_id=run_row.id,
        outcome=outcome,
        checkpoint_ref=checkpoint_ref,
        db_now=db_now,
    )
    workflow_store.mark_outbox_dispatched_by_event_key(
        conn,
        tenant_id=run_row.tenant_id,
        event_key=resume_outbox_key(run_row.tenant_id, run_row.round_id),
    )
    actor = jobs.resolve_audit_actor(
        conn,
        tenant_id=run_row.tenant_id,
        round_id=run_row.round_id,
        run_id=run_row.id,
    )
    if emit_resumed:
        workflow_store.append_run_event(
            conn,
            tenant_id=run_row.tenant_id,
            run_id=run_row.id,
            event_type="run.resumed",
            node_name="worker",
            payload={
                "round_id": run_row.round_id,
                "outcome": outcome,
                "attempt_no": run_row.attempt_no,
            },
            trace_id=trace_id,
            db_now=db_now,
        )
        audit.record_audit(
            conn,
            actor,
            "workflow.resumed",
            run_row.id,
            trace_id,
            {
                "round_id": run_row.round_id,
                "outcome": outcome,
                "attempt_no": run_row.attempt_no,
            },
        )
    workflow_store.append_run_event(
        conn,
        tenant_id=run_row.tenant_id,
        run_id=run_row.id,
        event_type="run.succeeded",
        node_name="finalize_round_projection",
        payload={"round_id": run_row.round_id, "outcome": outcome},
        trace_id=trace_id,
        db_now=db_now,
    )
    audit.record_audit(
        conn,
        actor,
        "workflow.succeeded",
        run_row.id,
        trace_id,
        {"round_id": run_row.round_id, "outcome": outcome},
    )


def execute_workflow_start(
    conn: Connection,
    *,
    tenant_id: str,
    run_id: str,
    trace_id: str,
    conn_params: CheckpointerParams,
) -> None:
    """Execute WORKFLOW_START under a short-pulse session advisory lock until WAITING."""
    probe = workflow_store.get_workflow_run(conn, tenant_id, run_id, for_update=False)
    if probe is None:
        raise JobExecutionError("run_not_found", retryable=False)

    with checkpointer.thread_advisory_lock(
        conn_params, tenant_id=tenant_id, thread_id=probe.thread_id
    ) as acquired:
        if not acquired:
            raise JobExecutionError("thread_locked", retryable=True)

        quote_row, round_row, task_rows, run_row = _lock_run_hierarchy(
            conn,
            tenant_id=tenant_id,
            quote_id=probe.quote_id,
            quote_rev=probe.quote_rev,
            round_id=probe.round_id,
            run_id=probe.id,
        )

        if run_row.status in {
            WorkflowRunStatus.SUCCEEDED.value,
            WorkflowRunStatus.CANCELLED.value,
            WorkflowRunStatus.FAILED.value,
            WorkflowRunStatus.WAITING.value,
        }:
            return

        if run_row.graph_version != SALES_REVIEW_GRAPH_VERSION:
            raise JobExecutionError("graph_version_mismatch", retryable=False)

        round_status = str(round_row["status"])
        if round_status == ReviewRoundStatus.EXPIRED.value and run_row.status in {
            WorkflowRunStatus.QUEUED.value,
            WorkflowRunStatus.RETRYABLE.value,
        }:
            _ = transition_workflow_run(
                run_row.status,
                "resume_and_complete",
                attempt_no=run_row.attempt_no,
                graph_version=run_row.graph_version,
                round_status=round_status,
            )
            _project_succeeded(
                conn,
                run_row=run_row,
                outcome=round_status,
                checkpoint_ref=run_row.checkpoint_ref,
                trace_id=trace_id,
                emit_resumed=False,
            )
            return

        if round_status == ReviewRoundStatus.CANCELLED.value:
            return
        if (
            round_status != ReviewRoundStatus.PENDING.value
            or str(quote_row["status"]) != QuoteStatus.IN_REVIEW.value
        ):
            raise JobExecutionError("state_conflict", retryable=False)

        _verify_c1_live_memberships(
            conn,
            tenant_id=tenant_id,
            opportunity_id=str(quote_row["opportunity_id"]),
            submitted_by=str(round_row["submitted_by"]),
            task_rows=task_rows,
        )

        try:
            tr_start = transition_workflow_run(
                run_row.status,
                "start",
                attempt_no=run_row.attempt_no,
                graph_version=run_row.graph_version,
                round_status=round_status,
            )
        except WorkflowContractError as exc:
            raise JobExecutionError(exc.code, retryable=False) from exc

        db_now = workflow_store.db_clock(conn)
        workflow_store.mark_workflow_run_running(
            conn,
            tenant_id=tenant_id,
            run_id=run_row.id,
            attempt_no=tr_start.attempt_no,
            set_started=tr_start.set_started,
            db_now=db_now,
        )
        workflow_store.append_run_event(
            conn,
            tenant_id=tenant_id,
            run_id=run_row.id,
            event_type="run.started",
            node_name="worker",
            payload={
                "attempt_no": tr_start.attempt_no,
                "graph_version": run_row.graph_version,
            },
            trace_id=trace_id,
            db_now=db_now,
        )
        actor = jobs.resolve_audit_actor(
            conn, tenant_id=tenant_id, round_id=run_row.round_id, run_id=run_row.id
        )
        audit.record_audit(
            conn,
            actor,
            "workflow.started",
            run_row.id,
            trace_id,
            {
                "round_id": run_row.round_id,
                "quote_id": run_row.quote_id,
                "quote_rev": run_row.quote_rev,
                "attempt_no": tr_start.attempt_no,
                "graph_version": run_row.graph_version,
            },
        )

        required_roles = [str(role) for role in round_row["required_roles"]]
        task_ids = sorted(str(task["id"]) for task in task_rows)
        cfg: RunnableConfig = {"configurable": {"thread_id": run_row.thread_id}}

        try:
            with checkpointer.open_checkpointer(conn_params, setup=False) as saver:
                graph = build_sales_review_graph(
                    checkpointer=saver,
                    round_outcome_loader=_round_outcome_loader(conn),
                )
                existing_tuple = saver.get_tuple(cfg)
                if existing_tuple is not None:
                    _validate_checkpoint_ownership(existing_tuple.checkpoint, run_row=run_row)
                    snap = graph.get_state(cfg)
                    pending_ids = extract_interrupt_ids(snap.interrupts)
                    if len(pending_ids) == 1:
                        live_interrupt_id = pending_ids[0]
                        checkpoint_ref = str(existing_tuple.config["configurable"]["checkpoint_id"])
                    elif snap.next and not pending_ids:
                        # Crash occurred after an earlier superstep but before interrupt():
                        # continue the existing checkpoint to reach collect_forms_and_wait.
                        continued = graph.invoke(None, config=cfg)
                        interrupt_ids = extract_interrupt_ids(continued.get("__interrupt__"))
                        if len(interrupt_ids) != 1:
                            raise JobExecutionError("interrupt_mismatch", retryable=False)
                        live_interrupt_id = interrupt_ids[0]
                        saved_tuple = saver.get_tuple(cfg)
                        if saved_tuple is None:
                            raise JobExecutionError("checkpoint_missing", retryable=False)
                        checkpoint_ref = str(saved_tuple.config["configurable"]["checkpoint_id"])
                    else:
                        raise JobExecutionError("interrupt_mismatch", retryable=False)
                else:
                    initial_state = validate_sales_review_state(
                        {
                            "schema_version": SALES_REVIEW_STATE_SCHEMA_VERSION,
                            "tenant_id": tenant_id,
                            "run_id": run_row.id,
                            "thread_id": run_row.thread_id,
                            "graph_version": run_row.graph_version,
                            "opportunity_id": str(quote_row["opportunity_id"]),
                            "quote_id": run_row.quote_id,
                            "quote_rev": run_row.quote_rev,
                            "round_id": run_row.round_id,
                            "round_no": int(round_row["round_no"]),
                            "content_hash": str(round_row["content_hash"]),
                            "release_id": (
                                str(quote_row["release_id"])
                                if quote_row["release_id"] is not None
                                else None
                            ),
                            "price_book_id": str(quote_row["price_book_id"]),
                            "required_roles": required_roles,
                            "task_ids": task_ids,
                            "prepared_task_ids": [],
                            "resolved_round_id": None,
                            "outcome": None,
                        }
                    )
                    invoked = graph.invoke(initial_state, config=cfg)
                    interrupt_ids = extract_interrupt_ids(invoked.get("__interrupt__"))
                    if len(interrupt_ids) != 1:
                        raise JobExecutionError("interrupt_mismatch", retryable=False)
                    live_interrupt_id = interrupt_ids[0]
                    saved_tuple = saver.get_tuple(cfg)
                    if saved_tuple is None:
                        raise JobExecutionError("checkpoint_missing", retryable=False)
                    checkpoint_ref = str(saved_tuple.config["configurable"]["checkpoint_id"])
        except WorkflowContractError as exc:
            raise JobExecutionError(exc.code, retryable=False) from exc

        wait_now = workflow_store.db_clock(conn)
        _ = transition_workflow_run(
            WorkflowRunStatus.RUNNING,
            "wait",
            attempt_no=tr_start.attempt_no,
            checkpoint_ref=checkpoint_ref,
            live_interrupt_id=live_interrupt_id,
        )
        workflow_store.mark_workflow_run_waiting(
            conn,
            tenant_id=tenant_id,
            run_id=run_row.id,
            checkpoint_ref=checkpoint_ref,
            live_interrupt_id=live_interrupt_id,
            db_now=wait_now,
        )
        # Iron rule (§3.1): idempotent card outbox writes occur AFTER checkpoint interrupt.
        for task in task_rows:
            if str(task["status"]) != ReviewTaskStatus.PENDING.value:
                continue
            tid = str(task["id"])
            workflow_store.insert_outbox_event(
                conn,
                tenant_id=tenant_id,
                event_key=card_outbox_key(tenant_id, tid),
                kind=OutboxKind.CARD_DISPATCH_SIM.value,
                run_id=run_row.id,
                round_id=run_row.round_id,
                payload={
                    "task_id": tid,
                    "required_role": str(task["required_role"]),
                    "round_id": run_row.round_id,
                },
                trace_id=trace_id,
                on_conflict="ignore",
            )
        workflow_store.append_run_event(
            conn,
            tenant_id=tenant_id,
            run_id=run_row.id,
            event_type="run.waiting",
            node_name="collect_forms_and_wait",
            payload={
                "round_id": run_row.round_id,
                "task_count": len(task_rows),
                "required_roles": required_roles,
            },
            trace_id=trace_id,
            db_now=wait_now,
        )
        audit.record_audit(
            conn,
            actor,
            "workflow.waiting",
            run_row.id,
            trace_id,
            {
                "round_id": run_row.round_id,
                "quote_id": run_row.quote_id,
                "quote_rev": run_row.quote_rev,
                "required_roles": required_roles,
            },
        )


def execute_workflow_resume(
    conn: Connection,
    *,
    tenant_id: str,
    run_id: str,
    trace_id: str,
    conn_params: CheckpointerParams,
    expected_interrupt_id: str | None = None,
) -> None:
    """Verify graph_version & live_interrupt_id, resume checkpoint and project SUCCEEDED."""
    probe = workflow_store.get_workflow_run(conn, tenant_id, run_id, for_update=False)
    if probe is None:
        raise JobExecutionError("run_not_found", retryable=False)

    with checkpointer.thread_advisory_lock(
        conn_params, tenant_id=tenant_id, thread_id=probe.thread_id
    ) as acquired:
        if not acquired:
            raise JobExecutionError("thread_locked", retryable=True)

        _, round_row, _, run_row = _lock_run_hierarchy(
            conn,
            tenant_id=tenant_id,
            quote_id=probe.quote_id,
            quote_rev=probe.quote_rev,
            round_id=probe.round_id,
            run_id=probe.id,
        )

        if run_row.status == WorkflowRunStatus.SUCCEEDED.value:
            workflow_store.mark_outbox_dispatched_by_event_key(
                conn,
                tenant_id=tenant_id,
                event_key=resume_outbox_key(tenant_id, run_row.round_id),
            )
            return
        if run_row.status in {
            WorkflowRunStatus.CANCELLED.value,
            WorkflowRunStatus.FAILED.value,
        }:
            return

        if run_row.graph_version != SALES_REVIEW_GRAPH_VERSION:
            raise JobExecutionError("graph_version_mismatch", retryable=False)

        round_status = str(round_row["status"])
        if round_status == ReviewRoundStatus.CANCELLED.value:
            return
        if round_status not in _TERMINAL_ROUND_OUTCOMES:
            raise JobExecutionError("round_not_resolved", retryable=False)

        if (
            run_row.status in {WorkflowRunStatus.QUEUED.value, WorkflowRunStatus.RETRYABLE.value}
            and round_status == ReviewRoundStatus.EXPIRED.value
            and run_row.live_interrupt_id is None
        ):
            _ = transition_workflow_run(
                run_row.status,
                "resume_and_complete",
                attempt_no=run_row.attempt_no,
                graph_version=run_row.graph_version,
                round_status=round_status,
            )
            _project_succeeded(
                conn,
                run_row=run_row,
                outcome=round_status,
                checkpoint_ref=run_row.checkpoint_ref,
                trace_id=trace_id,
                emit_resumed=False,
            )
            return

        cfg: RunnableConfig = {"configurable": {"thread_id": run_row.thread_id}}
        final_ckpt_ref: str | None = run_row.checkpoint_ref
        try:
            with checkpointer.open_checkpointer(conn_params, setup=False) as saver:
                tup = saver.get_tuple(cfg)
                if tup is None:
                    raise JobExecutionError("checkpoint_missing", retryable=False)

                _validate_checkpoint_ownership(tup.checkpoint, run_row=run_row)

                graph = build_sales_review_graph(
                    checkpointer=saver,
                    round_outcome_loader=_round_outcome_loader(conn),
                )
                snap = graph.get_state(cfg)
                pending_ids = extract_interrupt_ids(snap.interrupts)

                if not snap.next and not pending_ids:
                    # §3.2 crash-after-END recovery: project without re-running Command(resume).
                    final_ckpt_ref = str(tup.config["configurable"]["checkpoint_id"])
                    _project_succeeded(
                        conn,
                        run_row=run_row,
                        outcome=round_status,
                        checkpoint_ref=final_ckpt_ref,
                        trace_id=trace_id,
                        emit_resumed=False,
                    )
                    return

                if len(pending_ids) != 1:
                    raise JobExecutionError("interrupt_mismatch", retryable=False)
                checkpoint_interrupt_id = pending_ids[0]
                if (
                    not run_row.live_interrupt_id
                    or checkpoint_interrupt_id != run_row.live_interrupt_id
                ):
                    raise JobExecutionError("interrupt_mismatch", retryable=False)
                if (
                    expected_interrupt_id is not None
                    and expected_interrupt_id != checkpoint_interrupt_id
                ):
                    raise JobExecutionError("interrupt_mismatch", retryable=False)

                _ = transition_workflow_run(
                    run_row.status,
                    "resume_and_complete",
                    attempt_no=run_row.attempt_no,
                    graph_version=run_row.graph_version,
                    round_status=round_status,
                    live_interrupt_id=run_row.live_interrupt_id,
                    checkpoint_interrupt_id=checkpoint_interrupt_id,
                )

                resumed = graph.invoke(
                    Command(resume={checkpoint_interrupt_id: {"round_id": run_row.round_id}}),
                    config=cfg,
                )
                if (
                    not isinstance(resumed, Mapping)
                    or resumed.get("outcome") != round_status
                    or resumed.get("resolved_round_id") != run_row.round_id
                ):
                    raise JobExecutionError("interrupt_mismatch", retryable=False)

                tup_after = saver.get_tuple(cfg)
                final_ckpt_ref = (
                    str(tup_after.config["configurable"]["checkpoint_id"])
                    if tup_after is not None
                    else run_row.checkpoint_ref
                )
        except WorkflowContractError as exc:
            raise JobExecutionError(exc.code, retryable=False) from exc

        _project_succeeded(
            conn,
            run_row=run_row,
            outcome=round_status,
            checkpoint_ref=final_ckpt_ref,
            trace_id=trace_id,
            emit_resumed=True,
        )


def read_run_detail(conn: Connection, actor: Member, run_id: str) -> dict[str, Any]:
    """GET /v1/runs/{run_id} — C1 scoped, strictly sanitized run status summary (§5.1)."""
    run_row = workflow_store.get_workflow_run(conn, actor.tenant_id, run_id)
    if run_row is None:
        raise errors.not_found()

    rr = review_rounds.c
    round_row = (
        conn.execute(
            select(review_rounds).where(rr.tenant_id == actor.tenant_id, rr.id == run_row.round_id)
        )
        .mappings()
        .first()
    )
    q = quotes.c
    quote_row = (
        conn.execute(
            select(q.opportunity_id).where(
                q.tenant_id == actor.tenant_id,
                q.id == run_row.quote_id,
                q.rev == run_row.quote_rev,
            )
        )
        .mappings()
        .first()
    )
    if round_row is None or quote_row is None:
        raise errors.not_found()

    opportunity_id = str(quote_row["opportunity_id"])
    o = opportunities.c
    owner_id = conn.scalar(
        select(o.owner_id).where(o.tenant_id == actor.tenant_id, o.id == opportunity_id).limit(1)
    )
    if owner_id is None:
        raise errors.not_found()

    rt = review_tasks.c
    task_rows = list(
        conn.execute(
            select(rt.assignee_id, rt.required_role, rt.status)
            .where(rt.tenant_id == actor.tenant_id, rt.round_id == run_row.round_id)
            .order_by(rt.id.asc())
        )
        .mappings()
        .all()
    )

    is_sales_owner = actor.role == "sales" and actor.user_id == str(owner_id)
    if not is_sales_owner:
        assigned_tasks = [t for t in task_rows if str(t["assignee_id"]) == actor.user_id]
        if not assigned_tasks:
            raise errors.not_found()
        role_matches = actor.role in REVIEWER_ROLES and any(
            str(t["required_role"]) == actor.role for t in assigned_tasks
        )
        if not role_matches:
            raise errors.forbidden()

    pending_role_set = {
        str(t["required_role"])
        for t in task_rows
        if str(t["status"]) == ReviewTaskStatus.PENDING.value and t["required_role"] is not None
    }
    ordered_waiting: list[str] = []
    for role in round_row["required_roles"]:
        role_str = str(role)
        if role_str in pending_role_set and role_str not in ordered_waiting:
            ordered_waiting.append(role_str)
    for role_str in sorted(pending_role_set):
        if role_str not in ordered_waiting:
            ordered_waiting.append(role_str)

    return {
        "run_id": run_row.id,
        "thread_id": run_row.thread_id,
        "graph_name": run_row.graph_name,
        "graph_version": run_row.graph_version,
        "status": run_row.status,
        "outcome": run_row.outcome,
        "attempt_no": run_row.attempt_no,
        "opportunity_id": opportunity_id,
        "quote_id": run_row.quote_id,
        "quote_rev": run_row.quote_rev,
        "round_id": run_row.round_id,
        "round_no": int(round_row["round_no"]),
        "round_status": str(round_row["status"]),
        "waiting_roles": ordered_waiting,
        "last_seq": run_row.last_seq,
        "error_code": run_row.error_code,
        "started_at": iso_z(run_row.started_at) if run_row.started_at is not None else None,
        "waiting_since": (
            iso_z(run_row.waiting_since) if run_row.waiting_since is not None else None
        ),
        "resolved_at": iso_z(run_row.resolved_at) if run_row.resolved_at is not None else None,
        "created_at": iso_z(run_row.created_at),
        "updated_at": iso_z(run_row.updated_at),
    }

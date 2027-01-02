"""Offline T15 domain workflow contracts, dual run IDs, state machines and events."""

import ast
from pathlib import Path
from typing import Any

import pytest

import pilot.domain.states as states
import pilot.domain.workflow as wf

ROOT = Path(__file__).resolve().parents[2]
DOMAIN_DIR = ROOT / "src" / "pilot" / "domain"

FORBIDDEN_DOMAIN_IMPORTS = {
    "fastapi",
    "pydantic",
    "sqlalchemy",
    "psycopg",
    "langgraph",
    "jinja2",
    "starlette",
}
ALLOWED_DOMAIN_TOP_LEVEL = {
    "collections",
    "dataclasses",
    "decimal",
    "enum",
    "hashlib",
    "json",
    "typing",
    "pilot",
}
VALID_HASH = "421cf87c889c5dd2d2159612d843ee430fb12ee16d76779cbe2eb532a80ea441"


def _valid_state(**overrides: Any) -> dict[str, Any]:
    state: dict[str, Any] = {
        "schema_version": "1",
        "tenant_id": "t_demo",
        "run_id": "RUN-0123456789abcdef",
        "thread_id": "thr-0123456789abcdef",
        "graph_version": "p3.v1",
        "opportunity_id": "OP-001",
        "quote_id": "QT-001",
        "quote_rev": 1,
        "round_id": "RR-001",
        "round_no": 1,
        "content_hash": VALID_HASH,
        "release_id": "K1",
        "price_book_id": "PL-01",
        "required_roles": ["technical", "finance"],
        "task_ids": ["RT-tech-1", "RT-fin-1"],
        "prepared_task_ids": ["RT-tech-1"],
        "resolved_round_id": None,
        "outcome": None,
    }
    state.update(overrides)
    return state


def test_ac1_domain_package_zero_framework_or_extra_imports() -> None:
    files = sorted(DOMAIN_DIR.glob("*.py"))
    names = {path.name for path in files}
    assert {"__init__.py", "states.py", "workflow.py"} <= names

    imported: set[str] = set()
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                imported.add(node.module.split(".")[0])

    assert imported.isdisjoint(FORBIDDEN_DOMAIN_IMPORTS)
    assert imported <= ALLOWED_DOMAIN_TOP_LEVEL


def test_ac2_dual_run_ids_confusion_and_epoch_validation() -> None:
    assert wf.validate_thread_id("thr-abcd1234") == "thr-abcd1234"
    assert wf.validate_run_id("RUN-abcd1234") == "RUN-abcd1234"
    assert wf.validate_attempt_no(1) == 1
    assert wf.validate_claim_epoch(0) == 0

    identity = wf.WorkflowExecutionIdentity(
        tenant_id="t_demo",
        run_id="RUN-abcd1234",
        thread_id="thr-abcd1234",
        attempt_no=2,
        claim_epoch=3,
    )
    assert identity.attempt_no == 2 and identity.claim_epoch == 3

    with pytest.raises(wf.WorkflowContractError) as swapped_thread:
        wf.validate_thread_id("RUN-abcd1234")
    assert swapped_thread.value.code == "run_thread_id_confused"

    with pytest.raises(wf.WorkflowContractError) as swapped_run:
        wf.validate_run_id("thr-abcd1234")
    assert swapped_run.value.code == "run_thread_id_confused"

    for bad_id in ("", "thr-short", "thr-bad space", "thr-line\nbreak"):
        with pytest.raises(wf.WorkflowContractError):
            wf.validate_thread_id(bad_id)
        with pytest.raises(wf.WorkflowContractError):
            wf.validate_run_id(bad_id)

    for bad_attempt in (0, -1, True, "1"):
        with pytest.raises(wf.WorkflowContractError):
            wf.validate_attempt_no(bad_attempt)

    for bad_epoch in (-1, True, False, "0"):
        with pytest.raises(wf.WorkflowContractError):
            wf.validate_claim_epoch(bad_epoch)

    assert wf.resume_outbox_key("t_demo", "RR-1") == "resume:t_demo:RR-1"
    assert wf.card_outbox_key("t_demo", "RT-1") == "card:t_demo:RT-1"
    assert wf.start_job_dedupe_key("RUN-abcd1234") == "start:RUN-abcd1234"
    assert wf.api_inbox_key("RT-" + "a" * 32, "k" * 128) == f"api:RT-{'a' * 32}:{'k' * 128}"
    with pytest.raises(wf.WorkflowContractError):
        wf.api_inbox_key("RT-1", "k" * 129)


def test_ac2_sales_review_state_sanitization_and_idempotent_reducer() -> None:
    validated = wf.validate_sales_review_state(_valid_state())
    assert validated["run_id"] == "RUN-0123456789abcdef"
    assert validated["thread_id"] == "thr-0123456789abcdef"

    for forbidden in (
        "raw_request",
        "reason",
        "gross_total",
        "discount_rate",
        "object_key",
        "token",
        "jwt_secret",
    ):
        dirty = _valid_state()
        dirty[forbidden] = "leak"
        with pytest.raises(wf.WorkflowContractError) as exc:
            wf.validate_sales_review_state(dirty)
        assert exc.value.code == "sensitive_field_forbidden"

    extra = _valid_state()
    extra["unexpected"] = 1
    with pytest.raises(wf.WorkflowContractError):
        wf.validate_sales_review_state(extra)

    with pytest.raises(wf.WorkflowContractError) as bad_subset:
        wf.validate_sales_review_state(_valid_state(prepared_task_ids=["RT-unknown"]))
    assert bad_subset.value.code == "invalid_task_ids"

    with pytest.raises(wf.WorkflowContractError) as bad_hash:
        wf.validate_sales_review_state(_valid_state(content_hash="not-hex"))
    assert bad_hash.value.code == "content_hash_mismatch"

    first = wf.merge_prepared_task_ids(["RT-tech-1"], ["RT-tech-1", "RT-fin-1"])
    second = wf.merge_prepared_task_ids(first, ["RT-fin-1", "RT-tech-1"])
    assert first == ["RT-tech-1", "RT-fin-1"]
    assert second == first


def test_ac3_seven_contracts_c1_through_c7() -> None:
    # C1 identity & scope
    wf.check_c1_identity_scope(
        actor_tenant_id="t1",
        resource_tenant_id="t1",
        actor_id="tech_1",
        actor_role="technical",
        actor_active=True,
        allowed_roles=("technical", "finance"),
        assignee_id="tech_1",
    )
    with pytest.raises(wf.WorkflowContractError) as c1_tenant:
        wf.check_c1_identity_scope(
            actor_tenant_id="t2",
            resource_tenant_id="t1",
            actor_id="sales_2",
            actor_role="sales",
            actor_active=True,
            allowed_roles=("sales",),
        )
    assert c1_tenant.value.code == "not_found"

    with pytest.raises(wf.WorkflowContractError) as c1_worker:
        wf.check_c1_identity_scope(
            actor_tenant_id="t1",
            resource_tenant_id="t1",
            actor_id="tech_1",
            actor_role="sales",
            actor_active=True,
            allowed_roles=("technical",),
            worker_recheck=True,
        )
    assert c1_worker.value.code == "member_inactive_or_conflict"

    # C2 I/O schema
    wf.check_c2_io_payload(
        payload={"round_no": 1},
        required_keys=frozenset({"round_no"}),
        schema_version="1",
        event_key="evt-01",
    )
    with pytest.raises(wf.WorkflowContractError):
        wf.check_c2_io_payload(
            payload={"round_no": 1, "extra": True},
            required_keys=frozenset({"round_no"}),
        )

    # C3 state & concurrency
    wf.check_c3_state_concurrency(
        run_id="RUN-abcd1234",
        thread_id="thr-abcd1234",
        graph_version="p3.v1",
        expected_rev=2,
        actual_rev=2,
        expected_claim_epoch=4,
        actual_claim_epoch=4,
    )
    with pytest.raises(wf.WorkflowContractError) as c3_ver:
        wf.check_c3_state_concurrency(
            run_id="RUN-abcd1234",
            thread_id="thr-abcd1234",
            graph_version="p3.v0",
        )
    assert c3_ver.value.code == "graph_version_mismatch"
    with pytest.raises(wf.WorkflowContractError) as c3_lease:
        wf.check_c3_state_concurrency(
            run_id="RUN-abcd1234",
            thread_id="thr-abcd1234",
            graph_version="p3.v1",
            expected_claim_epoch=3,
            actual_claim_epoch=4,
        )
    assert c3_lease.value.code == "lease_lost"

    # C4 evidence & versions
    wf.check_c4_evidence_version(
        expected_content_hash=VALID_HASH,
        actual_content_hash=VALID_HASH,
        release_id="K1",
        price_window_open=True,
        quote_expired=False,
    )
    with pytest.raises(wf.WorkflowContractError) as c4_rel:
        wf.check_c4_evidence_version(
            expected_content_hash=VALID_HASH,
            actual_content_hash=VALID_HASH,
            release_id="K0",
            price_window_open=True,
            quote_expired=False,
        )
    assert c4_rel.value.code == "release_unavailable"

    # C5 external ops & dedupe
    wf.check_c5_external_operation(
        event_key="evt-01",
        attempt=1,
        max_attempts=3,
        lease_active=True,
    )
    with pytest.raises(wf.WorkflowContractError) as c5_dup:
        wf.check_c5_external_operation(
            event_key="evt-01",
            attempt=1,
            max_attempts=3,
            lease_active=True,
            already_processed=True,
            same_payload_hash=True,
        )
    assert c5_dup.value.code == "duplicate_event"
    with pytest.raises(wf.WorkflowContractError) as c5_conflict:
        wf.check_c5_external_operation(
            event_key="evt-01",
            attempt=1,
            max_attempts=3,
            lease_active=True,
            already_processed=True,
            same_payload_hash=False,
        )
    assert c5_conflict.value.code == "idempotency_conflict"

    # C6 human decision & single resume emission
    wf.check_c6_human_decision(
        round_status="PENDING",
        task_status="PENDING",
        actor_id="tech_1",
        assignee_id="tech_1",
        submitter_id="sales_1",
        owner_id="sales_1",
        round_deadline_passed=False,
        checkpoint_interrupt_id="int-1",
        live_interrupt_id="int-1",
        require_interrupt_match=True,
    )
    with pytest.raises(wf.WorkflowContractError) as c6_self:
        wf.check_c6_human_decision(
            round_status="PENDING",
            task_status="PENDING",
            actor_id="sales_1",
            assignee_id="sales_1",
            submitter_id="sales_1",
            owner_id="sales_1",
            round_deadline_passed=False,
        )
    assert c6_self.value.code == "self_approval_forbidden"

    with pytest.raises(wf.WorkflowContractError) as c6_int:
        wf.check_c6_human_decision(
            round_status="PENDING",
            task_status="PENDING",
            actor_id="tech_1",
            assignee_id="tech_1",
            submitter_id="sales_1",
            owner_id="sales_1",
            round_deadline_passed=False,
            checkpoint_interrupt_id="int-1",
            live_interrupt_id="int-2",
            require_interrupt_match=True,
        )
    assert c6_int.value.code == "interrupt_mismatch"

    assert wf.should_emit_workflow_resume("PENDING", "APPROVED") is True
    assert wf.should_emit_workflow_resume("PENDING", "REJECTED") is True
    assert wf.should_emit_workflow_resume("PENDING", "EXPIRED") is True
    assert wf.should_emit_workflow_resume("PENDING", "CANCELLED") is False
    assert wf.should_emit_workflow_resume("APPROVED", "APPROVED") is False

    # C7 audit / observability
    cleaned = wf.check_c7_audit_observability(
        trace_id="trace-123",
        details={"round_id": "RR-1", "attempt_no": 1, "roles": ["technical"]},
    )
    assert cleaned["round_id"] == "RR-1"
    with pytest.raises(wf.WorkflowContractError) as c7_trace:
        wf.check_c7_audit_observability(trace_id="", details={"round_id": "RR-1"})
    assert c7_trace.value.code == "audit_missing_trace"
    with pytest.raises(wf.WorkflowContractError) as c7_leak:
        wf.check_c7_audit_observability(trace_id="trace-1", details={"reason": "too expensive"})
    assert c7_leak.value.code == "audit_details_rejected"


def test_ac4_p3_state_enum_partitions() -> None:
    assert states.ACTIVE_WORKFLOW_RUN_STATUSES.isdisjoint(states.TERMINAL_WORKFLOW_RUN_STATUSES)
    assert states.ACTIVE_WORKFLOW_RUN_STATUSES | states.TERMINAL_WORKFLOW_RUN_STATUSES == frozenset(
        states.WorkflowRunStatus
    )
    assert states.ACTIVE_JOB_STATUSES.isdisjoint(states.TERMINAL_JOB_STATUSES)
    assert states.ACTIVE_JOB_STATUSES | states.TERMINAL_JOB_STATUSES == frozenset(states.JobStatus)
    assert {item.value for item in states.WorkflowOutcome} == {
        "APPROVED",
        "REJECTED",
        "EXPIRED",
        "CANCELLED",
    }
    assert {item.value for item in states.InboxStatus} == {"PROCESSED", "IGNORED"}
    assert {item.value for item in states.OutboxStatus} == {
        "PENDING",
        "DISPATCHED",
        "FAILED",
        "CANCELLED",
    }


def test_ac4_workflow_run_and_job_state_machines() -> None:
    # Normal flow: QUEUED -> RUNNING -> WAITING -> SUCCEEDED(APPROVED)
    t1 = wf.transition_workflow_run(None, "create")
    assert t1.to_status == states.WorkflowRunStatus.QUEUED
    t2 = wf.transition_workflow_run(t1.to_status, "start", attempt_no=1)
    assert t2.to_status == states.WorkflowRunStatus.RUNNING and t2.set_started
    t3 = wf.transition_workflow_run(
        t2.to_status, "wait", checkpoint_ref="ckpt-1", live_interrupt_id="int-1"
    )
    assert t3.to_status == states.WorkflowRunStatus.WAITING and t3.set_waiting
    t4 = wf.transition_workflow_run(
        t3.to_status,
        "resume_and_complete",
        round_status=states.ReviewRoundStatus.APPROVED,
        live_interrupt_id="int-1",
        checkpoint_interrupt_id="int-1",
    )
    assert t4.to_status == states.WorkflowRunStatus.SUCCEEDED
    assert t4.outcome == states.WorkflowOutcome.APPROVED and t4.set_resolved

    # Retry -> DLQ -> replay_dlq -> RETRYABLE -> RUNNING -> EXPIRED convergence
    retry = wf.transition_workflow_run(
        states.WorkflowRunStatus.RUNNING,
        "schedule_retry",
        attempt=1,
        max_attempts=3,
        error_code="db_unavailable",
    )
    assert retry.to_status == states.WorkflowRunStatus.RETRYABLE
    failed = wf.transition_workflow_run(retry.to_status, "fail", error_code="max_attempts_exceeded")
    assert failed.to_status == states.WorkflowRunStatus.FAILED and failed.set_resolved
    replayed = wf.transition_workflow_run(
        failed.to_status, "replay_dlq", round_status=states.ReviewRoundStatus.PENDING
    )
    assert replayed.to_status == states.WorkflowRunStatus.RETRYABLE and replayed.clear_resolution
    expired_before_wait = wf.transition_workflow_run(
        replayed.to_status,
        "resume_and_complete",
        round_status=states.ReviewRoundStatus.EXPIRED,
    )
    assert expired_before_wait.to_status == states.WorkflowRunStatus.SUCCEEDED
    assert expired_before_wait.outcome == states.WorkflowOutcome.EXPIRED

    # Cancelled run rejects stale resume
    cancelled = wf.transition_workflow_run(
        states.WorkflowRunStatus.WAITING, "cancel", cause="withdrawn"
    )
    assert cancelled.to_status == states.WorkflowRunStatus.CANCELLED
    with pytest.raises(wf.WorkflowContractError) as stale:
        wf.transition_workflow_run(
            cancelled.to_status,
            "resume_and_complete",
            round_status=states.ReviewRoundStatus.APPROVED,
            live_interrupt_id="int-1",
            checkpoint_interrupt_id="int-1",
        )
    assert stale.value.code == "stale_resume_invalidated"

    # Illegal jump QUEUED -> SUCCEEDED (via wait or complete on PENDING)
    with pytest.raises(wf.WorkflowContractError):
        wf.transition_workflow_run(states.WorkflowRunStatus.QUEUED, "wait")

    # Job lease claim, stale claim_epoch split-brain prevention, backoff & DLQ
    j1 = wf.transition_job(
        states.JobStatus.QUEUED, "claim", attempt=0, max_attempts=3, claim_epoch=0
    )
    assert j1.to_status == states.JobStatus.CLAIMED and j1.attempt == 1 and j1.claim_epoch == 1
    # Lease expired -> another worker reclaims incrementing claim_epoch to 2
    j2 = wf.transition_job(
        j1.to_status,
        "claim",
        attempt=j1.attempt,
        max_attempts=3,
        claim_epoch=j1.claim_epoch,
        lease_expired=True,
    )
    assert j2.attempt == 2 and j2.claim_epoch == 2
    # Stale worker with epoch=1 cannot complete
    with pytest.raises(wf.WorkflowContractError) as split_brain:
        wf.transition_job(
            j2.to_status,
            "complete",
            attempt=j2.attempt,
            max_attempts=3,
            claim_epoch=j2.claim_epoch,
            expected_claim_epoch=1,
        )
    assert split_brain.value.code == "lease_lost"

    j_retry = wf.transition_job(
        j2.to_status,
        "fail",
        attempt=j2.attempt,
        max_attempts=3,
        claim_epoch=j2.claim_epoch,
        expected_claim_epoch=2,
        retryable=True,
        retry_base_seconds=2,
        error_code="db_unavailable",
    )
    assert j_retry.to_status == states.JobStatus.RETRYABLE and j_retry.backoff_seconds == 4
    j3 = wf.transition_job(
        j_retry.to_status,
        "claim",
        attempt=j_retry.attempt,
        max_attempts=3,
        claim_epoch=j_retry.claim_epoch,
    )
    j_dlq = wf.transition_job(
        j3.to_status,
        "fail",
        attempt=j3.attempt,
        max_attempts=3,
        claim_epoch=j3.claim_epoch,
        expected_claim_epoch=j3.claim_epoch,
        retryable=True,
        error_code="db_unavailable",
    )
    assert j_dlq.to_status == states.JobStatus.DEAD_LETTER
    j_replay = wf.transition_job(
        j_dlq.to_status,
        "replay_dlq",
        attempt=j_dlq.attempt,
        max_attempts=j_dlq.max_attempts,
        claim_epoch=j_dlq.claim_epoch,
    )
    assert j_replay.to_status == states.JobStatus.QUEUED and j_replay.max_attempts == 4


def test_ac4_withdraw_supersede_and_run_event_whitelist() -> None:
    withdrawn = wf.transition_withdraw_review(
        quote_status=states.QuoteStatus.IN_REVIEW,
        is_latest_revision=True,
        round_status=states.ReviewRoundStatus.PENDING,
        expected_round_no=1,
        actual_round_no=1,
        round_deadline_passed=False,
        quote_validity_passed=False,
        active_run_status=states.WorkflowRunStatus.WAITING,
    )
    assert withdrawn.quote_status == states.QuoteStatus.DRAFT
    assert withdrawn.round_status == states.ReviewRoundStatus.CANCELLED
    assert withdrawn.workflow_run_status == states.WorkflowRunStatus.CANCELLED
    assert wf.next_round_no(1) == 2

    # Expired round/quote cannot withdraw back to DRAFT (P3-R2)
    with pytest.raises(wf.WorkflowContractError) as exp_round:
        wf.transition_withdraw_review(
            quote_status=states.QuoteStatus.IN_REVIEW,
            is_latest_revision=True,
            round_status=states.ReviewRoundStatus.PENDING,
            expected_round_no=1,
            actual_round_no=1,
            round_deadline_passed=True,
            quote_validity_passed=True,
            active_run_status=states.WorkflowRunStatus.WAITING,
        )
    assert exp_round.value.code == "round_expired"

    with pytest.raises(wf.WorkflowContractError) as exp_quote:
        wf.transition_withdraw_review(
            quote_status=states.QuoteStatus.EXPIRED,
            is_latest_revision=True,
            round_status=states.ReviewRoundStatus.EXPIRED,
            expected_round_no=1,
            actual_round_no=1,
            round_deadline_passed=False,
            quote_validity_passed=True,
            active_run_status=None,
        )
    assert exp_quote.value.code == "quote_expired"

    superseded = wf.transition_supersede_in_review(
        source_quote_status=states.QuoteStatus.IN_REVIEW,
        round_status=states.ReviewRoundStatus.PENDING,
        active_run_status=states.WorkflowRunStatus.WAITING,
    )
    assert superseded.source_quote_status == states.QuoteStatus.SUPERSEDED
    assert superseded.workflow_run_status == states.WorkflowRunStatus.CANCELLED

    # All 10 run_events pass valid payloads
    valid_events: list[tuple[str, dict[str, object]]] = [
        ("run.queued", {"quote_id": "QT-1", "quote_rev": 1, "round_id": "RR-1", "round_no": 1}),
        ("run.started", {"attempt_no": 1, "graph_version": "p3.v1"}),
        (
            "node.form_prepared",
            {"task_id": "RT-1", "required_role": "technical", "form_schema_version": "p3.form.v1"},
        ),
        (
            "run.waiting",
            {"round_id": "RR-1", "task_count": 2, "required_roles": ["technical", "finance"]},
        ),
        (
            "decision.recorded",
            {
                "task_id": "RT-1",
                "required_role": "technical",
                "verdict": "APPROVE",
                "source": "API",
            },
        ),
        ("run.resumed", {"round_id": "RR-1", "outcome": "APPROVED", "attempt_no": 1}),
        ("run.succeeded", {"round_id": "RR-1", "outcome": "APPROVED"}),
        (
            "run.retry_scheduled",
            {"attempt": 1, "error_code": "db_unavailable", "available_at": "2027-01-02T10:00:00Z"},
        ),
        ("run.failed", {"error_code": "interrupt_mismatch", "attempt": 2}),
        ("run.cancelled", {"cause": "withdrawn"}),
    ]
    assert {name for name, _ in valid_events} == set(wf.RUN_EVENT_PAYLOAD_SCHEMAS)
    for idx, (ev_type, ev_payload) in enumerate(valid_events, 1):
        rec = wf.validate_run_event(
            seq=idx,
            event_type=ev_type,
            node_name="worker",
            payload=ev_payload,
            trace_id="trace-1",
        )
        assert rec.seq == idx

    # Fail-closed rejections: unknown type, extra field, control char, oversized payload
    with pytest.raises(wf.WorkflowContractError):
        wf.validate_run_event(
            seq=1, event_type="run.unknown", node_name="worker", payload={}, trace_id="t"
        )
    with pytest.raises(wf.WorkflowContractError):
        wf.validate_run_event(
            seq=1,
            event_type="run.cancelled",
            node_name="worker",
            payload={"cause": "withdrawn", "reason": "leak"},
            trace_id="t",
        )
    with pytest.raises(wf.WorkflowContractError):
        wf.validate_run_event(
            seq=1,
            event_type="run.cancelled",
            node_name="worker",
            payload={"cause": "withdrawn\nnext"},
            trace_id="t",
        )
    with pytest.raises(wf.WorkflowContractError):
        wf.validate_run_event(
            seq=1,
            event_type="run.waiting",
            node_name="worker",
            payload={
                "round_id": "RR-1",
                "task_count": 2,
                "required_roles": ["r" * 200] * 17,
            },
            trace_id="t",
        )

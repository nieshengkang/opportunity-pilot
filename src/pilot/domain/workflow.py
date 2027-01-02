"""Pure-Python P3 workflow contracts (C1-C7), dual run IDs, state machines and events.

Implements the frozen contracts of ``docs/04-api/03-P3-workflow.md`` (T15):
- Two execution IDs (``thread_id`` ``thr-*`` vs ``run_id`` ``RUN-*``,
  with ``attempt_no`` and ``claim_epoch``)
- Strongly typed, sanitized ``SalesReviewState`` plus idempotent ``prepared_task_ids`` reducer
- Independent pure validators for workflow contracts C1-C7
- Transition tables covering active runs, retries, expiry, active withdraw, revision supersede,
  rejection, dead-lettering and DLQ replay
- Fail-closed whitelist validation for all 10 ``run_events`` event types

Only stdlib modules inside ``tests/unit/test_p2_pricing.py::ALLOWED_TOP_LEVEL`` and
``pilot.domain.*`` are imported so the domain AST purity gate stays 100% pure.
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TypedDict, TypeGuard

from pilot.domain import reference_data
from pilot.domain.states import (
    ACTIVE_WORKFLOW_RUN_STATUSES,
    TERMINAL_JOB_STATUSES,
    TERMINAL_WORKFLOW_RUN_STATUSES,
    JobKind,
    JobStatus,
    QuoteStatus,
    ReviewRole,
    ReviewRoundStatus,
    ReviewTaskStatus,
    WorkflowOutcome,
    WorkflowRunStatus,
    quote_cancel_review_error,
)

__all__ = [
    "FORBIDDEN_STATE_KEYS",
    "MAX_EVENT_ARRAY",
    "MAX_EVENT_PAYLOAD_BYTES",
    "MAX_EVENT_STRING",
    "MAX_IDEMPOTENCY_KEY_LEN",
    "MAX_INBOX_KEY_LEN",
    "ROLE_FORM_SCHEMA_VERSION",
    "RUN_EVENT_PAYLOAD_SCHEMAS",
    "SALES_REVIEW_GRAPH_NAME",
    "SALES_REVIEW_GRAPH_VERSION",
    "SALES_REVIEW_STATE_KEYS",
    "SALES_REVIEW_STATE_SCHEMA_VERSION",
    "JobTransition",
    "RunEventRecord",
    "SalesReviewState",
    "SupersedeInReviewOutcome",
    "WithdrawReviewOutcome",
    "WorkflowContractError",
    "WorkflowExecutionIdentity",
    "WorkflowRunTransition",
    "api_inbox_key",
    "card_outbox_key",
    "check_c1_identity_scope",
    "check_c2_io_payload",
    "check_c3_state_concurrency",
    "check_c4_evidence_version",
    "check_c5_external_operation",
    "check_c6_human_decision",
    "check_c7_audit_observability",
    "compute_backoff_seconds",
    "merge_prepared_task_ids",
    "next_round_no",
    "resume_outbox_key",
    "should_emit_workflow_resume",
    "start_job_dedupe_key",
    "transition_job",
    "transition_supersede_in_review",
    "transition_withdraw_review",
    "transition_workflow_run",
    "validate_attempt_no",
    "validate_claim_epoch",
    "validate_content_hash",
    "validate_run_event",
    "validate_run_id",
    "validate_sales_review_state",
    "validate_thread_id",
]

SALES_REVIEW_GRAPH_NAME = "sales_review"
SALES_REVIEW_GRAPH_VERSION = "p3.v1"
SALES_REVIEW_STATE_SCHEMA_VERSION = "1"
ROLE_FORM_SCHEMA_VERSION = "p3.form.v1"

MAX_IDEMPOTENCY_KEY_LEN = 128
MAX_INBOX_KEY_LEN = 320
MAX_OUTBOX_KEY_LEN = 256
MAX_EVENT_PAYLOAD_BYTES = 4096
MAX_EVENT_STRING = 256
MAX_EVENT_ARRAY = 16

_THREAD_PREFIX = "thr-"
_RUN_PREFIX = "RUN-"
_MIN_ID_SUFFIX_LEN = 8
_MAX_ID_LEN = 128
_LOWER_HEX = frozenset("0123456789abcdef")
_ID_SUFFIX_CHARS = frozenset("0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_-")
_ALLOWED_ROLE_VALUES = frozenset({ReviewRole.TECHNICAL.value, ReviewRole.FINANCE.value})
_RESOLVED_ROUND_OUTCOMES = frozenset(
    {
        ReviewRoundStatus.APPROVED.value,
        ReviewRoundStatus.REJECTED.value,
        ReviewRoundStatus.EXPIRED.value,
    }
)
_CANCEL_CAUSES = frozenset({"withdrawn", "superseded"})

SALES_REVIEW_STATE_KEYS: frozenset[str] = frozenset(
    {
        "schema_version",
        "tenant_id",
        "run_id",
        "thread_id",
        "graph_version",
        "opportunity_id",
        "quote_id",
        "quote_rev",
        "round_id",
        "round_no",
        "content_hash",
        "release_id",
        "price_book_id",
        "required_roles",
        "task_ids",
        "prepared_task_ids",
        "resolved_round_id",
        "outcome",
    }
)

# Forbidden keys must never enter SalesReviewState, run_events payloads or audit details.
FORBIDDEN_STATE_KEYS: frozenset[str] = frozenset(
    {
        "raw_request",
        "body",
        "message",
        "reason",
        "rejection_reason",
        "approval_note",
        "notes",
        "gross",
        "net",
        "tax",
        "gross_total",
        "net_total",
        "tax_total",
        "subtotal_excl_tax",
        "unit_price_excl_tax",
        "line_subtotal_excl_tax",
        "discount_rate",
        "tax_rate",
        "budget_incl_tax",
        "over_budget_by",
        "lines",
        "object_key",
        "path",
        "file_path",
        "token",
        "jwt",
        "authorization",
        "cookie",
        "password",
        "secret",
        "jwt_secret",
        "db_password",
    }
)

# Mirror docs/04-api/03-P3-workflow.md §5.3 whitelist exactly.
RUN_EVENT_PAYLOAD_SCHEMAS: dict[str, dict[str, str]] = {
    "run.queued": {
        "quote_id": "str",
        "quote_rev": "int",
        "round_id": "str",
        "round_no": "int",
    },
    "run.started": {
        "attempt_no": "int",
        "graph_version": "str",
    },
    "node.form_prepared": {
        "task_id": "str",
        "required_role": "str",
        "form_schema_version": "str",
    },
    "run.waiting": {
        "round_id": "str",
        "task_count": "int",
        "required_roles": "str_list",
    },
    "decision.recorded": {
        "task_id": "str",
        "required_role": "str",
        "verdict": "str",
        "source": "str",
    },
    "run.resumed": {
        "round_id": "str",
        "outcome": "str",
        "attempt_no": "int",
    },
    "run.succeeded": {
        "round_id": "str",
        "outcome": "str",
    },
    "run.retry_scheduled": {
        "attempt": "int",
        "error_code": "str",
        "available_at": "str",
    },
    "run.failed": {
        "error_code": "str",
        "attempt": "int",
    },
    "run.cancelled": {
        "cause": "str",
    },
}


class SalesReviewState(TypedDict):
    """Typed graph state carrying IDs, revisions, hashes and status summaries only."""

    schema_version: str
    tenant_id: str
    run_id: str
    thread_id: str
    graph_version: str
    opportunity_id: str
    quote_id: str
    quote_rev: int
    round_id: str
    round_no: int
    content_hash: str
    release_id: str | None
    price_book_id: str
    required_roles: list[str]
    task_ids: list[str]
    prepared_task_ids: list[str]
    resolved_round_id: str | None
    outcome: str | None


class WorkflowContractError(Exception):
    """Pure-domain contract or state-transition violation with frozen error code."""

    def __init__(self, contract: str, code: str, detail: str = "") -> None:
        super().__init__(code if not detail else f"{code}: {detail}")
        self.contract = contract
        self.code = code
        self.detail = detail


def _is_positive_int(value: object) -> TypeGuard[int]:
    return type(value) is int and value >= 1


def _is_non_negative_int(value: object) -> TypeGuard[int]:
    return type(value) is int and value >= 0


def _is_ascii_key(value: object, *, max_len: int) -> bool:
    return (
        isinstance(value, str)
        and 1 <= len(value) <= max_len
        and all(33 <= ord(ch) <= 126 for ch in value)
    )


def _is_clean_identifier(value: object, *, max_len: int = _MAX_ID_LEN) -> bool:
    return _is_ascii_key(value, max_len=max_len)


def _valid_text(value: object, *, max_len: int = MAX_EVENT_STRING) -> bool:
    return isinstance(value, str) and 1 <= len(value) <= max_len and value.isprintable()


def validate_content_hash(value: object, *, contract: str = "C4") -> str:
    """Validate 64-character lowercase SHA-256 hex digest."""
    if not isinstance(value, str) or len(value) != 64 or any(c not in _LOWER_HEX for c in value):
        raise WorkflowContractError(contract, "content_hash_mismatch", "invalid sha256 hex")
    return value


def validate_thread_id(thread_id: object) -> str:
    """Validate persistent checkpoint ``thread_id`` (must start with ``thr-``)."""
    if not isinstance(thread_id, str):
        raise WorkflowContractError("C3", "invalid_thread_id", "thread_id must be str")
    if thread_id.startswith(_RUN_PREFIX):
        raise WorkflowContractError("C3", "run_thread_id_confused", "run_id passed as thread_id")
    if not thread_id.startswith(_THREAD_PREFIX) or len(thread_id) > _MAX_ID_LEN:
        raise WorkflowContractError("C3", "invalid_thread_id", "thread_id must start with thr-")
    suffix = thread_id[len(_THREAD_PREFIX) :]
    if len(suffix) < _MIN_ID_SUFFIX_LEN or any(ch not in _ID_SUFFIX_CHARS for ch in suffix):
        raise WorkflowContractError("C3", "invalid_thread_id", "thread_id suffix invalid")
    return thread_id


def validate_run_id(run_id: object) -> str:
    """Validate business workflow aggregate ``run_id`` (must start with ``RUN-``)."""
    if not isinstance(run_id, str):
        raise WorkflowContractError("C3", "invalid_run_id", "run_id must be str")
    if run_id.startswith(_THREAD_PREFIX):
        raise WorkflowContractError("C3", "run_thread_id_confused", "thread_id passed as run_id")
    if not run_id.startswith(_RUN_PREFIX) or len(run_id) > _MAX_ID_LEN:
        raise WorkflowContractError("C3", "invalid_run_id", "run_id must start with RUN-")
    suffix = run_id[len(_RUN_PREFIX) :]
    if len(suffix) < _MIN_ID_SUFFIX_LEN or any(ch not in _ID_SUFFIX_CHARS for ch in suffix):
        raise WorkflowContractError("C3", "invalid_run_id", "run_id suffix invalid")
    return run_id


def validate_attempt_no(attempt_no: object) -> int:
    """Attempt counter is 1-based and never accepts booleans."""
    if not _is_positive_int(attempt_no):
        raise WorkflowContractError("C3", "invalid_attempt_no", "attempt_no must be int >= 1")
    return attempt_no


def validate_claim_epoch(claim_epoch: object) -> int:
    """Monotonic fencing token (>= 0) used to reject stale lease holders."""
    if not _is_non_negative_int(claim_epoch):
        raise WorkflowContractError("C3", "invalid_claim_epoch", "claim_epoch must be int >= 0")
    return claim_epoch


@dataclass(frozen=True)
class WorkflowExecutionIdentity:
    """Distinct identifiers separating persistent thread, aggregate run and slice."""

    tenant_id: str
    run_id: str
    thread_id: str
    attempt_no: int = 1
    claim_epoch: int = 0

    def __post_init__(self) -> None:
        if not _is_clean_identifier(self.tenant_id):
            raise WorkflowContractError("C1", "invalid_tenant_id")
        validate_run_id(self.run_id)
        validate_thread_id(self.thread_id)
        validate_attempt_no(self.attempt_no)
        validate_claim_epoch(self.claim_epoch)


def resume_outbox_key(tenant_id: str, round_id: str) -> str:
    """Unique outbox key ensuring at most one resume event per terminal round."""
    if not _is_clean_identifier(tenant_id) or not _is_clean_identifier(round_id):
        raise WorkflowContractError("C5", "invalid_key_segment")
    key = f"resume:{tenant_id}:{round_id}"
    if len(key) > MAX_OUTBOX_KEY_LEN:
        raise WorkflowContractError("C5", "outbox_key_too_long")
    return key


def card_outbox_key(tenant_id: str, task_id: str) -> str:
    """Unique outbox key for idempotent card-dispatch scheduling after interrupt."""
    if not _is_clean_identifier(tenant_id) or not _is_clean_identifier(task_id):
        raise WorkflowContractError("C5", "invalid_key_segment")
    key = f"card:{tenant_id}:{task_id}"
    if len(key) > MAX_OUTBOX_KEY_LEN:
        raise WorkflowContractError("C5", "outbox_key_too_long")
    return key


def api_inbox_key(task_id: str, idempotency_key: str) -> str:
    """Unified inbox key for synchronous API decisions (column width varchar(320))."""
    if not _is_clean_identifier(task_id) or not _is_ascii_key(
        idempotency_key, max_len=MAX_IDEMPOTENCY_KEY_LEN
    ):
        raise WorkflowContractError("C2", "invalid_idempotency_key")
    key = f"api:{task_id}:{idempotency_key}"
    if not _is_ascii_key(key, max_len=MAX_INBOX_KEY_LEN):
        raise WorkflowContractError("C2", "inbox_key_too_long")
    return key


def start_job_dedupe_key(run_id: str) -> str:
    """Active job dedupe key for queuing WORKFLOW_START."""
    validate_run_id(run_id)
    return f"start:{run_id}"


def merge_prepared_task_ids(existing: Sequence[str], incoming: Sequence[str]) -> list[str]:
    """Deterministic, deduplicating reducer for Send form preparation retries."""
    merged: list[str] = []
    seen: set[str] = set()
    for item in (*existing, *incoming):
        if not _is_clean_identifier(item):
            raise WorkflowContractError("C2", "invalid_task_id")
        if item not in seen:
            seen.add(item)
            merged.append(item)
    return merged


def _validate_str_list(
    raw: object,
    *,
    contract: str,
    code: str,
    non_empty: bool = False,
    unique: bool = True,
) -> list[str]:
    if not isinstance(raw, list) or not all(_is_clean_identifier(item) for item in raw):
        raise WorkflowContractError(contract, code, "expected list of clean identifiers")
    items = [str(item) for item in raw]
    if non_empty and not items:
        raise WorkflowContractError(contract, code, "list must be non-empty")
    if unique and len(set(items)) != len(items):
        raise WorkflowContractError(contract, code, "duplicate identifiers forbidden")
    return items


def validate_sales_review_state(raw: Mapping[str, object]) -> SalesReviewState:
    """Validate SalesReviewState keys, types, ID separation and zero-sensitive boundary."""
    if not isinstance(raw, Mapping):
        raise WorkflowContractError("C2", "invalid_schema", "state must be a mapping")
    keys = set(raw.keys())
    sensitive = keys & FORBIDDEN_STATE_KEYS
    if sensitive:
        raise WorkflowContractError("C2", "sensitive_field_forbidden", ",".join(sorted(sensitive)))
    if keys != SALES_REVIEW_STATE_KEYS:
        raise WorkflowContractError("C2", "invalid_schema", "state keys mismatch contract")

    if raw["schema_version"] != SALES_REVIEW_STATE_SCHEMA_VERSION:
        raise WorkflowContractError("C2", "invalid_schema", "unsupported state schema_version")
    if raw["graph_version"] != SALES_REVIEW_GRAPH_VERSION:
        raise WorkflowContractError("C3", "graph_version_mismatch", "graph_version mismatch")

    tenant_id = raw["tenant_id"]
    opportunity_id = raw["opportunity_id"]
    quote_id = raw["quote_id"]
    round_id = raw["round_id"]
    price_book_id = raw["price_book_id"]
    for field_name, val in (
        ("tenant_id", tenant_id),
        ("opportunity_id", opportunity_id),
        ("quote_id", quote_id),
        ("round_id", round_id),
        ("price_book_id", price_book_id),
    ):
        if not _is_clean_identifier(val):
            raise WorkflowContractError("C2", "invalid_schema", f"bad {field_name}")

    run_id = validate_run_id(raw["run_id"])
    thread_id = validate_thread_id(raw["thread_id"])
    quote_rev = raw["quote_rev"]
    round_no = raw["round_no"]
    if not _is_positive_int(quote_rev) or not _is_positive_int(round_no):
        raise WorkflowContractError("C2", "invalid_schema", "revisions must be positive ints")
    content_hash = validate_content_hash(raw["content_hash"], contract="C2")

    release_id = raw["release_id"]
    if release_id is not None and not _is_clean_identifier(release_id):
        raise WorkflowContractError("C4", "invalid_release_id")

    required_roles = _validate_str_list(
        raw["required_roles"], contract="C2", code="invalid_roles", non_empty=True
    )
    if any(role not in _ALLOWED_ROLE_VALUES for role in required_roles):
        raise WorkflowContractError("C2", "invalid_roles", "unknown review role")

    task_ids = _validate_str_list(
        raw["task_ids"], contract="C2", code="invalid_task_ids", non_empty=True
    )
    prepared_task_ids = _validate_str_list(
        raw["prepared_task_ids"], contract="C2", code="invalid_task_ids", non_empty=False
    )
    if not set(prepared_task_ids) <= set(task_ids):
        raise WorkflowContractError("C2", "invalid_task_ids", "prepared_task_ids outside task_ids")

    resolved_round_id = raw["resolved_round_id"]
    if resolved_round_id is not None and not _is_clean_identifier(resolved_round_id):
        raise WorkflowContractError("C2", "invalid_schema", "bad resolved_round_id")

    outcome = raw["outcome"]
    allowed_outcomes = {item.value for item in WorkflowOutcome}
    if outcome is not None and (not isinstance(outcome, str) or outcome not in allowed_outcomes):
        raise WorkflowContractError("C2", "invalid_schema", "invalid outcome")

    return SalesReviewState(
        schema_version=SALES_REVIEW_STATE_SCHEMA_VERSION,
        tenant_id=str(tenant_id),
        run_id=run_id,
        thread_id=thread_id,
        graph_version=SALES_REVIEW_GRAPH_VERSION,
        opportunity_id=str(opportunity_id),
        quote_id=str(quote_id),
        quote_rev=quote_rev,
        round_id=str(round_id),
        round_no=round_no,
        content_hash=content_hash,
        release_id=str(release_id) if release_id is not None else None,
        price_book_id=str(price_book_id),
        required_roles=required_roles,
        task_ids=task_ids,
        prepared_task_ids=prepared_task_ids,
        resolved_round_id=str(resolved_round_id) if resolved_round_id is not None else None,
        outcome=str(outcome) if outcome is not None else None,
    )


def check_c1_identity_scope(
    *,
    actor_tenant_id: str,
    resource_tenant_id: str,
    actor_id: str,
    actor_role: str,
    actor_active: bool,
    allowed_roles: Sequence[str],
    owner_id: str | None = None,
    assignee_id: str | None = None,
    worker_recheck: bool = False,
) -> None:
    """C1: verify tenant match, live active membership, role and owner/assignee scope."""
    if not _is_clean_identifier(actor_tenant_id) or not _is_clean_identifier(actor_id):
        raise WorkflowContractError("C1", "not_found")
    if actor_tenant_id != resource_tenant_id:
        raise WorkflowContractError("C1", "not_found")
    if not actor_active:
        code = "member_inactive_or_conflict" if worker_recheck else "forbidden"
        raise WorkflowContractError("C1", code)
    if actor_role not in allowed_roles:
        code = "member_inactive_or_conflict" if worker_recheck else "forbidden"
        raise WorkflowContractError("C1", code)
    if owner_id is not None and actor_id != owner_id:
        raise WorkflowContractError("C1", "not_found")
    if assignee_id is not None and actor_id != assignee_id:
        raise WorkflowContractError("C1", "not_found")


def check_c2_io_payload(
    *,
    payload: Mapping[str, object],
    required_keys: frozenset[str],
    optional_keys: frozenset[str] = frozenset(),
    schema_version: str | None = None,
    expected_schema_version: str = SALES_REVIEW_STATE_SCHEMA_VERSION,
    event_key: str | None = None,
    max_event_key_len: int = MAX_IDEMPOTENCY_KEY_LEN,
) -> None:
    """C2: enforce strict extra-forbid payload keys, forbidden text and key format."""
    if schema_version is not None and schema_version != expected_schema_version:
        raise WorkflowContractError("C2", "invalid_schema", "schema_version mismatch")
    if not isinstance(payload, Mapping):
        raise WorkflowContractError("C2", "invalid_request", "payload must be mapping")
    keys = set(payload.keys())
    if required_keys - keys:
        raise WorkflowContractError("C2", "invalid_request", "missing required field")
    extra = keys - (required_keys | optional_keys)
    if extra:
        raise WorkflowContractError("C2", "invalid_request", "extra field forbidden")
    if event_key is not None and not _is_ascii_key(event_key, max_len=max_event_key_len):
        raise WorkflowContractError("C2", "invalid_request", "bad event_key")


def check_c3_state_concurrency(
    *,
    run_id: str,
    thread_id: str,
    graph_version: str,
    expected_rev: int | None = None,
    actual_rev: int | None = None,
    expected_claim_epoch: int | None = None,
    actual_claim_epoch: int | None = None,
) -> None:
    """C3: validate dual IDs, graph version compatibility, optimistic rev and claim epoch."""
    validate_run_id(run_id)
    validate_thread_id(thread_id)
    if graph_version != SALES_REVIEW_GRAPH_VERSION:
        raise WorkflowContractError("C3", "graph_version_mismatch")
    if expected_rev is not None or actual_rev is not None:
        if (
            not _is_positive_int(expected_rev)
            or not _is_positive_int(actual_rev)
            or expected_rev != actual_rev
        ):
            raise WorkflowContractError("C3", "version_mismatch")
    if expected_claim_epoch is not None or actual_claim_epoch is not None:
        e_epoch = validate_claim_epoch(expected_claim_epoch)
        a_epoch = validate_claim_epoch(actual_claim_epoch)
        if e_epoch != a_epoch:
            raise WorkflowContractError("C3", "lease_lost")


def check_c4_evidence_version(
    *,
    expected_content_hash: str,
    actual_content_hash: str,
    release_id: str | None,
    price_window_open: bool,
    quote_expired: bool,
    expected_release_id: str = reference_data.RELEASE_ID,
) -> None:
    """C4: validate snapshot digest, active release reference and validity gates."""
    expected = validate_content_hash(expected_content_hash, contract="C4")
    actual = validate_content_hash(actual_content_hash, contract="C4")
    if expected != actual:
        raise WorkflowContractError("C4", "content_hash_mismatch")
    if not release_id or release_id != expected_release_id:
        raise WorkflowContractError("C4", "release_unavailable")
    if quote_expired:
        raise WorkflowContractError("C4", "quote_expired")
    if not price_window_open:
        raise WorkflowContractError("C4", "price_expired")


def check_c5_external_operation(
    *,
    event_key: str,
    attempt: int,
    max_attempts: int,
    lease_active: bool,
    already_processed: bool = False,
    same_payload_hash: bool = True,
    max_key_len: int = MAX_INBOX_KEY_LEN,
) -> None:
    """C5: validate event key, idempotency hash, active lease and retry ceiling."""
    if not _is_ascii_key(event_key, max_len=max_key_len):
        raise WorkflowContractError("C5", "invalid_event_key")
    if not _is_non_negative_int(attempt) or not _is_positive_int(max_attempts):
        raise WorkflowContractError("C5", "invalid_attempt_bounds")
    if already_processed:
        if not same_payload_hash:
            raise WorkflowContractError("C5", "idempotency_conflict")
        raise WorkflowContractError("C5", "duplicate_event")
    if not lease_active:
        raise WorkflowContractError("C5", "lease_lost")
    if attempt > max_attempts:
        raise WorkflowContractError("C5", "max_attempts_exceeded")


def should_emit_workflow_resume(previous_round_status: str, new_round_status: str) -> bool:
    """C6: emit unique outbox resume event only on first PENDING -> terminal resolution."""
    return (
        previous_round_status == ReviewRoundStatus.PENDING.value
        and new_round_status in _RESOLVED_ROUND_OUTCOMES
    )


def check_c6_human_decision(
    *,
    round_status: str,
    task_status: str,
    actor_id: str,
    assignee_id: str,
    submitter_id: str,
    owner_id: str,
    round_deadline_passed: bool,
    checkpoint_interrupt_id: str | None = None,
    live_interrupt_id: str | None = None,
    require_interrupt_match: bool = False,
) -> None:
    """C6: verify round/task state, anti-self-approval, deadline and interrupt match."""
    if actor_id == submitter_id or actor_id == owner_id:
        raise WorkflowContractError("C6", "self_approval_forbidden")
    if actor_id != assignee_id:
        raise WorkflowContractError("C6", "not_found")
    if round_deadline_passed:
        raise WorkflowContractError("C6", "round_expired")
    if round_status != ReviewRoundStatus.PENDING.value:
        if round_status == ReviewRoundStatus.EXPIRED.value:
            raise WorkflowContractError("C6", "round_expired")
        if round_status == ReviewRoundStatus.CANCELLED.value:
            raise WorkflowContractError("C6", "version_superseded")
        raise WorkflowContractError("C6", "round_closed")
    if task_status != ReviewTaskStatus.PENDING.value:
        raise WorkflowContractError("C6", "already_decided")
    if require_interrupt_match:
        if (
            not isinstance(checkpoint_interrupt_id, str)
            or not isinstance(live_interrupt_id, str)
            or not checkpoint_interrupt_id
            or checkpoint_interrupt_id != live_interrupt_id
        ):
            raise WorkflowContractError("C6", "interrupt_mismatch")


def _validate_sanitized_dict(
    details: Mapping[str, object],
    *,
    contract: str,
    code: str,
    schema: Mapping[str, str] | None = None,
) -> dict[str, object]:
    if not isinstance(details, Mapping):
        raise WorkflowContractError(contract, code, "details must be a mapping")
    sensitive = set(details.keys()) & FORBIDDEN_STATE_KEYS
    if sensitive:
        raise WorkflowContractError(contract, code, "forbidden detail key")
    if schema is not None:
        if set(details.keys()) - set(schema.keys()):
            raise WorkflowContractError(contract, code, "unknown detail key")
        missing = set(schema.keys()) - set(details.keys())
        if missing:
            raise WorkflowContractError(contract, code, "missing detail key")
    cleaned: dict[str, object] = {}
    for key, value in details.items():
        expected_kind = schema[key] if schema is not None else None
        if expected_kind == "int":
            if type(value) is not int:
                raise WorkflowContractError(contract, code, f"{key} must be int")
        elif expected_kind == "bool":
            if type(value) is not bool:
                raise WorkflowContractError(contract, code, f"{key} must be bool")
        elif expected_kind == "str":
            if not _valid_text(value):
                raise WorkflowContractError(contract, code, f"{key} invalid str")
        elif expected_kind == "str_list":
            if (
                not isinstance(value, list)
                or len(value) > MAX_EVENT_ARRAY
                or not all(_valid_text(item) for item in value)
            ):
                raise WorkflowContractError(contract, code, f"{key} invalid str_list")
        elif isinstance(value, bool) or isinstance(value, int):
            pass
        elif isinstance(value, str):
            if not _valid_text(value):
                raise WorkflowContractError(contract, code, f"{key} invalid str")
        elif isinstance(value, list):
            if len(value) > MAX_EVENT_ARRAY or not all(_valid_text(item) for item in value):
                raise WorkflowContractError(contract, code, f"{key} invalid list")
        else:
            raise WorkflowContractError(contract, code, f"{key} unsupported value type")
        cleaned[str(key)] = list(value) if isinstance(value, list) else value
    encoded = json.dumps(cleaned, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    if len(encoded.encode("utf-8")) > MAX_EVENT_PAYLOAD_BYTES:
        raise WorkflowContractError(contract, code, "payload exceeds 4096 bytes")
    return cleaned


def check_c7_audit_observability(
    *,
    trace_id: str,
    details: Mapping[str, object],
    schema: Mapping[str, str] | None = None,
) -> dict[str, object]:
    """C7: ensure trace_id and sanitized scalar/short-array observability details."""
    if not _is_clean_identifier(trace_id):
        raise WorkflowContractError("C7", "audit_missing_trace")
    return _validate_sanitized_dict(
        details, contract="C7", code="audit_details_rejected", schema=schema
    )


@dataclass(frozen=True)
class WorkflowRunTransition:
    from_status: WorkflowRunStatus | None
    to_status: WorkflowRunStatus
    outcome: WorkflowOutcome | None
    attempt_no: int
    set_started: bool = False
    set_waiting: bool = False
    set_resolved: bool = False
    clear_resolution: bool = False
    error_code: str | None = None


def transition_workflow_run(
    current_status: WorkflowRunStatus | str | None,
    action: str,
    *,
    attempt_no: int = 1,
    graph_version: str = SALES_REVIEW_GRAPH_VERSION,
    round_status: ReviewRoundStatus | str = ReviewRoundStatus.PENDING,
    checkpoint_ref: str | None = None,
    live_interrupt_id: str | None = None,
    checkpoint_interrupt_id: str | None = None,
    attempt: int = 1,
    max_attempts: int = 3,
    error_code: str | None = None,
    cause: str | None = None,
) -> WorkflowRunTransition:
    """Pure state transition matrix for ``workflow_runs`` (03-P3-workflow.md §1.4(1))."""
    validate_attempt_no(attempt_no)
    curr = WorkflowRunStatus(current_status) if current_status is not None else None
    rnd = ReviewRoundStatus(round_status)

    if action == "create":
        if curr is not None:
            raise WorkflowContractError("STATE", "state_conflict", "run already exists")
        return WorkflowRunTransition(
            from_status=None,
            to_status=WorkflowRunStatus.QUEUED,
            outcome=None,
            attempt_no=1,
        )

    if curr is None:
        raise WorkflowContractError("STATE", "state_conflict", "missing workflow_run")

    if action == "start":
        if graph_version != SALES_REVIEW_GRAPH_VERSION:
            raise WorkflowContractError("C3", "graph_version_mismatch")
        if curr not in {WorkflowRunStatus.QUEUED, WorkflowRunStatus.RETRYABLE}:
            raise WorkflowContractError("STATE", "state_conflict", f"cannot start from {curr}")
        if rnd != ReviewRoundStatus.PENDING:
            raise WorkflowContractError("STATE", "state_conflict", f"round is {rnd}")
        next_attempt = attempt_no + 1 if curr == WorkflowRunStatus.RETRYABLE else attempt_no
        return WorkflowRunTransition(
            from_status=curr,
            to_status=WorkflowRunStatus.RUNNING,
            outcome=None,
            attempt_no=next_attempt,
            set_started=curr == WorkflowRunStatus.QUEUED,
        )

    if action == "wait":
        if curr != WorkflowRunStatus.RUNNING:
            raise WorkflowContractError("STATE", "state_conflict", f"cannot wait from {curr}")
        if not checkpoint_ref or not live_interrupt_id:
            raise WorkflowContractError("C6", "interrupt_mismatch", "checkpoint/interrupt required")
        return WorkflowRunTransition(
            from_status=curr,
            to_status=WorkflowRunStatus.WAITING,
            outcome=None,
            attempt_no=attempt_no,
            set_waiting=True,
        )

    if action == "schedule_retry":
        if curr != WorkflowRunStatus.RUNNING:
            raise WorkflowContractError("STATE", "state_conflict", f"cannot retry from {curr}")
        if not _is_positive_int(attempt) or not _is_positive_int(max_attempts):
            raise WorkflowContractError("C5", "invalid_attempt_bounds")
        if attempt >= max_attempts:
            raise WorkflowContractError("C5", "max_attempts_exceeded")
        if not _valid_text(error_code, max_len=64):
            raise WorkflowContractError("C2", "invalid_error_code")
        return WorkflowRunTransition(
            from_status=curr,
            to_status=WorkflowRunStatus.RETRYABLE,
            outcome=None,
            attempt_no=attempt_no,
            error_code=str(error_code),
        )

    if action == "resume_and_complete":
        if curr == WorkflowRunStatus.CANCELLED:
            raise WorkflowContractError("C3", "stale_resume_invalidated")
        if curr in TERMINAL_WORKFLOW_RUN_STATUSES:
            raise WorkflowContractError("STATE", "state_conflict", f"run already {curr}")
        if graph_version != SALES_REVIEW_GRAPH_VERSION:
            raise WorkflowContractError("C3", "graph_version_mismatch")
        if rnd.value not in _RESOLVED_ROUND_OUTCOMES:
            raise WorkflowContractError("C6", "round_not_resolved")
        if curr == WorkflowRunStatus.WAITING:
            if (
                not checkpoint_interrupt_id
                or not live_interrupt_id
                or checkpoint_interrupt_id != live_interrupt_id
            ):
                raise WorkflowContractError("C6", "interrupt_mismatch")
        elif not (
            curr in {WorkflowRunStatus.QUEUED, WorkflowRunStatus.RETRYABLE}
            and rnd == ReviewRoundStatus.EXPIRED
        ):
            raise WorkflowContractError("STATE", "state_conflict", f"cannot resume from {curr}")
        return WorkflowRunTransition(
            from_status=curr,
            to_status=WorkflowRunStatus.SUCCEEDED,
            outcome=WorkflowOutcome(rnd.value),
            attempt_no=attempt_no,
            set_resolved=True,
        )

    if action == "cancel":
        if curr in TERMINAL_WORKFLOW_RUN_STATUSES:
            raise WorkflowContractError("STATE", "state_conflict", f"cannot cancel {curr}")
        if cause is not None and cause not in _CANCEL_CAUSES:
            raise WorkflowContractError("C2", "invalid_cancel_cause")
        return WorkflowRunTransition(
            from_status=curr,
            to_status=WorkflowRunStatus.CANCELLED,
            outcome=WorkflowOutcome.CANCELLED,
            attempt_no=attempt_no,
            set_resolved=True,
        )

    if action == "fail":
        if curr not in ACTIVE_WORKFLOW_RUN_STATUSES:
            raise WorkflowContractError("STATE", "state_conflict", f"cannot fail from {curr}")
        if not _valid_text(error_code, max_len=64):
            raise WorkflowContractError("C2", "invalid_error_code")
        return WorkflowRunTransition(
            from_status=curr,
            to_status=WorkflowRunStatus.FAILED,
            outcome=None,
            attempt_no=attempt_no,
            set_resolved=True,
            error_code=str(error_code),
        )

    if action == "replay_dlq":
        if curr != WorkflowRunStatus.FAILED:
            raise WorkflowContractError("STATE", "state_conflict", "replay requires FAILED run")
        if rnd != ReviewRoundStatus.PENDING:
            raise WorkflowContractError("STATE", "state_conflict", "round is not PENDING")
        return WorkflowRunTransition(
            from_status=curr,
            to_status=WorkflowRunStatus.RETRYABLE,
            outcome=None,
            attempt_no=attempt_no,
            clear_resolution=True,
        )

    raise WorkflowContractError("STATE", "unknown_transition_action", action)


def compute_backoff_seconds(
    attempt: int,
    *,
    retry_base_seconds: int = 2,
    cap_seconds: int = 300,
) -> int:
    """Exponential retry backoff capped at 300s (03-P3-workflow.md §2.2)."""
    if not _is_positive_int(attempt) or not _is_non_negative_int(retry_base_seconds):
        raise WorkflowContractError("C5", "invalid_attempt_bounds")
    if not _is_non_negative_int(cap_seconds):
        raise WorkflowContractError("C5", "invalid_attempt_bounds")
    shift = min(attempt - 1, 20)
    return min(cap_seconds, retry_base_seconds * (1 << shift))


@dataclass(frozen=True)
class JobTransition:
    from_status: JobStatus
    to_status: JobStatus
    attempt: int
    max_attempts: int
    claim_epoch: int
    backoff_seconds: int | None = None
    error_code: str | None = None


def transition_job(
    current_status: JobStatus | str,
    action: str,
    *,
    attempt: int = 0,
    max_attempts: int = 3,
    claim_epoch: int = 0,
    expected_claim_epoch: int | None = None,
    lease_expired: bool = False,
    retryable: bool = True,
    retry_base_seconds: int = 2,
    error_code: str | None = None,
    kind: JobKind | str = JobKind.WORKFLOW_START,
) -> JobTransition:
    """Pure state transition matrix for ``jobs`` (03-P3-workflow.md §1.4(2), §2)."""
    _ = JobKind(kind)
    curr = JobStatus(current_status)
    if not _is_non_negative_int(attempt) or not _is_positive_int(max_attempts):
        raise WorkflowContractError("C5", "invalid_attempt_bounds")
    epoch = validate_claim_epoch(claim_epoch)

    if action == "claim":
        can_reclaim = curr == JobStatus.CLAIMED and lease_expired
        if curr not in {JobStatus.QUEUED, JobStatus.RETRYABLE} and not can_reclaim:
            raise WorkflowContractError("STATE", "state_conflict", f"cannot claim from {curr}")
        if attempt >= max_attempts:
            raise WorkflowContractError("C5", "max_attempts_exceeded")
        return JobTransition(
            from_status=curr,
            to_status=JobStatus.CLAIMED,
            attempt=attempt + 1,
            max_attempts=max_attempts,
            claim_epoch=epoch + 1,
        )

    if action == "complete":
        if curr != JobStatus.CLAIMED:
            raise WorkflowContractError("STATE", "state_conflict", f"cannot complete {curr}")
        if expected_claim_epoch is None or validate_claim_epoch(expected_claim_epoch) != epoch:
            raise WorkflowContractError("C3", "lease_lost")
        return JobTransition(
            from_status=curr,
            to_status=JobStatus.SUCCEEDED,
            attempt=attempt,
            max_attempts=max_attempts,
            claim_epoch=epoch,
        )

    if action == "fail":
        if curr != JobStatus.CLAIMED:
            raise WorkflowContractError("STATE", "state_conflict", f"cannot fail from {curr}")
        if expected_claim_epoch is None or validate_claim_epoch(expected_claim_epoch) != epoch:
            raise WorkflowContractError("C3", "lease_lost")
        if not _valid_text(error_code, max_len=64):
            raise WorkflowContractError("C2", "invalid_error_code")
        if retryable and attempt < max_attempts:
            backoff = compute_backoff_seconds(attempt, retry_base_seconds=retry_base_seconds)
            return JobTransition(
                from_status=curr,
                to_status=JobStatus.RETRYABLE,
                attempt=attempt,
                max_attempts=max_attempts,
                claim_epoch=epoch,
                backoff_seconds=backoff,
                error_code=str(error_code),
            )
        return JobTransition(
            from_status=curr,
            to_status=JobStatus.DEAD_LETTER,
            attempt=attempt,
            max_attempts=max_attempts,
            claim_epoch=epoch,
            error_code=str(error_code),
        )

    if action == "cancel":
        if curr in TERMINAL_JOB_STATUSES:
            raise WorkflowContractError("STATE", "state_conflict", f"cannot cancel {curr}")
        return JobTransition(
            from_status=curr,
            to_status=JobStatus.CANCELLED,
            attempt=attempt,
            max_attempts=max_attempts,
            claim_epoch=epoch,
        )

    if action == "replay_dlq":
        if curr != JobStatus.DEAD_LETTER:
            raise WorkflowContractError("STATE", "job_not_dead_letter")
        return JobTransition(
            from_status=curr,
            to_status=JobStatus.QUEUED,
            attempt=attempt,
            max_attempts=attempt + 1,
            claim_epoch=epoch,
        )

    raise WorkflowContractError("STATE", "unknown_transition_action", action)


@dataclass(frozen=True)
class WithdrawReviewOutcome:
    """P3-R2 coordinated state transition when sales owner cancels an IN_REVIEW round."""

    quote_status: QuoteStatus
    round_status: ReviewRoundStatus
    pending_tasks_status: ReviewTaskStatus
    workflow_run_status: WorkflowRunStatus | None
    active_jobs_status: JobStatus | None
    pending_outbox_status: str | None
    cause: str


def transition_withdraw_review(
    *,
    quote_status: QuoteStatus | str,
    is_latest_revision: bool,
    round_status: ReviewRoundStatus | str,
    expected_round_no: int,
    actual_round_no: int,
    round_deadline_passed: bool,
    quote_validity_passed: bool,
    active_run_status: WorkflowRunStatus | str | None,
) -> WithdrawReviewOutcome:
    """P3-R2: withdraw IN_REVIEW quote to DRAFT while leaving EXPIRED irreversible."""
    quote_err = quote_cancel_review_error(str(quote_status), is_latest=is_latest_revision)
    if quote_err is not None:
        raise WorkflowContractError("STATE", quote_err)
    if not _is_positive_int(expected_round_no) or expected_round_no != actual_round_no:
        raise WorkflowContractError("C3", "version_mismatch")
    if round_deadline_passed:
        raise WorkflowContractError("C6", "round_expired")
    if quote_validity_passed:
        raise WorkflowContractError("C4", "quote_expired")

    rnd = ReviewRoundStatus(round_status)
    if rnd == ReviewRoundStatus.EXPIRED:
        raise WorkflowContractError("C6", "round_expired")
    if rnd == ReviewRoundStatus.CANCELLED:
        raise WorkflowContractError("STATE", "version_superseded")
    if rnd != ReviewRoundStatus.PENDING:
        raise WorkflowContractError("STATE", "state_conflict")

    next_run_status: WorkflowRunStatus | None = None
    if active_run_status is not None:
        run_enum = WorkflowRunStatus(active_run_status)
        if run_enum in ACTIVE_WORKFLOW_RUN_STATUSES:
            next_run_status = WorkflowRunStatus.CANCELLED
        elif run_enum != WorkflowRunStatus.CANCELLED:
            raise WorkflowContractError("STATE", "state_conflict")

    return WithdrawReviewOutcome(
        quote_status=QuoteStatus.DRAFT,
        round_status=ReviewRoundStatus.CANCELLED,
        pending_tasks_status=ReviewTaskStatus.CANCELLED,
        workflow_run_status=next_run_status,
        active_jobs_status=JobStatus.CANCELLED if next_run_status is not None else None,
        pending_outbox_status="CANCELLED" if next_run_status is not None else None,
        cause="withdrawn",
    )


@dataclass(frozen=True)
class SupersedeInReviewOutcome:
    """E07 revision cancelling active IN_REVIEW round, tasks, workflow run, jobs and outbox."""

    source_quote_status: QuoteStatus
    new_quote_status: QuoteStatus
    round_status: ReviewRoundStatus
    pending_tasks_status: ReviewTaskStatus
    workflow_run_status: WorkflowRunStatus
    active_jobs_status: JobStatus
    pending_outbox_status: str
    cause: str


def transition_supersede_in_review(
    *,
    source_quote_status: QuoteStatus | str,
    round_status: ReviewRoundStatus | str,
    active_run_status: WorkflowRunStatus | str,
) -> SupersedeInReviewOutcome:
    """E07 revision on an IN_REVIEW quote cancels active round and workflow run."""
    if QuoteStatus(source_quote_status) != QuoteStatus.IN_REVIEW:
        raise WorkflowContractError("STATE", "state_conflict")
    if ReviewRoundStatus(round_status) != ReviewRoundStatus.PENDING:
        raise WorkflowContractError("STATE", "state_conflict")
    run_enum = WorkflowRunStatus(active_run_status)
    if run_enum not in ACTIVE_WORKFLOW_RUN_STATUSES:
        raise WorkflowContractError("STATE", "state_conflict")
    return SupersedeInReviewOutcome(
        source_quote_status=QuoteStatus.SUPERSEDED,
        new_quote_status=QuoteStatus.DRAFT,
        round_status=ReviewRoundStatus.CANCELLED,
        pending_tasks_status=ReviewTaskStatus.CANCELLED,
        workflow_run_status=WorkflowRunStatus.CANCELLED,
        active_jobs_status=JobStatus.CANCELLED,
        pending_outbox_status="CANCELLED",
        cause="superseded",
    )


def next_round_no(previous_max_round_no: int) -> int:
    """Compute monotonic round_no for same-revision resubmission after withdraw."""
    if not _is_non_negative_int(previous_max_round_no):
        raise WorkflowContractError("C3", "invalid_round_no")
    return previous_max_round_no + 1


@dataclass(frozen=True)
class RunEventRecord:
    seq: int
    event_type: str
    node_name: str | None
    payload: dict[str, object]
    trace_id: str


def validate_run_event(
    *,
    seq: int,
    event_type: str,
    node_name: str | None,
    payload: Mapping[str, object],
    trace_id: str,
) -> RunEventRecord:
    """Validate serialized ``run_events`` entry against the 10-event whitelist."""
    if not _is_positive_int(seq):
        raise WorkflowContractError("EVENT", "event_payload_rejected", "seq must be int >= 1")
    if event_type not in RUN_EVENT_PAYLOAD_SCHEMAS:
        raise WorkflowContractError("EVENT", "event_payload_rejected", f"unknown {event_type}")
    if node_name is not None and not _is_clean_identifier(node_name, max_len=64):
        raise WorkflowContractError("EVENT", "event_payload_rejected", "invalid node_name")
    if not _is_clean_identifier(trace_id):
        raise WorkflowContractError("EVENT", "event_payload_rejected", "invalid trace_id")

    schema = RUN_EVENT_PAYLOAD_SCHEMAS[event_type]
    cleaned = _validate_sanitized_dict(
        payload, contract="EVENT", code="event_payload_rejected", schema=schema
    )
    if event_type == "run.cancelled" and cleaned.get("cause") not in _CANCEL_CAUSES:
        raise WorkflowContractError("EVENT", "event_payload_rejected", "invalid cancel cause")
    if event_type == "run.started" and cleaned.get("graph_version") != SALES_REVIEW_GRAPH_VERSION:
        raise WorkflowContractError("EVENT", "event_payload_rejected", "invalid graph_version")
    return RunEventRecord(
        seq=seq,
        event_type=event_type,
        node_name=node_name,
        payload=cleaned,
        trace_id=trace_id,
    )

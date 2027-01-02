"""Shared P2 and P3 object state enumerations (pure Python, stdlib only)."""

from enum import StrEnum


class QuoteStatus(StrEnum):
    DRAFT = "DRAFT"
    IN_REVIEW = "IN_REVIEW"
    APPROVED = "APPROVED"
    DELIVERED = "DELIVERED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
    SUPERSEDED = "SUPERSEDED"
    CANCELLED = "CANCELLED"


class RequirementStatus(StrEnum):
    DRAFT = "DRAFT"
    CONFIRMED = "CONFIRMED"


class ReviewRoundStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


class ReviewTaskStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


class ReviewRole(StrEnum):
    TECHNICAL = "technical"
    FINANCE = "finance"


class ReviewVerdict(StrEnum):
    APPROVE = "APPROVE"
    REJECT = "REJECT"


class DeliveryStatus(StrEnum):
    STAGING = "STAGING"
    FORMAL = "FORMAL"
    FAILED = "FAILED"


class ArtifactStatus(StrEnum):
    STAGING = "STAGING"
    FORMAL = "FORMAL"


class WorkflowRunStatus(StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    WAITING = "WAITING"
    SUCCEEDED = "SUCCEEDED"
    RETRYABLE = "RETRYABLE"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class WorkflowOutcome(StrEnum):
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


class JobStatus(StrEnum):
    QUEUED = "QUEUED"
    CLAIMED = "CLAIMED"
    SUCCEEDED = "SUCCEEDED"
    RETRYABLE = "RETRYABLE"
    DEAD_LETTER = "DEAD_LETTER"
    CANCELLED = "CANCELLED"


class JobKind(StrEnum):
    WORKFLOW_START = "WORKFLOW_START"
    WORKFLOW_RESUME = "WORKFLOW_RESUME"
    OUTBOX_DISPATCH = "OUTBOX_DISPATCH"


class InboxStatus(StrEnum):
    PROCESSED = "PROCESSED"
    IGNORED = "IGNORED"


class InboxSource(StrEnum):
    API = "API"
    WEB = "WEB"
    CALLBACK_SIM = "CALLBACK_SIM"
    RECONCILER = "RECONCILER"


class OutboxStatus(StrEnum):
    PENDING = "PENDING"
    DISPATCHED = "DISPATCHED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class OutboxKind(StrEnum):
    WORKFLOW_RESUME = "WORKFLOW_RESUME"
    CARD_DISPATCH_SIM = "CARD_DISPATCH_SIM"


ACTIVE_QUOTE_STATUSES: frozenset[QuoteStatus] = frozenset(
    {QuoteStatus.DRAFT, QuoteStatus.IN_REVIEW, QuoteStatus.APPROVED}
)
TERMINAL_QUOTE_STATUSES: frozenset[QuoteStatus] = frozenset(
    {
        QuoteStatus.DELIVERED,
        QuoteStatus.REJECTED,
        QuoteStatus.EXPIRED,
        QuoteStatus.SUPERSEDED,
        QuoteStatus.CANCELLED,
    }
)
TERMINAL_REVIEW_STATUSES: frozenset[ReviewRoundStatus] = frozenset(
    {
        ReviewRoundStatus.APPROVED,
        ReviewRoundStatus.REJECTED,
        ReviewRoundStatus.EXPIRED,
        ReviewRoundStatus.CANCELLED,
    }
)
ACTIVE_WORKFLOW_RUN_STATUSES: frozenset[WorkflowRunStatus] = frozenset(
    {
        WorkflowRunStatus.QUEUED,
        WorkflowRunStatus.RUNNING,
        WorkflowRunStatus.WAITING,
        WorkflowRunStatus.RETRYABLE,
    }
)
TERMINAL_WORKFLOW_RUN_STATUSES: frozenset[WorkflowRunStatus] = frozenset(
    {
        WorkflowRunStatus.SUCCEEDED,
        WorkflowRunStatus.FAILED,
        WorkflowRunStatus.CANCELLED,
    }
)
ACTIVE_JOB_STATUSES: frozenset[JobStatus] = frozenset(
    {
        JobStatus.QUEUED,
        JobStatus.CLAIMED,
        JobStatus.RETRYABLE,
    }
)
TERMINAL_JOB_STATUSES: frozenset[JobStatus] = frozenset(
    {
        JobStatus.SUCCEEDED,
        JobStatus.DEAD_LETTER,
        JobStatus.CANCELLED,
    }
)
REVIEWER_ROLES: frozenset[str] = frozenset({ReviewRole.TECHNICAL, ReviewRole.FINANCE})
# Statuses from which E07 may create a new revision; the first group is superseded,
# the second group keeps its terminal status while recording superseded_by_rev.
REVISABLE_ACTIVE_STATUSES: frozenset[str] = frozenset(
    {QuoteStatus.DRAFT.value, QuoteStatus.IN_REVIEW.value, QuoteStatus.APPROVED.value}
)
REVISABLE_TERMINAL_STATUSES: frozenset[str] = frozenset(
    {QuoteStatus.REJECTED.value, QuoteStatus.EXPIRED.value}
)
EXPIRABLE_QUOTE_STATUSES: frozenset[str] = frozenset(
    {
        QuoteStatus.DRAFT.value,
        QuoteStatus.IN_REVIEW.value,
        QuoteStatus.APPROVED.value,
        QuoteStatus.DELIVERED.value,
    }
)


def approval_invalidated_status(status: str) -> bool:
    """E07: only replacing an IN_REVIEW/APPROVED revision invalidates old approvals."""
    return status in {QuoteStatus.IN_REVIEW.value, QuoteStatus.APPROVED.value}


def quote_revision_error(status: str) -> str | None:
    """Error code blocking E07 for the latest revision row, or None when allowed."""
    if status in REVISABLE_ACTIVE_STATUSES or status in REVISABLE_TERMINAL_STATUSES:
        return None
    if status == QuoteStatus.SUPERSEDED.value:
        return "version_superseded"
    return "state_conflict"


def quote_submission_error(status: str, *, is_latest: bool) -> str | None:
    """Error code blocking E08 submission for a quote row, or None when structurally OK."""
    if not is_latest:
        return "version_superseded"
    if status == QuoteStatus.DRAFT.value:
        return None
    if status == QuoteStatus.SUPERSEDED.value:
        return "version_superseded"
    if status == QuoteStatus.REJECTED.value:
        return "quote_rejected"
    if status == QuoteStatus.EXPIRED.value:
        return "quote_expired"
    return "state_conflict"


def quote_cancel_review_error(status: str, *, is_latest: bool) -> str | None:
    """P3-R2: error code blocking active withdraw, or None when latest quote is IN_REVIEW."""
    if not is_latest or status == QuoteStatus.SUPERSEDED.value:
        return "version_superseded"
    if status == QuoteStatus.EXPIRED.value:
        return "quote_expired"
    if status == QuoteStatus.IN_REVIEW.value:
        return None
    return "state_conflict"

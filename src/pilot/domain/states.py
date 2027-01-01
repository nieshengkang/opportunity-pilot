"""Shared P2 object state enumerations for T11-T14 (pure Python, stdlib only)."""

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

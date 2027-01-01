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

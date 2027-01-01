"""Offline T11 domain state enumeration completeness and exclusivity checks."""

from enum import StrEnum

import pilot.domain.states as states


def _values(enum_type: type[StrEnum]) -> set[str]:
    return {member.value for member in enum_type}


def test_quote_status_partition_is_complete_and_disjoint() -> None:
    expected = {
        "DRAFT",
        "IN_REVIEW",
        "APPROVED",
        "DELIVERED",
        "REJECTED",
        "EXPIRED",
        "SUPERSEDED",
        "CANCELLED",
    }
    assert _values(states.QuoteStatus) == expected
    assert len(list(states.QuoteStatus)) == len(expected)
    assert all(str(member) == member.value for member in states.QuoteStatus)
    assert states.ACTIVE_QUOTE_STATUSES == frozenset(
        {states.QuoteStatus.DRAFT, states.QuoteStatus.IN_REVIEW, states.QuoteStatus.APPROVED}
    )
    assert states.TERMINAL_QUOTE_STATUSES == frozenset(
        {
            states.QuoteStatus.DELIVERED,
            states.QuoteStatus.REJECTED,
            states.QuoteStatus.EXPIRED,
            states.QuoteStatus.SUPERSEDED,
            states.QuoteStatus.CANCELLED,
        }
    )
    assert states.ACTIVE_QUOTE_STATUSES.isdisjoint(states.TERMINAL_QUOTE_STATUSES)
    assert states.ACTIVE_QUOTE_STATUSES | states.TERMINAL_QUOTE_STATUSES == frozenset(
        states.QuoteStatus
    )
    assert {item.value for item in states.ACTIVE_QUOTE_STATUSES} == {
        "DRAFT",
        "IN_REVIEW",
        "APPROVED",
    }
    assert {item.value for item in states.TERMINAL_QUOTE_STATUSES} == {
        "DELIVERED",
        "REJECTED",
        "EXPIRED",
        "SUPERSEDED",
        "CANCELLED",
    }


def test_requirement_review_and_verdict_enums() -> None:
    assert _values(states.RequirementStatus) == {"DRAFT", "CONFIRMED"}
    assert _values(states.ReviewRoundStatus) == {
        "PENDING",
        "APPROVED",
        "REJECTED",
        "EXPIRED",
        "CANCELLED",
    }
    assert _values(states.ReviewTaskStatus) == _values(states.ReviewRoundStatus)
    assert _values(states.ReviewRole) == {"technical", "finance"}
    assert _values(states.ReviewVerdict) == {"APPROVE", "REJECT"}
    assert states.REVIEWER_ROLES == frozenset({"technical", "finance"})
    assert {role.value for role in states.ReviewRole} == states.REVIEWER_ROLES
    assert states.ReviewRole.TECHNICAL.value == "technical"
    assert states.ReviewRole.FINANCE.value == "finance"
    assert states.ReviewVerdict.APPROVE.value == "APPROVE"
    assert states.ReviewVerdict.REJECT.value == "REJECT"


def test_review_terminal_statuses_are_exactly_non_pending() -> None:
    expected = {
        states.ReviewRoundStatus.APPROVED,
        states.ReviewRoundStatus.REJECTED,
        states.ReviewRoundStatus.EXPIRED,
        states.ReviewRoundStatus.CANCELLED,
    }
    assert states.TERMINAL_REVIEW_STATUSES == frozenset(expected)
    assert states.ReviewRoundStatus.PENDING not in states.TERMINAL_REVIEW_STATUSES
    assert states.TERMINAL_REVIEW_STATUSES.isdisjoint({states.ReviewRoundStatus.PENDING})
    assert states.TERMINAL_REVIEW_STATUSES | {states.ReviewRoundStatus.PENDING} == frozenset(
        states.ReviewRoundStatus
    )
    terminal_values = {status.value for status in states.TERMINAL_REVIEW_STATUSES}
    task_terminal = {
        status.value
        for status in states.ReviewTaskStatus
        if status is not states.ReviewTaskStatus.PENDING
    }
    assert terminal_values == task_terminal


def test_delivery_and_artifact_statuses() -> None:
    assert _values(states.DeliveryStatus) == {"STAGING", "FORMAL", "FAILED"}
    assert _values(states.ArtifactStatus) == {"STAGING", "FORMAL"}
    assert {status.value for status in states.ArtifactStatus} <= {
        status.value for status in states.DeliveryStatus
    }
    assert issubclass(states.ArtifactStatus, StrEnum)


def test_every_state_enum_is_str_enum_with_unique_values() -> None:
    enum_types: list[type[StrEnum]] = [
        states.QuoteStatus,
        states.RequirementStatus,
        states.ReviewRoundStatus,
        states.ReviewTaskStatus,
        states.ReviewRole,
        states.ReviewVerdict,
        states.DeliveryStatus,
        states.ArtifactStatus,
    ]
    for enum_type in enum_types:
        assert issubclass(enum_type, StrEnum)
        members = list(enum_type)
        assert members
        assert len({member.value for member in members}) == len(members)
        assert all(isinstance(member, str) for member in members)

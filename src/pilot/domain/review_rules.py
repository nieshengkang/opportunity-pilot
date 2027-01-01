"""Pure P2 approval rules: R5 assignability, E08 decision and round transitions.

Threshold and role constants stay in ``approval.py``; this module adds the pure
decision state machine shared verbatim by the HTTP use cases and the future
/web pages. Nothing here imports FastAPI, Pydantic or SQLAlchemy, and every
output is derived only from the inputs, so unit tests cover the rules offline.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from pilot.domain.states import ReviewRoundStatus, ReviewTaskStatus, ReviewVerdict

__all__ = [
    "REVIEWER_ROLES",
    "ApproverCandidate",
    "ApproverProblem",
    "DecisionInputs",
    "DecisionOutcome",
    "assign_approvers",
    "closed_decision_code",
    "content_hash_error",
    "decision_reason_error",
    "decide",
    "reviewer_role_allowed",
    "round_no_error",
    "round_resolves_approved",
]

REVIEWER_ROLES = ("technical", "finance")


class ApproverProblem(Exception):
    """Pure-domain violation carrying the frozen contract error code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class ApproverCandidate:
    """One active membership row considered for a required review role."""

    user_id: str
    role: str


def reviewer_role_allowed(role: str) -> bool:
    """GET /v1/review-tasks and its detail open only to technical/finance."""
    return role in REVIEWER_ROLES


def assign_approvers(
    candidates: Sequence[ApproverCandidate],
    required_roles: Sequence[str],
    *,
    submitter_id: str,
    owner_id: str,
) -> list[tuple[str, str]]:
    """R5: assign every required role in contract order.

    Each required role must match exactly one active member, the member must
    differ from the submitter and the opportunity owner, and technical must
    differ from finance when both roles are required. Any violation raises
    ``no_eligible_approver`` so callers return the public 422 without creating
    any round/task rows, changing quote state or writing audits.
    """
    chosen: dict[str, str] = {}
    for role in required_roles:
        matched = [candidate.user_id for candidate in candidates if candidate.role == role]
        if len(matched) != 1:
            raise ApproverProblem("no_eligible_approver")
        user_id = matched[0]
        if user_id == submitter_id or user_id == owner_id:
            raise ApproverProblem("no_eligible_approver")
        chosen[role] = user_id
    if "technical" in chosen and "finance" in chosen and chosen["technical"] == chosen["finance"]:
        raise ApproverProblem("no_eligible_approver")
    return [(role, chosen[role]) for role in required_roles]


def round_no_error(expected: int, actual: int) -> str | None:
    """AC5 binding: a decision naming another round is a version mismatch."""
    return None if expected == actual else "version_mismatch"


def content_hash_error(expected: str, actual: str) -> str | None:
    """AC5 binding: a decision bound to another content snapshot is rejected."""
    return None if expected == actual else "content_hash_mismatch"


def decision_reason_error(verdict: str, reason: str | None) -> bool:
    """Reject needs a trimmed 1-100 character reason; approve must omit any."""
    trimmed = (reason or "").strip()
    if verdict == ReviewVerdict.REJECT.value:
        return not 1 <= len(trimmed) <= 100
    return bool(trimmed)


def closed_decision_code(
    round_status: str,
    quote_status: str,
    *,
    round_deadline_passed: bool = True,
) -> str:
    """Contract §2.2.12 step 4/5 mapping for a task or round no longer open.

    An ``EXPIRED`` round maps to ``round_expired`` only while its deadline has
    actually passed (§5.2); a round lazily expired solely by the quote's
    ``valid_until`` (deadline still ahead) answers ``quote_expired`` so the
    second decision call stays consistent with the first.
    """
    if round_status == ReviewRoundStatus.CANCELLED.value:
        return "version_superseded"
    if round_status in {ReviewRoundStatus.APPROVED.value, ReviewRoundStatus.REJECTED.value}:
        return "round_closed"
    if round_status == ReviewRoundStatus.EXPIRED.value:
        return "round_expired" if round_deadline_passed else "quote_expired"
    if quote_status == "EXPIRED":
        return "quote_expired"
    return "state_conflict"


@dataclass(frozen=True)
class DecisionInputs:
    """Everything the pure decision rule needs, precomputed from locked rows."""

    task_status: str
    round_status: str
    quote_status: str
    round_no_matches: bool
    content_hash_matches: bool
    self_approval: bool
    task_decided: bool
    round_deadline_passed: bool = True
    verdict: str = ""
    reason: str | None = None


@dataclass(frozen=True)
class DecisionOutcome:
    """Transition the application layer persists inside one transaction.

    ``round_status``/``quote_status`` are ``None`` when the round/quote keep
    their current state (PENDING/IN_REVIEW after a non-final approve).
    """

    task_status: str
    round_status: str | None
    quote_status: str | None


def decide(inputs: DecisionInputs) -> DecisionOutcome:
    """Pure E08 decision transition; raises ``ApproverProblem`` on every block.

    Order follows contract §2.2.12: reason format → decided task
    (``already_decided``) → AC5 round_no binding → AC5 content_hash binding →
    closed round/quote mapping → self-approval. R4 lazy expiry is persisted by
    the application layer before this rule runs, so an expired round never
    reaches the open path.
    """
    if decision_reason_error(inputs.verdict, inputs.reason):
        raise ApproverProblem("invalid_reason")
    if inputs.task_status != ReviewTaskStatus.PENDING.value:
        if inputs.task_decided:
            raise ApproverProblem("already_decided")
        raise ApproverProblem(
            closed_decision_code(
                inputs.round_status,
                inputs.quote_status,
                round_deadline_passed=inputs.round_deadline_passed,
            )
        )
    if not inputs.round_no_matches:
        raise ApproverProblem("version_mismatch")
    if not inputs.content_hash_matches:
        raise ApproverProblem("content_hash_mismatch")
    if inputs.round_status != ReviewRoundStatus.PENDING.value:
        raise ApproverProblem(
            closed_decision_code(
                inputs.round_status,
                inputs.quote_status,
                round_deadline_passed=inputs.round_deadline_passed,
            )
        )
    if inputs.self_approval:
        raise ApproverProblem("self_approval_forbidden")
    task_status = (
        ReviewTaskStatus.APPROVED.value
        if inputs.verdict == ReviewVerdict.APPROVE.value
        else ReviewTaskStatus.REJECTED.value
    )
    if inputs.verdict == ReviewVerdict.REJECT.value:
        return DecisionOutcome(
            task_status=task_status,
            round_status=ReviewRoundStatus.REJECTED.value,
            quote_status="REJECTED",
        )
    return DecisionOutcome(task_status=task_status, round_status=None, quote_status=None)


def round_resolves_approved(
    required_roles: Sequence[str],
    approved_roles: Sequence[str],
    pending_task_roles: Sequence[str],
) -> bool:
    """True when every required role holds an approval and no task stays open."""
    if set(required_roles) - set(approved_roles):
        return False
    return len(pending_task_roles) == 0

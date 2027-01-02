"""Single append-only audit entry point with a strict details whitelist (P2 contract §7.2)."""

import json
from collections.abc import Mapping
from typing import Any

from sqlalchemy import Connection, insert

from pilot.adapters.tables import audit_events
from pilot.application.context import Member

# action -> {detail key: expected kind}; values are restricted to ids, enums, timestamps,
# fixed decimals, 64-char hashes and short string arrays. Free text is never allowed.
AUDIT_ACTIONS: dict[str, dict[str, str]] = {
    "opportunity.create": {},
    "requirement.draft_saved": {"opportunity_id": "str", "rev": "int"},
    "requirement.confirmed": {"opportunity_id": "str", "rev": "int"},
    "match.created": {
        "opportunity_id": "str",
        "requirement_rev": "int",
        "release_id": "str",
    },
    "proposal.created": {
        "opportunity_id": "str",
        "requirement_rev": "int",
        "match_id": "str",
        "release_id": "str",
        "rev": "int",
    },
    "quote.created": {
        "opportunity_id": "str",
        "revision": "int",
        "content_hash": "str",
        "discount_rate": "str",
        "gross_total": "str",
        "required_roles": "str_list",
        "can_submit": "bool",
    },
    "quote.revised": {
        "opportunity_id": "str",
        "base_revision": "int",
        "revision": "int",
        "content_hash": "str",
        "discount_rate": "str",
        "gross_total": "str",
        "approval_invalidated": "bool",
    },
    "review.submitted": {
        "quote_id": "str",
        "quote_rev": "int",
        "round_no": "int",
        "required_roles": "str_list",
        "deadline_at": "str",
    },
    "review.decided": {
        "round_id": "str",
        "quote_id": "str",
        "quote_rev": "int",
        "round_no": "int",
        "required_role": "str",
        "verdict": "str",
        "content_hash": "str",
    },
    "review.round_resolved": {
        "quote_id": "str",
        "quote_rev": "int",
        "round_no": "int",
        "outcome": "str",
        "resolved_at": "str",
    },
    "review.round_expired": {
        "quote_id": "str",
        "quote_rev": "int",
        "round_no": "int",
        "cause": "str",
        "expired_at": "str",
    },
    "review.round_cancelled": {
        "quote_id": "str",
        "quote_rev": "int",
        "round_no": "int",
        "cause": "str",
        "cancelled_at": "str",
    },
    "quote.approved": {
        "quote_id": "str",
        "revision": "int",
        "round_id": "str",
        "content_hash": "str",
    },
    "quote.rejected": {
        "quote_id": "str",
        "revision": "int",
        "round_id": "str",
        "content_hash": "str",
    },
    "quote.expired": {"revision": "int", "cause": "str", "expired_at": "str"},
    "quote.delivered": {
        "revision": "int",
        "package_id": "str",
        "content_hash": "str",
        "template_version": "str",
    },
    "artifact.generated": {
        "quote_id": "str",
        "quote_rev": "int",
        "content_hash": "str",
        "template_version": "str",
        "artifact_ids": "str_list",
        "kinds": "str_list",
        "formats": "str_list",
    },
    "artifact.downloaded": {
        "package_id": "str",
        "quote_id": "str",
        "quote_rev": "int",
        "kind": "str",
        "format": "str",
        "digest": "str",
    },
    "workflow.started": {
        "round_id": "str",
        "quote_id": "str",
        "quote_rev": "int",
        "attempt_no": "int",
        "graph_version": "str",
    },
    "workflow.waiting": {
        "round_id": "str",
        "quote_id": "str",
        "quote_rev": "int",
        "required_roles": "str_list",
    },
    "workflow.resumed": {
        "round_id": "str",
        "outcome": "str",
        "attempt_no": "int",
    },
    "workflow.succeeded": {
        "round_id": "str",
        "outcome": "str",
    },
    "workflow.cancelled": {
        "round_id": "str",
        "quote_id": "str",
        "quote_rev": "int",
        "cause": "str",
    },
    "workflow.failed": {
        "round_id": "str",
        "error_code": "str",
        "attempt": "int",
    },
    "workflow.reconciled": {
        "round_id": "str",
        "repair_kind": "str",
    },
    "review.callback_ignored": {
        "event_key": "str",
        "quote_rev": "int",
        "round_no": "int",
        "ignore_reason": "str",
    },
    "job.dead_lettered": {
        "kind": "str",
        "run_id": "str",
        "attempt": "int",
        "error_code": "str",
    },
    "job.replayed": {
        "kind": "str",
        "run_id": "str",
        "previous_attempt": "int",
    },
}

MAX_DETAIL_BYTES = 4096
MAX_STRING = 256
MAX_ARRAY = 16


def _valid_text(value: str) -> bool:
    return 1 <= len(value) <= MAX_STRING and value.isprintable()


def validate_details(action: str, details: Mapping[str, Any]) -> dict[str, Any]:
    """Fail closed when an action or detail key is outside the frozen catalog."""
    if action not in AUDIT_ACTIONS:
        raise RuntimeError("audit action is not in the frozen catalog")
    allowed = AUDIT_ACTIONS[action]
    if not isinstance(details, Mapping) or set(details) - set(allowed):
        raise RuntimeError("audit details keys are not in the frozen catalog")
    for key, value in details.items():
        kind = allowed[key]
        if kind == "str":
            if not isinstance(value, str) or not _valid_text(value):
                raise RuntimeError("audit detail string rejected")
        elif kind == "int":
            if type(value) is not int:
                raise RuntimeError("audit detail integer rejected")
        elif kind == "bool":
            if type(value) is not bool:
                raise RuntimeError("audit detail boolean rejected")
        elif kind == "str_list":
            if (
                not isinstance(value, list)
                or len(value) > MAX_ARRAY
                or not all(isinstance(item, str) and _valid_text(item) for item in value)
            ):
                raise RuntimeError("audit detail string array rejected")
        else:
            raise RuntimeError("audit detail kind is unknown")
    encoded = json.dumps(dict(details), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    if len(encoded.encode("utf-8")) > MAX_DETAIL_BYTES:
        raise RuntimeError("audit details exceed size limit")
    return dict(details)


def record_audit(
    conn: Connection,
    actor: Member,
    action: str,
    resource_id: str,
    trace_id: str,
    details: Mapping[str, Any] | None = None,
) -> None:
    payload = validate_details(action, details or {})
    conn.execute(
        insert(audit_events).values(
            tenant_id=actor.tenant_id,
            actor_id=actor.user_id,
            action=action,
            resource_id=resource_id,
            trace_id=trace_id,
            details=payload,
        )
    )

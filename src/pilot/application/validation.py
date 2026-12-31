"""Map validation error locations to the fixed field_errors whitelist."""

from collections.abc import Iterable, Mapping
from typing import Any

from pydantic import BaseModel, ValidationError

from pilot.application.errors import Problem

KNOWN_FIELDS = frozenset(
    {
        # P1
        "title",
        "account_id",
        "budget_incl_tax",
        "currency",
        "limit",
        "offset",
        "idempotency-key",
        # P2
        "raw_request",
        "message_id",
        "fields",
        "site_readers",
        "readers_total",
        "needs_platform",
        "needs_install",
        "discount_requested",
        "source_refs",
        "confirm",
        "requirement_rev",
        "match_id",
        "proposal_rev",
        "proposal_id",
        "base_rev",
        "changes",
        "reason",
        "revision",
        "content_hash",
        "discount_rate",
        "round_no",
        "decision",
        "status",
        "rev",
        "from_rev",
        "to_rev",
        "if-match",
        "opportunity_id",
        "quote_id",
        "task_id",
        "artifact_id",
    }
)


def field_errors_from(errors: Iterable[Mapping[str, Any]]) -> list[str]:
    """Resolve leaf locations to known field names; unknown/extra fields fall back to request."""
    fields: set[str] = set()
    for err in errors:
        loc = err.get("loc", ())
        name = ""
        if loc:
            last = loc[-1]
            if isinstance(last, int) and len(loc) >= 2:
                last = loc[-2]
            name = str(last).lower()
        fields.add(name if name in KNOWN_FIELDS else "request")
    return sorted(fields)


def parse_model[ModelT: BaseModel](model: type[ModelT], data: object) -> ModelT:
    """Validate a raw payload for web/application reuse, raising the public Problem on failure."""
    if isinstance(data, model):
        return data
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        raise Problem(
            422,
            "invalid_request",
            "请检查请求字段。",
            field_errors=field_errors_from(exc.errors()),
        ) from None

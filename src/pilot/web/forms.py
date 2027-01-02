"""Parse application/x-www-form-urlencoded web forms without python-multipart."""

import re
from typing import Any
from urllib.parse import parse_qs

from fastapi import Request

from pilot.application.errors import invalid_request

MAX_FORM_FIELDS = 1000
REQUIREMENT_FIELD_KEYS = (
    "site_readers",
    "readers_total",
    "budget_incl_tax",
    "currency",
    "needs_platform",
    "needs_install",
    "discount_requested",
)
REVIEW_STATUS_FILTERS = (
    "PENDING",
    "APPROVED",
    "REJECTED",
    "EXPIRED",
    "CANCELLED",
    "ALL",
)
DECISION_CHOICES = ("approve", "reject")
_INT_PATTERN = re.compile(r"^-?[0-9]+$")
_POSITIVE_INT_PATTERN = re.compile(r"^[1-9][0-9]*$")
_CONTENT_HASH_PATTERN = re.compile(r"^[0-9a-f]{64}$")
_SOURCE_INDEX_PATTERN = re.compile(r"^source_refs\.([0-9]+)\.(message_id|field|span)$")

FormParams = dict[str, list[str]]
RequirementFieldValues = dict[str, Any]


async def read_form(request: Request) -> FormParams:
    """Read a urlencoded body; reject other content types or invalid UTF-8 with 422."""
    content_type = request.headers.get("content-type", "")
    media_type = content_type.split(";", 1)[0].strip().lower()
    if media_type != "application/x-www-form-urlencoded":
        raise invalid_request(("request",))
    try:
        raw_body = (await request.body()).decode("utf-8")
    except UnicodeDecodeError:
        raise invalid_request(("request",)) from None
    try:
        return parse_qs(raw_body, keep_blank_values=True, max_num_fields=MAX_FORM_FIELDS)
    except ValueError:
        raise invalid_request(("request",)) from None


def first_value(params: FormParams, name: str) -> str:
    values = params.get(name)
    return values[0] if values else ""


def empty_new_form() -> dict[str, str]:
    return {
        "account_id": "",
        "title": "",
        "budget_incl_tax": "",
        "currency": "CNY",
        "raw_request": "",
        "message_id": "",
    }


def parse_new_opportunity_form(params: FormParams) -> dict[str, str]:
    return {
        "account_id": first_value(params, "account_id"),
        "title": first_value(params, "title"),
        "budget_incl_tax": first_value(params, "budget_incl_tax"),
        "currency": first_value(params, "currency"),
        "raw_request": first_value(params, "raw_request"),
        "message_id": first_value(params, "message_id"),
    }


def empty_requirement_fields() -> RequirementFieldValues:
    return {name: None for name in REQUIREMENT_FIELD_KEYS}


def _field_value(params: FormParams, field: str) -> str:
    for name in (f"fields.{field}", field):
        values = params.get(name)
        if values is not None:
            return values[0] if values else ""
    return ""


def _site_reader_values(params: FormParams) -> list[str]:
    groups = (
        ("fields.site_readers", "fields.site_readers[]"),
        ("site_readers", "site_readers[]"),
    )
    for names in groups:
        values: list[str] = []
        for name in names:
            values.extend(params.get(name, []))
        if any(value.strip() for value in values):
            return values
    return []


def parse_site_readers(params: FormParams) -> list[int] | str | None:
    """Accept repeated rows or comma-separated counts; blank means unknown (None)."""
    raw_values = [value for value in _site_reader_values(params) if value.strip()]
    if not raw_values:
        return None
    tokens: list[str] = []
    for raw in raw_values:
        for part in re.split(r"[,，]", raw):
            token = part.strip()
            if token:
                tokens.append(token)
    if not tokens:
        return None
    if all(_INT_PATTERN.fullmatch(token) for token in tokens):
        return [int(token) for token in tokens]
    # Keep a printable representation for form preservation; the application rejects it.
    return ", ".join(tokens)


def parse_readers_total(params: FormParams) -> int | str | None:
    raw = _field_value(params, "readers_total").strip()
    if not raw:
        return None
    if _INT_PATTERN.fullmatch(raw):
        return int(raw)
    return raw


def parse_optional_text(params: FormParams, field: str) -> str | None:
    raw = _field_value(params, field).strip()
    return raw or None


def parse_tri_state(params: FormParams, field: str) -> bool | str | None:
    raw = _field_value(params, field).strip()
    if not raw:
        return None
    lowered = raw.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    return raw


def parse_source_refs(params: FormParams) -> list[dict[str, Any]]:
    indexed: dict[int, dict[str, str]] = {}
    for key, values in params.items():
        matched = _SOURCE_INDEX_PATTERN.fullmatch(key)
        if matched is None or not values:
            continue
        slot = indexed.setdefault(
            int(matched.group(1)), {"message_id": "", "field": "", "span": ""}
        )
        slot[matched.group(2)] = values[0]
    ordered = [indexed[index] for index in sorted(indexed)]
    flat = {
        "message_id": first_value(params, "source_refs.message_id"),
        "field": first_value(params, "source_refs.field"),
        "span": first_value(params, "source_refs.span"),
    }
    if any(flat.values()):
        ordered.append(flat)
    refs: list[dict[str, Any]] = []
    for row in ordered:
        message_id = row.get("message_id", "").strip()
        field = row.get("field", "").strip()
        span_raw = row.get("span", "")
        span = span_raw if span_raw.strip() else None
        if not message_id and not field and span is None:
            continue
        refs.append({"message_id": message_id, "field": field, "span": span})
    return refs


def parse_requirement_form(
    params: FormParams,
) -> tuple[RequirementFieldValues, list[dict[str, Any]], str]:
    fields: RequirementFieldValues = {
        "site_readers": parse_site_readers(params),
        "readers_total": parse_readers_total(params),
        "budget_incl_tax": parse_optional_text(params, "budget_incl_tax"),
        "currency": parse_optional_text(params, "currency"),
        "needs_platform": parse_tri_state(params, "needs_platform"),
        "needs_install": parse_tri_state(params, "needs_install"),
        "discount_requested": parse_optional_text(params, "discount_requested"),
    }
    return fields, parse_source_refs(params), first_value(params, "intent").strip()


def _positive_int_field(params: FormParams, name: str) -> int:
    raw = first_value(params, name).strip()
    if not _POSITIVE_INT_PATTERN.fullmatch(raw):
        raise invalid_request((name,))
    return int(raw)


def _content_hash_field(params: FormParams, name: str) -> str:
    raw = first_value(params, name).strip()
    if not _CONTENT_HASH_PATTERN.fullmatch(raw):
        raise invalid_request((name,))
    return raw


def parse_decision_form(params: FormParams) -> dict[str, Any]:
    """W10 fields: decision, reason, plus the hidden round_no/content_hash binding."""
    decision = first_value(params, "decision").strip()
    if decision not in DECISION_CHOICES:
        raise invalid_request(("decision",))
    return {
        "decision": decision,
        "reason": first_value(params, "reason"),
        "round_no": _positive_int_field(params, "round_no"),
        "content_hash": _content_hash_field(params, "content_hash"),
    }


def parse_review_submit_form(params: FormParams) -> dict[str, Any]:
    """Sales submit fields: hidden revision/content_hash/if_match binding (W08 entry)."""
    return {
        "revision": _positive_int_field(params, "revision"),
        "content_hash": _content_hash_field(params, "content_hash"),
        "if_match": first_value(params, "if_match").strip() or None,
    }


def parse_delivery_request_form(params: FormParams) -> dict[str, Any]:
    """W12 fields: hidden revision/content_hash snapshot binding (contract §8.6.4).

    The idempotency key and CSRF token travel as separate hidden inputs and are
    validated by the route handler (CSRF double-submit + ``validate_idempotency_key``).
    """
    return {
        "revision": _positive_int_field(params, "revision"),
        "content_hash": _content_hash_field(params, "content_hash"),
    }

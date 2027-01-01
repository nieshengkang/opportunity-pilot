"""Canonical quote payload serialization and SHA-256 digest (P2 contract §3.3)."""

import hashlib
import json
from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Any

from pilot.domain.pricing import format_money, format_rate

SCHEMA_VERSION = "p2-quote-v1"


def canonical_json(obj: Any) -> str:
    """Deterministic compact JSON: sorted keys, no whitespace, non-ASCII kept."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(value: str | bytes) -> str:
    """Lowercase hex SHA-256 of UTF-8 text or raw bytes."""
    data = value.encode("utf-8") if isinstance(value, str) else value
    return hashlib.sha256(data).hexdigest()


def _line_payload(line: Mapping[str, Any]) -> dict[str, Any]:
    qty = line["qty"]
    if type(qty) is not int:
        raise ValueError("line qty must be an integer")
    return {
        "sku": str(line["sku"]),
        "qty": qty,
        "unit_price_excl_tax": format_money(line["unit_price_excl_tax"]),
        "net": format_money(line["net"]),
        "tax": format_money(line["tax"]),
        "gross": format_money(line["gross"]),
    }


def _citation_payload(citation: Mapping[str, Any]) -> dict[str, Any]:
    page = citation["page"]
    paragraph = citation["paragraph"]
    if type(page) is not int or type(paragraph) is not int:
        raise ValueError("citation page and paragraph must be integers")
    return {
        "document_id": str(citation["document_id"]),
        "release_id": str(citation["release_id"]),
        "page": page,
        "paragraph": paragraph,
    }


def build_quote_hash_payload(
    *,
    requirement_rev: int,
    proposal_rev: int,
    price_version: str,
    release_id: str,
    approval_policy_version: str,
    template_version: str,
    currency: str,
    budget_incl_tax: Decimal | str,
    discount_rate: Decimal | str,
    tax_rate: Decimal | str,
    rounding: str,
    quantum: Decimal | str,
    required_roles: Sequence[str],
    lines: Sequence[Mapping[str, Any]],
    subtotal_excl_tax: Decimal | str,
    net_total: Decimal | str,
    tax_total: Decimal | str,
    gross_total: Decimal | str,
    citations: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Build the fixed 20-key canonical payload; excludes ids, times and display text."""
    for name, rev in (("requirement_rev", requirement_rev), ("proposal_rev", proposal_rev)):
        if type(rev) is not int or rev < 1:
            raise ValueError(f"{name} must be a positive integer")
    ordered_lines = list(lines)
    if ordered_lines and all("line_no" in item for item in ordered_lines):
        ordered_lines.sort(key=lambda item: int(item["line_no"]))
    ordered_citations = sorted(
        (_citation_payload(citation) for citation in citations),
        key=lambda item: (str(item["release_id"]), str(item["document_id"])),
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "requirement_rev": requirement_rev,
        "proposal_rev": proposal_rev,
        "price_version": price_version,
        "release_id": release_id,
        "approval_policy_version": approval_policy_version,
        "template_version": template_version,
        "currency": currency,
        "budget_incl_tax": format_money(budget_incl_tax),
        "discount_rate": format_rate(discount_rate),
        "tax_rate": format_rate(tax_rate),
        "rounding": rounding,
        "quantum": format_rate(quantum),
        "required_roles": list(required_roles),
        "lines": [_line_payload(line) for line in ordered_lines],
        "subtotal_excl_tax": format_money(subtotal_excl_tax),
        "net_total": format_money(net_total),
        "tax_total": format_money(tax_total),
        "gross_total": format_money(gross_total),
        "citations": ordered_citations,
    }


def quote_content_hash(payload: Mapping[str, Any]) -> str:
    """SHA-256 lowercase hex of the canonical JSON encoding of the payload."""
    return sha256_hex(canonical_json(dict(payload)))

"""Deterministic quote revision comparison and role cropping (P2 contract §3.4)."""

from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Any

from pilot.domain import pricing

MONEY_FIELDS: tuple[str, ...] = (
    "unit_price_excl_tax",
    "line_subtotal_excl_tax",
    "net",
    "tax",
    "gross",
)


def _decimal(value: object) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int) and not isinstance(value, bool):
        return Decimal(value)
    return Decimal(str(value))


def _quantity(value: object) -> int:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return int(str(value))


def _money_delta(before: object | None, after: object | None) -> dict[str, str | None]:
    from_value = _decimal(before) if before is not None else None
    to_value = _decimal(after) if after is not None else None
    return {
        "from": pricing.format_money(from_value) if from_value is not None else None,
        "to": pricing.format_money(to_value) if to_value is not None else None,
        "delta": (
            pricing.format_money(to_value - from_value)
            if from_value is not None and to_value is not None
            else None
        ),
    }


def _rate_delta(before: object, after: object) -> dict[str, str]:
    from_value = _decimal(before)
    to_value = _decimal(after)
    return {
        "from": pricing.format_rate(from_value),
        "to": pricing.format_rate(to_value),
        "delta": pricing.format_rate(to_value - from_value),
    }


def _quantity_delta(before: object | None, after: object | None) -> dict[str, int | None]:
    from_value = _quantity(before) if before is not None else None
    to_value = _quantity(after) if after is not None else None
    return {
        "from": from_value,
        "to": to_value,
        "delta": (
            to_value - from_value if from_value is not None and to_value is not None else None
        ),
    }


def _keyed_lines(lines: Sequence[Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
    keyed: dict[str, Mapping[str, Any]] = {}
    for line in lines:
        keyed[str(line["sku"])] = line
    return keyed


def _sorted_lines(lines: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    return sorted(lines, key=lambda item: (int(item["line_no"]), str(item["sku"])))


def _same_numbers(before: Mapping[str, Any], after: Mapping[str, Any]) -> bool:
    if _quantity(before["qty"]) != _quantity(after["qty"]):
        return False
    for field in MONEY_FIELDS:
        if _decimal(before[field]) != _decimal(after[field]):
            return False
    return True


def _flat_line(line: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "line_no": int(line["line_no"]),
        "sku": str(line["sku"]),
        "name": str(line["name"]),
        "qty": _quantity(line["qty"]),
        "unit_price_excl_tax": pricing.format_money(_decimal(line["unit_price_excl_tax"])),
        "line_subtotal_excl_tax": pricing.format_money(_decimal(line["line_subtotal_excl_tax"])),
        "net": pricing.format_money(_decimal(line["net"])),
        "tax": pricing.format_money(_decimal(line["tax"])),
        "gross": pricing.format_money(_decimal(line["gross"])),
    }


def _compared_line(
    before: Mapping[str, Any] | None, after: Mapping[str, Any] | None
) -> dict[str, Any]:
    if after is not None:
        line_no = int(after["line_no"])
        sku = str(after["sku"])
        name = str(after["name"])
    elif before is not None:
        line_no = int(before["line_no"])
        sku = str(before["sku"])
        name = str(before["name"])
    else:
        raise ValueError("a compared line needs at least one side")
    if before is None:
        change = "added"
    elif after is None:
        change = "removed"
    elif _same_numbers(before, after):
        change = "unchanged"
    else:
        change = "changed"
    result: dict[str, Any] = {
        "line_no": line_no,
        "sku": sku,
        "name": name,
        "change": change,
        "qty": _quantity_delta(
            before["qty"] if before is not None else None,
            after["qty"] if after is not None else None,
        ),
    }
    for field in MONEY_FIELDS:
        result[field] = _money_delta(
            before[field] if before is not None else None,
            after[field] if after is not None else None,
        )
    return result


def _evidence_key(citations: Sequence[Mapping[str, Any]]) -> list[tuple[str, str, int, int]]:
    keys: list[tuple[str, str, int, int]] = []
    for item in citations:
        keys.append(
            (
                str(item.get("release_id", "")),
                str(item.get("document_id", "")),
                int(item.get("page", 0)),
                int(item.get("paragraph", 0)),
            )
        )
    return sorted(keys)


def _roles(value: object) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value]
    return []


def build_comparison(
    *,
    quote_id: str,
    opportunity_id: str,
    from_row: Mapping[str, Any],
    to_row: Mapping[str, Any],
    from_lines: Sequence[Mapping[str, Any]],
    to_lines: Sequence[Mapping[str, Any]],
    from_citations: Sequence[Mapping[str, Any]],
    to_citations: Sequence[Mapping[str, Any]],
    old_status: str,
    new_status: str,
    approval_invalidated: bool,
) -> dict[str, Any]:
    """Build the contract 3.4 Comparison object from two stored revision snapshots."""
    before = _keyed_lines(from_lines)
    after = _keyed_lines(to_lines)
    lines: list[dict[str, Any]] = []
    added_lines: list[dict[str, Any]] = []
    removed_lines: list[dict[str, Any]] = []
    for line in _sorted_lines(to_lines):
        sku = str(line["sku"])
        lines.append(_compared_line(before.get(sku), line))
        if sku not in before:
            added_lines.append(_flat_line(line))
    for line in _sorted_lines(from_lines):
        sku = str(line["sku"])
        if sku not in after:
            lines.append(_compared_line(line, None))
            removed_lines.append(_flat_line(line))
    evidence_changed = _evidence_key(from_citations) != _evidence_key(to_citations) or str(
        from_row["release_id"]
    ) != str(to_row["release_id"])
    return {
        "quote_id": quote_id,
        "opportunity_id": opportunity_id,
        "from_revision": int(from_row["rev"]),
        "to_revision": int(to_row["rev"]),
        "old_status": old_status,
        "new_status": new_status,
        "approval_invalidated": bool(approval_invalidated),
        "currency": str(to_row["currency"]),
        "discount_rate": _rate_delta(from_row["discount_rate"], to_row["discount_rate"]),
        "required_roles": {
            "from": _roles(from_row["required_roles"]),
            "to": _roles(to_row["required_roles"]),
        },
        "totals": {
            "budget_incl_tax": pricing.format_money(_decimal(to_row["budget_incl_tax"])),
            "subtotal_excl_tax": _money_delta(
                from_row["subtotal_excl_tax"], to_row["subtotal_excl_tax"]
            ),
            "net_total": _money_delta(from_row["net_total"], to_row["net_total"]),
            "tax_total": _money_delta(from_row["tax_total"], to_row["tax_total"]),
            "gross_total": _money_delta(from_row["gross_total"], to_row["gross_total"]),
            "over_budget_by": _money_delta(from_row["over_budget_by"], to_row["over_budget_by"]),
            "can_submit": {
                "from": bool(from_row["can_submit"]),
                "to": bool(to_row["can_submit"]),
            },
        },
        "lines": lines,
        "added_lines": added_lines,
        "removed_lines": removed_lines,
        "requirement_rev": {
            "from": int(from_row["requirement_rev"]),
            "to": int(to_row["requirement_rev"]),
        },
        "proposal_rev": {
            "from": int(from_row["proposal_rev"]),
            "to": int(to_row["proposal_rev"]),
        },
        "evidence_changed": evidence_changed,
    }


def _clone(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _clone(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_clone(item) for item in value]
    return value


def crop_comparison(comparison: Mapping[str, Any], role: str) -> dict[str, Any]:
    """Project a Comparison for the caller role; only technical hides every price field."""
    if role not in {"sales", "finance", "technical"}:
        raise ValueError("unknown comparison role")
    view: dict[str, Any] = _clone(dict(comparison))
    if role != "technical":
        return view
    view["discount_rate"] = None
    totals: dict[str, Any] = view["totals"]
    totals["budget_incl_tax"] = None
    for key in ("subtotal_excl_tax", "net_total", "tax_total", "gross_total", "over_budget_by"):
        totals[key] = None
    for line in view["lines"]:
        for field in MONEY_FIELDS:
            line[field] = None
    for collection in ("added_lines", "removed_lines"):
        for line in view[collection]:
            for field in MONEY_FIELDS:
                line[field] = None
    return view

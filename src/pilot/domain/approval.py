"""Synthetic P2 approval thresholds, required roles and budget-blocking rules.

Thresholds live only in this policy module (contract AC11). All values are Decimal
and all outputs are deterministic, so the API and future /web pages share one policy.
"""

from collections.abc import Mapping, Sequence
from decimal import ROUND_HALF_UP, Decimal

MIN_DISCOUNT = Decimal("0.00")
FINANCE_THRESHOLD = Decimal("0.05")
BLOCK_THRESHOLD = Decimal("0.10")
MAX_DISCOUNT = BLOCK_THRESHOLD
QUANTUM = Decimal("0.01")


def validate_discount(discount_rate: Decimal) -> None:
    if not isinstance(discount_rate, Decimal):
        raise ValueError("discount must be a Decimal")
    if not MIN_DISCOUNT <= discount_rate <= MAX_DISCOUNT:
        raise ValueError("discount out of range")


def validate_tax_rate(tax_rate: Decimal) -> None:
    if not isinstance(tax_rate, Decimal):
        raise ValueError("tax rate must be a Decimal")
    if not Decimal("0") <= tax_rate <= Decimal("1"):
        raise ValueError("tax out of range")


def discount_out_of_range(discount_rate: Decimal) -> bool:
    """R2: any discount above 10% is rejected before persistence."""
    return discount_rate > MAX_DISCOUNT


def finance_required(discount_rate: Decimal) -> bool:
    """Finance joins strictly above 5%: 0.05 stays technical-only, 0.0501 is dual."""
    validate_discount(discount_rate)
    return discount_rate > FINANCE_THRESHOLD


def required_roles(discount_rate: Decimal) -> list[str]:
    roles = ["technical"]
    if finance_required(discount_rate):
        roles.append("finance")
    return roles


def over_budget(
    gross_total: Decimal, budget_incl_tax: Decimal
) -> tuple[Decimal, bool, list[dict[str, str]]]:
    """Return (over_budget_by, can_submit, blockers) for a priced quote."""
    excess = gross_total - budget_incl_tax
    over = excess.quantize(QUANTUM, rounding=ROUND_HALF_UP) if excess > 0 else Decimal("0.00")
    if over > 0:
        over_text = format(over, ".2f")
        blockers = [
            {
                "code": "over_budget",
                "message": f"超出预算 {over_text} 元，禁止送审。",
                "over_budget_by": over_text,
            }
        ]
        return over, False, blockers
    return Decimal("0.00"), True, []


def submission_block_code(can_submit: bool, blockers: Sequence[Mapping[str, object]]) -> str | None:
    """Shared submit guard: any stored blocker or can_submit=false means quote_blocked."""
    if not can_submit or len(blockers) > 0:
        return "quote_blocked"
    return None

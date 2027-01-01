"""Deterministic capacity and Decimal ROUND_HALF_UP line pricing (pure Python)."""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from pilot.domain import approval

READERS_PER_CONTROLLER = 20
QUANTUM = Decimal("0.01")
RATE_QUANTUM = Decimal("0.000001")


def money(value: Decimal) -> Decimal:
    """Round a Decimal amount to cents with ROUND_HALF_UP."""
    return value.quantize(QUANTUM, rounding=ROUND_HALF_UP)


def format_money(value: Decimal | str) -> str:
    """Format an amount as fixed 2-decimal text; never emits a negative zero."""
    amount = value if isinstance(value, Decimal) else Decimal(value)
    rounded = money(amount)
    if rounded == 0:
        return "0.00"
    return format(rounded, ".2f")


def format_rate(value: Decimal | str) -> str:
    """Format a ratio as fixed 6-decimal text; never emits a negative zero."""
    rate = value if isinstance(value, Decimal) else Decimal(value)
    rounded = rate.quantize(RATE_QUANTUM, rounding=ROUND_HALF_UP)
    if rounded == 0:
        return "0.000000"
    return format(rounded, ".6f")


def ceil_div(value: int, divisor: int) -> int:
    """Integer ceiling division; both inputs must be positive ints (no bool/float)."""
    if type(value) is not int or value <= 0:
        raise ValueError("site readers must be a positive integer")
    if type(divisor) is not int or divisor <= 0:
        raise ValueError("readers per controller must be a positive integer")
    return (value + divisor - 1) // divisor


def controllers_by_site(
    site_readers: Sequence[int], readers_per_controller: int = READERS_PER_CONTROLLER
) -> list[int]:
    """Ceiling-divide every site independently; never sum readers first."""
    return [ceil_div(n, readers_per_controller) for n in site_readers]


def capacity_result(
    site_readers: Sequence[int], readers_per_controller: int = READERS_PER_CONTROLLER
) -> dict[str, object]:
    """Build the E04 capacity_result object from per-site reader counts."""
    by_site = controllers_by_site(site_readers, readers_per_controller)
    return {
        "sites": len(site_readers),
        "readers_per_controller": readers_per_controller,
        "site_readers": list(site_readers),
        "controllers_by_site": by_site,
        "controllers_total": sum(by_site),
    }


@dataclass(frozen=True)
class LineInput:
    sku: str
    name: str
    qty: int
    unit_price_excl_tax: Decimal


@dataclass(frozen=True)
class PricedLine:
    line_no: int
    sku: str
    name: str
    qty: int
    unit_price_excl_tax: Decimal
    line_subtotal_excl_tax: Decimal
    net: Decimal
    tax: Decimal
    gross: Decimal


@dataclass(frozen=True)
class PricedQuote:
    lines: tuple[PricedLine, ...]
    subtotal_excl_tax: Decimal
    net_total: Decimal
    tax_total: Decimal
    gross_total: Decimal
    over_budget_by: Decimal
    can_submit: bool
    blockers: tuple[dict[str, str], ...]
    required_roles: tuple[str, ...]


def price_line(
    qty: int, unit_price: Decimal, discount: Decimal, tax_rate: Decimal
) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    """Price one line: subtotal, discounted net, per-line tax, gross (all 2dp)."""
    if type(qty) is not int or qty <= 0:
        raise ValueError("qty must be positive int")
    if not isinstance(unit_price, Decimal) or unit_price < 0:
        raise ValueError("unit price negative")
    approval.validate_discount(discount)
    approval.validate_tax_rate(tax_rate)
    subtotal = money(unit_price * qty)
    net = money(subtotal * (Decimal("1") - discount))
    tax = money(net * tax_rate)
    gross = net + tax
    return subtotal, net, tax, gross


def price_lines(
    lines: Sequence[LineInput],
    *,
    discount_rate: Decimal,
    tax_rate: Decimal,
    budget_incl_tax: Decimal,
) -> PricedQuote:
    """Price every line independently, then sum columns and apply approval policy."""
    if not lines:
        raise ValueError("at least one quote line is required")
    approval.validate_discount(discount_rate)
    approval.validate_tax_rate(tax_rate)
    if not isinstance(budget_incl_tax, Decimal) or budget_incl_tax < 0:
        raise ValueError("budget must be a non-negative Decimal")
    priced: list[PricedLine] = []
    for line_no, item in enumerate(lines, start=1):
        subtotal, net, tax, gross = price_line(
            item.qty, item.unit_price_excl_tax, discount_rate, tax_rate
        )
        priced.append(
            PricedLine(
                line_no=line_no,
                sku=item.sku,
                name=item.name,
                qty=item.qty,
                unit_price_excl_tax=item.unit_price_excl_tax,
                line_subtotal_excl_tax=subtotal,
                net=net,
                tax=tax,
                gross=gross,
            )
        )
    subtotal_total = sum((p.line_subtotal_excl_tax for p in priced), Decimal("0.00"))
    net_total = sum((p.net for p in priced), Decimal("0.00"))
    tax_total = sum((p.tax for p in priced), Decimal("0.00"))
    gross_total = sum((p.gross for p in priced), Decimal("0.00"))
    over_budget_by, can_submit, blockers = approval.over_budget(gross_total, budget_incl_tax)
    roles = approval.required_roles(discount_rate)
    return PricedQuote(
        lines=tuple(priced),
        subtotal_excl_tax=subtotal_total,
        net_total=net_total,
        tax_total=tax_total,
        gross_total=gross_total,
        over_budget_by=over_budget_by,
        can_submit=can_submit,
        blockers=tuple(blockers),
        required_roles=tuple(roles),
    )

"""Offline T11 domain pricing checks: capacity, Decimal lines, policy and purity."""

import ast
import json
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import pytest

import pilot.domain.approval as approval
import pilot.domain.pricing as pricing

ROOT = Path(__file__).resolve().parents[2]
DOMAIN_DIR = ROOT / "src" / "pilot" / "domain"
PARK: dict[str, Any] = json.loads((ROOT / "fixtures" / "park.json").read_text(encoding="utf-8"))
C01: dict[str, Any] = next(case for case in PARK["cases"] if case["id"] == "C01")

FORBIDDEN_IMPORTS = {"fastapi", "pydantic", "sqlalchemy", "psycopg", "starlette"}
ALLOWED_TOP_LEVEL = {
    "collections",
    "dataclasses",
    "decimal",
    "enum",
    "hashlib",
    "json",
    "typing",
    "pilot",
}


def _line_inputs() -> list[pricing.LineInput]:
    return [
        pricing.LineInput("READER", "门禁读头", 240, Decimal("800.00")),
        pricing.LineInput("CTRL", "控制器", 12, Decimal("4600.00")),
        pricing.LineInput("PLATFORM", "统一管理平台", 1, Decimal("68000.00")),
        pricing.LineInput("INSTALL", "安装调试", 1, Decimal("24800.00")),
    ]


def _quote(discount: Decimal, budget: Decimal) -> pricing.PricedQuote:
    return pricing.price_lines(
        _line_inputs(),
        discount_rate=discount,
        tax_rate=Decimal("0.13"),
        budget_incl_tax=budget,
    )


def test_site_capacity_uses_independent_ceiling() -> None:
    assert pricing.controllers_by_site([80, 80, 80]) == [4, 4, 4]
    assert sum(pricing.controllers_by_site([80, 80, 80])) == 12

    merged_total = pricing.ceil_div(sum([79, 80, 81]), pricing.READERS_PER_CONTROLLER)
    assert merged_total == 12
    by_site = pricing.controllers_by_site([79, 80, 81])
    assert by_site == [4, 4, 5]
    assert sum(by_site) == 13
    assert sum(by_site) != merged_total

    assert pricing.controllers_by_site([20]) == [1]
    assert pricing.controllers_by_site([21]) == [2]
    assert pricing.controllers_by_site([1]) == [1]
    assert pricing.controllers_by_site([19, 20, 21]) == [1, 1, 2]
    assert pricing.capacity_result([79, 80, 81]) == {
        "sites": 3,
        "readers_per_controller": 20,
        "site_readers": [79, 80, 81],
        "controllers_by_site": [4, 4, 5],
        "controllers_total": 13,
    }
    assert pricing.capacity_result([80, 80, 80]) == {
        "sites": 3,
        "readers_per_controller": 20,
        "site_readers": [80, 80, 80],
        "controllers_by_site": [4, 4, 4],
        "controllers_total": 12,
    }


@pytest.mark.parametrize(
    "bad",
    [[0], [-1], [80, 0], [80, -5], [1.5], [True], ["80"], [None]],
)
def test_capacity_rejects_illegal_site_readers(bad: list[object]) -> None:
    with pytest.raises(ValueError):
        pricing.controllers_by_site(cast(Sequence[int], bad))


@pytest.mark.parametrize("divisor", [0, -20, 20.0, True])
def test_capacity_rejects_illegal_divisor_and_values(divisor: object) -> None:
    with pytest.raises(ValueError):
        pricing.controllers_by_site([80], cast(int, divisor))
    with pytest.raises(ValueError):
        pricing.ceil_div(80, cast(int, divisor))


def test_quote_8_percent_matches_every_line() -> None:
    quoted = _quote(Decimal("0.08"), Decimal("360000.00"))
    expected_lines: dict[str, tuple[str, str, str, str, str]] = {
        "READER": ("192000.00", "176640.00", "22963.20", "199603.20", "800.00"),
        "CTRL": ("55200.00", "50784.00", "6601.92", "57385.92", "4600.00"),
        "PLATFORM": ("68000.00", "62560.00", "8132.80", "70692.80", "68000.00"),
        "INSTALL": ("24800.00", "22816.00", "2966.08", "25782.08", "24800.00"),
    }
    fixture_lines: dict[str, dict[str, Any]] = {
        str(row["sku"]): row for row in C01["expected"]["lines"]
    }
    assert [line.line_no for line in quoted.lines] == [1, 2, 3, 4]
    assert [line.sku for line in quoted.lines] == ["READER", "CTRL", "PLATFORM", "INSTALL"]
    for line in quoted.lines:
        subtotal, net, tax, gross, unit_price = expected_lines[line.sku]
        assert pricing.format_money(line.unit_price_excl_tax) == unit_price
        assert pricing.format_money(line.line_subtotal_excl_tax) == subtotal
        assert pricing.format_money(line.net) == net
        assert pricing.format_money(line.tax) == tax
        assert pricing.format_money(line.gross) == gross
        fixture = fixture_lines[line.sku]
        assert line.qty == fixture["qty"]
        assert pricing.format_money(line.net) == fixture["net"]
        assert pricing.format_money(line.tax) == fixture["tax"]
        assert pricing.format_money(line.gross) == fixture["gross"]

    expected = C01["expected"]
    assert pricing.format_money(quoted.subtotal_excl_tax) == expected["subtotal_excl_tax"]
    assert pricing.format_money(quoted.subtotal_excl_tax) == "340000.00"
    assert pricing.format_money(quoted.net_total) == expected["net"] == "312800.00"
    assert pricing.format_money(quoted.tax_total) == expected["tax"] == "40664.00"
    assert pricing.format_money(quoted.gross_total) == expected["gross"] == "353464.00"
    assert quoted.over_budget_by == Decimal("0.00")
    assert quoted.can_submit is True
    assert quoted.blockers == ()
    assert (
        list(quoted.required_roles)
        == expected["required_roles"]
        == [
            "technical",
            "finance",
        ]
    )


def test_decimal_per_line_rounding_sums_to_014_not_013() -> None:
    lines = [
        pricing.LineInput("A", "行A", 1, Decimal("0.50")),
        pricing.LineInput("B", "行B", 1, Decimal("0.50")),
    ]
    quoted = pricing.price_lines(
        lines,
        discount_rate=Decimal("0"),
        tax_rate=Decimal("0.13"),
        budget_incl_tax=Decimal("100.00"),
    )
    assert [line.line_subtotal_excl_tax for line in quoted.lines] == [
        Decimal("0.50"),
        Decimal("0.50"),
    ]
    assert [line.net for line in quoted.lines] == [Decimal("0.50"), Decimal("0.50")]
    assert [line.tax for line in quoted.lines] == [Decimal("0.07"), Decimal("0.07")]
    assert [line.gross for line in quoted.lines] == [Decimal("0.57"), Decimal("0.57")]
    assert quoted.subtotal_excl_tax == Decimal("1.00")
    assert quoted.net_total == Decimal("1.00")
    assert quoted.tax_total == Decimal("0.14")
    assert quoted.gross_total == Decimal("1.14")
    wrong_whole_order = pricing.money(Decimal("1.00") * Decimal("0.13"))
    assert wrong_whole_order == Decimal("0.13")
    assert quoted.tax_total != wrong_whole_order
    assert pricing.format_money(quoted.tax_total) == "0.14"


def test_money_rounds_half_up_and_formats_without_negative_zero() -> None:
    assert pricing.money(Decimal("0.005")) == Decimal("0.01")
    assert pricing.money(Decimal("0.125")) == Decimal("0.13")
    assert pricing.money(Decimal("2.665")) == Decimal("2.67")
    assert pricing.money(Decimal("0.065")) == Decimal("0.07")
    assert pricing.format_money(Decimal("0")) == "0.00"
    assert pricing.format_money(Decimal("-0.00")) == "0.00"
    assert pricing.format_money(Decimal("353464")) == "353464.00"
    assert pricing.format_rate(Decimal("-0.000000")) == "0.000000"
    assert pricing.format_rate(Decimal("0.08")) == "0.080000"
    assert pricing.format_rate(Decimal("0.13")) == "0.130000"
    assert pricing.format_money(Decimal("1E+2")) == "100.00"
    assert "E" not in pricing.format_money(Decimal("1234567890123456.78"))
    assert "e" not in pricing.format_rate(Decimal("1E-7"))


def test_discount_and_approval_thresholds() -> None:
    assert approval.discount_out_of_range(Decimal("0.10")) is False
    assert approval.discount_out_of_range(Decimal("0.100001")) is True
    assert approval.required_roles(Decimal("0")) == ["technical"]
    assert approval.required_roles(Decimal("0.05")) == ["technical"]
    assert approval.required_roles(Decimal("0.050001")) == ["technical", "finance"]
    assert approval.required_roles(Decimal("0.0501")) == ["technical", "finance"]
    assert approval.required_roles(Decimal("0.08")) == ["technical", "finance"]
    assert approval.required_roles(Decimal("0.10")) == ["technical", "finance"]

    zero = _quote(Decimal("0"), Decimal("400000.00"))
    assert pricing.format_money(zero.gross_total) == "384200.00"
    assert zero.can_submit is True
    assert zero.over_budget_by == Decimal("0.00")
    assert zero.required_roles == ("technical",)
    assert zero.blockers == ()

    five_under_400k = _quote(Decimal("0.05"), Decimal("400000.00"))
    assert pricing.format_money(five_under_400k.gross_total) == "364990.00"
    assert five_under_400k.over_budget_by == Decimal("0.00")
    assert five_under_400k.can_submit is True
    assert five_under_400k.required_roles == ("technical",)
    assert five_under_400k.blockers == ()

    five_over_360k = _quote(Decimal("0.05"), Decimal("360000.00"))
    assert pricing.format_money(five_over_360k.net_total) == "323000.00"
    assert pricing.format_money(five_over_360k.tax_total) == "41990.00"
    assert pricing.format_money(five_over_360k.gross_total) == "364990.00"
    assert five_over_360k.over_budget_by == Decimal("4990.00")
    assert five_over_360k.can_submit is False
    assert five_over_360k.blockers == (
        {
            "code": "over_budget",
            "message": "超出预算 4990.00 元，禁止送审。",
            "over_budget_by": "4990.00",
        },
    )
    assert five_over_360k.required_roles == ("technical",)

    exact_budget = _quote(Decimal("0.05"), Decimal("364990.00"))
    assert exact_budget.over_budget_by == Decimal("0.00")
    assert exact_budget.can_submit is True
    assert exact_budget.blockers == ()

    five_01 = _quote(Decimal("0.0501"), Decimal("400000.00"))
    assert five_01.required_roles == ("technical", "finance")
    assert five_01.can_submit is True

    eight = _quote(Decimal("0.08"), Decimal("360000.00"))
    assert pricing.format_money(eight.gross_total) == "353464.00"
    assert eight.required_roles == ("technical", "finance")
    assert eight.can_submit is True

    ten = _quote(Decimal("0.10"), Decimal("360000.00"))
    assert pricing.format_money(ten.net_total) == "306000.00"
    assert pricing.format_money(ten.tax_total) == "39780.00"
    assert pricing.format_money(ten.gross_total) == "345780.00"
    assert ten.over_budget_by == Decimal("0.00")
    assert ten.can_submit is True
    assert ten.blockers == ()
    assert ten.required_roles == ("technical", "finance")

    over, can_submit, blockers = approval.over_budget(Decimal("100.01"), Decimal("100.00"))
    assert over == Decimal("0.01")
    assert can_submit is False
    assert blockers == [
        {
            "code": "over_budget",
            "message": "超出预算 0.01 元，禁止送审。",
            "over_budget_by": "0.01",
        }
    ]
    ok_over, ok_submit, ok_blockers = approval.over_budget(Decimal("100.00"), Decimal("100.00"))
    assert ok_over == Decimal("0.00")
    assert ok_submit is True
    assert ok_blockers == []


@pytest.mark.parametrize(
    "discount",
    [Decimal("0.1001"), Decimal("0.100001"), Decimal("0.11"), Decimal("-0.01")],
)
def test_discount_out_of_range_is_rejected(discount: Decimal) -> None:
    with pytest.raises(ValueError):
        pricing.price_line(1, Decimal("100.00"), discount, Decimal("0.13"))
    with pytest.raises(ValueError):
        _quote(discount, Decimal("360000.00"))
    with pytest.raises(ValueError):
        approval.required_roles(discount)


@pytest.mark.parametrize(
    "tax_rate", [Decimal("-0.01"), Decimal("1.000001"), Decimal("1.01"), Decimal("2")]
)
def test_tax_rate_out_of_range_is_rejected(tax_rate: Decimal) -> None:
    with pytest.raises(ValueError):
        pricing.price_line(1, Decimal("100.00"), Decimal("0.05"), tax_rate)
    with pytest.raises(ValueError):
        pricing.price_lines(
            _line_inputs(),
            discount_rate=Decimal("0.08"),
            tax_rate=tax_rate,
            budget_incl_tax=Decimal("360000.00"),
        )


@pytest.mark.parametrize("qty", [0, -1, 1.0, True, "1"])
def test_price_line_rejects_illegal_quantity(qty: object) -> None:
    with pytest.raises(ValueError):
        pricing.price_line(cast(int, qty), Decimal("100.00"), Decimal("0.05"), Decimal("0.13"))


def test_price_line_rejects_negative_unit_price_and_bad_budget() -> None:
    with pytest.raises(ValueError):
        pricing.price_line(1, Decimal("-0.01"), Decimal("0.05"), Decimal("0.13"))
    with pytest.raises(ValueError):
        pricing.price_lines(
            [],
            discount_rate=Decimal("0.08"),
            tax_rate=Decimal("0.13"),
            budget_incl_tax=Decimal("360000.00"),
        )
    with pytest.raises(ValueError):
        pricing.price_lines(
            _line_inputs(),
            discount_rate=Decimal("0.08"),
            tax_rate=Decimal("0.13"),
            budget_incl_tax=Decimal("-0.01"),
        )


def test_domain_package_is_pure_python_without_framework_imports() -> None:
    files = sorted(DOMAIN_DIR.glob("*.py"))
    assert {path.name for path in files} >= {
        "__init__.py",
        "approval.py",
        "content_hash.py",
        "pricing.py",
        "reference_data.py",
        "states.py",
    }
    imported: set[str] = set()
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                imported.add(node.module.split(".")[0])
    assert imported.isdisjoint(FORBIDDEN_IMPORTS), sorted(imported & FORBIDDEN_IMPORTS)
    assert imported <= ALLOWED_TOP_LEVEL, sorted(imported - ALLOWED_TOP_LEVEL)

    pricing_source = (DOMAIN_DIR / "pricing.py").read_text(encoding="utf-8")
    assert "0.05" not in pricing_source
    assert "0.10" not in pricing_source
    assert "finance" not in pricing_source

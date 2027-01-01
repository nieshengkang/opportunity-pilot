"""Offline T12 domain checks: comparison, role cropping, M3 formatting and purity."""

import ast
import json
import re
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from pilot.domain import approval, comparison, pricing, states

ROOT = Path(__file__).resolve().parents[2]
DOMAIN_DIR = ROOT / "src" / "pilot" / "domain"
FORBIDDEN_DOMAIN_IMPORTS = {"fastapi", "pydantic", "sqlalchemy", "psycopg", "starlette"}

TOP_LEVEL_KEYS = {
    "quote_id",
    "opportunity_id",
    "from_revision",
    "to_revision",
    "old_status",
    "new_status",
    "approval_invalidated",
    "currency",
    "discount_rate",
    "required_roles",
    "totals",
    "lines",
    "added_lines",
    "removed_lines",
    "requirement_rev",
    "proposal_rev",
    "evidence_changed",
}
TOTAL_KEYS = {
    "budget_incl_tax",
    "subtotal_excl_tax",
    "net_total",
    "tax_total",
    "gross_total",
    "over_budget_by",
    "can_submit",
}
LINE_KEYS = {
    "line_no",
    "sku",
    "name",
    "change",
    "qty",
    "unit_price_excl_tax",
    "line_subtotal_excl_tax",
    "net",
    "tax",
    "gross",
}
FLAT_LINE_KEYS = {
    "line_no",
    "sku",
    "name",
    "qty",
    "unit_price_excl_tax",
    "line_subtotal_excl_tax",
    "net",
    "tax",
    "gross",
}
MONEY_FIELDS = (
    "unit_price_excl_tax",
    "line_subtotal_excl_tax",
    "net",
    "tax",
    "gross",
)

CITATIONS = [
    {"document_id": "D1@2", "release_id": "K1", "page": 4, "paragraph": 2},
    {"document_id": "D2@1", "release_id": "K1", "page": 2, "paragraph": 3},
]


def _row(
    *,
    rev: int,
    discount: str,
    subtotal: str,
    net: str,
    tax: str,
    gross: str,
    over_budget: str = "0.00",
    can_submit: bool = True,
    required_roles: Sequence[str] = ("technical", "finance"),
    budget: str = "360000.00",
    requirement_rev: int = 1,
    proposal_rev: int = 1,
    release_id: str = "K1",
) -> dict[str, Any]:
    return {
        "rev": rev,
        "currency": "CNY",
        "budget_incl_tax": budget,
        "discount_rate": discount,
        "required_roles": list(required_roles),
        "subtotal_excl_tax": subtotal,
        "net_total": net,
        "tax_total": tax,
        "gross_total": gross,
        "over_budget_by": over_budget,
        "can_submit": can_submit,
        "requirement_rev": requirement_rev,
        "proposal_rev": proposal_rev,
        "release_id": release_id,
    }


def _line(
    line_no: int,
    sku: str,
    name: str,
    qty: int,
    unit_price: str,
    subtotal: str,
    net: str,
    tax: str,
    gross: str,
) -> dict[str, Any]:
    return {
        "line_no": line_no,
        "sku": sku,
        "name": name,
        "qty": qty,
        "unit_price_excl_tax": unit_price,
        "line_subtotal_excl_tax": subtotal,
        "net": net,
        "tax": tax,
        "gross": gross,
    }


LINES_8 = [
    _line(
        1, "READER", "门禁读头", 240, "800.00", "192000.00", "176640.00", "22963.20", "199603.20"
    ),
    _line(2, "CTRL", "控制器", 12, "4600.00", "55200.00", "50784.00", "6601.92", "57385.92"),
    _line(
        3, "PLATFORM", "统一管理平台", 1, "68000.00", "68000.00", "62560.00", "8132.80", "70692.80"
    ),
    _line(4, "INSTALL", "安装调试", 1, "24800.00", "24800.00", "22816.00", "2966.08", "25782.08"),
]

LINES_10 = [
    _line(
        1, "READER", "门禁读头", 240, "800.00", "192000.00", "172800.00", "22464.00", "195264.00"
    ),
    _line(2, "CTRL", "控制器", 12, "4600.00", "55200.00", "49680.00", "6458.40", "56138.40"),
    _line(
        3, "PLATFORM", "统一管理平台", 1, "68000.00", "68000.00", "61200.00", "7956.00", "69156.00"
    ),
    _line(4, "INSTALL", "安装调试", 1, "24800.00", "24800.00", "22320.00", "2901.60", "25221.60"),
]

ROW_8 = _row(
    rev=1,
    discount="0.080000",
    subtotal="340000.00",
    net="312800.00",
    tax="40664.00",
    gross="353464.00",
)
ROW_10 = _row(
    rev=2,
    discount="0.100000",
    subtotal="340000.00",
    net="306000.00",
    tax="39780.00",
    gross="345780.00",
)


def _full_comparison() -> dict[str, Any]:
    return comparison.build_comparison(
        quote_id="Q-test",
        opportunity_id="OP-001",
        from_row=ROW_8,
        to_row=ROW_10,
        from_lines=LINES_8,
        to_lines=LINES_10,
        from_citations=CITATIONS,
        to_citations=CITATIONS,
        old_status="DRAFT",
        new_status="DRAFT",
        approval_invalidated=False,
    )


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Decimal("-0.001"), "0.00"),
        (Decimal("-0.004"), "0.00"),
        (Decimal("-0.005"), "-0.01"),
        (Decimal("-0.00"), "0.00"),
        (Decimal("0"), "0.00"),
        (Decimal("0.004"), "0.00"),
        (Decimal("0.005"), "0.01"),
        (Decimal("-1.005"), "-1.01"),
        (Decimal("1.005"), "1.01"),
        (Decimal("-1234.56"), "-1234.56"),
    ],
)
def test_format_money_rounds_before_the_negative_zero_guard(value: Decimal, expected: str) -> None:
    assert pricing.format_money(value) == expected
    assert pricing.format_money(str(value)) == expected
    if expected == "0.00":
        assert not pricing.format_money(value).startswith("-")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Decimal("-0.0000004"), "0.000000"),
        (Decimal("-0.0000005"), "-0.000001"),
        (Decimal("-0.0000001"), "0.000000"),
        (Decimal("0.0000004"), "0.000000"),
        (Decimal("0.0000005"), "0.000001"),
        (Decimal("-0.000000"), "0.000000"),
        (Decimal("-0.000001"), "-0.000001"),
        (Decimal("0.080000"), "0.080000"),
        (Decimal("0.100000"), "0.100000"),
    ],
)
def test_format_rate_never_emits_negative_zero(value: Decimal, expected: str) -> None:
    assert pricing.format_rate(value) == expected
    assert pricing.format_rate(str(value)) == expected
    if expected == "0.000000":
        assert not pricing.format_rate(value).startswith("-")


def test_format_money_and_rate_have_no_negative_zero_for_tiny_negatives() -> None:
    for cents in ("0.0001", "0.001", "0.004", "0.004999"):
        rendered = pricing.format_money(Decimal(f"-{cents}"))
        assert rendered == "0.00"
        assert not rendered.startswith("-")
    for micros in ("0.000000001", "0.0000001", "0.0000004999"):
        rendered = pricing.format_rate(Decimal(f"-{micros}"))
        assert rendered == "0.000000"
        assert not rendered.startswith("-")


def test_build_comparison_eight_to_ten_percent_is_cent_exact() -> None:
    result = _full_comparison()
    assert set(result) == TOP_LEVEL_KEYS
    assert set(result["totals"]) == TOTAL_KEYS
    assert result["quote_id"] == "Q-test"
    assert result["opportunity_id"] == "OP-001"
    assert result["from_revision"] == 1
    assert result["to_revision"] == 2
    assert result["old_status"] == "DRAFT"
    assert result["new_status"] == "DRAFT"
    assert result["approval_invalidated"] is False
    assert result["currency"] == "CNY"
    assert result["discount_rate"] == {
        "from": "0.080000",
        "to": "0.100000",
        "delta": "0.020000",
    }
    assert result["required_roles"] == {
        "from": ["technical", "finance"],
        "to": ["technical", "finance"],
    }
    totals = result["totals"]
    assert totals["budget_incl_tax"] == "360000.00"
    assert totals["subtotal_excl_tax"] == {
        "from": "340000.00",
        "to": "340000.00",
        "delta": "0.00",
    }
    assert totals["net_total"] == {
        "from": "312800.00",
        "to": "306000.00",
        "delta": "-6800.00",
    }
    assert totals["tax_total"] == {
        "from": "40664.00",
        "to": "39780.00",
        "delta": "-884.00",
    }
    assert totals["gross_total"] == {
        "from": "353464.00",
        "to": "345780.00",
        "delta": "-7684.00",
    }
    assert totals["over_budget_by"] == {
        "from": "0.00",
        "to": "0.00",
        "delta": "0.00",
    }
    assert totals["can_submit"] == {"from": True, "to": True}
    assert result["requirement_rev"] == {"from": 1, "to": 1}
    assert result["proposal_rev"] == {"from": 1, "to": 1}
    assert result["evidence_changed"] is False
    assert result["added_lines"] == []
    assert result["removed_lines"] == []

    assert len(result["lines"]) == 4
    by_sku = {line["sku"]: line for line in result["lines"]}
    assert [line["line_no"] for line in result["lines"]] == [1, 2, 3, 4]
    for line in result["lines"]:
        assert set(line) == LINE_KEYS
        assert line["change"] == "changed"
        assert line["qty"] == {"from": line["qty"]["to"], "to": line["qty"]["to"], "delta": 0}
        assert line["unit_price_excl_tax"]["delta"] == "0.00"
        assert line["line_subtotal_excl_tax"]["delta"] == "0.00"
    assert by_sku["READER"]["net"] == {
        "from": "176640.00",
        "to": "172800.00",
        "delta": "-3840.00",
    }
    assert by_sku["READER"]["tax"] == {
        "from": "22963.20",
        "to": "22464.00",
        "delta": "-499.20",
    }
    assert by_sku["READER"]["gross"] == {
        "from": "199603.20",
        "to": "195264.00",
        "delta": "-4339.20",
    }
    assert by_sku["CTRL"]["net"]["delta"] == "-1104.00"
    assert by_sku["CTRL"]["tax"]["delta"] == "-143.52"
    assert by_sku["PLATFORM"]["gross"]["delta"] == "-1536.80"
    assert by_sku["INSTALL"]["gross"]["delta"] == "-560.48"


def _mixed_from_lines() -> list[dict[str, Any]]:
    return [
        LINES_8[0],
        LINES_8[1],
        LINES_8[2],
    ]


def _mixed_to_lines() -> list[dict[str, Any]]:
    return [
        LINES_10[0],
        LINES_8[1],
        LINES_10[3],
    ]


def _mixed_rows() -> tuple[dict[str, Any], dict[str, Any]]:
    from_row = _row(
        rev=1,
        discount="0.080000",
        subtotal="315200.00",
        net="289984.00",
        tax="37697.92",
        gross="327681.92",
    )
    to_row = _row(
        rev=2,
        discount="0.100000",
        subtotal="272000.00",
        net="245904.00",
        tax="31967.52",
        gross="277871.52",
    )
    return from_row, to_row


def test_build_comparison_covers_changed_unchanged_added_and_removed_lines() -> None:
    from_row, to_row = _mixed_rows()
    result = comparison.build_comparison(
        quote_id="Q-mixed",
        opportunity_id="OP-001",
        from_row=from_row,
        to_row=to_row,
        from_lines=_mixed_from_lines(),
        to_lines=_mixed_to_lines(),
        from_citations=CITATIONS,
        to_citations=CITATIONS,
        old_status="SUPERSEDED",
        new_status="DRAFT",
        approval_invalidated=True,
    )
    assert [line["line_no"] for line in result["lines"]] == [1, 2, 4, 3]
    assert [line["sku"] for line in result["lines"]] == ["READER", "CTRL", "INSTALL", "PLATFORM"]
    assert [line["change"] for line in result["lines"]] == [
        "changed",
        "unchanged",
        "added",
        "removed",
    ]
    assert result["approval_invalidated"] is True
    assert result["old_status"] == "SUPERSEDED"
    assert result["new_status"] == "DRAFT"

    reader, ctrl, install, platform = result["lines"]
    assert reader["change"] == "changed"
    assert reader["net"]["delta"] == "-3840.00"
    assert ctrl["change"] == "unchanged"
    assert ctrl["net"] == {"from": "50784.00", "to": "50784.00", "delta": "0.00"}
    assert ctrl["qty"] == {"from": 12, "to": 12, "delta": 0}
    assert platform["change"] == "removed"
    assert platform["line_no"] == 3
    assert platform["name"] == "统一管理平台"
    assert platform["qty"] == {"from": 1, "to": None, "delta": None}
    for field_name in MONEY_FIELDS:
        assert platform[field_name] == {
            "from": platform[field_name]["from"],
            "to": None,
            "delta": None,
        }
    assert install["change"] == "added"
    assert install["line_no"] == 4
    assert install["name"] == "安装调试"
    assert install["qty"] == {"from": None, "to": 1, "delta": None}
    for field_name in MONEY_FIELDS:
        assert install[field_name] == {
            "from": None,
            "to": install[field_name]["to"],
            "delta": None,
        }

    assert result["added_lines"] == [
        {
            "line_no": 4,
            "sku": "INSTALL",
            "name": "安装调试",
            "qty": 1,
            "unit_price_excl_tax": "24800.00",
            "line_subtotal_excl_tax": "24800.00",
            "net": "22320.00",
            "tax": "2901.60",
            "gross": "25221.60",
        }
    ]
    assert result["removed_lines"] == [
        {
            "line_no": 3,
            "sku": "PLATFORM",
            "name": "统一管理平台",
            "qty": 1,
            "unit_price_excl_tax": "68000.00",
            "line_subtotal_excl_tax": "68000.00",
            "net": "62560.00",
            "tax": "8132.80",
            "gross": "70692.80",
        }
    ]
    assert set(result["added_lines"][0]) == FLAT_LINE_KEYS
    assert set(result["removed_lines"][0]) == FLAT_LINE_KEYS
    assert result["totals"]["net_total"]["delta"] == "-44080.00"
    assert result["totals"]["tax_total"]["delta"] == "-5730.40"
    assert result["totals"]["gross_total"]["delta"] == "-49810.40"


def test_build_comparison_evidence_changed_flips_on_citation_or_release_change() -> None:
    from_row, to_row = _mixed_rows()
    kwargs: dict[str, Any] = {
        "quote_id": "Q-evidence",
        "opportunity_id": "OP-001",
        "from_row": from_row,
        "to_row": to_row,
        "from_lines": _mixed_from_lines(),
        "to_lines": _mixed_to_lines(),
        "old_status": "DRAFT",
        "new_status": "DRAFT",
        "approval_invalidated": False,
    }
    same_order = comparison.build_comparison(
        **kwargs,
        from_citations=CITATIONS,
        to_citations=list(reversed(CITATIONS)),
    )
    assert same_order["evidence_changed"] is False

    removed_one = comparison.build_comparison(
        **kwargs,
        from_citations=CITATIONS,
        to_citations=[CITATIONS[0]],
    )
    assert removed_one["evidence_changed"] is True

    changed_page = comparison.build_comparison(
        **kwargs,
        from_citations=CITATIONS,
        to_citations=[CITATIONS[0], {**CITATIONS[1], "page": 3}],
    )
    assert changed_page["evidence_changed"] is True

    changed_release = comparison.build_comparison(
        **{**kwargs, "to_row": {**to_row, "release_id": "K2"}},
        from_citations=CITATIONS,
        to_citations=CITATIONS,
    )
    assert changed_release["evidence_changed"] is True


def test_comparison_money_deltas_use_m3_signed_zero_formatting() -> None:
    tiny = comparison.build_comparison(
        quote_id="Q-tiny",
        opportunity_id="OP-001",
        from_row=_row(
            rev=1,
            discount="0.08",
            subtotal="100.000",
            net="100.000",
            tax="0.000",
            gross="100.000",
        ),
        to_row=_row(
            rev=2,
            discount="0.08",
            subtotal="99.999",
            net="99.999",
            tax="0.000",
            gross="99.999",
        ),
        from_lines=[
            _line(1, "READER", "门禁读头", 1, "100.000", "100.000", "100.000", "0.000", "100.000")
        ],
        to_lines=[
            _line(1, "READER", "门禁读头", 1, "100.000", "100.000", "99.999", "0.000", "99.999")
        ],
        from_citations=CITATIONS,
        to_citations=CITATIONS,
        old_status="DRAFT",
        new_status="DRAFT",
        approval_invalidated=False,
    )
    assert tiny["totals"]["net_total"] == {"from": "100.00", "to": "100.00", "delta": "0.00"}
    assert tiny["totals"]["gross_total"]["delta"] == "0.00"
    assert tiny["lines"][0]["net"]["delta"] == "0.00"
    dumped = json.dumps(tiny, ensure_ascii=False)
    assert '"-0.00"' not in dumped
    assert '"-0.000000"' not in dumped


def test_crop_comparison_sales_finance_keep_money_and_technical_nulls_every_price() -> None:
    full = _full_comparison()
    equal_view = comparison.crop_comparison(full, "sales")
    assert equal_view == full
    assert equal_view is not full
    finance_view = comparison.crop_comparison(full, "finance")
    assert finance_view == full
    assert finance_view is not full
    equal_view["totals"]["gross_total"]["from"] = "0.00"
    assert full["totals"]["gross_total"]["from"] == "353464.00"

    technical = comparison.crop_comparison(full, "technical")
    assert full["discount_rate"]["from"] == "0.080000"
    assert technical["discount_rate"] is None
    totals = technical["totals"]
    assert totals["budget_incl_tax"] is None
    for key in (
        "subtotal_excl_tax",
        "net_total",
        "tax_total",
        "gross_total",
        "over_budget_by",
    ):
        assert totals[key] is None
    assert totals["can_submit"] == {"from": True, "to": True}
    assert technical["quote_id"] == full["quote_id"]
    assert technical["opportunity_id"] == full["opportunity_id"]
    assert technical["from_revision"] == 1
    assert technical["to_revision"] == 2
    assert technical["old_status"] == "DRAFT"
    assert technical["new_status"] == "DRAFT"
    assert technical["approval_invalidated"] is False
    assert technical["currency"] == "CNY"
    assert technical["required_roles"] == full["required_roles"]
    assert technical["requirement_rev"] == full["requirement_rev"]
    assert technical["proposal_rev"] == full["proposal_rev"]
    assert technical["evidence_changed"] is False
    assert technical["added_lines"] == []
    assert technical["removed_lines"] == []
    for technical_line, full_line in zip(technical["lines"], full["lines"], strict=True):
        assert technical_line["line_no"] == full_line["line_no"]
        assert technical_line["sku"] == full_line["sku"]
        assert technical_line["name"] == full_line["name"]
        assert technical_line["change"] == full_line["change"]
        assert technical_line["qty"] == full_line["qty"]
        for field_name in MONEY_FIELDS:
            assert technical_line[field_name] is None
    dumped = json.dumps(technical, ensure_ascii=False)
    assert re.search(r"\d+\.\d+", dumped) is None
    for forbidden in (
        "353464",
        "345780",
        "312800",
        "306000",
        "340000",
        "360000",
        "0.080000",
        "0.100000",
    ):
        assert forbidden not in dumped


def test_crop_comparison_technical_also_nulls_added_and_removed_line_money() -> None:
    from_row, to_row = _mixed_rows()
    full = comparison.build_comparison(
        quote_id="Q-mixed",
        opportunity_id="OP-001",
        from_row=from_row,
        to_row=to_row,
        from_lines=_mixed_from_lines(),
        to_lines=_mixed_to_lines(),
        from_citations=CITATIONS,
        to_citations=CITATIONS,
        old_status="SUPERSEDED",
        new_status="DRAFT",
        approval_invalidated=True,
    )
    technical = comparison.crop_comparison(full, "technical")
    assert technical["approval_invalidated"] is True
    for collection in ("added_lines", "removed_lines"):
        assert len(technical[collection]) == 1
        flat = technical[collection][0]
        assert flat["line_no"] in {3, 4}
        assert flat["sku"] in {"PLATFORM", "INSTALL"}
        assert flat["name"]
        assert flat["qty"] == 1
        for field_name in MONEY_FIELDS:
            assert flat[field_name] is None
    added = technical["added_lines"][0]
    removed = technical["removed_lines"][0]
    assert added["sku"] == "INSTALL"
    assert removed["sku"] == "PLATFORM"
    dumped = json.dumps(technical, ensure_ascii=False)
    assert re.search(r"\d+\.\d+", dumped) is None
    assert comparison.crop_comparison(full, "finance")["added_lines"][0]["gross"] == "25221.60"


@pytest.mark.parametrize("role", ["manager", "", "SALES", "admin"])
def test_crop_comparison_rejects_unknown_roles(role: str) -> None:
    with pytest.raises(ValueError):
        comparison.crop_comparison(_full_comparison(), role)


def test_submission_block_code_matrix() -> None:
    assert approval.submission_block_code(True, []) is None
    assert approval.submission_block_code(True, ()) is None
    assert approval.submission_block_code(False, []) == "quote_blocked"
    assert approval.submission_block_code(False, ()) == "quote_blocked"
    assert approval.submission_block_code(True, [{"code": "over_budget"}]) == "quote_blocked"
    assert (
        approval.submission_block_code(
            False,
            [{"code": "over_budget", "message": "超出预算", "over_budget_by": "4990.00"}],
        )
        == "quote_blocked"
    )


def test_quote_revision_error_matrix_covers_all_statuses() -> None:
    expected = {
        states.QuoteStatus.DRAFT.value: None,
        states.QuoteStatus.IN_REVIEW.value: None,
        states.QuoteStatus.APPROVED.value: None,
        states.QuoteStatus.REJECTED.value: None,
        states.QuoteStatus.EXPIRED.value: None,
        states.QuoteStatus.DELIVERED.value: "state_conflict",
        states.QuoteStatus.CANCELLED.value: "state_conflict",
        states.QuoteStatus.SUPERSEDED.value: "version_superseded",
    }
    all_values = {status.value for status in states.QuoteStatus}
    assert set(expected) == all_values
    for status in all_values:
        assert states.quote_revision_error(status) == expected[status]
    assert states.quote_revision_error("UNKNOWN") == "state_conflict"
    assert states.REVISABLE_ACTIVE_STATUSES == {"DRAFT", "IN_REVIEW", "APPROVED"}
    assert states.REVISABLE_TERMINAL_STATUSES == {"REJECTED", "EXPIRED"}
    assert states.EXPIRABLE_QUOTE_STATUSES == {
        "DRAFT",
        "IN_REVIEW",
        "APPROVED",
        "DELIVERED",
    }


def test_quote_submission_error_matrix_covers_latest_and_old_rows() -> None:
    expected_latest = {
        states.QuoteStatus.DRAFT.value: None,
        states.QuoteStatus.SUPERSEDED.value: "version_superseded",
        states.QuoteStatus.REJECTED.value: "quote_rejected",
        states.QuoteStatus.EXPIRED.value: "quote_expired",
        states.QuoteStatus.IN_REVIEW.value: "state_conflict",
        states.QuoteStatus.APPROVED.value: "state_conflict",
        states.QuoteStatus.DELIVERED.value: "state_conflict",
        states.QuoteStatus.CANCELLED.value: "state_conflict",
    }
    all_values = {status.value for status in states.QuoteStatus}
    assert set(expected_latest) == all_values
    for status in all_values:
        assert states.quote_submission_error(status, is_latest=True) == expected_latest[status]
        assert states.quote_submission_error(status, is_latest=False) == "version_superseded"
    assert states.quote_submission_error("UNKNOWN", is_latest=True) == "state_conflict"


def test_approval_invalidated_and_expirable_status_sets() -> None:
    expected = {
        states.QuoteStatus.DRAFT.value: False,
        states.QuoteStatus.IN_REVIEW.value: True,
        states.QuoteStatus.APPROVED.value: True,
        states.QuoteStatus.DELIVERED.value: False,
        states.QuoteStatus.REJECTED.value: False,
        states.QuoteStatus.EXPIRED.value: False,
        states.QuoteStatus.SUPERSEDED.value: False,
        states.QuoteStatus.CANCELLED.value: False,
    }
    assert set(expected) == {status.value for status in states.QuoteStatus}
    for status, invalidated in expected.items():
        assert states.approval_invalidated_status(status) is invalidated
    assert states.EXPIRABLE_QUOTE_STATUSES.isdisjoint({"REJECTED", "SUPERSEDED", "CANCELLED"})


def test_domain_package_never_imports_api_or_database_frameworks() -> None:
    files = sorted(DOMAIN_DIR.glob("*.py"))
    assert {path.name for path in files} >= {
        "__init__.py",
        "approval.py",
        "comparison.py",
        "content_hash.py",
        "pricing.py",
        "reference_data.py",
        "states.py",
    }
    imported: dict[str, set[str]] = {}
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        names: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names.add(node.module.split(".")[0])
        assert names.isdisjoint(FORBIDDEN_DOMAIN_IMPORTS), (
            f"{path.name}: {sorted(names & FORBIDDEN_DOMAIN_IMPORTS)}"
        )
        imported[path.name] = names
    assert imported["comparison.py"] <= {"collections", "decimal", "typing", "pilot"}

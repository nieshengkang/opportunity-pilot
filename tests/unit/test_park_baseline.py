"""Offline arithmetic and cross-references for the synthetic OP-001 acceptance set."""

import json
from decimal import ROUND_HALF_UP, Decimal
from itertools import pairwise
from pathlib import Path

import pytest

PARK = json.loads((Path(__file__).parents[2] / "fixtures/park.json").read_text(encoding="utf-8"))
REQUEST = PARK["opportunity"]
BOOK = PARK["price_list"]
CASES = {case["id"]: case for case in PARK["cases"]}
ACTORS = {actor["id"]: actor for actor in PARK["actors"]}
KNOWLEDGE = PARK["knowledge"]
K1 = KNOWLEDGE["releases"]["K1"]


def _cents(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _controllers(distribution: list[int]) -> list[int]:
    capacity = K1["readers_per_controller"]
    assert capacity == 20
    return [(count + capacity - 1) // capacity for count in distribution]


def test_baseline_references_and_isolation_case() -> None:
    assert len(PARK["cases"]) == len(CASES) == 10
    assert set(CASES) == {f"C{i:02d}" for i in range(1, 11)}
    assert REQUEST["release_id"] == "K1"
    assert REQUEST["tenant_id"] == BOOK["tenant_id"] == KNOWLEDGE["tenant_id"]
    assert len(ACTORS) == len(PARK["actors"]) == 6
    assert {a["role"] for a in ACTORS.values() if a["tenant_id"] == REQUEST["tenant_id"]} == {
        "sales",
        "technical",
        "finance",
        "product_manager",
        "knowledge_admin",
    }
    other = CASES["C07"]["input"]
    assert other["opportunity_id"] == REQUEST["opportunity_id"]
    assert ACTORS[other["actor"]]["tenant_id"] != REQUEST["tenant_id"]
    assert CASES["C07"]["expected"] == {"access_granted": False, "returned_record_count": 0}


def test_capacity_is_rounded_per_site_and_missing_is_unknown() -> None:
    assert _controllers([20, 21]) == [1, 2]
    examples = PARK["capacity_examples"]["examples"]
    assert len(examples) == 2
    for row, total in zip(examples, (12, 13), strict=True):
        sites = row.get("site_readers") or [row["readers_per_site"]] * row["sites"]
        assert len(sites) == row["sites"] == REQUEST["sites"]
        assert sum(sites) == REQUEST["readers_total"] == 240
        counts = _controllers(sites)
        assert counts == row["controllers_by_site"]
        assert sum(counts) == row["expected_controllers"] == total
    missing = CASES["C03"]["input"]
    assert missing["site_readers"] is None and missing["readers_per_site"] is None
    assert missing["readers_total"] == 240
    assert CASES["C03"]["expected"] == {
        "ask_for": ["site_readers"],
        "quote_count": 0,
        "approval_task_count": 0,
    }


@pytest.mark.parametrize(
    ("case_id", "discount", "net", "tax", "gross"),
    [
        ("C01", "0.08", "312800.00", "40664.00", "353464.00"),
        ("C02", "0.05", "323000.00", "41990.00", "364990.00"),
        ("C06", "0.10", "306000.00", "39780.00", "345780.00"),
    ],
)
def test_independent_line_totals(
    case_id: str, discount: str, net: str, tax: str, gross: str
) -> None:
    assert BOOK["id"] == "PL-01" and BOOK["tax_rate"] == "0.13"
    assert BOOK["currency"] == REQUEST["currency"] == "CNY"
    assert BOOK["quantum"] == "0.01" and BOOK["rounding"] == ROUND_HALF_UP
    case = CASES[case_id]
    source = case["input"]
    rate = source.get("new_discount_rate", source.get("discount_rate", REQUEST["discount_rate"]))
    assert rate == discount
    sites = [REQUEST["readers_per_site"]] * REQUEST["sites"]
    counts = {
        "READER": sum(sites),
        "CTRL": sum(_controllers(sites)),
        "PLATFORM": 1,
        "INSTALL": 1,
    }
    assert {item["sku"] for item in BOOK["items"]} == set(counts)
    subtotal = total_net = total_tax = Decimal(0)
    lines = []
    for item in BOOK["items"]:
        sku = item["sku"]
        raw = Decimal(item["unit_price_excl_tax"]) * counts[sku]
        line_net = _cents(raw * (1 - Decimal(discount)))
        line_tax = _cents(line_net * Decimal(BOOK["tax_rate"]))
        subtotal += raw
        total_net += line_net
        total_tax += line_tax
        lines.append(
            {
                "sku": sku,
                "qty": counts[sku],
                "net": str(line_net),
                "tax": str(line_tax),
                "gross": str(line_net + line_tax),
            }
        )
    expected = case["expected"]
    assert subtotal == Decimal("340000.00")
    assert (str(total_net), str(total_tax)) == (net, tax)
    assert str(total_net + total_tax) == gross == expected["gross"]
    budget = Decimal(REQUEST["budget_incl_tax"])
    assert budget == Decimal("360000.00")
    if case_id == "C01":
        assert lines == expected["lines"]
        assert str(subtotal) == expected["subtotal_excl_tax"]
        assert (net, tax) == (expected["net"], expected["tax"])
    else:
        assert expected["can_submit"] is (Decimal(gross) <= budget)
    if case_id == "C02":
        assert str(Decimal(gross) - budget) == expected["over_budget_by"] == "4990.00"
        assert expected["approval_task_count"] == 0


def test_approval_roles_and_separate_delivery_request() -> None:
    policy = PARK["approval_policy"]
    assert policy["required_roles"] == ["technical"]
    assert policy["finance_if_discount_above"] == "0.05"
    assert policy["block_if_discount_above"] == "0.10"
    assert policy["block_if_over_budget"] and policy["require_all_approvals"]
    assert policy["allow_self_approval"] is False
    first = CASES["C01"]
    sales = first["input"]["submitter"]
    assert sales == REQUEST["owner_id"] and ACTORS[sales]["role"] == "sales"
    approvers = first["input"]["approve_by"]
    assert sales not in approvers
    assert all(ACTORS[a]["tenant_id"] == REQUEST["tenant_id"] for a in approvers)
    roles = [ACTORS[a]["role"] for a in approvers]
    assert roles == first["expected"]["required_roles"] == ["technical", "finance"]
    for case in (first, CASES["C05"]):
        assert case["input"]["delivery_request"] == {
            "actor": sales,
            "when": "after_all_approvals",
            "count": 1,
        }
        assert case["expected"]["delivery_count_before_request"] == 0
        assert case["expected"]["delivery_count"] == 1


def test_rejection_duplicate_and_superseded_events() -> None:
    rejected = CASES["C04"]
    assert rejected["input"]["reject_by"] not in rejected["input"]["approve_by"]
    assert ACTORS[rejected["input"]["reject_by"]]["role"] == "finance"
    assert rejected["input"]["reason"].strip()
    assert (
        rejected["expected"]["rejected"] and rejected["expected"]["resubmit_requires_new_revision"]
    )
    assert rejected["expected"]["delivery_count"] == 0
    repeated = CASES["C05"]
    events = repeated["input"]["events"]
    unique = {event["id"]: event for event in events}
    assert all(unique[event["id"]] == event for event in events)
    assert len(unique) == repeated["expected"]["unique_decision_count"] == 2
    assert len(events) - len(unique) == repeated["expected"]["duplicate_count"] == 1
    latest = CASES["C06"]
    old = latest["input"]["late_event"]["revision"]
    assert old == latest["input"]["revision"] < latest["expected"]["revision"]
    assert latest["expected"]["late_event_applied"] is False
    assert latest["expected"]["pending_roles"] == CASES["C01"]["expected"]["required_roles"]
    assert latest["expected"]["delivery_count"] == 0


def test_inference_path_and_withdrawn_edge() -> None:
    before, after = CASES["C08"], CASES["C09"]
    head, relation, tail = before["input"]["query"]
    assert before["input"]["query"] == after["input"]["query"]
    assert relation in KNOWLEDGE["transitive_predicates"]
    path = before["expected"]["path"]
    assert path[0] == head and path[-1] == tail
    edges = K1["edges"]
    assert before["expected"]["relation"] == "inferred"
    assert before["input"]["query"] not in edges
    assert [[a, relation, b] for a, b in pairwise(path)] == edges
    k2 = KNOWLEDGE["releases"][after["input"]["release_id"]]
    assert k2["base"] == after["input"]["previous_release_id"] == before["input"]["release_id"]
    assert k2["remove_edges"] == [[path[-2], relation, tail]]
    assert after["expected"]["relation"] == "unknown"
    assert after["expected"]["reuse_previous_inference"] is False


def test_citation_points_to_active_document_and_excludes_old_revision() -> None:
    expected = CASES["C10"]["expected"]
    citation = expected["citation"]
    documents = {d["id"]: d for d in KNOWLEDGE["documents"]}
    assert citation["id"] in K1["active_documents"]
    assert documents[citation["id"]].items() >= citation.items()
    assert expected["readers_per_controller"] == K1["readers_per_controller"]
    assert "20 台" in documents[citation["id"]]["text"]
    assert expected["excluded_documents"] == ["D1@1"]
    for obsolete in expected["excluded_documents"]:
        assert obsolete in documents and obsolete not in K1["active_documents"]

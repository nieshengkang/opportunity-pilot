"""Offline T11 reference-data checks against fixtures/park.json."""

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import pilot.domain.approval as approval
import pilot.domain.content_hash as content_hash
import pilot.domain.pricing as pricing
import pilot.domain.reference_data as reference_data

ROOT = Path(__file__).resolve().parents[2]
PARK: dict[str, Any] = json.loads((ROOT / "fixtures" / "park.json").read_text(encoding="utf-8"))
PRICE_LIST: dict[str, Any] = PARK["price_list"]
KNOWLEDGE: dict[str, Any] = PARK["knowledge"]
DOCUMENTS: dict[str, dict[str, Any]] = {
    str(document["id"]): document for document in KNOWLEDGE["documents"]
}
K1: dict[str, Any] = KNOWLEDGE["releases"]["K1"]
CAPACITY: dict[str, Any] = PARK["capacity_examples"]
POLICY: dict[str, Any] = PARK["approval_policy"]

UNITS = {"READER": "个", "CTRL": "台", "PLATFORM": "套", "INSTALL": "项"}
CAPACITIES: dict[str, int | None] = {
    "READER": None,
    "CTRL": 20,
    "PLATFORM": None,
    "INSTALL": None,
}


def test_catalog_matches_park_price_list_and_versions() -> None:
    assert reference_data.RELEASE_ID == PARK["opportunity"]["release_id"] == "K1"
    assert reference_data.PRICE_BOOK_ID == PRICE_LIST["id"] == "PL-01"
    assert reference_data.PRICE_VERSION == reference_data.PRICE_BOOK_ID == "PL-01"
    assert reference_data.CURRENCY == PRICE_LIST["currency"] == "CNY"
    assert reference_data.TAX_RATE == Decimal(PRICE_LIST["tax_rate"]) == Decimal("0.13")
    assert reference_data.ROUNDING == PRICE_LIST["rounding"] == "ROUND_HALF_UP"
    assert reference_data.QUANTUM == Decimal(PRICE_LIST["quantum"]) == Decimal("0.01")
    assert reference_data.READERS_PER_CONTROLLER == K1["readers_per_controller"] == 20
    assert reference_data.PRICE_CALCULATION_RULE == PRICE_LIST["calculation"]
    assert reference_data.APPROVAL_POLICY_VERSION == "P2-AP-1"
    assert reference_data.TEMPLATE_VERSION == "P2-TPL-1"
    assert reference_data.SCHEMA_VERSION == content_hash.SCHEMA_VERSION == "p2-quote-v1"

    items = {str(item["sku"]): item for item in PRICE_LIST["items"]}
    assert (
        set(items)
        == set(reference_data.CATALOG_SKUS)
        == {
            "READER",
            "CTRL",
            "PLATFORM",
            "INSTALL",
        }
    )
    assert [spec.sku for spec in reference_data.PRODUCTS] == [
        str(item["sku"]) for item in PRICE_LIST["items"]
    ]
    assert reference_data.CATALOG_SKUS == ("READER", "CTRL", "PLATFORM", "INSTALL")
    for spec in reference_data.PRODUCTS:
        fixture = items[spec.sku]
        assert spec.name == fixture["name"]
        assert spec.unit_price_excl_tax == Decimal(fixture["unit_price_excl_tax"])
        assert spec.unit == UNITS[spec.sku]
        assert spec.capacity_per_controller == CAPACITIES[spec.sku]
        assert reference_data.PRODUCTS_BY_SKU[spec.sku] is spec
    assert list(reference_data.product_specs()) == list(reference_data.PRODUCTS)
    assert reference_data.PRODUCTS_BY_SKU["CTRL"].capacity_per_controller == 20


def test_k1_citations_match_park_documents_and_exclude_d1_at_1() -> None:
    assert (
        reference_data.K1_ACTIVE_DOCUMENTS
        == tuple(K1["active_documents"])
        == (
            "D1@2",
            "D2@1",
        )
    )
    assert reference_data.K1_EXCLUDED_DOCUMENTS == ("D1@1",)
    assert "D1@1" not in reference_data.K1_ACTIVE_DOCUMENTS
    assert (
        set(reference_data.DOCUMENTS_BY_ID)
        == set(DOCUMENTS)
        == {
            "D1@2",
            "D2@1",
            "D1@1",
        }
    )
    for document in reference_data.KNOWLEDGE_DOCUMENTS:
        fixture = DOCUMENTS[document.document_id]
        assert document.title == fixture["title"]
        assert document.page == fixture["page"]
        assert document.paragraph == fixture["paragraph"]
        assert document.text == fixture["text"]
    assert reference_data.DOCUMENTS_BY_ID["D1@2"].page == 4
    assert reference_data.DOCUMENTS_BY_ID["D1@2"].paragraph == 2
    assert reference_data.DOCUMENTS_BY_ID["D2@1"].page == 2
    assert reference_data.DOCUMENTS_BY_ID["D2@1"].paragraph == 3
    assert [document.document_id for document in reference_data.K1_CITATIONS] == [
        "D1@2",
        "D2@1",
    ]

    citations = reference_data.k1_citations()
    assert [citation["document_id"] for citation in citations] == ["D1@2", "D2@1"]
    assert [citation["release_id"] for citation in citations] == ["K1", "K1"]
    for citation in citations:
        fixture = DOCUMENTS[str(citation["document_id"])]
        assert citation["title"] == fixture["title"]
        assert citation["page"] == fixture["page"]
        assert citation["paragraph"] == fixture["paragraph"]
        assert citation["quote"] == fixture["text"]
        assert citation["document_id"] in reference_data.K1_ACTIVE_DOCUMENTS
    assert "D1@1" not in json.dumps(citations, ensure_ascii=False)


def test_reference_data_returns_fresh_defensive_copies() -> None:
    first = reference_data.k1_citations()
    first[0]["page"] = 999
    first[0]["quote"] = "tampered"
    first.append({"document_id": "D1@1"})
    assert reference_data.k1_citations() == [
        {
            "document_id": "D1@2",
            "release_id": "K1",
            "title": "门禁设备选型手册",
            "page": 4,
            "paragraph": 2,
            "quote": (
                "每台控制器最多接入 20 台读头。各园区独立配置，控制器数量分别向上取整后相加。"
                "仅有读头总数时须追问各园区数量，不可假设平均分配。"
            ),
        },
        {
            "document_id": "D2@1",
            "release_id": "K1",
            "title": "多园区部署说明",
            "page": 2,
            "paragraph": 3,
            "quote": "统一管理项目按一套平台授权，安装调试按整个项目计一次。",
        },
    ]

    path = reference_data.dependency_path()
    path[0].append("INSTALL")
    assert reference_data.dependency_path() == [["READER", "CTRL", "PLATFORM"]]

    refs = reference_data.source_refs_for("READER")
    refs[0]["page"] = 99
    assert reference_data.source_refs_for("READER") == [
        {"document_id": "D1@2", "page": 4, "paragraph": 2}
    ]


def test_source_refs_follow_k1_whitelist_per_sku() -> None:
    assert reference_data.source_refs_for("READER") == [
        {"document_id": "D1@2", "page": 4, "paragraph": 2}
    ]
    assert reference_data.source_refs_for("CTRL") == [
        {"document_id": "D1@2", "page": 4, "paragraph": 2}
    ]
    assert reference_data.source_refs_for("PLATFORM") == [
        {"document_id": "D2@1", "page": 2, "paragraph": 3}
    ]
    assert reference_data.source_refs_for("INSTALL") == [
        {"document_id": "D2@1", "page": 2, "paragraph": 3}
    ]
    with pytest.raises(ValueError):
        reference_data.source_refs_for("UNKNOWN")


def test_dependency_edges_and_capacity_examples_match_park() -> None:
    assert reference_data.TRANSITIVE_PREDICATES == tuple(KNOWLEDGE["transitive_predicates"])
    assert reference_data.K1_EDGES == tuple(tuple(edge) for edge in K1["edges"])
    assert reference_data.DEPENDENCY_PATH == (("READER", "CTRL", "PLATFORM"),)
    assert reference_data.dependency_path() == [["READER", "CTRL", "PLATFORM"]]
    c08 = next(case for case in PARK["cases"] if case["id"] == "C08")
    assert reference_data.dependency_path()[0] == c08["expected"]["path"]

    assert reference_data.CAPACITY_RULE == CAPACITY["rule"]
    assert reference_data.RELEASE_ID == CAPACITY["release_id"]
    assert reference_data.CAPACITY_EXAMPLES == tuple(CAPACITY["examples"])
    examples = list(reference_data.CAPACITY_EXAMPLES)
    assert examples[0]["controllers_by_site"] == [4, 4, 4]
    assert examples[0]["expected_controllers"] == 12
    assert examples[1]["site_readers"] == [79, 80, 81]
    assert examples[1]["controllers_by_site"] == [4, 4, 5]
    assert examples[1]["expected_controllers"] == 13
    for example in examples:
        if "site_readers" in example:
            sites = list(example["site_readers"])
        else:
            sites = [int(example["readers_per_site"])] * int(example["sites"])
        computed = pricing.controllers_by_site(sites)
        assert computed == example["controllers_by_site"]
        assert sum(computed) == example["expected_controllers"]


def test_approval_policy_constants_match_park_policy() -> None:
    assert approval.MIN_DISCOUNT == Decimal("0.00")
    assert (
        approval.FINANCE_THRESHOLD
        == Decimal(POLICY["finance_if_discount_above"])
        == (Decimal("0.05"))
    )
    assert approval.MAX_DISCOUNT == Decimal(POLICY["block_if_discount_above"]) == (Decimal("0.10"))
    assert approval.BLOCK_THRESHOLD == approval.MAX_DISCOUNT
    assert approval.required_roles(Decimal("0")) == POLICY["required_roles"] == ["technical"]
    assert approval.required_roles(Decimal("0.05")) == ["technical"]
    assert approval.required_roles(Decimal("0.050001")) == ["technical", "finance"]
    assert approval.finance_required(Decimal("0.05")) is False
    assert approval.finance_required(Decimal("0.050001")) is True
    assert POLICY["block_if_over_budget"] is True
    assert POLICY["allow_self_approval"] is False
    assert POLICY["require_all_approvals"] is True
    over, can_submit, blockers = approval.over_budget(Decimal("100.01"), Decimal("100.00"))
    assert POLICY["block_if_over_budget"] is True
    assert over == Decimal("0.01")
    assert can_submit is False
    assert blockers[0]["code"] == "over_budget"

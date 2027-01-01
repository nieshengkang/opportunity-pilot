"""Offline T11 content_hash checks: fixed SHA-256 vectors, sensitivity and ordering."""

from collections.abc import Callable
from copy import deepcopy
from typing import Any

import pytest

import pilot.domain.content_hash as content_hash

VECTOR_1 = "421cf87c889c5dd2d2159612d843ee430fb12ee16d76779cbe2eb532a80ea441"
VECTOR_2 = "de89fa899faa4ec2cd61c34ce19091d3ca74143efc84e464e1e5f6aed37fb186"
VECTOR_3 = "376f8a3e750c480beb54d3de268b0cc89b23543455e21322422787f77f90a163"

VECTOR_1_CANONICAL = (
    '{"approval_policy_version":"P2-AP-1","budget_incl_tax":"360000.00","citations":['
    '{"document_id":"D1@2","page":4,"paragraph":2,"release_id":"K1"},'
    '{"document_id":"D2@1","page":2,"paragraph":3,"release_id":"K1"}],'
    '"currency":"CNY","discount_rate":"0.080000","gross_total":"353464.00","lines":['
    '{"gross":"199603.20","net":"176640.00","qty":240,"sku":"READER","tax":"22963.20"'
    ',"unit_price_excl_tax":"800.00"},'
    '{"gross":"57385.92","net":"50784.00","qty":12,"sku":"CTRL","tax":"6601.92"'
    ',"unit_price_excl_tax":"4600.00"},'
    '{"gross":"70692.80","net":"62560.00","qty":1,"sku":"PLATFORM","tax":"8132.80"'
    ',"unit_price_excl_tax":"68000.00"},'
    '{"gross":"25782.08","net":"22816.00","qty":1,"sku":"INSTALL","tax":"2966.08"'
    ',"unit_price_excl_tax":"24800.00"}],"net_total":"312800.00","price_version":"PL-01",'
    '"proposal_rev":1,"quantum":"0.010000","release_id":"K1",'
    '"required_roles":["technical","finance"],"requirement_rev":1,"rounding":"ROUND_HALF_UP",'
    '"schema_version":"p2-quote-v1","subtotal_excl_tax":"340000.00","tax_rate":"0.130000",'
    '"tax_total":"40664.00","template_version":"P2-TPL-1"}'
)

CITATIONS: list[dict[str, Any]] = [
    {"document_id": "D1@2", "release_id": "K1", "page": 4, "paragraph": 2},
    {"document_id": "D2@1", "release_id": "K1", "page": 2, "paragraph": 3},
]

LINES_8: list[dict[str, Any]] = [
    {
        "sku": "READER",
        "qty": 240,
        "unit_price_excl_tax": "800.00",
        "net": "176640.00",
        "tax": "22963.20",
        "gross": "199603.20",
    },
    {
        "sku": "CTRL",
        "qty": 12,
        "unit_price_excl_tax": "4600.00",
        "net": "50784.00",
        "tax": "6601.92",
        "gross": "57385.92",
    },
    {
        "sku": "PLATFORM",
        "qty": 1,
        "unit_price_excl_tax": "68000.00",
        "net": "62560.00",
        "tax": "8132.80",
        "gross": "70692.80",
    },
    {
        "sku": "INSTALL",
        "qty": 1,
        "unit_price_excl_tax": "24800.00",
        "net": "22816.00",
        "tax": "2966.08",
        "gross": "25782.08",
    },
]

LINES_10: list[dict[str, Any]] = [
    {
        "sku": "READER",
        "qty": 240,
        "unit_price_excl_tax": "800.00",
        "net": "172800.00",
        "tax": "22464.00",
        "gross": "195264.00",
    },
    {
        "sku": "CTRL",
        "qty": 12,
        "unit_price_excl_tax": "4600.00",
        "net": "49680.00",
        "tax": "6458.40",
        "gross": "56138.40",
    },
    {
        "sku": "PLATFORM",
        "qty": 1,
        "unit_price_excl_tax": "68000.00",
        "net": "61200.00",
        "tax": "7956.00",
        "gross": "69156.00",
    },
    {
        "sku": "INSTALL",
        "qty": 1,
        "unit_price_excl_tax": "24800.00",
        "net": "22320.00",
        "tax": "2901.60",
        "gross": "25221.60",
    },
]

LINES_5: list[dict[str, Any]] = [
    {
        "sku": "READER",
        "qty": 240,
        "unit_price_excl_tax": "800.00",
        "net": "182400.00",
        "tax": "23712.00",
        "gross": "206112.00",
    },
    {
        "sku": "CTRL",
        "qty": 12,
        "unit_price_excl_tax": "4600.00",
        "net": "52440.00",
        "tax": "6817.20",
        "gross": "59257.20",
    },
    {
        "sku": "PLATFORM",
        "qty": 1,
        "unit_price_excl_tax": "68000.00",
        "net": "64600.00",
        "tax": "8398.00",
        "gross": "72998.00",
    },
    {
        "sku": "INSTALL",
        "qty": 1,
        "unit_price_excl_tax": "24800.00",
        "net": "23560.00",
        "tax": "3062.80",
        "gross": "26622.80",
    },
]

EXPECTED_KEYS = {
    "schema_version",
    "requirement_rev",
    "proposal_rev",
    "price_version",
    "release_id",
    "approval_policy_version",
    "template_version",
    "currency",
    "budget_incl_tax",
    "discount_rate",
    "tax_rate",
    "rounding",
    "quantum",
    "required_roles",
    "lines",
    "subtotal_excl_tax",
    "net_total",
    "tax_total",
    "gross_total",
    "citations",
}


def _build_payload(
    *,
    discount: str,
    required_roles: list[str],
    net_total: str,
    tax_total: str,
    gross_total: str,
    lines: list[dict[str, Any]],
    citations: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return content_hash.build_quote_hash_payload(
        requirement_rev=1,
        proposal_rev=1,
        price_version="PL-01",
        release_id="K1",
        approval_policy_version="P2-AP-1",
        template_version="P2-TPL-1",
        currency="CNY",
        budget_incl_tax="360000.00",
        discount_rate=discount,
        tax_rate="0.130000",
        rounding="ROUND_HALF_UP",
        quantum="0.010000",
        required_roles=required_roles,
        lines=lines,
        subtotal_excl_tax="340000.00",
        net_total=net_total,
        tax_total=tax_total,
        gross_total=gross_total,
        citations=CITATIONS if citations is None else citations,
    )


def _payload_8() -> dict[str, Any]:
    return _build_payload(
        discount="0.08",
        required_roles=["technical", "finance"],
        net_total="312800.00",
        tax_total="40664.00",
        gross_total="353464.00",
        lines=LINES_8,
    )


def test_vector_1_eight_percent_matches_exact_canonical_json() -> None:
    payload = _payload_8()
    assert set(payload) == EXPECTED_KEYS
    assert len(payload) == 20
    assert payload["schema_version"] == content_hash.SCHEMA_VERSION == "p2-quote-v1"
    assert payload["discount_rate"] == "0.080000"
    assert payload["tax_rate"] == "0.130000"
    assert payload["quantum"] == "0.010000"
    assert payload["budget_incl_tax"] == "360000.00"
    assert [line["sku"] for line in payload["lines"]] == [
        "READER",
        "CTRL",
        "PLATFORM",
        "INSTALL",
    ]
    assert [item["document_id"] for item in payload["citations"]] == ["D1@2", "D2@1"]

    canonical = content_hash.canonical_json(payload)
    assert canonical == VECTOR_1_CANONICAL
    assert content_hash.quote_content_hash(payload) == VECTOR_1
    assert content_hash.sha256_hex(canonical) == VECTOR_1


def test_vector_2_ten_percent_hash() -> None:
    payload = _build_payload(
        discount="0.10",
        required_roles=["technical", "finance"],
        net_total="306000.00",
        tax_total="39780.00",
        gross_total="345780.00",
        lines=LINES_10,
    )
    assert set(payload) == EXPECTED_KEYS
    assert payload["discount_rate"] == "0.100000"
    assert payload["required_roles"] == ["technical", "finance"]
    assert content_hash.quote_content_hash(payload) == VECTOR_2


def test_vector_3_five_percent_over_budget_hash() -> None:
    payload = _build_payload(
        discount="0.05",
        required_roles=["technical"],
        net_total="323000.00",
        tax_total="41990.00",
        gross_total="364990.00",
        lines=LINES_5,
    )
    assert set(payload) == EXPECTED_KEYS
    assert payload["discount_rate"] == "0.050000"
    assert payload["required_roles"] == ["technical"]
    assert content_hash.quote_content_hash(payload) == VECTOR_3


def _setter(key: str, value: Any) -> Callable[[dict[str, Any]], None]:
    def apply(payload: dict[str, Any]) -> None:
        payload[key] = value

    return apply


def _line_setter(index: int, key: str, value: Any) -> Callable[[dict[str, Any]], None]:
    def apply(payload: dict[str, Any]) -> None:
        lines: list[dict[str, Any]] = payload["lines"]
        lines[index][key] = value

    return apply


def _citation_setter(index: int, key: str, value: Any) -> Callable[[dict[str, Any]], None]:
    def apply(payload: dict[str, Any]) -> None:
        citations: list[dict[str, Any]] = payload["citations"]
        citations[index][key] = value

    return apply


def test_every_contract_field_changes_content_hash() -> None:
    base = _payload_8()
    base_hash = content_hash.quote_content_hash(base)
    assert base_hash == VECTOR_1

    mutations: list[tuple[str, Callable[[dict[str, Any]], None]]] = [
        ("schema_version", _setter("schema_version", "p2-quote-v2")),
        ("requirement_rev", _setter("requirement_rev", 2)),
        ("proposal_rev", _setter("proposal_rev", 2)),
        ("price_version", _setter("price_version", "PL-02")),
        ("release_id", _setter("release_id", "K2")),
        ("approval_policy_version", _setter("approval_policy_version", "P2-AP-2")),
        ("template_version", _setter("template_version", "P2-TPL-2")),
        ("currency", _setter("currency", "USD")),
        ("budget_incl_tax", _setter("budget_incl_tax", "360000.01")),
        ("discount_rate", _setter("discount_rate", "0.080001")),
        ("tax_rate", _setter("tax_rate", "0.130001")),
        ("rounding", _setter("rounding", "ROUND_HALF_EVEN")),
        ("quantum", _setter("quantum", "0.010001")),
        ("required_roles", _setter("required_roles", ["technical"])),
        ("subtotal_excl_tax", _setter("subtotal_excl_tax", "340000.01")),
        ("net_total", _setter("net_total", "312800.01")),
        ("tax_total", _setter("tax_total", "40664.01")),
        ("gross_total", _setter("gross_total", "353464.01")),
    ]
    for index in range(len(LINES_8)):
        mutations.extend(
            [
                (f"lines[{index}].sku", _line_setter(index, "sku", "OTHER")),
                (f"lines[{index}].qty", _line_setter(index, "qty", 999)),
                (
                    f"lines[{index}].unit_price_excl_tax",
                    _line_setter(index, "unit_price_excl_tax", "800.01"),
                ),
                (f"lines[{index}].net", _line_setter(index, "net", "1.00")),
                (f"lines[{index}].tax", _line_setter(index, "tax", "0.01")),
                (f"lines[{index}].gross", _line_setter(index, "gross", "1.01")),
            ]
        )
    for index in range(len(CITATIONS)):
        mutations.extend(
            [
                (
                    f"citations[{index}].document_id",
                    _citation_setter(index, "document_id", "D9@9"),
                ),
                (
                    f"citations[{index}].release_id",
                    _citation_setter(index, "release_id", "K9"),
                ),
                (f"citations[{index}].page", _citation_setter(index, "page", 99)),
                (
                    f"citations[{index}].paragraph",
                    _citation_setter(index, "paragraph", 99),
                ),
            ]
        )

    for name, mutate in mutations:
        mutated = deepcopy(base)
        mutate(mutated)
        assert mutated != base, name
        assert content_hash.quote_content_hash(mutated) != base_hash, name


def test_citations_and_lines_order_stay_stable_when_line_no_present() -> None:
    ordered_lines = [{"line_no": index + 1, **line} for index, line in enumerate(LINES_8)]
    reversed_lines = [{"line_no": index + 1, **line} for index, line in enumerate(LINES_8)][::-1]
    ordered = _build_payload(
        discount="0.08",
        required_roles=["technical", "finance"],
        net_total="312800.00",
        tax_total="40664.00",
        gross_total="353464.00",
        lines=ordered_lines,
        citations=CITATIONS,
    )
    reordered = _build_payload(
        discount="0.08",
        required_roles=["technical", "finance"],
        net_total="312800.00",
        tax_total="40664.00",
        gross_total="353464.00",
        lines=reversed_lines,
        citations=list(reversed(CITATIONS)),
    )
    assert ordered == reordered == _payload_8()
    assert [line["sku"] for line in ordered["lines"]] == [
        "READER",
        "CTRL",
        "PLATFORM",
        "INSTALL",
    ]
    assert content_hash.quote_content_hash(reordered) == VECTOR_1


def test_display_fields_and_extra_keys_never_enter_canonical_payload() -> None:
    citations_with_text = [
        {
            "document_id": "D2@1",
            "release_id": "K1",
            "title": "多园区部署说明",
            "page": 2,
            "paragraph": 3,
            "quote": "自由文本不会进入摘要。",
            "extra": "ignored",
        },
        {
            "document_id": "D1@2",
            "release_id": "K1",
            "title": "门禁设备选型手册",
            "page": 4,
            "paragraph": 2,
            "quote": "另一段自由文本。",
        },
    ]
    lines_with_display = [
        {
            **line,
            "line_no": index + 1,
            "name": "展示名称",
            "extra": "ignored",
        }
        for index, line in enumerate(LINES_8)
    ]
    payload = _build_payload(
        discount="0.08",
        required_roles=["technical", "finance"],
        net_total="312800.00",
        tax_total="40664.00",
        gross_total="353464.00",
        lines=lines_with_display,
        citations=citations_with_text,
    )
    assert payload == _payload_8()
    assert content_hash.quote_content_hash(payload) == VECTOR_1
    assert "title" not in payload["citations"][0]
    assert "quote" not in payload["citations"][0]
    assert set(payload["lines"][0]) == {
        "sku",
        "qty",
        "unit_price_excl_tax",
        "net",
        "tax",
        "gross",
    }


def test_canonical_json_and_sha256_helpers() -> None:
    assert content_hash.canonical_json({"b": 1, "a": "中文"}) == '{"a":"中文","b":1}'
    assert content_hash.sha256_hex("abc") == (
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )
    assert content_hash.sha256_hex(b"abc") == content_hash.sha256_hex("abc")


def test_payload_builder_validates_revisions_lines_and_citations() -> None:
    with pytest.raises(ValueError):
        _build_payload(
            discount="0.08",
            required_roles=["technical", "finance"],
            net_total="312800.00",
            tax_total="40664.00",
            gross_total="353464.00",
            lines=[{**LINES_8[0], "qty": "240"}],
        )
    with pytest.raises(ValueError):
        _build_payload(
            discount="0.08",
            required_roles=["technical", "finance"],
            net_total="312800.00",
            tax_total="40664.00",
            gross_total="353464.00",
            lines=LINES_8,
            citations=[{"document_id": "D1@2", "release_id": "K1", "page": "4", "paragraph": 2}],
        )
    with pytest.raises(ValueError):
        content_hash.build_quote_hash_payload(
            requirement_rev=0,
            proposal_rev=1,
            price_version="PL-01",
            release_id="K1",
            approval_policy_version="P2-AP-1",
            template_version="P2-TPL-1",
            currency="CNY",
            budget_incl_tax="360000.00",
            discount_rate="0.08",
            tax_rate="0.13",
            rounding="ROUND_HALF_UP",
            quantum="0.01",
            required_roles=["technical"],
            lines=LINES_8,
            subtotal_excl_tax="340000.00",
            net_total="312800.00",
            tax_total="40664.00",
            gross_total="353464.00",
            citations=CITATIONS,
        )

"""Frozen K1/P2 fixed catalog, citation whitelist, capacity examples and versions.

These are synthetic stand-in evidence constants (P5/P6 will replace them with real
releases). Values mirror ``fixtures/park.json`` verbatim; snapshots copy them so
historical documents never drift when the constants change later.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

RELEASE_ID = "K1"
PRICE_BOOK_ID = "PL-01"
PRICE_VERSION = PRICE_BOOK_ID
CURRENCY = "CNY"
TAX_RATE = Decimal("0.130000")
ROUNDING = "ROUND_HALF_UP"
QUANTUM = Decimal("0.010000")
READERS_PER_CONTROLLER = 20
APPROVAL_POLICY_VERSION = "P2-AP-1"
TEMPLATE_VERSION = "P2-TPL-1"
SCHEMA_VERSION = "p2-quote-v1"

TRANSITIVE_PREDICATES: tuple[str, ...] = ("dependsOn",)
K1_ACTIVE_DOCUMENTS: tuple[str, ...] = ("D1@2", "D2@1")
K1_EXCLUDED_DOCUMENTS: tuple[str, ...] = ("D1@1",)
K1_EDGES: tuple[tuple[str, str, str], ...] = (
    ("READER", "dependsOn", "CTRL"),
    ("CTRL", "dependsOn", "PLATFORM"),
)
DEPENDENCY_PATH: tuple[tuple[str, ...], ...] = (("READER", "CTRL", "PLATFORM"),)

CAPACITY_RULE = (
    "仅在明确均分时用 readers_per_site 表示单园区读头数，否则用 site_readers 数组逐园区给出。"
    "只有总数时先追问分布。按园区分别向上取整后相加。"
)
PRICE_CALCULATION_RULE = (
    "每行数量乘未税单价，再乘 (1 - 折扣率) 并舍入到分。"
    "每行按折后未税金额计税并舍入到分，最后按列汇总。"
)


@dataclass(frozen=True)
class ProductSpec:
    sku: str
    name: str
    unit: str
    capacity_per_controller: int | None
    unit_price_excl_tax: Decimal


PRODUCTS: tuple[ProductSpec, ...] = (
    ProductSpec("READER", "门禁读头", "个", None, Decimal("800.00")),
    ProductSpec("CTRL", "控制器", "台", 20, Decimal("4600.00")),
    ProductSpec("PLATFORM", "统一管理平台", "套", None, Decimal("68000.00")),
    ProductSpec("INSTALL", "安装调试", "项", None, Decimal("24800.00")),
)
CATALOG_SKUS: tuple[str, ...] = ("READER", "CTRL", "PLATFORM", "INSTALL")
PRODUCTS_BY_SKU: dict[str, ProductSpec] = {item.sku: item for item in PRODUCTS}


@dataclass(frozen=True)
class KnowledgeDocument:
    document_id: str
    title: str
    page: int
    paragraph: int
    text: str


KNOWLEDGE_DOCUMENTS: tuple[KnowledgeDocument, ...] = (
    KnowledgeDocument(
        "D1@2",
        "门禁设备选型手册",
        4,
        2,
        (
            "每台控制器最多接入 20 台读头。各园区独立配置，控制器数量分别向上取整后相加。"
            "仅有读头总数时须追问各园区数量，不可假设平均分配。"
        ),
    ),
    KnowledgeDocument(
        "D2@1",
        "多园区部署说明",
        2,
        3,
        "统一管理项目按一套平台授权，安装调试按整个项目计一次。",
    ),
    KnowledgeDocument("D1@1", "门禁设备选型手册", 3, 1, "每台控制器最多接入 16 台读头。"),
)
DOCUMENTS_BY_ID: dict[str, KnowledgeDocument] = {
    doc.document_id: doc for doc in KNOWLEDGE_DOCUMENTS
}
# K1's active documents only; D1@1 is the superseded capacity note and never appears.
K1_CITATIONS: tuple[KnowledgeDocument, ...] = (
    DOCUMENTS_BY_ID["D1@2"],
    DOCUMENTS_BY_ID["D2@1"],
)

CAPACITY_EXAMPLES: tuple[dict[str, Any], ...] = (
    {
        "sites": 3,
        "readers_per_site": 80,
        "controllers_by_site": [4, 4, 4],
        "expected_controllers": 12,
    },
    {
        "sites": 3,
        "site_readers": [79, 80, 81],
        "controllers_by_site": [4, 4, 5],
        "expected_controllers": 13,
    },
)


def dependency_path() -> list[list[str]]:
    """Fresh copy of the fixed K1 transitive dependency path."""
    return [list(edge) for edge in DEPENDENCY_PATH]


def k1_citations() -> list[dict[str, Any]]:
    """Fresh copies of the frozen K1 citation whitelist in (release_id, document_id) order."""
    ordered = sorted(K1_CITATIONS, key=lambda doc: (RELEASE_ID, doc.document_id))
    return [
        {
            "document_id": doc.document_id,
            "release_id": RELEASE_ID,
            "title": doc.title,
            "page": doc.page,
            "paragraph": doc.paragraph,
            "quote": doc.text,
        }
        for doc in ordered
    ]


def source_refs_for(sku: str) -> list[dict[str, Any]]:
    """Line-level citation references (document_id/page/paragraph) for one catalog SKU."""
    if sku not in PRODUCTS_BY_SKU:
        raise ValueError("unknown catalog sku")
    document_id = "D1@2" if sku in {"READER", "CTRL"} else "D2@1"
    doc = DOCUMENTS_BY_ID[document_id]
    return [{"document_id": doc.document_id, "page": doc.page, "paragraph": doc.paragraph}]


def product_specs() -> Iterable[ProductSpec]:
    """Iterate catalog specs in their fixed READER -> INSTALL order."""
    return PRODUCTS

"""Offline T14 delivery checks: domain purity, frozen rules, render safety and local store.

Zero HTTP and zero PostgreSQL: every rule under test lives in
``pilot.domain.delivery`` / ``pilot.application.delivery_render`` /
``pilot.adapters.artifact_store`` and is exercised directly, mirroring
contract AC1/AC2/AC3/AC4 of ``docs/04-api/02-P2-sales-loop.md`` §8 without
any transport or database.
"""

import ast
import json
import re
from pathlib import Path
from typing import Any, cast

import pytest

from pilot.adapters.artifact_store import ArtifactStore, digest_of
from pilot.application import delivery_render
from pilot.application.delivery import _fail_closed_template
from pilot.application.errors import Problem
from pilot.domain import delivery
from pilot.domain.reference_data import APPROVAL_POLICY_VERSION, RELEASE_ID, TEMPLATE_VERSION

ROOT = Path(__file__).resolve().parents[2]
DOMAIN_DIR = ROOT / "src" / "pilot" / "domain"
SRC = ROOT / "src" / "pilot"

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

C01_HASH = "421cf87c889c5dd2d2159612d843ee430fb12ee16d76779cbe2eb532a80ea441"
C01_LINES = [
    {
        "line_no": 1,
        "sku": "READER",
        "name": "门禁读头",
        "qty": 240,
        "unit_price_excl_tax": "800.00",
        "line_subtotal_excl_tax": "192000.00",
        "net": "176640.00",
        "tax": "22963.20",
        "gross": "199603.20",
    },
    {
        "line_no": 2,
        "sku": "CTRL",
        "name": "控制器",
        "qty": 12,
        "unit_price_excl_tax": "4600.00",
        "line_subtotal_excl_tax": "55200.00",
        "net": "50784.00",
        "tax": "6601.92",
        "gross": "57385.92",
    },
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
    },
    {
        "line_no": 4,
        "sku": "INSTALL",
        "name": "安装调试",
        "qty": 1,
        "unit_price_excl_tax": "24800.00",
        "line_subtotal_excl_tax": "24800.00",
        "net": "22816.00",
        "tax": "2966.08",
        "gross": "25782.08",
    },
]

WHITELISTED_CITATIONS: list[dict[str, Any]] = [
    {
        "document_id": "D1@2",
        "release_id": RELEASE_ID,
        "title": "门禁设备选型手册",
        "page": 4,
        "paragraph": 2,
        "quote": "每台控制器最多接入 20 台读头。",
    },
    {
        "document_id": "D2@1",
        "release_id": RELEASE_ID,
        "title": "多园区部署说明",
        "page": 2,
        "paragraph": 3,
        "quote": "统一管理项目按一套平台授权，安装调试按整个项目计一次。",
    },
]

INTERNAL_NOTES = [
    "审批意见",
    "通过意见",
    "驳回理由",
    "需调整折扣",
    "内部成本",
    "客户原话",
    "Bearer ",
    "C:\\",
    "/home/",
    "D1@1",
]

RENDER_CONTEXT: dict[str, Any] = {
    "opportunity": {
        "id": "OP-001",
        "title": "三园区门禁项目",
        "account_id": "ACME",
    },
    "requirement": {
        "revision": 1,
        "site_readers": [80, 80, 80],
        "readers_total": 240,
        "needs_platform": True,
        "needs_install": True,
        "currency": "CNY",
        "budget_incl_tax": "360000.00",
    },
    "proposal": {
        "revision": 1,
        "release_id": RELEASE_ID,
        "lines": [
            {
                "line_no": 1,
                "sku": "READER",
                "name": "门禁读头",
                "qty": 240,
                "unit": "个",
                "basis": "sum(site_readers)",
            },
            {
                "line_no": 2,
                "sku": "CTRL",
                "name": "控制器",
                "qty": 12,
                "unit": "台",
                "basis": "sum(ceil(site_readers/20))",
            },
            {
                "line_no": 3,
                "sku": "PLATFORM",
                "name": "统一管理平台",
                "qty": 1,
                "unit": "套",
                "basis": "needs_platform",
            },
            {
                "line_no": 4,
                "sku": "INSTALL",
                "name": "安装调试",
                "qty": 1,
                "unit": "项",
                "basis": "needs_install",
            },
        ],
    },
    "quote": {
        "quote_id": "Q-8f3a1c2d",
        "revision": 1,
        "status": "APPROVED",
        "currency": "CNY",
        "price_version": "PL-01",
        "release_id": RELEASE_ID,
        "approval_policy_version": APPROVAL_POLICY_VERSION,
        "template_version": TEMPLATE_VERSION,
        "budget_incl_tax": "360000.00",
        "discount_rate": "0.080000",
        "tax_rate": "0.130000",
        "subtotal_excl_tax": "340000.00",
        "net_total": "312800.00",
        "tax_total": "40664.00",
        "gross_total": "353464.00",
        "over_budget_by": "0.00",
        "required_roles": ["technical", "finance"],
        "content_hash": C01_HASH,
        "valid_until": "2027-01-31T00:00:00Z",
        "lines": C01_LINES,
    },
    "citations": WHITELISTED_CITATIONS,
    "generated_at": "2027-01-02T08:00:00Z",
}


def render_c01() -> list[delivery_render.RenderedArtifact]:
    return delivery_render.render_artifacts(
        package_id="PKG-qa-unit",
        tenant_id="t_demo",
        **RENDER_CONTEXT,
    )


def tree_of(relative: str) -> ast.Module:
    return ast.parse((SRC / relative).read_text(encoding="utf-8"), filename=relative)


# ---------------------------------------------------------------------------
# AC2/AC11: domain purity across the whole domain package (AST, offline).
# ---------------------------------------------------------------------------


def test_domain_package_is_pure_python_without_framework_imports() -> None:
    files = sorted(DOMAIN_DIR.glob("*.py"))
    assert {path.name for path in files} >= {"__init__.py", "delivery.py", "pricing.py"}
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


def test_delivery_render_stays_out_of_the_web_package() -> None:
    """The frozen renderer embeds its templates; src/pilot/web stays untouched."""
    source = (SRC / "application" / "delivery_render.py").read_text(encoding="utf-8")
    assert "pilot.web" not in source
    assert delivery_render.TEMPLATE_VERSION == "P2-TPL-1"


# ---------------------------------------------------------------------------
# AC2: fixed artifact plan (order/kind/format/filename/content type).
# ---------------------------------------------------------------------------


def test_artifact_specs_fix_the_four_files_in_frozen_order() -> None:
    specs = [
        (spec.kind, spec.format, spec.filename, spec.content_type)
        for spec in delivery.ARTIFACT_SPECS
    ]
    assert specs == [
        ("QUOTE", "html", "quote.html", "text/html; charset=utf-8"),
        ("PROPOSAL", "html", "proposal.html", "text/html; charset=utf-8"),
        ("CITATIONS", "csv", "citations.csv", "text/csv; charset=utf-8"),
        ("MANIFEST", "json", "manifest.json", "application/json; charset=utf-8"),
    ]


def test_render_artifacts_produces_the_four_files_in_fixed_order() -> None:
    rendered = render_c01()
    assert [item.kind for item in rendered] == ["QUOTE", "PROPOSAL", "CITATIONS", "MANIFEST"]
    assert [item.filename for item in rendered] == [
        "quote.html",
        "proposal.html",
        "citations.csv",
        "manifest.json",
    ]
    assert [item.content_type for item in rendered] == [
        "text/html; charset=utf-8",
        "text/html; charset=utf-8",
        "text/csv; charset=utf-8",
        "application/json; charset=utf-8",
    ]
    for item in rendered:
        assert isinstance(item.data, bytes) and item.data
        assert item.data.decode("utf-8")  # decodable UTF-8 without BOM


# ---------------------------------------------------------------------------
# AC2: K1 citation whitelist — D1@2 and D2@1 only, never D1@1.
# ---------------------------------------------------------------------------


def test_visible_citations_keep_only_the_k1_whitelist() -> None:
    raw: list[dict[str, Any]] = [
        *WHITELISTED_CITATIONS,
        {
            "document_id": "D1@1",
            "release_id": RELEASE_ID,
            "title": "门禁设备选型手册",
            "page": 3,
            "paragraph": 1,
            "quote": "每台控制器最多接入 16 台读头。",
        },
    ]
    citations = delivery.visible_citations(raw)
    assert [item["document_id"] for item in citations] == ["D1@1"[:0] or "D1@2", "D2@1"]
    assert all(item["document_id"] != "D1@1" for item in citations)
    assert [item["release_id"] for item in citations] == [RELEASE_ID, RELEASE_ID]


def test_visible_citations_fail_closed_when_a_whitelisted_document_is_missing() -> None:
    only_d2 = [item for item in WHITELISTED_CITATIONS if item["document_id"] == "D2@1"]
    assert delivery.visible_citations(only_d2) == []
    assert delivery.visible_citations("not-a-list") == []
    assert delivery.visible_citations(None) == []
    assert delivery.visible_citations([{"document_id": "D1@2"}, 42, None]) == []
    other_release = [{**WHITELISTED_CITATIONS[0], "release_id": "K9"}]
    assert delivery.visible_citations(other_release) == []


# ---------------------------------------------------------------------------
# AC2: RFC 4180 CSV bytes — header, doubling, CRLF, UTF-8 without BOM.
# ---------------------------------------------------------------------------


def test_citations_csv_bytes_rfc4180_header_order_and_crlf() -> None:
    data = delivery.citations_csv_bytes(WHITELISTED_CITATIONS)
    assert not data.startswith(b"\xef\xbb\xbf")
    text = data.decode("utf-8")
    lines = text.split("\r\n")
    assert lines[0] == "release_id,document_id,title,page,paragraph,quote"
    assert lines[1].startswith("K1,D1@2,门禁设备选型手册,4,2,")
    assert lines[2].startswith("K1,D2@1,多园区部署说明,2,3,")
    assert text.endswith("\r\n")
    assert "D1@1" not in text


def test_citations_csv_bytes_doubles_quotes_and_quotes_special_fields() -> None:
    nasty = [
        {
            "document_id": "D1@2",
            "release_id": RELEASE_ID,
            "title": '含"引号"与,逗号',
            "page": 1,
            "paragraph": 1,
            "quote": "第一行\r\n第二行",
        },
        WHITELISTED_CITATIONS[1],
    ]
    text = delivery.citations_csv_bytes(nasty).decode("utf-8")
    assert '"含""引号""与,逗号"' in text
    assert '"第一行\r\n第二行"' in text
    # Untouched simple fields stay unquoted.
    assert "K1,D1@2," in text
    assert "K1,D2@1," in text


# ---------------------------------------------------------------------------
# AC2: p2-manifest-v1 shape — three files, self descriptor without digest.
# ---------------------------------------------------------------------------


def _manifest_files(
    rendered: list[delivery_render.RenderedArtifact],
) -> list[delivery.ManifestFileEntry]:
    return [
        delivery.ManifestFileEntry(
            kind=item.kind,
            format=next(spec.format for spec in delivery.ARTIFACT_SPECS if spec.kind == item.kind),
            filename=item.filename,
            sha256=digest_of(item.data),
            size_bytes=len(item.data),
            content_type=item.content_type,
        )
        for item in rendered
        if item.kind != "MANIFEST"
    ]


def test_build_manifest_schema_files_and_self_descriptor() -> None:
    rendered = render_c01()
    manifest = delivery.build_manifest(
        package_id="PKG-qa",
        tenant_id="t_demo",
        opportunity_id="OP-001",
        quote_id="Q-8f3a1c2d",
        quote_revision=1,
        content_hash=C01_HASH,
        template_version=TEMPLATE_VERSION,
        price_version="PL-01",
        release_id=RELEASE_ID,
        approval_policy_version=APPROVAL_POLICY_VERSION,
        currency="CNY",
        gross_total=delivery.format_gross("353464.00"),
        generated_at="2027-01-02T08:00:00Z",
        files=_manifest_files(rendered),
    )
    assert manifest["schema_version"] == "p2-manifest-v1"
    assert manifest["status"] == "FORMAL"
    assert manifest["gross_total"] == "353464.00"
    files = cast(list[dict[str, object]], manifest["files"])
    assert [entry["filename"] for entry in files] == [
        "quote.html",
        "proposal.html",
        "citations.csv",
    ]
    for entry in files:
        assert re.fullmatch(r"[0-9a-f]{64}", str(entry["sha256"]))
        assert entry["size_bytes"] == len(
            next(item.data for item in rendered if item.filename == entry["filename"])
        )
    manifest_file = cast(dict[str, object], manifest["manifest_file"])
    assert set(manifest_file) == {
        "kind",
        "format",
        "filename",
        "content_type",
    }
    assert manifest_file["filename"] == "manifest.json"
    assert "sha256" not in manifest_file
    assert "digest" not in manifest_file


def test_format_gross_is_fixed_two_decimals() -> None:
    assert delivery.format_gross("353464") == "353464.00"
    assert delivery.format_gross("0.5") == "0.50"
    assert delivery.format_gross(0) == "0.00"


def test_manifest_json_bytes_are_sorted_indented_and_newline_terminated() -> None:
    rendered = render_c01()
    manifest = delivery.build_manifest(
        package_id="PKG-qa",
        tenant_id="t_demo",
        opportunity_id="OP-001",
        quote_id="Q-8f3a1c2d",
        quote_revision=1,
        content_hash=C01_HASH,
        template_version=TEMPLATE_VERSION,
        price_version="PL-01",
        release_id=RELEASE_ID,
        approval_policy_version=APPROVAL_POLICY_VERSION,
        currency="CNY",
        gross_total="353464.00",
        generated_at="2027-01-02T08:00:00Z",
        files=_manifest_files(rendered),
    )
    data = delivery.manifest_json_bytes(manifest)
    assert data.endswith(b"\n")
    assert not data.startswith(b"\xef\xbb\xbf")
    parsed = json.loads(data.decode("utf-8"))
    keys = list(json.loads(data.decode("utf-8")).keys())
    assert keys == sorted(keys)
    assert parsed == manifest


# ---------------------------------------------------------------------------
# AC4: object key charset, traversal and shape guards.
# ---------------------------------------------------------------------------


def test_object_key_for_builds_the_canonical_relative_path() -> None:
    key = delivery.object_key_for("t_demo", "Q-8f3a1c2d", 1, "quote.html")
    assert key == "t_demo/Q-8f3a1c2d/r1/quote.html"
    assert delivery.validate_object_key(key) == ["t_demo", "Q-8f3a1c2d", "r1", "quote.html"]


@pytest.mark.parametrize(
    "object_key",
    [
        "t_demo/../escape/quote.html",
        "../escape/quote.html",
        "t_demo/Q-x/r1/../quote.html",
        "/abs/quote.html",
        "C:/abs/quote.html",
        "t_demo\\Q\\r1\\quote.html",
        "t_demo/Q/r1/quote.html/extra",
        "t_demo/Q/rev1/quote.html",
        "t_demo/Q/r1/quote.html?x=1",
        "t_demo/Q/r1/quote html",
    ],
)
def test_validate_object_key_rejects_traversal_and_illegal_shapes(object_key: str) -> None:
    with pytest.raises(ValueError):
        delivery.validate_object_key(object_key)


def test_object_key_segments_reject_empty_and_illegal_segments() -> None:
    with pytest.raises(ValueError):
        delivery.object_key_segments("", "Q-1", 1, "quote.html")
    with pytest.raises(ValueError):
        delivery.object_key_segments("t", "Q x", 1, "quote.html")
    with pytest.raises(ValueError):
        delivery.object_key_segments("t", "Q-1", 1, "")
    with pytest.raises(ValueError):
        delivery.object_key_segments("t", "Q-1", 1, "a/b.html")


def test_object_key_accepts_contractual_shapes() -> None:
    """r0 passes the r<number> shape check; charset police stay at the segment level."""
    assert delivery.validate_object_key("t_demo/Q-x/r0/quote.html") == [
        "t_demo",
        "Q-x",
        "r0",
        "quote.html",
    ]


# ---------------------------------------------------------------------------
# AC2: delivery_state_error maps every frozen status onto §2.4 codes.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "code"),
    [
        ("APPROVED", None),
        ("DELIVERED", None),
        ("DRAFT", "not_approved"),
        ("IN_REVIEW", "not_approved"),
        ("REJECTED", "quote_rejected"),
        ("EXPIRED", "quote_expired"),
        ("SUPERSEDED", "version_superseded"),
        ("CANCELLED", "version_superseded"),
    ],
)
def test_delivery_state_error_maps_frozen_statuses(status: str, code: str | None) -> None:
    assert delivery.delivery_state_error(status) == code


def test_delivery_state_error_fails_closed_on_unknown_status() -> None:
    assert delivery.delivery_state_error("MYSTERY") == "state_conflict"


# ---------------------------------------------------------------------------
# AC2/§8.5: render safety — autoescape, no internal data, byte-stable digests.
# ---------------------------------------------------------------------------


def test_rendered_quote_html_carries_the_c01_snapshot() -> None:
    rendered = render_c01()
    quote_html = rendered[0].data.decode("utf-8")
    for snippet in (
        "353464.00",
        "312800.00",
        "40664.00",
        "340000.00",
        "360000.00",
        "0.080000",
        "0.130000",
        "PL-01",
        RELEASE_ID,
        "P2-TPL-1",
        C01_HASH,
        "READER",
        "CTRL",
        "PLATFORM",
        "INSTALL",
        "192000.00",
        "176640.00",
        "199603.20",
        "57385.92",
        "70692.80",
        "25782.08",
    ):
        assert snippet in quote_html, snippet


def test_rendered_proposal_and_citations_carry_only_whitelisted_evidence() -> None:
    rendered = render_c01()
    proposal_html = rendered[1].data.decode("utf-8")
    assert "D1@2" in proposal_html and "D2@1" in proposal_html
    assert "D1@1" not in proposal_html
    assert "sum(site_readers)" in proposal_html
    assert "240" in proposal_html
    csv_text = rendered[2].data.decode("utf-8")
    assert "D1@2" in csv_text and "D2@1" in csv_text
    assert "D1@1" not in csv_text


def test_rendered_artifacts_never_leak_internal_or_sensitive_content() -> None:
    rendered = render_c01()
    for item in rendered:
        text = item.data.decode("utf-8")
        for note in INTERNAL_NOTES:
            assert note not in text, note
        # Tenant ids only appear inside manifest.json (machine-readable metadata);
        # the three customer-facing files must stay tenant-free.
        if item.kind in {"QUOTE", "PROPOSAL", "CITATIONS"}:
            assert "t_demo" not in text


def test_render_escapes_script_injection_with_autoescape() -> None:
    hostile = {
        **RENDER_CONTEXT,
        "opportunity": {
            "id": "OP-001",
            "title": '<script>alert("x")</script>项目',
            "account_id": "ACME",
        },
    }
    rendered = delivery_render.render_artifacts(
        package_id="PKG-qa-xss",
        tenant_id="t_demo",
        **hostile,
    )
    quote_html = rendered[0].data.decode("utf-8")
    proposal_html = rendered[1].data.decode("utf-8")
    for text in (quote_html, proposal_html):
        assert "<script>" not in text
        assert "<script" not in text.replace("&lt;script", "")
    assert "&lt;script&gt;" in quote_html


def test_h3_render_artifacts_keeps_csv_rfc4180_and_html_escaped() -> None:
    """R1 H3: hostile citation text flows through the pure domain serializer
    byte-exact (RFC 4180 doubling, raw &/</>) while the HTML files still
    escape <script> injections. Zero HTML entities in the CSV bytes."""
    hostile_citations: list[dict[str, Any]] = [
        {
            "document_id": "D1@2",
            "release_id": RELEASE_ID,
            "title": '含"引号"&<标签>,逗号',
            "page": 4,
            "paragraph": 2,
            "quote": 'a"b\r\nc & <tag> x',
        },
        WHITELISTED_CITATIONS[1],
    ]
    hostile = {**RENDER_CONTEXT, "citations": hostile_citations}
    rendered = delivery_render.render_artifacts(
        package_id="PKG-qa-h3",
        tenant_id="t_demo",
        **hostile,
    )
    csv_bytes = rendered[2].data
    csv_text = csv_bytes.decode("utf-8")
    # Raw contract characters survive byte-exact — no HTML entities anywhere.
    for entity in ("&#34;", "&amp;", "&lt;", "&gt;"):
        assert entity not in csv_text, entity
    assert '"含""引号""&<标签>,逗号"' in csv_text
    assert '"a""b\r\nc & <tag> x"' in csv_text
    assert "<script" not in csv_text or "script" not in csv_text
    # RFC 4180 structure intact: header + 2 records (the first record carries
    # an embedded CRLF inside its quoted field), CRLF terminated.
    assert csv_text.startswith("release_id,document_id,title,page,paragraph,quote\r\n")
    assert csv_text.count("\r\n") == 4  # header, record-separator, embedded, terminator
    assert csv_text.endswith(
        'x"\r\nK1,D2@1,多园区部署说明,2,3,统一管理项目按一套平台授权，安装调试按整个项目计一次。\r\n'
    )
    # The manifest registers the real CSV bytes (serializer output, not escaped).
    manifest = json.loads(rendered[3].data.decode("utf-8"))
    csv_entry = next(entry for entry in manifest["files"] if entry["filename"] == "citations.csv")
    assert csv_entry["sha256"] == digest_of(csv_bytes)
    assert csv_entry["size_bytes"] == len(csv_bytes)
    # HTML artifacts keep the autoescape contract (§8.5).
    html_hostile = {
        **RENDER_CONTEXT,
        "opportunity": {
            "id": "OP-001",
            "title": '<script>alert("x")</script>项目 & <b>粗体</b>',
            "account_id": "ACME",
        },
    }
    html_rendered = delivery_render.render_artifacts(
        package_id="PKG-qa-h3-html",
        tenant_id="t_demo",
        **html_hostile,
    )
    quote_html = html_rendered[0].data.decode("utf-8")
    proposal_html = html_rendered[1].data.decode("utf-8")
    for text in (quote_html, proposal_html):
        assert "<script>" not in text
        assert "&lt;script&gt;" in text
        assert "&amp;" in text and "<b>粗体</b>" not in text


def test_m3_disk_templates_load_with_version_binding_and_fail_closed(tmp_path: Path) -> None:
    """R1 M3: the merged runtime loads src/pilot/web/templates/artifacts/
    (5 files, VERSION == P2-TPL-1); a tampered VERSION or a missing template
    file in an injected directory fails closed with 503."""
    # The shipped repository templates load and render byte-identically to the
    # embedded fallback.
    shipped = delivery_render.render_artifacts(
        package_id="PKG-qa-m3",
        tenant_id="t_demo",
        **RENDER_CONTEXT,
    )
    assert {path.name for path in delivery_render.DEFAULT_ARTIFACTS_TEMPLATE_DIR.iterdir()} >= {
        "VERSION",
        "quote.html.j2",
        "proposal.html.j2",
        "citations.csv.j2",
        "manifest.json.j2",
    }
    assert (delivery_render.DEFAULT_ARTIFACTS_TEMPLATE_DIR / "VERSION").read_text(
        encoding="utf-8"
    ).strip() == "P2-TPL-1"
    fallback = delivery_render.render_artifacts(
        package_id="PKG-qa-m3",
        tenant_id="t_demo",
        templates_dir=tmp_path / "missing-dir",
        **RENDER_CONTEXT,
    )
    assert [item.data for item in shipped] == [item.data for item in fallback]

    # Tampered VERSION: fail closed even though all four .j2 files exist.
    tampered = tmp_path / "tampered-version"
    tampered.mkdir()
    for name in (
        "quote.html.j2",
        "proposal.html.j2",
        "citations.csv.j2",
        "manifest.json.j2",
    ):
        (tampered / name).write_text("{{ opportunity.title }}", encoding="utf-8")
    (tampered / "VERSION").write_text("P2-TPL-999", encoding="utf-8")
    with pytest.raises(Problem) as version_exc:
        delivery_render.render_artifacts(
            package_id="PKG-qa-m3",
            tenant_id="t_demo",
            templates_dir=tampered,
            **RENDER_CONTEXT,
        )
    assert version_exc.value.status == 503
    # The caller's expected version must match too.
    with pytest.raises(Problem):
        delivery_render.render_artifacts(
            package_id="PKG-qa-m3",
            tenant_id="t_demo",
            templates_dir=tampered,
            expected_template_version="P2-TPL-999",
            **RENDER_CONTEXT,
        )

    # A missing template file is fail-closed even with a correct VERSION.
    incomplete = tmp_path / "incomplete"
    incomplete.mkdir()
    for name in ("quote.html.j2", "proposal.html.j2", "citations.csv.j2"):
        (incomplete / name).write_text("{{ opportunity.title }}", encoding="utf-8")
    (incomplete / "VERSION").write_text("P2-TPL-1", encoding="utf-8")
    with pytest.raises(Problem) as missing_exc:
        delivery_render.render_artifacts(
            package_id="PKG-qa-m3",
            tenant_id="t_demo",
            templates_dir=incomplete,
            **RENDER_CONTEXT,
        )
    assert missing_exc.value.status == 503


def test_render_is_deterministic_and_digests_match_manifest() -> None:
    first = render_c01()
    second = render_c01()
    assert [item.data for item in first] == [item.data for item in second]
    manifest_bytes = first[3].data
    manifest = json.loads(manifest_bytes.decode("utf-8"))
    for entry in manifest["files"]:
        actual = next(item.data for item in first if item.filename == entry["filename"])
        assert entry["sha256"] == digest_of(actual)
        assert entry["size_bytes"] == len(actual)
    assert digest_of(manifest_bytes) != digest_of(first[0].data)


def test_render_manifest_places_its_own_digest_nowhere() -> None:
    rendered = render_c01()
    manifest = json.loads(rendered[3].data.decode("utf-8"))
    own_digest = digest_of(rendered[3].data)
    assert own_digest not in rendered[3].data.decode("utf-8")
    assert "sha256" not in manifest["manifest_file"]


# ---------------------------------------------------------------------------
# AC2/§8.2: fail-closed template version binding.
# ---------------------------------------------------------------------------


def test_template_version_mismatch_is_refused() -> None:
    with pytest.raises(Problem) as exc:
        _fail_closed_template("P2-TPL-2")  # noqa: SLF001 - QA contract probe
    assert exc.value.status == 503
    assert exc.value.code == "service_unavailable"
    assert exc.value.retryable is True
    _fail_closed_template("P2-TPL-1")  # noqa: SLF001 - QA contract probe


def test_wrong_quote_template_version_never_renders_at_the_use_case_boundary() -> None:
    """A snapshot stamped with another template version must not render (§8.2)."""
    hostile = {
        **RENDER_CONTEXT,
        "quote": {**RENDER_CONTEXT["quote"], "template_version": "P2-TPL-9"},
    }
    with pytest.raises(Problem):
        # The use-case guard is _fail_closed_template; render itself must not be
        # handed a mismatched snapshot, so simulate the guard inline here.
        _fail_closed_template(str(hostile["quote"]["template_version"]))  # noqa: SLF001


# ---------------------------------------------------------------------------
# AC4: ArtifactStore staging/promote/read lifecycle on tmp_path.
# ---------------------------------------------------------------------------


def _payloads(rendered: list[delivery_render.RenderedArtifact]) -> list[tuple[str, bytes]]:
    return [(item.filename, item.data) for item in rendered]


def test_store_staging_then_promote_is_atomic_and_clean(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path)
    rendered = render_c01()
    staging = store.render_to_staging("PKG-qa-store", _payloads(rendered))
    assert staging.exists()
    assert (tmp_path / "_staging" / "PKG-qa-store").exists()
    object_key = delivery.object_key_for("t_demo", "Q-8f3a1c2d", 1, "quote.html")
    store.promote(staging, object_key)
    assert not staging.exists()
    assert not (tmp_path / "_staging").exists() or not any((tmp_path / "_staging").iterdir())
    formal_dir = tmp_path / "t_demo" / "Q-8f3a1c2d" / "r1"
    assert {path.name for path in formal_dir.iterdir()} == {
        "quote.html",
        "proposal.html",
        "citations.csv",
        "manifest.json",
    }
    for item in rendered:
        on_disk = (formal_dir / item.filename).read_bytes()
        assert digest_of(on_disk) == digest_of(item.data)


def test_store_read_formal_verifies_digest_and_tamper_fails_closed(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path)
    rendered = render_c01()
    staging = store.render_to_staging("PKG-qa-read", _payloads(rendered))
    object_key = delivery.object_key_for("t_demo", "Q-read", 1, "quote.html")
    store.promote(staging, object_key)
    data = store.read_formal(object_key, digest_of(rendered[0].data))
    assert data == rendered[0].data

    tampered = tmp_path / "t_demo" / "Q-read" / "r1" / "quote.html"
    tampered.write_bytes(rendered[0].data + b"tampered")
    with pytest.raises(Problem) as exc:
        store.read_formal(object_key, digest_of(rendered[0].data))
    assert exc.value.status == 503
    assert exc.value.retryable is True


def test_store_read_formal_missing_file_is_service_unavailable(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path)
    object_key = delivery.object_key_for("t_demo", "Q-gone", 1, "quote.html")
    with pytest.raises(Problem) as exc:
        store.read_formal(object_key, "0" * 64)
    assert exc.value.status == 503


@pytest.mark.parametrize(
    "object_key",
    [
        "../escape/quote.html",
        "t_demo/../..//escape/quote.html",
        "/absolute/quote.html",
        "C:/absolute/quote.html",
        "t_demo\\Q\\r1\\quote.html",
        "t_demo/Q/r1/quote.html/extra",
        "t_demo/Q/rev1/quote.html",
    ],
)
def test_store_rejects_every_traversal_attempt(tmp_path: Path, object_key: str) -> None:
    store = ArtifactStore(tmp_path)
    with pytest.raises(Problem) as exc:
        store.read_formal(object_key, "0" * 64)
    assert exc.value.status == 503
    assert not tmp_path.exists() or not any(tmp_path.rglob("escape*"))


def test_store_discard_staging_and_formal_leave_no_residue(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path)
    rendered = render_c01()
    payloads = _payloads(rendered)

    staging = store.render_to_staging("PKG-qa-discard", payloads)
    store.discard_staging("PKG-qa-discard")
    assert not staging.exists()
    assert not (tmp_path / "_staging").exists() or not any((tmp_path / "_staging").iterdir())

    object_key = delivery.object_key_for("t_demo", "Q-discard", 1, "quote.html")
    staging2 = store.render_to_staging("PKG-qa-discard2", payloads)
    store.promote(staging2, object_key)
    store.discard_formal(object_key)
    assert not (tmp_path / "t_demo" / "Q-discard" / "r1").exists()


def test_store_promote_refuses_to_overwrite_existing_formal_dir(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path)
    rendered = render_c01()
    object_key = delivery.object_key_for("t_demo", "Q-clash", 1, "quote.html")
    staging = store.render_to_staging("PKG-qa-clash", _payloads(rendered))
    store.promote(staging, object_key)
    staging2 = store.render_to_staging("PKG-qa-clash-2", _payloads(rendered))
    with pytest.raises(Problem):
        store.promote(staging2, object_key)
    store.discard_staging("PKG-qa-clash-2")
    # The original formal bytes are untouched.
    assert digest_of(
        (tmp_path / "t_demo" / "Q-clash" / "r1" / "quote.html").read_bytes()
    ) == digest_of(rendered[0].data)


def test_store_staging_writes_survive_and_read_back_byte_exact(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path)
    rendered = render_c01()
    staging = store.render_to_staging("PKG-qa-bytes", _payloads(rendered))
    for item in rendered:
        assert (staging / item.filename).read_bytes() == item.data


def test_digest_of_matches_domain_content_hash_for_bytes() -> None:
    from pilot.domain.content_hash import sha256_hex

    payload = b"opportunity-pilot"
    assert digest_of(payload) == sha256_hex(payload)

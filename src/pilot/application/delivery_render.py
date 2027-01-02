"""Frozen delivery renderers for E09 (P2-TPL-1).

The renderer lives in the application layer, so ``src/pilot/web/**`` stays
untouched by this slice. Two loading modes (M3):

- ``templates_dir`` exists (the merged ``feat/p2-t14`` runtime): templates load
  from ``src/pilot/web/templates/artifacts/`` via ``FileSystemLoader`` and the
  ``VERSION`` file must equal ``P2-TPL-1`` or rendering fails closed (503).
- ``templates_dir`` missing (this branch before the FE merge): the embedded
  literal templates below act as the fallback.

Escaping is contract §8.5 exact: HTML templates go through Jinja2 with an
explicit name-based check (``_autoescape_html``, which covers the ``.j2``
suffix that ``select_autoescape`` misses); ``citations.csv``/``manifest.json``
bytes come straight from the pure domain serializers (RFC 4180 quoting and
``json.dumps(sort_keys, indent=2)``) and are never HTML-escaped (H3). The
render context is the approved quote snapshot only — no review notes,
approvals, rejections, costs, memories, other-tenant data or paths.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jinja2 import DictLoader, Environment, FileSystemLoader

from pilot.application.errors import unavailable
from pilot.domain import delivery, reference_data
from pilot.domain.content_hash import sha256_hex

__all__ = [
    "DEFAULT_ARTIFACTS_TEMPLATE_DIR",
    "RenderedArtifact",
    "TEMPLATE_VERSION",
    "render_artifacts",
]

TEMPLATE_VERSION = reference_data.TEMPLATE_VERSION
DEFAULT_ARTIFACTS_TEMPLATE_DIR = (
    Path(__file__).resolve().parent.parent / "web" / "templates" / "artifacts"
)

_QUOTE_HTML_TEMPLATE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>正式报价单 · {{ opportunity.title }}</title>
<style>
:root { font-family: system-ui, sans-serif; }
body { margin: 0 auto; max-width: 56rem; padding: 2rem; color: #1c2430; }
h1 { font-size: 1.4rem; margin: 0 0 .25rem; }
h2 { font-size: 1.05rem; margin: 1.75rem 0 .5rem; }
.meta, .fineprint { color: #5b6675; font-size: .85rem; }
table { border-collapse: collapse; width: 100%; margin: .5rem 0; }
th, td { border: 1px solid #d5dbe3; padding: .4rem .6rem; font-size: .9rem; text-align: right; }
th:first-child, td:first-child { text-align: left; }
tfoot td { font-weight: 600; }
.fineprint { margin-top: 1.5rem; line-height: 1.6; }
</style>
</head>
<body>
<h1>正式报价单</h1>
<p class="meta">客户项目：{{ opportunity.title }}
（客户编号 {{ opportunity.account_id }} · 商机 {{ opportunity.id }}）</p>
<p class="meta">报价编号 {{ quote.quote_id }} · 版本 r{{ quote.revision }}
· 内容摘要 {{ quote.content_hash }}</p>
<p class="meta">价表版本 {{ quote.price_version }} · 知识发布 {{ quote.release_id }}
· 模板版本 {{ quote.template_version }} · 币种 {{ quote.currency }}</p>
<h2>报价明细</h2>
<table>
<thead><tr>
<th>产品</th><th>SKU</th><th>数量</th><th>未税单价</th>
<th>未税小计</th><th>折后净额</th><th>税额</th><th>含税金额</th>
</tr></thead>
<tbody>
{% for line in quote.lines -%}
<tr>
<td>{{ line.name }}</td><td>{{ line.sku }}</td><td>{{ line.qty }}</td>
<td>{{ line.unit_price_excl_tax }}</td><td>{{ line.line_subtotal_excl_tax }}</td>
<td>{{ line.net }}</td><td>{{ line.tax }}</td><td>{{ line.gross }}</td>
</tr>
{% endfor -%}
</tbody>
<tfoot>
<tr><td colspan="4">未税合计</td><td colspan="2">{{ quote.subtotal_excl_tax }}</td>
<td colspan="2">{{ quote.net_total }}</td></tr>
<tr><td colspan="4">税额合计（税率 {{ quote.tax_rate }}）</td>
<td colspan="4">{{ quote.tax_total }}</td></tr>
<tr><td colspan="4">含税总额</td><td colspan="4">{{ quote.gross_total }}</td></tr>
<tr><td colspan="4">预算（含税）</td><td colspan="4">{{ quote.budget_incl_tax }}</td></tr>
<tr><td colspan="4">折扣率</td><td colspan="4">{{ quote.discount_rate }}</td></tr>
</tfoot>
</table>
<p class="meta">报价有效期至 {{ quote.valid_until }}。
审批策略版本 {{ quote.approval_policy_version }}。</p>
<p class="fineprint">本文件按批准快照冻结渲染，金额与内容摘要逐分一致。
配套交付物：实施方案（proposal.html）、客户可见引用清单（citations.csv）、
文件清单（manifest.json）。演示有效期/合成规则，非真实财务政策。</p>
</body>
</html>
"""

_PROPOSAL_HTML_TEMPLATE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>实施方案 · {{ opportunity.title }}</title>
<style>
:root { font-family: system-ui, sans-serif; }
body { margin: 0 auto; max-width: 56rem; padding: 2rem; color: #1c2430; }
h1 { font-size: 1.4rem; margin: 0 0 .25rem; }
h2 { font-size: 1.05rem; margin: 1.75rem 0 .5rem; }
.meta, .fineprint { color: #5b6675; font-size: .85rem; }
table { border-collapse: collapse; width: 100%; margin: .5rem 0; }
th, td { border: 1px solid #d5dbe3; padding: .4rem .6rem; font-size: .9rem; text-align: right; }
th:first-child, td:first-child { text-align: left; }
ul { padding-left: 1.25rem; }
li { margin: .2rem 0; font-size: .9rem; }
.fineprint { margin-top: 1.5rem; line-height: 1.6; }
</style>
</head>
<body>
<h1>实施方案</h1>
<p class="meta">客户项目：{{ opportunity.title }}
（客户编号 {{ opportunity.account_id }} · 商机 {{ opportunity.id }}）</p>
<p class="meta">报价编号 {{ quote.quote_id }} · 版本 r{{ quote.revision }}
· 方案版本 r{{ proposal.revision }} · 知识发布 {{ proposal.release_id }}</p>
<p class="meta">需求版本 r{{ requirement.revision }}
· 各园区读头 {{ requirement.site_readers | join(' / ') }}
· 合计 {{ requirement.readers_total }} 个</p>
<h2>配置方案</h2>
<table>
<thead><tr>
<th>序号</th><th>产品</th><th>SKU</th><th>数量</th><th>单位</th><th>数量依据</th>
</tr></thead>
<tbody>
{% for line in proposal.lines -%}
<tr>
<td>{{ line.line_no }}</td><td>{{ line.name }}</td><td>{{ line.sku }}</td>
<td>{{ line.qty }}</td><td>{{ line.unit }}</td><td>{{ line.basis }}</td>
</tr>
{% endfor -%}
</tbody>
</table>
<h2>部署范围</h2>
<ul>
<li>统一管理平台：{{ '包含' if requirement.needs_platform else '不包含' }}</li>
<li>安装调试服务：{{ '包含' if requirement.needs_install else '不包含' }}</li>
</ul>
<h2>配置依据（客户可见引用）</h2>
<ul>
{% for citation in citations -%}
<li>{{ citation.title }}（{{ citation.release_id }} · {{ citation.document_id }}）
第 {{ citation.page }} 页第 {{ citation.paragraph }} 段：{{ citation.quote }}</li>
{% endfor -%}
</ul>
<p class="fineprint">本文件按批准快照冻结渲染。
配套交付物：正式报价单（quote.html）、客户可见引用清单（citations.csv）、
文件清单（manifest.json）。演示有效期/合成规则，非真实财务政策。</p>
</body>
</html>
"""

_TEMPLATES: dict[str, str] = {
    "quote.html.j2": _QUOTE_HTML_TEMPLATE,
    "proposal.html.j2": _PROPOSAL_HTML_TEMPLATE,
}

_DISK_TEMPLATES: tuple[str, ...] = (
    "quote.html.j2",
    "proposal.html.j2",
    "citations.csv.j2",
    "manifest.json.j2",
)


def _autoescape_html(template_name: str | None) -> bool:
    """Escape only HTML-ish templates, including the ``.j2`` suffix (H3/fix-1).

    ``select_autoescape`` matches the *final* extension, so ``quote.html.j2``
    never hits ``html`` — an XSS regression QA caught. The domain serializers
    own the CSV/JSON bytes, which never pass through Jinja2 at all.
    """
    if not template_name:
        return False
    return template_name.endswith((".html", ".htm", ".xml", ".html.j2", ".htm.j2", ".xml.j2"))


def _resolve_environment(templates_dir: Path | None, expected_template_version: str) -> Environment:
    """Fail-closed template source selection with VERSION binding (M3).

    A template directory (the merged runtime, or an injected path for tests)
    must contain all four ``.j2`` files plus a ``VERSION`` file equal to both
    the frozen constant and the caller's expected version; anything else is a
    503. Without a directory the embedded fallback templates render with the
    same autoescape policy.
    """
    directory = DEFAULT_ARTIFACTS_TEMPLATE_DIR if templates_dir is None else templates_dir
    if directory.is_dir():
        for name in _DISK_TEMPLATES:
            if not (directory / name).is_file():
                raise unavailable()
        version_file = directory / "VERSION"
        try:
            version = version_file.read_text(encoding="utf-8").strip()
        except OSError:
            raise unavailable() from None
        if version != TEMPLATE_VERSION or version != expected_template_version:
            raise unavailable()
        return Environment(
            loader=FileSystemLoader(str(directory)),
            autoescape=_autoescape_html,
            trim_blocks=True,
            lstrip_blocks=True,
        )
    return Environment(
        loader=DictLoader(_TEMPLATES),
        autoescape=_autoescape_html,
        trim_blocks=True,
        lstrip_blocks=True,
    )


@dataclass(frozen=True)
class RenderedArtifact:
    """One rendered formal file plus its real digest inputs."""

    kind: str
    filename: str
    content_type: str
    data: bytes


def _site_readers(requirement: dict[str, Any]) -> list[int]:
    readers = requirement.get("site_readers")
    return [int(item) for item in readers] if isinstance(readers, list) else []


def render_artifacts(
    *,
    package_id: str,
    tenant_id: str,
    opportunity: dict[str, Any],
    requirement: dict[str, Any],
    proposal: dict[str, Any],
    quote: dict[str, Any],
    citations: list[dict[str, object]],
    generated_at: str,
    templates_dir: Path | None = None,
    expected_template_version: str = TEMPLATE_VERSION,
) -> list[RenderedArtifact]:
    """Render the four formal artifacts from the approved snapshot, in fixed order.

    Order: QUOTE → PROPOSAL → CITATIONS → MANIFEST. HTML templates render
    through Jinja2 with file-extension autoescape; ``citations.csv`` and
    ``manifest.json`` are the pure domain serializer bytes (RFC 4180 and
    sorted/indented JSON, never HTML-escaped). The manifest carries the real
    SHA-256 digests and byte sizes of the first three renders. Template-version
    binding is fail-closed: the caller's snapshot version and any on-disk
    ``VERSION`` must equal ``TEMPLATE_VERSION``.
    """
    if str(quote["template_version"]) != TEMPLATE_VERSION:
        raise unavailable()
    env = _resolve_environment(templates_dir, expected_template_version)
    context: dict[str, Any] = {
        "schema_version": "p2-artifact-v1",
        "template_version": TEMPLATE_VERSION,
        "generated_at": generated_at,
        "package_id": package_id,
        "tenant_id": tenant_id,
        "opportunity": opportunity,
        "requirement": {
            **requirement,
            "site_readers": _site_readers(requirement),
        },
        "proposal": proposal,
        "quote": quote,
        "citations": citations,
    }
    rendered: dict[str, bytes] = {}
    for spec in delivery.ARTIFACT_SPECS:
        if spec.kind == "MANIFEST":
            continue
        if spec.kind == "CITATIONS":
            rendered[spec.kind] = delivery.citations_csv_bytes(citations)
            continue
        rendered[spec.kind] = (
            env.get_template(f"{spec.filename}.j2").render(**context).encode("utf-8")
        )

    files = [
        delivery.ManifestFileEntry(
            kind=spec.kind,
            format=spec.format,
            filename=spec.filename,
            sha256=sha256_hex(rendered[spec.kind]),
            size_bytes=len(rendered[spec.kind]),
            content_type=spec.content_type,
        )
        for spec in delivery.ARTIFACT_SPECS
        if spec.kind != "MANIFEST"
    ]
    manifest = delivery.build_manifest(
        package_id=package_id,
        tenant_id=tenant_id,
        opportunity_id=str(opportunity["id"]),
        quote_id=str(quote["quote_id"]),
        quote_revision=int(quote["revision"]),
        content_hash=str(quote["content_hash"]),
        template_version=str(quote["template_version"]),
        price_version=str(quote["price_version"]),
        release_id=str(quote["release_id"]),
        approval_policy_version=str(quote["approval_policy_version"]),
        currency=str(quote["currency"]),
        gross_total=str(quote["gross_total"]),
        generated_at=generated_at,
        files=files,
    )
    rendered["MANIFEST"] = delivery.manifest_json_bytes(manifest)
    return [
        RenderedArtifact(
            kind=spec.kind,
            filename=spec.filename,
            content_type=spec.content_type,
            data=rendered[spec.kind],
        )
        for spec in delivery.ARTIFACT_SPECS
    ]

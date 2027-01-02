"""Frozen delivery HTML renderers for E09 (P2-TPL-1).

The renderer lives in the application layer and embeds the four artifact
templates as literals, so ``src/pilot/web/**`` stays untouched (T14-BE red
line) and the delivered bytes cannot drift with page-template edits. Every
HTML variable goes through Jinja2 with ``autoescape=True``; CSV/JSON are
serialized by the pure domain module. The render context is the approved
quote snapshot only — no review notes, approvals, rejections, costs,
memories, other-tenant data or filesystem paths.
"""

from dataclasses import dataclass
from typing import Any

from jinja2 import DictLoader, Environment

from pilot.domain import delivery, reference_data
from pilot.domain.content_hash import sha256_hex

__all__ = [
    "RenderedArtifact",
    "TEMPLATE_VERSION",
    "render_artifacts",
]

TEMPLATE_VERSION = reference_data.TEMPLATE_VERSION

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

# Jinja2 `tojson` is unsafe here: the manifest contract demands sorted keys,
# two-space indent and a trailing newline (§8.3), so the domain module renders
# the exact bytes and this template only inserts the frozen JSON text.
_MANIFEST_JSON_TEMPLATE = "{{ manifest_json }}"

# CSV is serialized by the pure domain module (RFC 4180 quoting, CRLF rows);
# the template exists so every artifact flows through the same render plan.
_CITATIONS_CSV_TEMPLATE = "{{ citations_csv }}"

_TEMPLATES: dict[str, str] = {
    "artifacts/quote.html.j2": _QUOTE_HTML_TEMPLATE,
    "artifacts/proposal.html.j2": _PROPOSAL_HTML_TEMPLATE,
    "artifacts/citations.csv.j2": _CITATIONS_CSV_TEMPLATE,
    "artifacts/manifest.json.j2": _MANIFEST_JSON_TEMPLATE,
}

_ENV = Environment(
    loader=DictLoader(_TEMPLATES),
    autoescape=True,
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
) -> list[RenderedArtifact]:
    """Render the four formal artifacts from the approved snapshot, in fixed order.

    Order: QUOTE → PROPOSAL → CITATIONS → MANIFEST. The manifest carries the real
    SHA-256 digests and byte sizes of the first three renders; manifest bytes are
    rendered last from that object (§8.3/§8.4). Template-version binding is the
    caller's fail-closed duty: ``quote["template_version"]`` must equal
    ``TEMPLATE_VERSION`` before rendering is attempted.
    """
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
    rendered_citations_text = delivery.citations_csv_bytes(citations).decode("utf-8")
    for spec in delivery.ARTIFACT_SPECS:
        template_name = f"artifacts/{spec.filename}.j2"
        if spec.kind == "MANIFEST":
            continue
        if spec.kind == "CITATIONS":
            # CSV bytes come from the pure domain serializer (RFC 4180); the
            # template placeholder receives the exact text so every artifact
            # flows through the same render plan.
            context["citations_csv"] = rendered_citations_text
            template = _ENV.get_template(template_name)
            rendered[spec.kind] = template.render(**context).encode("utf-8")
            continue
        rendered[spec.kind] = _ENV.get_template(template_name).render(**context).encode("utf-8")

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

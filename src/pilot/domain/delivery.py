"""E09 delivery domain rules: artifact plan, citation whitelist and manifest shape.

Pure Python (stdlib + pilot.domain only): no FastAPI/Pydantic/SQLAlchemy/psycopg.
The four formal artifacts, their filenames, content types and fixed order are the
frozen P2 contract (``docs/04-api/02-P2-sales-loop.md`` §8.1 / AC2); every render
consumes the approved quote snapshot only.
"""

import json
from dataclasses import dataclass

from pilot.domain import reference_data
from pilot.domain.pricing import format_money

__all__ = [
    "ARTIFACT_SPECS",
    "ArtifactSpec",
    "ManifestFileEntry",
    "build_manifest",
    "citations_csv_bytes",
    "delivery_state_error",
    "manifest_json_bytes",
    "object_key_for",
    "object_key_segments",
    "validate_object_key",
    "visible_citations",
]

MANIFEST_SCHEMA_VERSION = "p2-manifest-v1"

_SEGMENTS = ("tenant_id", "quote_id", "quote_rev", "filename")
_SEGMENT_CHARS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.:-")


def _check_segment(segment: str) -> None:
    if not segment or any(ch not in _SEGMENT_CHARS for ch in segment):
        raise ValueError("object key segment is outside the allowed charset")


@dataclass(frozen=True)
class ArtifactSpec:
    """One formal artifact: kind/format/filename/content_type are server-owned."""

    kind: str
    format: str
    filename: str
    content_type: str


# Fixed order, names and content types per contract §8.1; the artifacts table
# check constraint (ck_artifacts_kind_format) enforces the same mapping.
ARTIFACT_SPECS: tuple[ArtifactSpec, ...] = (
    ArtifactSpec("QUOTE", "html", "quote.html", "text/html; charset=utf-8"),
    ArtifactSpec("PROPOSAL", "html", "proposal.html", "text/html; charset=utf-8"),
    ArtifactSpec("CITATIONS", "csv", "citations.csv", "text/csv; charset=utf-8"),
    ArtifactSpec("MANIFEST", "json", "manifest.json", "application/json; charset=utf-8"),
)

SPECS_BY_KIND: dict[str, ArtifactSpec] = {spec.kind: spec for spec in ARTIFACT_SPECS}


@dataclass(frozen=True)
class ManifestFileEntry:
    """A ``files`` row of manifest.json: one of the three rendered artifacts."""

    kind: str
    format: str
    filename: str
    sha256: str
    size_bytes: int
    content_type: str


def delivery_state_error(status: str) -> str | None:
    """Error code blocking E09 generation for a quote row, or None when allowed.

    Only the latest revision in APPROVED/DELIVERED may deliver (AC1); every other
    state maps onto the frozen §2.4 codes.
    """
    if status in {"APPROVED", "DELIVERED"}:
        return None
    if status in {"DRAFT", "IN_REVIEW"}:
        return "not_approved"
    if status == "REJECTED":
        return "quote_rejected"
    if status == "EXPIRED":
        return "quote_expired"
    if status in {"SUPERSEDED", "CANCELLED"}:
        return "version_superseded"
    return "state_conflict"


def visible_citations(raw: object) -> list[dict[str, object]]:
    """Customer-visible citations only: the frozen K1 whitelist, never D1@1.

    Filters the approved proposal snapshot down to the active K1 documents and
    sorts by ``(release_id, document_id)``. Fails closed (empty result) when the
    snapshot is missing either whitelisted document, so a corrupted snapshot can
    never render an incomplete evidence list.
    """
    whitelist = set(reference_data.K1_ACTIVE_DOCUMENTS)
    kept: dict[str, dict[str, object]] = {}
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue
            document_id = item.get("document_id")
            release_id = item.get("release_id")
            if (
                not isinstance(document_id, str)
                or not isinstance(release_id, str)
                or document_id not in whitelist
                or release_id != reference_data.RELEASE_ID
            ):
                continue
            kept.setdefault(
                document_id,
                {
                    "document_id": document_id,
                    "release_id": release_id,
                    "title": item.get("title"),
                    "page": item.get("page"),
                    "paragraph": item.get("paragraph"),
                    "quote": item.get("quote"),
                },
            )
    missing = whitelist - set(kept)
    if missing:
        return []
    return [kept[document_id] for document_id in reference_data.K1_ACTIVE_DOCUMENTS]


def _csv_field(value: object) -> str:
    """RFC 4180 field: quotes doubled when the text contains quote/comma/CR/LF."""
    text = str(value)
    if any(ch in text for ch in ('"', ",", "\r", "\n")):
        return '"' + text.replace('"', '""') + '"'
    return text


def citations_csv_bytes(citations: list[dict[str, object]]) -> bytes:
    """RFC 4180 CSV with the frozen header, UTF-8 without BOM, CRLF rows."""
    header = ("release_id", "document_id", "title", "page", "paragraph", "quote")
    lines = [",".join(_csv_field(cell) for cell in header)]
    for item in citations:
        cells = (
            item["release_id"],
            item["document_id"],
            item["title"],
            item["page"],
            item["paragraph"],
            item["quote"],
        )
        lines.append(",".join(_csv_field(cell) for cell in cells))
    return ("\r\n".join(lines) + "\r\n").encode("utf-8")


def build_manifest(
    *,
    package_id: str,
    tenant_id: str,
    opportunity_id: str,
    quote_id: str,
    quote_revision: int,
    content_hash: str,
    template_version: str,
    price_version: str,
    release_id: str,
    approval_policy_version: str,
    currency: str,
    gross_total: str,
    generated_at: str,
    files: list[ManifestFileEntry],
) -> dict[str, object]:
    """``p2-manifest-v1`` object: three rendered files plus a self-descriptor.

    ``files`` carries each rendered file's real SHA-256 and byte size;
    ``manifest_file`` identifies the manifest itself without a self digest.
    """
    return {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "package_id": package_id,
        "tenant_id": tenant_id,
        "opportunity_id": opportunity_id,
        "quote_id": quote_id,
        "quote_revision": quote_revision,
        "content_hash": content_hash,
        "status": "FORMAL",
        "template_version": template_version,
        "price_version": price_version,
        "release_id": release_id,
        "approval_policy_version": approval_policy_version,
        "currency": currency,
        "gross_total": gross_total,
        "generated_at": generated_at,
        "files": [
            {
                "kind": entry.kind,
                "format": entry.format,
                "filename": entry.filename,
                "sha256": entry.sha256,
                "size_bytes": entry.size_bytes,
                "content_type": entry.content_type,
            }
            for entry in files
        ],
        "manifest_file": {
            "kind": SPECS_BY_KIND["MANIFEST"].kind,
            "format": SPECS_BY_KIND["MANIFEST"].format,
            "filename": SPECS_BY_KIND["MANIFEST"].filename,
            "content_type": SPECS_BY_KIND["MANIFEST"].content_type,
        },
    }


def manifest_json_bytes(manifest: dict[str, object]) -> bytes:
    """Stable manifest bytes: sorted keys, two-space indent, trailing newline."""
    text = json.dumps(manifest, sort_keys=True, ensure_ascii=False, indent=2) + "\n"
    return text.encode("utf-8")


def format_gross(gross_total: object) -> str:
    """Manifest ``gross_total`` as fixed 2-decimal text from the frozen snapshot."""
    return format_money(gross_total)  # type: ignore[arg-type]


def object_key_segments(tenant_id: str, quote_id: str, quote_rev: int, filename: str) -> list[str]:
    """The four canonical object-key segments, charset-validated (AC4)."""
    segments = [tenant_id, quote_id, f"r{quote_rev}", filename]
    if len(segments) != len(_SEGMENTS):
        raise ValueError("object key must have exactly four segments")
    for segment in segments:
        _check_segment(segment)
    return segments


def object_key_for(tenant_id: str, quote_id: str, quote_rev: int, filename: str) -> str:
    """DB-stored relative object key ``{tenant}/{quote}/r{rev}/{filename}``."""
    return "/".join(object_key_segments(tenant_id, quote_id, quote_rev, filename))


def validate_object_key(object_key: str) -> list[str]:
    """Validate a stored object key before any filesystem access (AC4/AC5)."""
    if "\\" in object_key or object_key.startswith("/"):
        raise ValueError("object key contains a forbidden separator")
    segments = object_key.split("/")
    if len(segments) != len(_SEGMENTS):
        raise ValueError("object key must have exactly four segments")
    if not segments[2].startswith("r") or not segments[2][1:].isdigit():
        raise ValueError("revision segment must be r<number>")
    for segment in segments:
        _check_segment(segment)
    return segments

"""E09 delivery use cases: generate the formal package and authorize downloads.

Contract anchors (``docs/04-api/02-P2-sales-loop.md``): §2.2.10 endpoints,
§2.3 permission matrix, §5.3 lock order ``quotes -> review_rounds ->
review_tasks -> delivery_packages -> artifacts``, §5.4 lazy expiry on the
database clock, §6 idempotency (live authorization before any replay), §7.2
audit catalog, §8 delivery package and local storage. The /web pages
(T14-FE W11–W13) reuse these use cases verbatim.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import uuid4

import sqlalchemy as sa
from pydantic import BaseModel, ConfigDict, Field, StrictInt
from sqlalchemy import Connection, insert, select, update

from pilot.adapters.artifact_store import ArtifactStore, digest_of
from pilot.adapters.tables import (
    artifacts,
    delivery_packages,
    opportunities,
    proposals,
    quote_lines,
    quotes,
    requirements,
    review_decisions,
    review_rounds,
    review_tasks,
)
from pilot.application import audit, delivery_render, errors, expiry, idempotency, lifecycle
from pilot.application.context import Member
from pilot.application.errors import (
    content_hash_mismatch,
    forbidden,
    not_found,
    unavailable,
    version_mismatch,
)
from pilot.application.serialization import iso_z
from pilot.application.validation import parse_model
from pilot.domain import delivery, pricing, states

__all__ = [
    "ArtifactDownload",
    "DeliveryRequest",
    "PackageResult",
    "generate_package",
    "package_manifest",
    "read_download",
]

_GENERATE_OPERATION = "artifact.generate"
_GENERATE_ROUTE = "/v1/quotes/{quote_id}/artifacts"
_HASH_PATTERN = r"^[0-9a-f]{64}$"


class DeliveryRequest(BaseModel):
    """E09 generate body: the revision and snapshot hash being delivered."""

    model_config = ConfigDict(extra="forbid")
    revision: StrictInt = Field(ge=1)
    content_hash: str = Field(pattern=_HASH_PATTERN)


@dataclass(frozen=True)
class PackageResult:
    status_code: int
    body: dict[str, Any]


@dataclass(frozen=True)
class ArtifactDownload:
    """Verified formal bytes ready for a streaming 200 response."""

    body: dict[str, Any]
    data: bytes


def _snapshot_line(row: Mapping[Any, Any]) -> dict[str, Any]:
    return {
        "line_no": int(row["line_no"]),
        "sku": str(row["sku"]),
        "name": str(row["name"]),
        "qty": int(row["qty"]),
        "unit_price_excl_tax": pricing.format_money(row["unit_price_excl_tax"]),
        "line_subtotal_excl_tax": pricing.format_money(row["line_subtotal_excl_tax"]),
        "net": pricing.format_money(row["net"]),
        "tax": pricing.format_money(row["tax"]),
        "gross": pricing.format_money(row["gross"]),
    }


def _latest_approved_round(
    conn: Connection, tenant_id: str, quote_id: str, quote_rev: int
) -> Mapping[Any, Any] | None:
    rr = review_rounds.c
    return (
        conn.execute(
            select(review_rounds)
            .where(
                rr.tenant_id == tenant_id,
                rr.quote_id == quote_id,
                rr.quote_rev == quote_rev,
                rr.status == states.ReviewRoundStatus.APPROVED.value,
            )
            .order_by(rr.round_no.desc())
            .limit(1)
        )
        .mappings()
        .first()
    )


def _round_fully_approved(conn: Connection, tenant_id: str, round_row: Mapping[Any, Any]) -> bool:
    """The round's every required role holds an APPROVED task whose decision
    matches the round content hash (AC1 anti-bypass)."""
    rt = review_tasks.c
    rd = review_decisions.c
    required_roles = list(round_row["required_roles"])
    approved: dict[str, str] = {}
    for task in conn.execute(
        select(rt.required_role, rt.id).where(
            rt.tenant_id == tenant_id,
            rt.round_id == str(round_row["id"]),
            rt.status == states.ReviewTaskStatus.APPROVED.value,
        )
    ).all():
        approved[str(task.required_role)] = str(task.id)
    if set(approved) != set(required_roles):
        return False
    for task_id in approved.values():
        decision = (
            conn.execute(
                select(rd.content_hash, rd.verdict).where(
                    rd.tenant_id == tenant_id,
                    rd.task_id == task_id,
                )
            )
            .mappings()
            .first()
        )
        if (
            decision is None
            or str(decision["verdict"]) != states.ReviewVerdict.APPROVE.value
            or str(decision["content_hash"]) != str(round_row["content_hash"])
        ):
            return False
    return True


def _formal_package(
    conn: Connection, tenant_id: str, quote_id: str, quote_rev: int
) -> Mapping[Any, Any] | None:
    dp = delivery_packages.c
    return (
        conn.execute(
            select(delivery_packages)
            .where(
                dp.tenant_id == tenant_id,
                dp.quote_id == quote_id,
                dp.quote_rev == quote_rev,
                dp.status == states.DeliveryStatus.FORMAL.value,
            )
            .limit(1)
        )
        .mappings()
        .first()
    )


def _artifact_rows(conn: Connection, tenant_id: str, package_id: str) -> list[Mapping[Any, Any]]:
    a = artifacts.c
    rows = (
        conn.execute(
            select(artifacts)
            .where(a.tenant_id == tenant_id, a.package_id == package_id)
            .order_by(
                sa.case(
                    {
                        "QUOTE": 1,
                        "PROPOSAL": 2,
                        "CITATIONS": 3,
                        "MANIFEST": 4,
                    },
                    value=a.kind,
                    else_=5,
                ).asc()
            )
        )
        .mappings()
        .all()
    )
    return list(rows)


def _artifact_payload(row: Mapping[Any, Any], trace_id: str) -> dict[str, Any]:
    artifact_id = str(row["id"])
    return {
        "id": artifact_id,
        "kind": str(row["kind"]),
        "format": str(row["format"]),
        "filename": str(row["filename"]),
        "size_bytes": int(row["size_bytes"]),
        "digest": str(row["digest"]),
        "content_type": str(row["content_type"]),
        "download_url": f"/v1/artifacts/{artifact_id}/download",
    }


def _manifest_body(
    package_row: Mapping[Any, Any],
    artifact_payloads: list[dict[str, Any]],
) -> dict[str, Any]:
    package_id = str(package_row["id"])
    return {
        "package_id": package_id,
        "status": str(package_row["status"]),
        "quote_id": str(package_row["quote_id"]),
        "revision": int(package_row["quote_rev"]),
        "content_hash": str(package_row["content_hash"]),
        "template_version": str(package_row["manifest"].get("template_version", "")),
        "price_version": str(package_row["manifest"].get("price_version", "")),
        "release_id": str(package_row["manifest"].get("release_id", "")),
        "approval_policy_version": str(package_row["manifest"].get("approval_policy_version", "")),
        "generated_at": iso_z(package_row["generated_at"]),
        "manifest": dict(package_row["manifest"]),
        "artifacts": artifact_payloads,
    }


def _fail_closed_template(package_template: str) -> None:
    """The frozen P2-TPL-1 template must match the approved quote snapshot."""
    if package_template != delivery_render.TEMPLATE_VERSION:
        raise unavailable()


def generate_package(
    conn: Connection,
    actor: Member,
    quote_id: str,
    *,
    payload: Mapping[str, Any] | DeliveryRequest,
    idempotency_key: str,
    trace_id: str,
    artifact_store: ArtifactStore,
) -> PackageResult:
    """POST /v1/quotes/{quote_id}/artifacts — sales owner generates the formal package.

    One approved revision yields one FORMAL package with the four frozen
    artifacts (AC2/AC3). Same-key replays return the cached 201 after live
    authorization; a different key on an existing package returns 200 with the
    same manifest and no new files or audits (§6.1). Any failure rolls the
    transaction back and removes staged or promoted files (AC8).
    """
    data = parse_model(DeliveryRequest, payload)
    digest = idempotency.request_hash(
        {"revision": data.revision, "content_hash": data.content_hash}
    )
    # Live authorization BEFORE the idempotency reserve: a disabled member, a
    # role change or a transferred opportunity must never replay a stored
    # response (§6.1 step 3 / H1). §2.3: assigned reviewers on this quote get
    # the guiding 403 (they act through the decision endpoint, T12/T13
    # pattern); every other non-sales identity and a former owner get the
    # hidden 404.
    if actor.role != "sales":
        if actor.role in states.REVIEWER_ROLES:
            assigned_anywhere = conn.scalar(
                select(review_tasks.c.id).where(
                    review_tasks.c.tenant_id == actor.tenant_id,
                    review_tasks.c.assignee_id == actor.user_id,
                    review_tasks.c.quote_id == quote_id,
                )
            )
            if assigned_anywhere is not None:
                raise forbidden()
        raise not_found()
    q_gate = quotes.c
    probe = conn.execute(
        select(q_gate.opportunity_id)
        .where(q_gate.tenant_id == actor.tenant_id, q_gate.id == quote_id)
        .order_by(q_gate.rev.desc())
        .limit(1)
    ).first()
    if probe is None:
        raise not_found()
    o_gate = opportunities.c
    owned = conn.scalar(
        select(o_gate.id).where(
            o_gate.tenant_id == actor.tenant_id,
            o_gate.id == probe[0],
            o_gate.owner_id == actor.user_id,
        )
    )
    if owned is None:
        raise not_found()

    cached = idempotency.reserve(
        conn,
        actor,
        operation=_GENERATE_OPERATION,
        route=_GENERATE_ROUTE,
        resource_id=quote_id,
        key=idempotency_key,
        digest=digest,
    )
    if cached is not None:
        return PackageResult(cached.status_code, cached.body)

    # §5.3 lock order: quotes (FOR UPDATE) -> review_rounds -> review_tasks ->
    # delivery_packages -> artifacts inserts.
    q = quotes.c
    latest = (
        conn.execute(
            select(quotes)
            .where(q.tenant_id == actor.tenant_id, q.id == quote_id)
            .order_by(q.rev.desc())
            .limit(1)
            .with_for_update()
        )
        .mappings()
        .first()
    )
    if latest is None:
        raise not_found()
    quote_rev = int(latest["rev"])
    if data.revision != quote_rev:
        raise version_mismatch()
    if str(latest["content_hash"]) != data.content_hash:
        raise content_hash_mismatch()

    # §5.4 lazy expiry on the database clock, sampled after the lock (CCR-T12).
    db_now = expiry.database_now(conn)
    if expiry.quote_will_expire(conn, latest, db_now):
        # The 409 must not roll the EXPIRED state back: the caller's transaction
        # (with its idempotency placeholder) is rolled back and the expiry plus
        # its audits are committed in a short transaction of the same connection
        # before answering (T12 guard pattern / §5.3).
        lifecycle.commit_round_expiry(conn, actor, quote_id, trace_id=trace_id)
        raise errors.quote_expired()
    current = expiry.expire_quote_if_needed(conn, actor, latest, db_now=db_now, trace_id=trace_id)
    status = str(current["status"])
    state_error = delivery.delivery_state_error(status)
    if state_error is not None:
        raise errors.for_code(state_error)
    if not expiry.price_book_window_valid(conn, actor.tenant_id, db_now):
        raise errors.price_expired()

    round_row = _latest_approved_round(conn, actor.tenant_id, quote_id, quote_rev)
    if (
        round_row is None
        or str(round_row["content_hash"]) != str(current["content_hash"])
        or not _round_fully_approved(conn, actor.tenant_id, round_row)
    ):
        raise errors.not_approved()

    existing = _formal_package(conn, actor.tenant_id, quote_id, quote_rev)
    if existing is not None:
        # Different key on an existing FORMAL package: 200 same manifest, no
        # re-render, no new audit (§2.2.10 step 4 / §6.1). The 200 must be
        # stored against this key too — a reserve-only placeholder row would
        # harden into a permanent 503 on the client's legitimate retry (H1).
        rows = _artifact_rows(conn, actor.tenant_id, str(existing["id"]))
        body = _manifest_body(existing, [_artifact_payload(row, trace_id) for row in rows])
        idempotency.store(
            conn,
            actor,
            operation=_GENERATE_OPERATION,
            route=_GENERATE_ROUTE,
            resource_id=quote_id,
            key=idempotency_key,
            status_code=200,
            body=body,
        )
        return PackageResult(200, body)

    _fail_closed_template(str(current["template_version"]))

    # Frozen snapshot reads (no current price-book re-query, no re-pricing).
    opportunity_id = str(current["opportunity_id"])
    o = opportunities.c
    opportunity = (
        conn.execute(
            select(o.id, o.title, o.account_id).where(
                o.tenant_id == actor.tenant_id, o.id == opportunity_id
            )
        )
        .mappings()
        .one()
    )
    r = requirements.c
    requirement_row = (
        conn.execute(
            select(r.rev, r.fields).where(
                r.tenant_id == actor.tenant_id,
                r.opportunity_id == opportunity_id,
                r.rev == int(current["requirement_rev"]),
            )
        )
        .mappings()
        .first()
    )
    p = proposals.c
    proposal_row = (
        conn.execute(
            select(p.rev, p.release_id, p.lines).where(
                p.tenant_id == actor.tenant_id,
                p.opportunity_id == opportunity_id,
                p.rev == int(current["proposal_rev"]),
            )
        )
        .mappings()
        .first()
    )
    if requirement_row is None or proposal_row is None:
        raise unavailable()
    citations = delivery.visible_citations(
        _proposal_citations(conn, actor.tenant_id, opportunity_id, int(current["proposal_rev"]))
    )
    if not citations:
        # A corrupted snapshot missing a whitelisted K1 document must never
        # render an empty citations.csv (M1, fail-closed).
        raise unavailable()
    line_rows = (
        conn.execute(
            select(quote_lines)
            .where(
                quote_lines.c.tenant_id == actor.tenant_id,
                quote_lines.c.quote_id == quote_id,
                quote_lines.c.quote_rev == quote_rev,
            )
            .order_by(quote_lines.c.line_no.asc())
        )
        .mappings()
        .all()
    )
    if not line_rows:
        raise unavailable()

    fields = requirement_row["fields"] if isinstance(requirement_row["fields"], dict) else {}
    package_id = f"PKG-{uuid4().hex}"
    rendered = delivery_render.render_artifacts(
        package_id=package_id,
        tenant_id=actor.tenant_id,
        opportunity={
            "id": str(opportunity["id"]),
            "title": str(opportunity["title"]),
            "account_id": str(opportunity["account_id"]),
        },
        requirement={
            "revision": int(requirement_row["rev"]),
            "site_readers": fields.get("site_readers"),
            "readers_total": fields.get("readers_total"),
            "needs_platform": fields.get("needs_platform") is True,
            "needs_install": fields.get("needs_install") is True,
            "currency": str(current["currency"]),
            "budget_incl_tax": pricing.format_money(current["budget_incl_tax"]),
        },
        proposal={
            "revision": int(proposal_row["rev"]),
            "release_id": str(proposal_row["release_id"]),
            "lines": _proposal_lines_payload(proposal_row),
        },
        quote={
            "quote_id": quote_id,
            "revision": quote_rev,
            "status": status,
            "currency": str(current["currency"]),
            "price_version": str(current["price_book_id"]),
            "release_id": str(current["release_id"]),
            "approval_policy_version": str(current["approval_policy_version"]),
            "template_version": str(current["template_version"]),
            "budget_incl_tax": pricing.format_money(current["budget_incl_tax"]),
            "discount_rate": pricing.format_rate(current["discount_rate"]),
            "tax_rate": pricing.format_rate(current["tax_rate"]),
            "subtotal_excl_tax": pricing.format_money(current["subtotal_excl_tax"]),
            "net_total": pricing.format_money(current["net_total"]),
            "tax_total": pricing.format_money(current["tax_total"]),
            "gross_total": pricing.format_money(current["gross_total"]),
            "over_budget_by": pricing.format_money(current["over_budget_by"]),
            "required_roles": list(current["required_roles"]),
            "content_hash": str(current["content_hash"]),
            "valid_until": iso_z(current["valid_until"]),
            "lines": [_snapshot_line(row) for row in line_rows],
        },
        citations=citations,
        generated_at=iso_z(db_now),
    )
    for rendered_artifact, spec in zip(rendered, delivery.ARTIFACT_SPECS, strict=True):
        if rendered_artifact.kind != spec.kind:
            raise unavailable()

    payloads = [(item.filename, item.data) for item in rendered]
    staging = artifact_store.render_to_staging(package_id, payloads)
    object_root = delivery.object_key_for(
        actor.tenant_id, quote_id, quote_rev, rendered[0].filename
    )
    manifest_object = _parse_rendered_manifest(rendered)
    try:
        _insert_delivery_rows(
            conn,
            actor,
            package_id=package_id,
            quote_id=quote_id,
            quote_rev=quote_rev,
            content_hash=str(current["content_hash"]),
            rendered=rendered,
            manifest_object=manifest_object,
            trace_id=trace_id,
            db_now=db_now,
        )
        conn.execute(
            update(quotes)
            .where(q.tenant_id == actor.tenant_id, q.id == quote_id, q.rev == quote_rev)
            .values(
                status=states.QuoteStatus.DELIVERED.value,
                row_version=q.row_version + 1,
                updated_at=db_now,
            )
        )
        audit.record_audit(
            conn,
            actor,
            "quote.delivered",
            quote_id,
            trace_id,
            {
                "revision": quote_rev,
                "package_id": package_id,
                "content_hash": str(current["content_hash"]),
                "template_version": str(current["template_version"]),
            },
        )
        # The atomic rename sits inside the guarded block too: a promote failure
        # discards the staging directory, and any failure after a successful
        # promote (package read-back, idempotency store, later DB commit)
        # discards the formal directory so a retry never meets an orphan (M2).
        artifact_store.promote(staging, object_root)
        package_row = _formal_package(conn, actor.tenant_id, quote_id, quote_rev)
        if package_row is None:
            raise unavailable()
        rows = _artifact_rows(conn, actor.tenant_id, package_id)
        body = _manifest_body(package_row, [_artifact_payload(row, trace_id) for row in rows])
        idempotency.store(
            conn,
            actor,
            operation=_GENERATE_OPERATION,
            route=_GENERATE_ROUTE,
            resource_id=quote_id,
            key=idempotency_key,
            status_code=201,
            body=body,
        )
    except Exception:
        artifact_store.discard_formal(object_root)
        artifact_store.discard_staging(package_id)
        raise
    return PackageResult(201, body)


def _proposal_citations(
    conn: Connection, tenant_id: str, opportunity_id: str, proposal_rev: int
) -> object:
    p = proposals.c
    return conn.scalar(
        select(p.citations).where(
            p.tenant_id == tenant_id,
            p.opportunity_id == opportunity_id,
            p.rev == proposal_rev,
        )
    )


def _proposal_lines_payload(proposal_row: Mapping[Any, Any]) -> list[dict[str, Any]]:
    """Frozen proposal lines (no prices) from the already-queried snapshot row."""
    raw = proposal_row["lines"]
    if not isinstance(raw, list):
        return []
    return [dict(item) for item in raw if isinstance(item, Mapping)]


def _parse_rendered_manifest(rendered: list[Any]) -> dict[str, Any]:
    import json

    for item in rendered:
        if item.kind == "MANIFEST":
            parsed = json.loads(item.data.decode("utf-8"))
            if not isinstance(parsed, dict):
                raise unavailable()
            return parsed
    raise unavailable()


def _insert_delivery_rows(
    conn: Connection,
    actor: Member,
    *,
    package_id: str,
    quote_id: str,
    quote_rev: int,
    content_hash: str,
    rendered: list[Any],
    manifest_object: dict[str, Any],
    trace_id: str,
    db_now: datetime,
) -> list[str]:
    """Insert the FORMAL package, its four artifacts and both audits in one transaction.

    ``generated_at`` is the same locked ``db_now`` that stamped the rendered
    manifest, so the DB column and manifest JSON never drift apart (M2).
    """
    conn.execute(
        insert(delivery_packages).values(
            tenant_id=actor.tenant_id,
            id=package_id,
            quote_id=quote_id,
            quote_rev=quote_rev,
            content_hash=content_hash,
            status=states.DeliveryStatus.FORMAL.value,
            manifest=manifest_object,
            requested_by=actor.user_id,
            generated_by=actor.user_id,
            generated_at=db_now,
        )
    )
    artifact_ids: list[str] = []
    for item in rendered:
        spec = delivery.SPECS_BY_KIND[item.kind]
        artifact_id = f"ART-{uuid4().hex}"
        artifact_ids.append(artifact_id)
        object_key = delivery.object_key_for(actor.tenant_id, quote_id, quote_rev, spec.filename)
        conn.execute(
            insert(artifacts).values(
                tenant_id=actor.tenant_id,
                id=artifact_id,
                package_id=package_id,
                quote_id=quote_id,
                quote_rev=quote_rev,
                kind=spec.kind,
                format=spec.format,
                filename=spec.filename,
                object_key=object_key,
                digest=artifact_store_digest(item.data),
                size_bytes=len(item.data),
                content_type=spec.content_type,
                status=states.ArtifactStatus.FORMAL.value,
                generated_by=actor.user_id,
                trace_id=trace_id,
            )
        )
    audit.record_audit(
        conn,
        actor,
        "artifact.generated",
        package_id,
        trace_id,
        {
            "quote_id": quote_id,
            "quote_rev": quote_rev,
            "content_hash": content_hash,
            "template_version": delivery_render.TEMPLATE_VERSION,
            "artifact_ids": artifact_ids,
            "kinds": [item.kind for item in rendered],
            "formats": [delivery.SPECS_BY_KIND[item.kind].format for item in rendered],
        },
    )
    return artifact_ids


def artifact_store_digest(data: bytes) -> str:
    """DB digest of rendered bytes (hex SHA-256)."""
    return digest_of(data)


def package_manifest(
    conn: Connection,
    actor: Member,
    quote_id: str,
) -> dict[str, Any] | None:
    """Sales-owner package lookup for the W11 delivery center page (§8.6.3).

    Returns the formal package manifest payload for the quote's latest revision
    or ``None`` when no package exists yet; every visibility failure raises.
    """
    if actor.role != "sales":
        raise not_found()
    q = quotes.c
    latest = conn.execute(
        select(q.rev)
        .where(q.tenant_id == actor.tenant_id, q.id == quote_id)
        .order_by(q.rev.desc())
        .limit(1)
    ).first()
    if latest is None:
        raise not_found()
    opportunity_id = conn.scalar(
        select(q.opportunity_id).where(
            q.tenant_id == actor.tenant_id, q.id == quote_id, q.rev == latest[0]
        )
    )
    o = opportunities.c
    owned = conn.scalar(
        select(o.id).where(
            o.tenant_id == actor.tenant_id,
            o.id == opportunity_id,
            o.owner_id == actor.user_id,
        )
    )
    if owned is None:
        raise not_found()
    package = _formal_package(conn, actor.tenant_id, quote_id, int(latest[0]))
    if package is None:
        return None
    rows = _artifact_rows(conn, actor.tenant_id, str(package["id"]))
    return _manifest_body(package, [_artifact_payload(row, "") for row in rows])


def read_download(
    conn: Connection,
    actor: Member,
    artifact_id: str,
    *,
    trace_id: str,
    artifact_store: ArtifactStore,
) -> ArtifactDownload:
    """GET /v1/artifacts/{artifact_id}/download — R6 real-time re-authorization.

    Order (§2.2.10): (1) auth 401 handled by the transport; live ``member()``
    and role checks — non-sales 403; (2) missing/cross-tenant artifact or a
    non-owner sales caller → hidden 404; (3) lazy expiry on the database clock;
    (4) version/status gates on the artifact's own (quote_id, quote_rev);
    (5) formal-only file verification against the registered digest. Successful
    reads write the whitelisted ``artifact.downloaded`` audit in the same
    transaction; every rejection writes nothing.
    """
    # Step 1: role gate (the transport has already resolved the live member).
    if actor.role != "sales":
        raise forbidden()

    # Step 2: artifact existence and tenant scoping (hidden 404).
    a = artifacts.c
    row = (
        conn.execute(select(artifacts).where(a.tenant_id == actor.tenant_id, a.id == artifact_id))
        .mappings()
        .first()
    )
    if row is None:
        raise not_found()
    quote_id = str(row["quote_id"])
    quote_rev = int(row["quote_rev"])

    q = quotes.c
    quote_row = (
        conn.execute(
            select(quotes)
            .where(q.tenant_id == actor.tenant_id, q.id == quote_id, q.rev == quote_rev)
            .with_for_update()
        )
        .mappings()
        .first()
    )
    if quote_row is None:
        raise not_found()
    opportunity_id = str(quote_row["opportunity_id"])
    o = opportunities.c
    owner_id = conn.scalar(
        select(o.owner_id).where(o.tenant_id == actor.tenant_id, o.id == opportunity_id)
    )
    if owner_id is None or owner_id != actor.user_id:
        raise not_found()

    # Step 3: lazy expiry after the lock, on the database clock (CCR-T12).
    db_now = expiry.database_now(conn)
    if expiry.quote_will_expire(conn, quote_row, db_now):
        # Commit the EXPIRED transition before answering 409 (§5.3; the caller's
        # transaction with no placeholder here is rolled back and the short
        # transaction of the same connection persists the state).
        lifecycle.commit_round_expiry(conn, actor, quote_id, trace_id=trace_id)
        raise errors.quote_expired()
    current = expiry.expire_quote_if_needed(
        conn, actor, quote_row, db_now=db_now, trace_id=trace_id
    )
    status = str(current["status"])
    # Step 4: version and status gates for this artifact's revision (R6).
    latest_rev = conn.scalar(
        select(q.rev)
        .where(q.tenant_id == actor.tenant_id, q.id == quote_id)
        .order_by(q.rev.desc())
        .limit(1)
    )
    if (
        latest_rev is None
        or quote_rev != int(latest_rev)
        or status == states.QuoteStatus.SUPERSEDED.value
        or current["superseded_by_rev"] is not None
    ):
        raise errors.version_superseded()
    # Fail-closed download whitelist (M1) with §2.2.10 step-4 dedicated codes:
    # only APPROVED/DELIVERED continue; every other state refuses with its
    # specific contract code, and CANCELLED plus any unknown future status
    # fall back to state_conflict so nothing ever slips past the whitelist.
    if status not in {states.QuoteStatus.APPROVED.value, states.QuoteStatus.DELIVERED.value}:
        download_codes = {
            states.QuoteStatus.SUPERSEDED.value: errors.version_superseded,
            states.QuoteStatus.REJECTED.value: errors.quote_rejected,
            states.QuoteStatus.EXPIRED.value: errors.quote_expired,
            states.QuoteStatus.DRAFT.value: errors.not_approved,
            states.QuoteStatus.IN_REVIEW.value: errors.not_approved,
        }
        raise download_codes.get(status, errors.state_conflict)()
    if not expiry.price_book_window_valid(conn, actor.tenant_id, db_now):
        raise errors.price_expired()

    # Step 5: formal-only rows, then read and digest-verify the bytes.
    package = (
        conn.execute(
            select(delivery_packages).where(
                delivery_packages.c.tenant_id == actor.tenant_id,
                delivery_packages.c.id == str(row["package_id"]),
                delivery_packages.c.status == states.DeliveryStatus.FORMAL.value,
            )
        )
        .mappings()
        .first()
    )
    if package is None or str(row["status"]) != states.ArtifactStatus.FORMAL.value:
        raise unavailable()
    object_key = str(row["object_key"])
    data = artifact_store.read_formal(object_key, str(row["digest"]))
    audit.record_audit(
        conn,
        actor,
        "artifact.downloaded",
        str(row["id"]),
        trace_id,
        {
            "package_id": str(row["package_id"]),
            "quote_id": quote_id,
            "quote_rev": quote_rev,
            "kind": str(row["kind"]),
            "format": str(row["format"]),
            "digest": str(row["digest"]),
        },
    )
    body = {
        "artifact_id": str(row["id"]),
        "package_id": str(row["package_id"]),
        "kind": str(row["kind"]),
        "format": str(row["format"]),
        "filename": str(row["filename"]),
        "content_type": str(row["content_type"]),
        "size_bytes": int(row["size_bytes"]),
        "digest": str(row["digest"]),
    }
    return ArtifactDownload(body=body, data=data)

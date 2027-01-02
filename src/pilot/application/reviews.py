"""E08 approval use cases: submit, list, detail and decide — independent of HTTP.

The routes in ``pilot.api.reviews`` only authenticate, parse and wrap a
transaction around these functions; the /web pages (T13-FE) reuse the same
use cases verbatim, so no rule is duplicated at the boundary. All persistence
follows contract §5.3 lock order
``quotes -> review_rounds -> review_tasks -> review_decisions`` and §5.4 lazy
expiry on the database UTC clock.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated, Any, cast
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StringConstraints
from sqlalchemy import Connection, and_, func, insert, or_, select, update

from pilot.adapters.tables import (
    memberships,
    opportunities,
    product_matches,
    proposals,
    quote_lines,
    quotes,
    requirements,
    review_decisions,
    review_rounds,
    review_tasks,
)
from pilot.application import audit, catalog, errors, expiry, idempotency, lifecycle, runs
from pilot.application.context import Member
from pilot.application.requirements import parse_if_match
from pilot.application.serialization import iso_z
from pilot.application.validation import parse_model
from pilot.domain import pricing, review_rules, states
from pilot.domain.reference_data import APPROVAL_POLICY_VERSION

__all__ = [
    "DecisionInput",
    "ReviewResult",
    "ReviewSubmit",
    "assign_reviewers",
    "list_review_tasks",
    "read_review_task",
    "record_decision",
    "submit_review",
]

_SUBMIT_OPERATION = "quote.submit_review"
_DECIDE_OPERATION = "review.decide"
_SUBMIT_ROUTE = "/v1/quotes/{quote_id}/reviews"
_DECIDE_ROUTE = "/v1/review-tasks/{task_id}/decisions"
_HASH_PATTERN = r"^[0-9a-f]{64}$"
_ReasonText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]


class ReviewSubmit(BaseModel):
    """E08 request body: the revision and snapshot hash being sent for review."""

    model_config = ConfigDict(extra="forbid")
    revision: StrictInt = Field(ge=1)
    content_hash: str = Field(pattern=_HASH_PATTERN)


class DecisionInput(BaseModel):
    """E08 decision body; round_no + content_hash carry the version preconditions."""

    model_config = ConfigDict(extra="forbid")
    round_no: StrictInt = Field(ge=1)
    content_hash: str = Field(pattern=_HASH_PATTERN)
    decision: str = Field(pattern=r"^(approve|reject)$")
    reason: _ReasonText | None = None


@dataclass(frozen=True)
class ReviewResult:
    status_code: int
    body: dict[str, Any]


def _for_domain(code: str) -> errors.Problem:
    """Map pure-domain codes onto the frozen public error contract."""
    mapping: dict[str, Callable[[], errors.Problem]] = {
        "no_eligible_approver": lambda: errors.Problem(
            422,
            "no_eligible_approver",
            "需管理员配置审批成员：每个必审岗位须恰有 1 名有效成员，且审批人不能是申请人。",
        ),
        "self_approval_forbidden": lambda: errors.Problem(
            403, "self_approval_forbidden", "申请人不得审批本人提交的报价。"
        ),
        "invalid_reason": lambda: errors.invalid_request(("reason",)),
        "version_mismatch": errors.version_mismatch,
        "content_hash_mismatch": errors.content_hash_mismatch,
        "round_expired": errors.round_expired,
        "quote_expired": errors.quote_expired,
        "already_decided": lambda: errors.Problem(409, "already_decided", "该任务已有最终决定。"),
        "round_closed": lambda: errors.Problem(409, "round_closed", "审批轮次已关闭，无法决定。"),
        "version_superseded": errors.version_superseded,
        "state_conflict": errors.state_conflict,
    }
    factory = mapping.get(code)
    if factory is None:
        return errors.state_conflict()
    return factory()


def _active_candidates(conn: Connection, tenant_id: str) -> list[review_rules.ApproverCandidate]:
    m = memberships.c
    rows = conn.execute(
        select(m.user_id, m.role).where(m.tenant_id == tenant_id, m.active.is_(True))
    ).all()
    return [review_rules.ApproverCandidate(str(row.user_id), str(row.role)) for row in rows]


def assign_reviewers(
    conn: Connection,
    tenant_id: str,
    required_roles: Sequence[str],
    *,
    submitter_id: str,
    owner_id: str,
) -> list[tuple[str, str]]:
    """R5 assignment over live memberships; raises the public 422 on any gap.

    Exposed as a use-case helper so the /web submit form (T13-FE) surfaces the
    same blocking rule before calling ``submit_review``.
    """
    try:
        return review_rules.assign_approvers(
            _active_candidates(conn, tenant_id),
            required_roles,
            submitter_id=submitter_id,
            owner_id=owner_id,
        )
    except review_rules.ApproverProblem as problem:
        raise _for_domain(problem.code) from None


def _load_owner(conn: Connection, tenant_id: str, opportunity_id: str) -> str:
    o = opportunities.c
    owner_id = conn.scalar(
        select(o.owner_id).where(o.tenant_id == tenant_id, o.id == opportunity_id).limit(1)
    )
    if owner_id is None:
        raise errors.not_found()
    return str(owner_id)


def submit_review(
    conn: Connection,
    actor: Member,
    quote_id: str,
    *,
    payload: Mapping[str, Any] | ReviewSubmit,
    idempotency_key: str,
    if_match: str | None,
    trace_id: str,
    review_deadline_hours: int,
    job_max_attempts: int = 3,
) -> ReviewResult:
    """POST /v1/quotes/{quote_id}/reviews — sales owner sends a DRAFT for approval.

    Contract §2.2.9: reuses the T12 submission guard (revision/If-Match/hash
    preconditions, DRAFT state, lazy expiry, price window, budget blockers),
    then R5 approver configuration, then creates one PENDING round plus one
    task per required role and flips the quote to IN_REVIEW, all inside one
    transaction with the ``review.submitted`` audit. Any failure leaves no
    round/task rows, no quote-state change and no idempotency placeholder.
    """
    data = parse_model(ReviewSubmit, payload)
    expected_row_version = parse_if_match(if_match)
    digest = idempotency.request_hash(
        {"revision": data.revision, "content_hash": data.content_hash}
    )
    # H1: live authorization runs BEFORE the idempotency reserve so a replayed
    # key cannot bypass a role change or ownership transfer (§6.1 step 3).
    # Assigned reviewers get the guiding 403; every other non-sales identity
    # and a former owner get the hidden 404.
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
                raise errors.forbidden()
        raise errors.not_found()
    q_gate = quotes.c
    submit_opportunity_id = conn.scalar(
        select(q_gate.opportunity_id)
        .where(q_gate.tenant_id == actor.tenant_id, q_gate.id == quote_id)
        .limit(1)
    )
    if submit_opportunity_id is None:
        raise errors.not_found()
    o_gate = opportunities.c
    owned = conn.scalar(
        select(o_gate.id).where(
            o_gate.tenant_id == actor.tenant_id,
            o_gate.id == submit_opportunity_id,
            o_gate.owner_id == actor.user_id,
        )
    )
    if owned is None:
        raise errors.not_found()
    # Reserve after the live authorization (E07 pattern): a replay returns the
    # cached 201 even though the original submission already moved the
    # row_version; the guard then re-verifies the remaining preconditions only
    # for new keys.
    cached = idempotency.reserve(
        conn,
        actor,
        operation=_SUBMIT_OPERATION,
        route=_SUBMIT_ROUTE,
        resource_id=quote_id,
        key=idempotency_key,
        digest=digest,
    )
    if cached is not None:
        return ReviewResult(cached.status_code, cached.body)
    # §2.3: assigned reviewers on this quote submit decisions, not submissions —
    # they get the guiding 403 before the guard's 404 fallback.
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
                raise errors.forbidden()
        raise errors.not_found()
    locked = lifecycle.validate_quote_for_submission(
        conn,
        actor,
        quote_id,
        trace_id=trace_id,
        expected_revision=data.revision,
        expected_content_hash=data.content_hash,
        expected_row_version=expected_row_version,
    )

    required_roles = [str(role) for role in locked["required_roles"]]
    opportunity_id = str(locked["opportunity_id"])
    owner_id = _load_owner(conn, actor.tenant_id, opportunity_id)
    assigned = assign_reviewers(
        conn,
        actor.tenant_id,
        required_roles,
        submitter_id=actor.user_id,
        owner_id=owner_id,
    )

    quote_rev = int(locked["rev"])
    content_hash = str(locked["content_hash"])
    db_now = expiry.database_now(conn)
    deadline = db_now + timedelta(hours=review_deadline_hours)
    rr = review_rounds.c
    round_no = (
        int(
            conn.scalar(
                select(func.coalesce(func.max(rr.round_no), 0)).where(
                    rr.tenant_id == actor.tenant_id,
                    rr.quote_id == quote_id,
                    rr.quote_rev == quote_rev,
                )
            )
            or 0
        )
        + 1
    )
    round_id = f"RR-{uuid4().hex}"
    conn.execute(
        insert(review_rounds).values(
            tenant_id=actor.tenant_id,
            id=round_id,
            quote_id=quote_id,
            quote_rev=quote_rev,
            round_no=round_no,
            subject_type="QUOTE",
            subject_id=quote_id,
            subject_rev=quote_rev,
            content_hash=content_hash,
            approval_policy_version=APPROVAL_POLICY_VERSION,
            required_roles=list(required_roles),
            status=states.ReviewRoundStatus.PENDING.value,
            submitted_by=actor.user_id,
            deadline_at=deadline,
            row_version=1,
        )
    )
    task_rows: list[dict[str, str]] = []
    for role, assignee in assigned:
        task_id = f"RT-{uuid4().hex}"
        task_rows.append({"task_id": task_id, "required_role": role, "assignee_id": assignee})
        conn.execute(
            insert(review_tasks).values(
                tenant_id=actor.tenant_id,
                id=task_id,
                opportunity_id=opportunity_id,
                assignee_id=assignee,
                status=states.ReviewTaskStatus.PENDING.value,
                round_id=round_id,
                quote_id=quote_id,
                quote_rev=quote_rev,
                required_role=role,
                content_hash=content_hash,
                deadline_at=deadline,
                row_version=1,
            )
        )
    q = quotes.c
    quote_row_version = int(
        conn.scalar(
            update(quotes)
            .where(q.tenant_id == actor.tenant_id, q.id == quote_id, q.rev == quote_rev)
            .values(
                status=states.QuoteStatus.IN_REVIEW.value,
                submitted_by=actor.user_id,
                submitted_at=db_now,
                row_version=q.row_version + 1,
                updated_at=db_now,
            )
            .returning(q.row_version)
        )
        or 0
    )
    run_row = runs.enqueue_workflow_start(
        conn,
        tenant_id=actor.tenant_id,
        quote_id=quote_id,
        quote_rev=quote_rev,
        round_id=round_id,
        round_no=round_no,
        trace_id=trace_id,
        db_now=db_now,
        max_attempts=job_max_attempts,
    )
    audit.record_audit(
        conn,
        actor,
        "review.submitted",
        round_id,
        trace_id,
        {
            "quote_id": quote_id,
            "quote_rev": quote_rev,
            "round_no": round_no,
            "required_roles": list(required_roles),
            "deadline_at": iso_z(deadline),
        },
    )
    body = {
        "round_id": round_id,
        "round_no": round_no,
        "quote_id": quote_id,
        "quote_rev": quote_rev,
        "status": states.ReviewRoundStatus.PENDING.value,
        "content_hash": content_hash,
        "approval_policy_version": APPROVAL_POLICY_VERSION,
        "required_roles": list(required_roles),
        "deadline_at": iso_z(deadline),
        "resolved_at": None,
        "tasks": [
            {
                "task_id": item["task_id"],
                "required_role": item["required_role"],
                "assignee_id": item["assignee_id"],
                "status": states.ReviewTaskStatus.PENDING.value,
                "deadline_at": iso_z(deadline),
            }
            for item in task_rows
        ],
        "quote_row_version": quote_row_version,
        "run_id": run_row.id,
        "thread_id": run_row.thread_id,
        "run_status": run_row.status,
    }
    idempotency.store(
        conn,
        actor,
        operation=_SUBMIT_OPERATION,
        route=_SUBMIT_ROUTE,
        resource_id=quote_id,
        key=idempotency_key,
        status_code=201,
        body=body,
    )
    return ReviewResult(201, body)


def _pending_task_scopes(conn: Connection, actor: Member) -> list[dict[str, Any]]:
    """Distinct PENDING rounds referenced by this actor's assigned tasks."""
    rt = review_tasks.c
    rows = conn.execute(
        select(rt.round_id, rt.quote_id, rt.quote_rev)
        .where(
            rt.tenant_id == actor.tenant_id,
            rt.assignee_id == actor.user_id,
            rt.status == states.ReviewTaskStatus.PENDING.value,
            rt.round_id.is_not(None),
        )
        .distinct()
    ).all()
    return [
        {
            "round_id": str(row.round_id),
            "quote_id": str(row.quote_id),
            "quote_rev": int(row.quote_rev),
        }
        for row in rows
    ]


def _expire_actor_scopes(conn: Connection, actor: Member, *, trace_id: str) -> None:
    """§5.4 lazy expiry for the actor's PENDING rounds before any list/detail read.

    Locks each referenced quote row in contract lock order; a quote that is not
    due (or already terminal) skips silently so repeated reads never re-write
    audits.
    """
    for scope in _pending_task_scopes(conn, actor):
        q = quotes.c
        row = (
            conn.execute(
                select(quotes)
                .where(
                    q.tenant_id == actor.tenant_id,
                    q.id == scope["quote_id"],
                    q.rev == scope["quote_rev"],
                )
                .with_for_update()
            )
            .mappings()
            .first()
        )
        if row is None:
            continue
        db_now = expiry.database_now(conn)
        if expiry.quote_will_expire(conn, row, db_now):
            expiry.expire_quote_if_needed(conn, actor, row, db_now=db_now, trace_id=trace_id)


def _task_summary(row: Mapping[Any, Any]) -> dict[str, Any]:
    """Summary with the contract §4.1 fields; ``round_no`` comes from the round."""
    deadline_at = row["deadline_at"]
    decided_at = row["decided_at"]
    round_no = row.get("round_no") if hasattr(row, "get") else None
    return {
        "id": str(row["id"]),
        "tenant_id": str(row["tenant_id"]),
        "opportunity_id": str(row["opportunity_id"]),
        "assignee_id": str(row["assignee_id"]),
        "status": str(row["status"]),
        "round_id": row["round_id"],
        "round_no": int(round_no) if round_no is not None else None,
        "quote_id": row["quote_id"],
        "quote_rev": int(row["quote_rev"]) if row["quote_rev"] is not None else None,
        "required_role": row["required_role"],
        "content_hash": row["content_hash"],
        "deadline_at": iso_z(deadline_at) if deadline_at is not None else None,
        "decided_at": iso_z(decided_at) if decided_at is not None else None,
        "created_at": iso_z(row["created_at"]),
        "row_version": int(row["row_version"]),
    }


def _listed_rows(conn: Connection, actor: Member, *, status: str, limit: int, offset: int) -> Any:
    """Assigned rows joined with their round number for the §4.1 summary fields.

    Contract §4.1: P1 legacy rows (``round_id IS NULL``) appear only while
    PENDING; closed legacy rows stay hidden under every status filter while P2
    rows are returned in whatever state was requested. The outer join carries
    the full composite key so rows never mix across tenants. A P2 task is only
    listed while the actor's current role still matches its required role
    (M2): after a technical -> finance transfer the old technical tasks no
    longer appear, while P1 legacy rows (required_role IS NULL) stay visible
    for their owner.
    """
    rt = review_tasks.c
    rr = review_rounds.c
    query = (
        select(review_tasks, rr.round_no)
        .join(
            review_rounds,
            and_(rr.tenant_id == rt.tenant_id, rr.id == rt.round_id),
            isouter=True,
        )
        .where(
            rt.tenant_id == actor.tenant_id,
            rt.assignee_id == actor.user_id,
            or_(rt.round_id.is_not(None), rt.status == states.ReviewTaskStatus.PENDING.value),
            or_(rt.required_role.is_(None), rt.required_role == actor.role),
        )
    )
    if status != "ALL":
        query = query.where(rt.status == status)
    return query.order_by(rt.created_at.desc(), rt.id).limit(limit).offset(offset)


def _assigned_task_row(conn: Connection, actor: Member, task_id: str, *, lock: bool) -> Any:
    rt = review_tasks.c
    query = select(review_tasks).where(
        rt.tenant_id == actor.tenant_id,
        rt.id == task_id,
        rt.assignee_id == actor.user_id,
    )
    if lock:
        query = query.with_for_update()
    return conn.execute(query).mappings().first()


def list_review_tasks(
    conn: Connection,
    actor: Member,
    *,
    status: str,
    limit: int,
    offset: int,
    trace_id: str,
) -> dict[str, Any]:
    """GET /v1/review-tasks — technical/finance assignees only; other roles 404.

    Runs §5.4 lazy expiry over the actor's PENDING rounds first, then returns
    the assigned rows (default PENDING, ALL for history) with no money fields.
    """
    if not review_rules.reviewer_role_allowed(actor.role):
        raise errors.not_found()
    _expire_actor_scopes(conn, actor, trace_id=trace_id)
    rows = conn.execute(
        _listed_rows(conn, actor, status=status, limit=limit, offset=offset)
    ).mappings()
    return {"items": [_task_summary(row) for row in rows], "limit": limit, "offset": offset}


def read_review_task(
    conn: Connection,
    actor: Member,
    task_id: str,
    *,
    trace_id: str,
) -> dict[str, Any]:
    """GET /v1/review-tasks/{task_id} — assignee only, with the role-cropped view.

    P1 legacy rows (``round_id IS NULL``) stay PENDING-only and return 404 once
    closed; P2 rows remain readable in every state as the frozen read-only
    history view. The response keeps the P1 five fields and appends the P2
    extensions (``round``/``quote``/``snapshot``/``resolution``/``can_decide``).
    """
    if not review_rules.reviewer_role_allowed(actor.role):
        raise errors.not_found()
    row = _assigned_task_row(conn, actor, task_id, lock=False)
    if row is None:
        raise errors.not_found()
    if row["round_id"] is None:
        if row["status"] != states.ReviewTaskStatus.PENDING.value:
            raise errors.not_found()
        # P1 legacy row: the P2 extensions stay null and nothing is decidable
        # (contract §4.2 "P1 旧行…新字段 null, snapshot=null/resolution=null,
        # can_decide=false").
        body = _task_summary(row)
        body.update({"round": None, "quote": None, "snapshot": None, "resolution": None})
        body["can_decide"] = False
        return body
    _expire_actor_scopes(conn, actor, trace_id=trace_id)
    row = _assigned_task_row(conn, actor, task_id, lock=False)
    if row is None:
        raise errors.not_found()
    # M2: a reviewer who changed role (technical -> finance/sales) must not
    # read the old role's cropped snapshot; the 403 mirrors the decision gate.
    if row["required_role"] is not None and actor.role != str(row["required_role"]):
        raise errors.forbidden()
    body = _task_summary(row)
    body.update(_task_extensions(conn, actor, row))
    return body


def _task_extensions(conn: Connection, actor: Member, row: Mapping[Any, Any]) -> dict[str, Any]:
    """Round/quote/snapshot/resolution/can_decide for a P2 task row."""
    round_id = str(row["round_id"])
    quote_id = str(row["quote_id"])
    quote_rev = int(row["quote_rev"])
    rr = review_rounds.c
    round_row = (
        conn.execute(
            select(review_rounds).where(rr.tenant_id == actor.tenant_id, rr.id == round_id)
        )
        .mappings()
        .first()
    )
    q = quotes.c
    quote_row = (
        conn.execute(
            select(quotes).where(
                q.tenant_id == actor.tenant_id, q.id == quote_id, q.rev == quote_rev
            )
        )
        .mappings()
        .first()
    )
    if round_row is None or quote_row is None:
        raise errors.not_found()
    owner_id = _load_owner(conn, actor.tenant_id, str(quote_row["opportunity_id"]))
    role = str(row["required_role"])
    can_decide = bool(
        row["status"] == states.ReviewTaskStatus.PENDING.value
        and round_row["status"] == states.ReviewRoundStatus.PENDING.value
        and actor.user_id != str(round_row["submitted_by"])
        and actor.user_id != owner_id
    )
    return {
        "round": {
            "id": round_id,
            "quote_id": quote_id,
            "quote_rev": quote_rev,
            "round_no": int(round_row["round_no"]),
            "status": str(round_row["status"]),
            "content_hash": str(round_row["content_hash"]),
            "approval_policy_version": str(round_row["approval_policy_version"]),
            "required_roles": list(round_row["required_roles"]),
            "deadline_at": iso_z(round_row["deadline_at"]),
            "resolved_at": (
                iso_z(round_row["resolved_at"]) if round_row["resolved_at"] is not None else None
            ),
        },
        "quote": {
            "quote_id": quote_id,
            "revision": quote_rev,
            "status": str(quote_row["status"]),
            "currency": str(quote_row["currency"]),
            "content_hash": str(quote_row["content_hash"]),
            "valid_until": iso_z(quote_row["valid_until"]),
            "row_version": int(quote_row["row_version"]),
        },
        "snapshot": _snapshot(conn, actor.tenant_id, quote_row, role),
        "resolution": _resolution(conn, actor.tenant_id, round_row),
        "can_decide": can_decide,
    }


def _resolution(
    conn: Connection, tenant_id: str, round_row: Mapping[Any, Any]
) -> dict[str, Any] | None:
    """Round outcome for the assignee: the rejection reason only, never approvals."""
    status = str(round_row["status"])
    if status == states.ReviewRoundStatus.PENDING.value:
        return None
    rejection = None
    if status == states.ReviewRoundStatus.REJECTED.value:
        rd = review_decisions.c
        decision = (
            conn.execute(
                select(rd.role, rd.reason, rd.decided_at)
                .where(
                    rd.tenant_id == tenant_id,
                    rd.round_id == str(round_row["id"]),
                    rd.verdict == states.ReviewVerdict.REJECT.value,
                )
                .order_by(rd.decided_at.asc(), rd.id.asc())
                .limit(1)
            )
            .mappings()
            .first()
        )
        if decision is not None:
            rejection = {
                "role": str(decision["role"]),
                "reason": str(decision["reason"]),
                "decided_at": iso_z(decision["decided_at"]),
            }
    return {
        "outcome": status,
        "rejection": rejection,
        "resolved_at": iso_z(round_row["resolved_at"]),
    }


def _requirement_snapshot(requirement_row: Mapping[Any, Any]) -> dict[str, Any]:
    fields = catalog.requirement_fields(requirement_row)
    site_readers = fields.get("site_readers")
    return {
        "revision": int(requirement_row["rev"]),
        "site_readers": list(site_readers) if isinstance(site_readers, list) else None,
        "readers_total": fields.get("readers_total"),
        "needs_platform": fields.get("needs_platform"),
        "needs_install": fields.get("needs_install"),
    }


def _match_snapshot(match_row: Mapping[Any, Any]) -> dict[str, Any]:
    return {
        "capacity_result": dict(match_row["capacity_result"]),
        "dependency_path": list(match_row["dependency_path"]),
        "unknowns": list(match_row["unknowns"]),
    }


def _proposal_snapshot(proposal_row: Mapping[Any, Any]) -> dict[str, Any]:
    lines = proposal_row["lines"]
    citations = proposal_row["citations"]
    return {
        "revision": int(proposal_row["rev"]),
        "lines": list(lines) if isinstance(lines, list) else [],
        "citations": list(citations) if isinstance(citations, list) else [],
    }


def _technical_snapshot(
    conn: Connection,
    tenant_id: str,
    quote_row: Mapping[Any, Any],
) -> dict[str, Any]:
    """Technical view: requirement distribution, capacity and proposal lines.

    Contract §4.3: never returns unit prices, discounts, taxes, totals, budget
    or over-budget amounts; the API response model also rejects extra fields.
    """
    opp_id = str(quote_row["opportunity_id"])
    r = requirements.c
    requirement_row = (
        conn.execute(
            select(requirements).where(
                r.tenant_id == tenant_id,
                r.opportunity_id == opp_id,
                r.rev == int(quote_row["requirement_rev"]),
            )
        )
        .mappings()
        .first()
    )
    m = product_matches.c
    match_row = (
        conn.execute(
            select(product_matches).where(
                m.tenant_id == tenant_id, m.id == str(quote_row["match_id"])
            )
        )
        .mappings()
        .first()
    )
    p = proposals.c
    proposal_row = (
        conn.execute(
            select(proposals).where(
                p.tenant_id == tenant_id,
                p.opportunity_id == opp_id,
                p.rev == int(quote_row["proposal_rev"]),
            )
        )
        .mappings()
        .first()
    )
    return {
        "role": states.ReviewRole.TECHNICAL.value,
        "requirement": _requirement_snapshot(requirement_row) if requirement_row else None,
        "match": _match_snapshot(match_row) if match_row else None,
        "proposal": _proposal_snapshot(proposal_row) if proposal_row else None,
    }


def _finance_snapshot(
    conn: Connection,
    tenant_id: str,
    quote_row: Mapping[Any, Any],
) -> dict[str, Any]:
    """Finance view: prices, discount, budget and quote lines only.

    Contract §4.3: never returns site_readers, capacity, dependency paths,
    citations or the raw customer request.
    """
    lines: list[dict[str, Any]] = []
    ql = quote_lines.c
    for row in conn.execute(
        select(quote_lines)
        .where(
            ql.tenant_id == tenant_id,
            ql.quote_id == str(quote_row["id"]),
            ql.quote_rev == int(quote_row["rev"]),
        )
        .order_by(ql.line_no.asc())
    ).mappings():
        lines.append(
            {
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
        )
    return {
        "role": states.ReviewRole.FINANCE.value,
        "financial": {
            "currency": str(quote_row["currency"]),
            "budget_incl_tax": pricing.format_money(quote_row["budget_incl_tax"]),
            "discount_rate": pricing.format_rate(quote_row["discount_rate"]),
            "tax_rate": pricing.format_rate(quote_row["tax_rate"]),
            "subtotal_excl_tax": pricing.format_money(quote_row["subtotal_excl_tax"]),
            "net_total": pricing.format_money(quote_row["net_total"]),
            "tax_total": pricing.format_money(quote_row["tax_total"]),
            "gross_total": pricing.format_money(quote_row["gross_total"]),
            "over_budget_by": pricing.format_money(quote_row["over_budget_by"]),
            "can_submit": bool(quote_row["can_submit"]),
            "required_roles": list(quote_row["required_roles"]),
            "approval_policy_version": str(quote_row["approval_policy_version"]),
            "price_version": str(quote_row["price_book_id"]),
            "release_id": str(quote_row["release_id"]),
            "requirement_rev": int(quote_row["requirement_rev"]),
            "proposal_rev": int(quote_row["proposal_rev"]),
        },
        "lines": lines,
    }


def _snapshot(
    conn: Connection, tenant_id: str, quote_row: Mapping[Any, Any], role: str
) -> dict[str, Any] | None:
    builders = {
        states.ReviewRole.TECHNICAL.value: _technical_snapshot,
        states.ReviewRole.FINANCE.value: _finance_snapshot,
    }
    builder = builders.get(role)
    if builder is None:
        raise errors.not_found()
    return builder(conn, tenant_id, quote_row)


def record_decision(
    conn: Connection,
    actor: Member,
    task_id: str,
    *,
    payload: Mapping[str, Any] | DecisionInput,
    idempotency_key: str,
    trace_id: str,
) -> ReviewResult:
    """POST /v1/review-tasks/{task_id}/decisions — assignee approves or rejects.

    Contract §2.2.12: only the assignee may decide; the body's ``round_no`` and
    ``content_hash`` carry the version preconditions; self-approval is a 403;
    R4 lazy expiry persists EXPIRED then answers 409; a reject closes the
    round, cancels its other PENDING tasks and flips the quote to REJECTED; an
    approve resolves the round only when every required role has approved.
    Decision/round/quote audits stay inside the same transaction and never
    carry the reason text.
    """
    data = parse_model(DecisionInput, payload)
    verdict_value = (
        states.ReviewVerdict.APPROVE.value
        if data.decision == "approve"
        else states.ReviewVerdict.REJECT.value
    )
    reason_text = data.reason.strip() if data.reason is not None and data.reason.strip() else None
    digest = idempotency.request_hash(
        {
            "round_no": data.round_no,
            "content_hash": data.content_hash,
            "decision": data.decision,
            "reason": reason_text,
        }
    )
    # H1: live authorization runs BEFORE the idempotency reserve so a replayed
    # key cannot bypass a role change or revocation (§6.1 step 3). The task
    # must belong to this tenant and stay assigned to the actor; the actor's
    # current role must still match the task's role — unless the actor is the
    # submitter/owner, whose self-approval 403 outranks the role gate (AC6,
    # also for tasks wrongly assigned to the submitter).
    probe = _assigned_task_row(conn, actor, task_id, lock=False)
    if probe is None:
        raise errors.not_found()
    if probe["round_id"] is None:
        raise errors.state_conflict()
    probe_quote_id = str(probe["quote_id"])
    probe_quote_rev = int(probe["quote_rev"])
    probe_round_id = str(probe["round_id"])
    probe_owner_id = conn.scalar(
        select(opportunities.c.owner_id).where(
            opportunities.c.tenant_id == actor.tenant_id,
            opportunities.c.id
            == (
                select(quotes.c.opportunity_id)
                .where(
                    quotes.c.tenant_id == actor.tenant_id,
                    quotes.c.id == probe_quote_id,
                    quotes.c.rev == probe_quote_rev,
                )
                .scalar_subquery()
            ),
        )
    )
    probe_submitted_by = conn.scalar(
        select(review_rounds.c.submitted_by).where(
            review_rounds.c.tenant_id == actor.tenant_id, review_rounds.c.id == probe_round_id
        )
    )
    self_gate = actor.user_id in {probe_submitted_by, probe_owner_id}
    if not self_gate and (
        not review_rules.reviewer_role_allowed(actor.role)
        or actor.role != str(probe["required_role"])
    ):
        raise errors.forbidden()
    cached = idempotency.reserve(
        conn,
        actor,
        operation=_DECIDE_OPERATION,
        route=_DECIDE_ROUTE,
        resource_id=task_id,
        key=idempotency_key,
        digest=digest,
    )
    if cached is not None:
        return ReviewResult(cached.status_code, cached.body)

    # B1 §5.3 unified lock order: quotes -> review_rounds -> review_tasks.
    # The unlocked probe above supplied the coordinates; every authoritative
    # read below re-locks in exactly the order revise_quote and the lazy
    # expiry helper use, so opposite decisions and revisions cannot AB-BA.
    quote_id = str(probe["quote_id"])
    quote_rev = int(probe["quote_rev"])
    round_id_ref = str(probe["round_id"])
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
        raise errors.not_found()
    rr = review_rounds.c
    round_row = (
        conn.execute(
            select(review_rounds)
            .where(rr.tenant_id == actor.tenant_id, rr.id == round_id_ref)
            .with_for_update()
        )
        .mappings()
        .first()
    )
    if round_row is None:
        raise errors.not_found()
    rt = review_tasks.c
    task = (
        conn.execute(
            select(review_tasks)
            .where(rt.tenant_id == actor.tenant_id, rt.id == task_id)
            .with_for_update()
        )
        .mappings()
        .first()
    )
    if task is None or str(task["assignee_id"]) != actor.user_id:
        raise errors.not_found()
    round_id = str(round_row["id"])
    round_no = int(round_row["round_no"])
    owner_id = _load_owner(conn, actor.tenant_id, str(quote_row["opportunity_id"]))
    required_role = str(task["required_role"])

    # AC6: self-approval is refused even when the task was wrongly assigned to
    # the submitter/owner — the 403 outranks every other mapping.
    if actor.user_id == str(round_row["submitted_by"]) or actor.user_id == owner_id:
        raise _for_domain("self_approval_forbidden")

    # R4 lazy expiry inside the decision transaction: deadline first, then the
    # quote validity window. The 409 must not roll the EXPIRED state back, so
    # the caller's transaction (with its idempotency placeholder) is rolled
    # back and the expiry is committed on a short transaction of the same
    # connection (contract §5.3; T12 guard pattern).
    db_now = expiry.database_now(conn)
    cause = expiry.detect_round_expiry(conn, quote_row, round_row, db_now=db_now)
    if cause is not None:
        lifecycle.commit_round_expiry(conn, actor, quote_id, trace_id=trace_id)
        raise _for_domain("round_expired" if cause == "deadline" else "quote_expired")

    decided_before = _task_has_decision(conn, actor.tenant_id, task_id)
    try:
        outcome = review_rules.decide(
            review_rules.DecisionInputs(
                task_status=str(task["status"]),
                round_status=str(round_row["status"]),
                quote_status=str(quote_row["status"]),
                round_no_matches=review_rules.round_no_error(round_no, data.round_no) is None,
                content_hash_matches=review_rules.content_hash_error(
                    str(round_row["content_hash"]), data.content_hash
                )
                is None,
                self_approval=(
                    actor.user_id == str(round_row["submitted_by"]) or actor.user_id == owner_id
                ),
                task_decided=decided_before,
                round_deadline_passed=cast(datetime, round_row["deadline_at"]) <= db_now,
                verdict=verdict_value,
                reason=data.reason,
            )
        )
    except review_rules.ApproverProblem as problem:
        raise _for_domain(problem.code) from None
    # B2 (R3 / §5.4 step 6): a decision must never approve work priced on an
    # expired price book. Checked after every other precondition and before
    # any write, on the same locked db_now; the 409 rolls the transaction back
    # so no round/task/quote state changes and no idempotency placeholder is
    # kept — the same key retries cleanly once PL-01 regains its window.
    if not lifecycle.price_book_valid(lifecycle.load_price_book(conn, actor.tenant_id), db_now):
        raise errors.price_expired()
    return _persist_decision(
        conn,
        actor,
        task_id=task_id,
        required_role=required_role,
        round_id=round_id,
        round_no=round_no,
        quote_id=quote_id,
        quote_rev=quote_rev,
        quote_row=quote_row,
        required_roles=[str(role) for role in round_row["required_roles"]],
        verdict_value=verdict_value,
        reason_text=reason_text,
        outcome=outcome,
        db_now=db_now,
        idempotency_key=idempotency_key,
        trace_id=trace_id,
    )


def _task_has_decision(conn: Connection, tenant_id: str, task_id: str) -> bool:
    rd = review_decisions.c
    return (
        conn.scalar(select(rd.id).where(rd.tenant_id == tenant_id, rd.task_id == task_id).limit(1))
        is not None
    )


def _persist_decision(
    conn: Connection,
    actor: Member,
    *,
    task_id: str,
    required_role: str,
    round_id: str,
    round_no: int,
    quote_id: str,
    quote_rev: int,
    quote_row: Mapping[Any, Any],
    required_roles: Sequence[str],
    verdict_value: str,
    reason_text: str | None,
    outcome: review_rules.DecisionOutcome,
    db_now: datetime,
    idempotency_key: str,
    trace_id: str,
) -> ReviewResult:
    """Write the decision, task/round/quote transitions and audits in one go."""
    rt = review_tasks.c
    rr = review_rounds.c
    q = quotes.c
    content_hash = str(quote_row["content_hash"])
    conn.execute(
        insert(review_decisions).values(
            tenant_id=actor.tenant_id,
            id=f"RD-{uuid4().hex}",
            round_id=round_id,
            task_id=task_id,
            quote_id=quote_id,
            quote_rev=quote_rev,
            actor_id=actor.user_id,
            role=required_role,
            verdict=verdict_value,
            reason=reason_text,
            content_hash=content_hash,
            event_key=None,
            trace_id=trace_id,
            decided_at=db_now,
        )
    )
    conn.execute(
        update(review_tasks)
        .where(rt.tenant_id == actor.tenant_id, rt.id == task_id)
        .values(
            status=outcome.task_status,
            decided_at=db_now,
            row_version=rt.row_version + 1,
        )
    )
    audit.record_audit(
        conn,
        actor,
        "review.decided",
        task_id,
        trace_id,
        {
            "round_id": round_id,
            "quote_id": quote_id,
            "quote_rev": quote_rev,
            "round_no": round_no,
            "required_role": required_role,
            "verdict": verdict_value,
            "content_hash": content_hash,
        },
    )
    round_status = outcome.round_status
    if round_status is None and verdict_value == states.ReviewVerdict.APPROVE.value:
        # After this task's update, every required role must hold an APPROVED
        # task and no sibling task may remain open for the round to resolve.
        approved_roles = {required_role}
        pending_roles: set[str] = set()
        for row in conn.execute(
            select(rt.required_role, rt.status).where(
                rt.tenant_id == actor.tenant_id, rt.round_id == round_id, rt.id != task_id
            )
        ).all():
            if str(row.status) == states.ReviewTaskStatus.APPROVED.value:
                approved_roles.add(str(row.required_role))
            elif str(row.status) == states.ReviewTaskStatus.PENDING.value:
                pending_roles.add(str(row.required_role))
        if review_rules.round_resolves_approved(
            required_roles, sorted(approved_roles), sorted(pending_roles)
        ):
            round_status = states.ReviewRoundStatus.APPROVED.value
    if round_status is not None:
        conn.execute(
            update(review_rounds)
            .where(rr.tenant_id == actor.tenant_id, rr.id == round_id)
            .values(
                status=round_status,
                resolved_at=db_now,
                row_version=rr.row_version + 1,
                updated_at=db_now,
            )
        )
        if verdict_value == states.ReviewVerdict.REJECT.value:
            conn.execute(
                update(review_tasks)
                .where(
                    rt.tenant_id == actor.tenant_id,
                    rt.round_id == round_id,
                    rt.id != task_id,
                    rt.status == states.ReviewTaskStatus.PENDING.value,
                )
                .values(
                    status=states.ReviewTaskStatus.CANCELLED.value,
                    row_version=rt.row_version + 1,
                )
            )
        audit.record_audit(
            conn,
            actor,
            "review.round_resolved",
            round_id,
            trace_id,
            {
                "quote_id": quote_id,
                "quote_rev": quote_rev,
                "round_no": round_no,
                "outcome": round_status,
                "resolved_at": iso_z(db_now),
            },
        )
        quote_action = (
            "quote.rejected"
            if round_status == states.ReviewRoundStatus.REJECTED.value
            else "quote.approved"
        )
        audit.record_audit(
            conn,
            actor,
            quote_action,
            quote_id,
            trace_id,
            {
                "quote_id": quote_id,
                "revision": quote_rev,
                "round_id": round_id,
                "content_hash": content_hash,
            },
        )
    quote_status = (
        str(outcome.quote_status)
        if outcome.quote_status is not None
        else (
            states.QuoteStatus.APPROVED.value
            if round_status == states.ReviewRoundStatus.APPROVED.value
            else str(quote_row["status"])
        )
    )
    if quote_status != str(quote_row["status"]):
        conn.execute(
            update(quotes)
            .where(q.tenant_id == actor.tenant_id, q.id == quote_id, q.rev == quote_rev)
            .values(
                status=quote_status,
                row_version=q.row_version + 1,
                updated_at=db_now,
            )
        )
    refreshed_round = (
        conn.execute(
            select(review_rounds).where(rr.tenant_id == actor.tenant_id, rr.id == round_id)
        )
        .mappings()
        .one()
    )
    sibling_rows = conn.execute(
        select(rt.id, rt.required_role, rt.status).where(
            rt.tenant_id == actor.tenant_id, rt.round_id == round_id
        )
    ).mappings()
    body = {
        "round_id": round_id,
        "round_no": round_no,
        "status": str(refreshed_round["status"]),
        "quote_id": quote_id,
        "quote_rev": quote_rev,
        "quote_status": quote_status,
        "decision": {
            "task_id": task_id,
            "verdict": verdict_value,
            "decided_at": iso_z(db_now),
        },
        "tasks": [
            {
                "task_id": str(item["id"]),
                "required_role": str(item["required_role"]),
                "status": str(item["status"]),
            }
            for item in sibling_rows
        ],
        "resolved_at": (
            iso_z(refreshed_round["resolved_at"])
            if refreshed_round["resolved_at"] is not None
            else None
        ),
    }
    idempotency.store(
        conn,
        actor,
        operation=_DECIDE_OPERATION,
        route=_DECIDE_ROUTE,
        resource_id=task_id,
        key=idempotency_key,
        status_code=200,
        body=body,
    )
    return ReviewResult(200, body)

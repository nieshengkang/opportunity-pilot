"""Synchronous lazy expiry shared by quote reads, revisions and T13 submission guards."""

from collections.abc import Mapping
from datetime import datetime
from typing import Any, cast

from sqlalchemy import Connection, Engine, select, text, update

from pilot.adapters.tables import price_books, quotes, review_rounds, review_tasks
from pilot.application import audit
from pilot.application.context import Member
from pilot.application.serialization import iso_z
from pilot.domain import states

__all__ = [
    "database_now",
    "detect_round_expiry",
    "expire_quote_if_needed",
    "persist_quote_expiry",
    "price_book_window_valid",
    "quote_will_expire",
]


def database_now(conn: Connection) -> datetime:
    """Read PostgreSQL wall time after locking. now() is frozen at transaction start."""
    return cast(datetime, conn.scalar(text("SELECT clock_timestamp()")))


def price_book_window_valid(conn: Connection, tenant_id: str, db_now: datetime) -> bool:
    """PL-01 window check against a sampled database clock (R3/§5.4 step 6)."""
    b = price_books.c
    row = (
        conn.execute(
            select(b.effective_from, b.effective_to).where(
                b.tenant_id == tenant_id, b.id == "PL-01"
            )
        )
        .mappings()
        .first()
    )
    if row is None:
        return False
    return bool(row["effective_from"] <= db_now < row["effective_to"])


def _pending_round(
    conn: Connection,
    tenant_id: str,
    quote_id: str,
    quote_rev: int,
    *,
    lock: bool,
) -> Mapping[Any, Any] | None:
    r = review_rounds.c
    query = (
        select(review_rounds)
        .where(
            r.tenant_id == tenant_id,
            r.quote_id == quote_id,
            r.quote_rev == quote_rev,
            r.status == states.ReviewRoundStatus.PENDING.value,
        )
        .order_by(r.round_no.desc())
        .limit(1)
    )
    if lock:
        query = query.with_for_update()
    return conn.execute(query).mappings().first()


def _detect_expiry(
    conn: Connection,
    row: Mapping[Any, Any],
    db_now: datetime,
    *,
    lock_round: bool,
) -> tuple[str | None, str | None, Mapping[Any, Any] | None]:
    """Return (quote_cause, round_cause, pending_round_row) for one quote row."""
    status = str(row["status"])
    if status not in states.EXPIRABLE_QUOTE_STATUSES:
        return None, None, None
    expired = cast(datetime, row["valid_until"]) <= db_now
    if status == states.QuoteStatus.IN_REVIEW.value:
        round_row = _pending_round(
            conn,
            str(row["tenant_id"]),
            str(row["id"]),
            int(row["rev"]),
            lock=lock_round,
        )
        if round_row is not None and cast(datetime, round_row["deadline_at"]) <= db_now:
            return "round_timeout", "deadline", round_row
        if expired:
            round_cause = "quote_validity" if round_row is not None else None
            return "quote_validity", round_cause, round_row
        return None, None, None
    if expired:
        return "quote_validity", None, None
    return None, None, None


def quote_will_expire(conn: Connection, row: Mapping[Any, Any], db_now: datetime) -> bool:
    """Read-only expiry probe used before deciding whether a write is required."""
    cause, _, _ = _detect_expiry(conn, row, db_now, lock_round=False)
    return cause is not None


def expire_quote_if_needed(
    conn: Connection,
    actor: Member,
    row: Mapping[Any, Any],
    *,
    db_now: datetime,
    trace_id: str,
) -> dict[str, Any]:
    """Persist EXPIRED state and audits in the current transaction when due.

    Already-expired or terminal rows return unchanged without writing any audit.
    """
    cause, round_cause, round_row = _detect_expiry(conn, row, db_now, lock_round=True)
    if cause is None:
        return dict(row)
    tenant_id = str(row["tenant_id"])
    quote_id = str(row["id"])
    quote_rev = int(row["rev"])
    if round_row is not None and round_cause is not None:
        round_id = str(round_row["id"])
        round_no = int(round_row["round_no"])
        rr = review_rounds.c
        conn.execute(
            update(review_rounds)
            .where(rr.tenant_id == tenant_id, rr.id == round_id)
            .values(
                status=states.ReviewRoundStatus.EXPIRED.value,
                resolved_at=db_now,
                row_version=rr.row_version + 1,
                updated_at=db_now,
            )
        )
        rt = review_tasks.c
        conn.execute(
            update(review_tasks)
            .where(
                rt.tenant_id == tenant_id,
                rt.round_id == round_id,
                rt.status == states.ReviewTaskStatus.PENDING.value,
            )
            .values(
                status=states.ReviewTaskStatus.EXPIRED.value,
                decided_at=None,
                row_version=rt.row_version + 1,
            )
        )
        audit.record_audit(
            conn,
            actor,
            "review.round_expired",
            round_id,
            trace_id,
            {
                "quote_id": quote_id,
                "quote_rev": quote_rev,
                "round_no": round_no,
                "cause": round_cause,
                "expired_at": iso_z(db_now),
            },
        )
    q = quotes.c
    updated = (
        conn.execute(
            update(quotes)
            .where(q.tenant_id == tenant_id, q.id == quote_id, q.rev == quote_rev)
            .values(
                status=states.QuoteStatus.EXPIRED.value,
                row_version=q.row_version + 1,
                updated_at=db_now,
            )
            .returning(quotes)
        )
        .mappings()
        .one()
    )
    audit.record_audit(
        conn,
        actor,
        "quote.expired",
        quote_id,
        trace_id,
        {"revision": quote_rev, "cause": cause, "expired_at": iso_z(db_now)},
    )
    return dict(updated)


def detect_round_expiry(
    conn: Connection,
    quote_row: Mapping[Any, Any],
    round_row: Mapping[Any, Any] | None,
    *,
    db_now: datetime,
) -> str | None:
    """R4 decision-path probe over an already locked quote and pending round.

    Returns ``"deadline"`` when the round passed its deadline (round expiry
    wins), ``"quote_validity"`` when only the quote validity window passed, and
    ``None`` when nothing is due. The decision use case persists the EXPIRED
    transition via ``lifecycle.commit_round_expiry`` before answering 409.
    """
    if str(quote_row["status"]) != states.QuoteStatus.IN_REVIEW.value:
        return None
    if round_row is None or str(round_row["status"]) != states.ReviewRoundStatus.PENDING.value:
        return None
    if cast(datetime, round_row["deadline_at"]) <= db_now:
        return "deadline"
    if cast(datetime, quote_row["valid_until"]) <= db_now:
        return "quote_validity"
    return None


def persist_quote_expiry(
    engine: Engine,
    actor: Member,
    quote_id: str,
    *,
    trace_id: str,
) -> bool:
    """Persist expiry on a separate connection; unlocked callers only.

    Never call this while the caller holds a quote row lock in another transaction:
    the nested FOR UPDATE would self-deadlock. The submission guard performs locked
    expiry on the caller's own connection instead (no second pooled connection).
    """
    with engine.begin() as conn:
        q = quotes.c
        row = (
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
        if row is None:
            return False
        db_now = database_now(conn)
        before_status = str(row["status"])
        updated = expire_quote_if_needed(conn, actor, row, db_now=db_now, trace_id=trace_id)
        return (
            str(updated["status"]) == states.QuoteStatus.EXPIRED.value
            and before_status != states.QuoteStatus.EXPIRED.value
        )

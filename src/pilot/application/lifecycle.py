"""Shared quote submission guard reused by T12 checks and T13 review submission."""

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from sqlalchemy import Connection, select

from pilot.adapters.tables import opportunities, price_books, quotes
from pilot.application import errors, expiry
from pilot.application.context import Member
from pilot.domain import approval, reference_data, states

__all__ = [
    "assert_quote_submittable",
    "commit_round_expiry",
    "load_price_book",
    "price_book_valid",
    "validate_quote_for_submission",
]


def load_price_book(conn: Connection, tenant_id: str) -> Mapping[Any, Any] | None:
    """Read the frozen PL-01 price book row for a tenant."""
    b = price_books.c
    return (
        conn.execute(
            select(price_books).where(
                b.tenant_id == tenant_id, b.id == reference_data.PRICE_BOOK_ID
            )
        )
        .mappings()
        .first()
    )


def price_book_valid(book: Mapping[Any, Any] | None, db_now: datetime) -> bool:
    """PL-01 is valid inside [effective_from, effective_to) on the database clock."""
    if book is None:
        return False
    return bool(book["effective_from"] <= db_now < book["effective_to"])


def _latest_quote_row(
    conn: Connection, tenant_id: str, quote_id: str, *, lock: bool
) -> Mapping[Any, Any] | None:
    q = quotes.c
    query = (
        select(quotes)
        .where(q.tenant_id == tenant_id, q.id == quote_id)
        .order_by(q.rev.desc())
        .limit(1)
    )
    if lock:
        query = query.with_for_update()
    return conn.execute(query).mappings().first()


def _require_sales_owner(conn: Connection, actor: Member, quote_id: str) -> None:
    """Read-only owner gate before any row lock or lazy-expiry write (404 fallback)."""
    if actor.role != "sales":
        raise errors.not_found()
    q = quotes.c
    opportunity_id = conn.scalar(
        select(q.opportunity_id).where(q.tenant_id == actor.tenant_id, q.id == quote_id).limit(1)
    )
    if opportunity_id is None:
        raise errors.not_found()
    o = opportunities.c
    owned = conn.scalar(
        select(o.owner_id).where(
            o.tenant_id == actor.tenant_id,
            o.id == opportunity_id,
            o.owner_id == actor.user_id,
        )
    )
    if owned is None:
        raise errors.not_found()


def _expire_in_fresh_transaction(
    conn: Connection, actor: Member, quote_id: str, *, trace_id: str
) -> None:
    """Persist lazy expiry on the same connection without second-connection locking.

    The caller's current transaction is rolled back so pre-locked rows are released
    and uncommitted placeholders (e.g. idempotency.reserve) are discarded; a short
    committed transaction on the same DBAPI connection then locks the quote row and
    writes EXPIRED plus its audit. SQLAlchemy 2.0 refuses a new transaction while a
    closed context-manager transaction is still attached, so that context token is
    temporarily detached and restored around the short transaction.
    """
    context = getattr(conn, "_trans_context_manager", None)
    conn.rollback()
    conn._trans_context_manager = None
    try:
        with conn.begin():
            fresh = _latest_quote_row(conn, actor.tenant_id, quote_id, lock=True)
            if fresh is None:
                return
            fresh_now = expiry.database_now(conn)
            expiry.expire_quote_if_needed(conn, actor, fresh, db_now=fresh_now, trace_id=trace_id)
    finally:
        conn._trans_context_manager = context


def commit_round_expiry(
    conn: Connection,
    actor: Member,
    quote_id: str,
    *,
    trace_id: str,
) -> None:
    """Persist decision-path lazy expiry after rolling back the caller's transaction.

    E08 decisions must answer 409 while still committing the EXPIRED state
    (contract §5.3). The rollback releases the caller's row locks and discards
    the idempotency placeholder; the short transaction on the same connection
    then re-locks the quote row and writes EXPIRED plus its audits.
    """
    _expire_in_fresh_transaction(conn, actor, quote_id, trace_id=trace_id)


def validate_quote_for_submission(
    conn: Connection,
    actor: Member,
    quote_id: str,
    *,
    trace_id: str = "",
    revision: int | None = None,
    expected_revision: int | None = None,
    expected_content_hash: str | None = None,
    expected_row_version: int | None = None,
) -> dict[str, Any]:
    """Guard E08 submission: latest revision, state, validity, price window and budget.

    Returns the FOR UPDATE locked latest quote row mapping when submission may proceed;
    otherwise raises a Problem. Order follows contract §2.2.9: (1) revision/If-Match/
    content-hash preconditions (412, non-destructive) → (2) old version / non-DRAFT
    state (409, non-destructive) → (3) lazy expiry and price window re-checked after the
    row lock using the current database clock → (4) can_submit/blockers (409 quote_blocked).

    Callers such as T13 POST /v1/quotes/{id}/reviews must still perform §2.3 assigned
    reviewer 403 / disabled member 403 checks first; this guard additionally enforces a
    sales-owner 404 fallback before any lock or lazy-expiry write so misuse cannot let
    another user trigger state changes. On expiry, the caller's current transaction is
    rolled back and the EXPIRED transition plus audits are committed on the same
    connection before raising 409 quote_expired (no second pooled connection).
    """
    _require_sales_owner(conn, actor, quote_id)
    locked = _latest_quote_row(conn, actor.tenant_id, quote_id, lock=True)
    if locked is None:
        raise errors.not_found()
    if expected_row_version is not None and int(locked["row_version"]) != expected_row_version:
        raise errors.version_mismatch()
    if expected_revision is not None and expected_revision != int(locked["rev"]):
        raise errors.version_mismatch()
    if expected_content_hash is not None and str(locked["content_hash"]) != expected_content_hash:
        raise errors.content_hash_mismatch()
    if revision is not None and revision != int(locked["rev"]):
        raise errors.version_superseded()
    status = str(locked["status"])
    if status != states.QuoteStatus.DRAFT.value:
        state_code = states.quote_submission_error(status, is_latest=True)
        raise errors.for_code(state_code or "state_conflict")
    now = expiry.database_now(conn)
    if expiry.quote_will_expire(conn, locked, now):
        _expire_in_fresh_transaction(conn, actor, quote_id, trace_id=trace_id)
        raise errors.quote_expired()
    if not price_book_valid(load_price_book(conn, actor.tenant_id), now):
        raise errors.price_expired()
    raw_blockers = locked["blockers"]
    blockers: list[Mapping[str, object]] = (
        [item for item in raw_blockers if isinstance(item, Mapping)]
        if isinstance(raw_blockers, list)
        else []
    )
    block_code = approval.submission_block_code(bool(locked["can_submit"]), blockers)
    if block_code is not None:
        raise errors.for_code(block_code)
    return dict(locked)


def assert_quote_submittable(
    conn: Connection,
    actor: Member,
    quote_id: str,
    *,
    trace_id: str = "",
    revision: int | None = None,
    expected_revision: int | None = None,
    expected_content_hash: str | None = None,
    expected_row_version: int | None = None,
) -> dict[str, Any]:
    """Alias with an assertion-style name for T12 QA and T13 application reuse."""
    return validate_quote_for_submission(
        conn,
        actor,
        quote_id,
        trace_id=trace_id,
        revision=revision,
        expected_revision=expected_revision,
        expected_content_hash=expected_content_hash,
        expected_row_version=expected_row_version,
    )

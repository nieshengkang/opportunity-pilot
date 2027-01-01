"""Shared quote submission guard reused by T12 checks and T13 review submission."""

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from sqlalchemy import Connection, select

from pilot.adapters.tables import price_books, quotes
from pilot.application import errors, expiry
from pilot.application.context import Member
from pilot.domain import approval, reference_data, states

__all__ = [
    "assert_quote_submittable",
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

    Returns the locked latest quote row mapping when submission may proceed; otherwise
    raises a Problem. When lazy expiry applies, the EXPIRED transition and its audits
    are persisted on an independent transaction before raising 409 quote_expired.

    ``expected_revision``/``expected_content_hash``/``expected_row_version`` map a
    mismatched request precondition to 412; ``revision`` names an old version and maps
    to 409 version_superseded (T12 AC2 shared guard semantics).
    """
    row = _latest_quote_row(conn, actor.tenant_id, quote_id, lock=False)
    if row is None:
        raise errors.not_found()
    now = expiry.database_now(conn)
    if expiry.quote_will_expire(conn, row, now):
        expiry.persist_quote_expiry(conn.engine, actor, quote_id, trace_id=trace_id)
        raise errors.quote_expired()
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
    state_code = states.quote_submission_error(str(locked["status"]), is_latest=True)
    if state_code is not None:
        raise errors.for_code(state_code)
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

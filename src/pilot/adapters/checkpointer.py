"""Isolated LangGraph PostgresSaver adapter and short-pulse thread advisory locks.

Every checkpointer connection explicitly binds ``options="-c search_path=langgraph_ckpt"``
and ``row_factory=dict_row`` so LangGraph internal tables never pollute ``public`` and
``alembic check`` remains zero-diff. Session-level advisory locks use a dedicated
short-lived PostgreSQL connection and are always unlocked and closed before returning,
guaranteeing zero held locks while a workflow run is in ``WAITING``.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from sqlalchemy import Engine

from pilot.config import Settings

CHECKPOINT_SCHEMA = "langgraph_ckpt"
CHECKPOINT_OPTIONS = f"-c search_path={CHECKPOINT_SCHEMA}"
_SETUP_LOCK_KEY = "langgraph_ckpt:setup"
_CONNECT_TIMEOUT_SECONDS = 3

__all__ = [
    "CHECKPOINT_OPTIONS",
    "CHECKPOINT_SCHEMA",
    "CheckpointerParams",
    "open_checkpointer",
    "setup_checkpointer",
    "thread_advisory_lock",
    "thread_lock_key",
]


@dataclass(frozen=True, repr=False)
class CheckpointerParams:
    """Connection target for dedicated short-lived checkpointer and lock sessions.

    ``repr=False`` ensures credentials are never accidentally formatted in logs or tracebacks.
    """

    host: str
    port: int
    dbname: str
    user: str
    password: str
    connect_timeout: int = _CONNECT_TIMEOUT_SECONDS

    def __repr__(self) -> str:
        return (
            f"CheckpointerParams(host={self.host!r}, port={self.port!r}, "
            f"dbname={self.dbname!r}, user={self.user!r})"
        )

    @classmethod
    def from_settings(cls, settings: Settings) -> "CheckpointerParams":
        secret = settings.db_password
        if secret is None or not secret.get_secret_value().strip():
            raise RuntimeError("database password is not configured")
        return cls(
            host=settings.db_host,
            port=settings.db_port,
            dbname=settings.db_name,
            user=settings.db_user,
            password=secret.get_secret_value(),
        )

    @classmethod
    def from_engine(
        cls,
        engine: Engine,
        *,
        settings: Settings | None = None,
    ) -> "CheckpointerParams":
        url = engine.url
        password = url.password
        if password is None or not str(password).strip():
            if settings is not None:
                return cls.from_settings(settings)
            raise RuntimeError("database password is not configured")
        return cls(
            host=str(url.host or (settings.db_host if settings is not None else "127.0.0.1")),
            port=int(url.port or (settings.db_port if settings is not None else 5432)),
            dbname=str(url.database or (settings.db_name if settings is not None else "pilot")),
            user=str(url.username or (settings.db_user if settings is not None else "pilot")),
            password=str(password),
        )


def thread_lock_key(tenant_id: str, thread_id: str) -> str:
    """Frozen §3.2 advisory lock key format: ``{tenant_id}:wf:{thread_id}``."""
    return f"{tenant_id}:wf:{thread_id}"


def _resolve_params(source: CheckpointerParams | Settings | Engine) -> CheckpointerParams:
    if isinstance(source, CheckpointerParams):
        return source
    if isinstance(source, Settings):
        return CheckpointerParams.from_settings(source)
    if isinstance(source, Engine):
        return CheckpointerParams.from_engine(source)
    raise TypeError("unsupported checkpointer connection source")


def _connect_checkpoint(params: CheckpointerParams) -> psycopg.Connection[dict[str, Any]]:
    return psycopg.connect(
        host=params.host,
        port=params.port,
        dbname=params.dbname,
        user=params.user,
        password=params.password,
        connect_timeout=params.connect_timeout,
        autocommit=True,
        row_factory=dict_row,
        options=CHECKPOINT_OPTIONS,
    )


def _connect_lock(params: CheckpointerParams) -> psycopg.Connection[tuple[Any, ...]]:
    return psycopg.connect(
        host=params.host,
        port=params.port,
        dbname=params.dbname,
        user=params.user,
        password=params.password,
        connect_timeout=params.connect_timeout,
        autocommit=True,
    )


def _unlock_safely(conn: psycopg.Connection[Any], key: str) -> None:
    """Release session advisory lock without masking an active exception on broken connections."""
    if conn.closed or conn.broken:
        return
    try:
        conn.execute(
            "SELECT pg_advisory_unlock(hashtextextended(%s, 0))",
            (key,),
        )
    except psycopg.Error:
        # PostgreSQL automatically releases session advisory locks when the session drops.
        if not (conn.closed or conn.broken):
            raise


def _setup_saver_safely(
    conn: psycopg.Connection[dict[str, Any]],
    saver: PostgresSaver,
) -> None:
    """Run idempotent PostgresSaver.setup() serialized against concurrent cold starts."""
    conn.execute(
        "SELECT pg_advisory_lock(hashtextextended(%s, 0))",
        (_SETUP_LOCK_KEY,),
    )
    try:
        saver.setup()
    finally:
        _unlock_safely(conn, _SETUP_LOCK_KEY)


def setup_checkpointer(source: CheckpointerParams | Settings | Engine) -> None:
    """Idempotently initialize LangGraph checkpoint tables inside ``langgraph_ckpt``."""
    params = _resolve_params(source)
    with _connect_checkpoint(params) as conn:
        saver = PostgresSaver(conn)
        _setup_saver_safely(conn, saver)


@contextmanager
def open_checkpointer(
    source: CheckpointerParams | Settings | Engine,
    *,
    setup: bool = False,
) -> Iterator[PostgresSaver]:
    """Yield a short-lived PostgresSaver bound strictly to ``search_path=langgraph_ckpt``."""
    params = _resolve_params(source)
    with _connect_checkpoint(params) as conn:
        saver = PostgresSaver(conn)
        if setup:
            _setup_saver_safely(conn, saver)
        yield saver


@contextmanager
def thread_advisory_lock(
    source: CheckpointerParams | Settings | Engine,
    *,
    tenant_id: str,
    thread_id: str,
) -> Iterator[bool]:
    """Acquire a short-pulse session-level ``pg_try_advisory_lock`` on a dedicated connection.

    Always unlocks via ``pg_advisory_unlock`` and closes the dedicated session in ``finally``
    so no lock is ever held while waiting for human approval.
    """
    params = _resolve_params(source)
    key = thread_lock_key(tenant_id, thread_id)
    with _connect_lock(params) as lock_conn:
        row = lock_conn.execute(
            "SELECT pg_try_advisory_lock(hashtextextended(%s, 0))",
            (key,),
        ).fetchone()
        acquired = bool(row is not None and row[0])
        try:
            yield acquired
        finally:
            if acquired:
                _unlock_safely(lock_conn, key)

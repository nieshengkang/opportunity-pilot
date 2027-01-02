"""Lease-based worker loop executing jobs with claim_epoch fencing and backoff."""

import signal
import socket
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

import psycopg
from sqlalchemy import Connection, Engine
from sqlalchemy.exc import SQLAlchemyError

from pilot.adapters import checkpointer, workflow_store
from pilot.adapters.checkpointer import CheckpointerParams
from pilot.adapters.workflow_store import JobRow
from pilot.application import jobs, runs
from pilot.application.jobs import JobExecutionError, LeaseLostError
from pilot.config import Settings
from pilot.domain.states import JobKind


@dataclass(frozen=True)
class JobContext:
    job: JobRow
    worker_id: str
    trace_id: str


JobHandler = Callable[[Connection, JobContext], None]


@dataclass(frozen=True)
class ProcessOutcome:
    job_id: str
    kind: str
    status: str
    error_code: str | None = None


@dataclass(frozen=True)
class WorkerRunStats:
    reconciled_dead_letters: int
    processed: int
    succeeded: int
    retried: int
    dead_lettered: int
    lease_lost: int


def default_worker_id() -> str:
    host = socket.gethostname()[:32] or "local"
    return f"worker-{host}-{uuid4().hex[:8]}"


def _handle_outbox_dispatch(conn: Connection, ctx: JobContext) -> None:
    ref = ctx.job.payload_ref
    outbox_id = ref.get("outbox_id")
    event_key = ref.get("event_key")
    if isinstance(outbox_id, str) and outbox_id:
        row = workflow_store.get_outbox_event(conn, ctx.job.tenant_id, outbox_id, for_update=True)
        if row is None:
            raise JobExecutionError("outbox_missing", retryable=False)
        if row.status == "PENDING":
            workflow_store.mark_outbox_dispatched(
                conn, tenant_id=ctx.job.tenant_id, outbox_id=row.id
            )
        return
    if isinstance(event_key, str) and event_key:
        row = workflow_store.get_outbox_event_by_key(
            conn, ctx.job.tenant_id, event_key, for_update=True
        )
        if row is None:
            raise JobExecutionError("outbox_missing", retryable=False)
        if row.status == "PENDING":
            workflow_store.mark_outbox_dispatched_by_event_key(
                conn, tenant_id=ctx.job.tenant_id, event_key=row.event_key
            )
        return
    raise JobExecutionError("invalid_outbox_payload_ref", retryable=False)


def _build_workflow_start_handler(
    conn_params: CheckpointerParams | None,
    *,
    settings: Settings | None = None,
) -> JobHandler:
    def _handle(conn: Connection, ctx: JobContext) -> None:
        if ctx.job.run_id is None:
            raise JobExecutionError("run_not_found", retryable=False)
        params = conn_params or CheckpointerParams.from_settings(settings or Settings())
        runs.execute_workflow_start(
            conn,
            tenant_id=ctx.job.tenant_id,
            run_id=ctx.job.run_id,
            trace_id=ctx.trace_id,
            conn_params=params,
        )

    return _handle


def _build_workflow_resume_handler(
    conn_params: CheckpointerParams | None,
    *,
    settings: Settings | None = None,
) -> JobHandler:
    def _handle(conn: Connection, ctx: JobContext) -> None:
        if ctx.job.run_id is None:
            raise JobExecutionError("run_not_found", retryable=False)
        params = conn_params or CheckpointerParams.from_settings(settings or Settings())
        raw_intr = ctx.job.payload_ref.get("interrupt_id")
        expected_interrupt_id = str(raw_intr) if isinstance(raw_intr, str) and raw_intr else None
        runs.execute_workflow_resume(
            conn,
            tenant_id=ctx.job.tenant_id,
            run_id=ctx.job.run_id,
            trace_id=ctx.trace_id,
            conn_params=params,
            expected_interrupt_id=expected_interrupt_id,
        )

    return _handle


def default_handlers(
    conn_params: CheckpointerParams | None = None,
    *,
    settings: Settings | None = None,
) -> dict[str, JobHandler]:
    """Return built-in P3 handlers (outbox dispatch + LangGraph start/resume)."""
    return {
        JobKind.OUTBOX_DISPATCH.value: _handle_outbox_dispatch,
        JobKind.WORKFLOW_START.value: _build_workflow_start_handler(conn_params, settings=settings),
        JobKind.WORKFLOW_RESUME.value: _build_workflow_resume_handler(
            conn_params, settings=settings
        ),
    }


class WorkerRunner:
    """Single-shot and resident PostgreSQL job worker with lease fencing."""

    def __init__(
        self,
        engine: Engine,
        *,
        settings: Settings | None = None,
        worker_id: str | None = None,
        handlers: Mapping[str, JobHandler] | None = None,
    ) -> None:
        self.engine = engine
        self.settings = settings or Settings()
        self.worker_id = worker_id or default_worker_id()
        conn_params: CheckpointerParams | None = None
        try:
            conn_params = CheckpointerParams.from_engine(engine, settings=self.settings)
        except RuntimeError:
            conn_params = None
        self._conn_params: CheckpointerParams | None = conn_params
        self._checkpointer_ready = False
        self._custom_handler_kinds: frozenset[str] = (
            frozenset(handlers.keys()) if handlers is not None else frozenset()
        )
        merged = default_handlers(conn_params, settings=self.settings)
        if handlers is not None:
            merged.update(handlers)
        self.handlers: dict[str, JobHandler] = merged

    def _ensure_checkpointer_ready(self) -> None:
        """Run PostgresSaver.setup() OUTSIDE any open transaction.

        PostgresSaver.setup() executes ``CREATE INDEX CONCURRENTLY`` on cold start,
        which waits on all active virtualxids in the database and would self-deadlock
        if invoked while the caller's own transaction is still open.
        """
        if self._checkpointer_ready:
            return
        params = self._conn_params or CheckpointerParams.from_settings(self.settings)
        checkpointer.setup_checkpointer(params)
        self._checkpointer_ready = True

    def process_one(self, *, tenant_id: str | None = None) -> ProcessOutcome | None:
        with self.engine.begin() as conn:
            claimed = jobs.claim_job(
                conn,
                worker_id=self.worker_id,
                lease_seconds=self.settings.job_lease_seconds,
                tenant_id=tenant_id,
            )
        if claimed is None:
            return None

        trace_id = jobs.new_trace_id()
        ctx = JobContext(job=claimed, worker_id=self.worker_id, trace_id=trace_id)
        handler = self.handlers.get(claimed.kind)
        if handler is None:
            return self._record_failure(
                claimed,
                error_code="unknown_job_kind",
                retryable=False,
                trace_id=trace_id,
            )

        try:
            if (
                claimed.kind
                in {
                    JobKind.WORKFLOW_START.value,
                    JobKind.WORKFLOW_RESUME.value,
                }
                and claimed.kind not in self._custom_handler_kinds
            ):
                self._ensure_checkpointer_ready()
            with self.engine.begin() as conn:
                handler(conn, ctx)
                jobs.finish_job_succeeded(conn, job=claimed)
            return ProcessOutcome(job_id=claimed.id, kind=claimed.kind, status="SUCCEEDED")
        except LeaseLostError:
            return ProcessOutcome(
                job_id=claimed.id,
                kind=claimed.kind,
                status="LEASE_LOST",
                error_code="lease_lost",
            )
        except JobExecutionError as exc:
            return self._record_failure(
                claimed,
                error_code=exc.error_code,
                retryable=exc.retryable,
                trace_id=trace_id,
            )
        except (SQLAlchemyError, psycopg.Error):
            return self._record_failure(
                claimed,
                error_code="db_unavailable",
                retryable=True,
                trace_id=trace_id,
            )
        except Exception:
            return self._record_failure(
                claimed,
                error_code="worker_handler_error",
                retryable=True,
                trace_id=trace_id,
            )

    def _record_failure(
        self,
        claimed: JobRow,
        *,
        error_code: str,
        retryable: bool,
        trace_id: str,
    ) -> ProcessOutcome:
        try:
            with self.engine.begin() as conn:
                result = jobs.fail_claimed_job(
                    conn,
                    job=claimed,
                    error_code=error_code,
                    retryable=retryable,
                    retry_base_seconds=self.settings.job_retry_base_seconds,
                    trace_id=trace_id,
                )
            return ProcessOutcome(
                job_id=result.job.id,
                kind=result.job.kind,
                status=result.job.status,
                error_code=error_code,
            )
        except LeaseLostError:
            return ProcessOutcome(
                job_id=claimed.id,
                kind=claimed.kind,
                status="LEASE_LOST",
                error_code="lease_lost",
            )

    def run_reconcile(self, *, tenant_id: str | None = None) -> int:
        with self.engine.begin() as conn:
            dead_lettered = jobs.reconcile_expired_leases(conn, tenant_id=tenant_id)
        return len(dead_lettered)

    def run_once(
        self,
        *,
        reconcile: bool = True,
        max_jobs: int | None = None,
        tenant_id: str | None = None,
    ) -> WorkerRunStats:
        reconciled = self.run_reconcile(tenant_id=tenant_id) if reconcile else 0
        processed = succeeded = retried = dead_lettered = lease_lost = 0
        while max_jobs is None or processed < max_jobs:
            outcome = self.process_one(tenant_id=tenant_id)
            if outcome is None:
                break
            processed += 1
            if outcome.status == "SUCCEEDED":
                succeeded += 1
            elif outcome.status == "RETRYABLE":
                retried += 1
            elif outcome.status == "DEAD_LETTER":
                dead_lettered += 1
            elif outcome.status == "LEASE_LOST":
                lease_lost += 1
        return WorkerRunStats(
            reconciled_dead_letters=reconciled,
            processed=processed,
            succeeded=succeeded,
            retried=retried,
            dead_lettered=dead_lettered,
            lease_lost=lease_lost,
        )

    def run_forever(
        self,
        *,
        reconcile: bool = True,
        poll_interval: float = 1.0,
        max_jobs: int | None = None,
        tenant_id: str | None = None,
        stop_event: threading.Event | None = None,
    ) -> WorkerRunStats:
        event = stop_event or threading.Event()
        previous_handlers: dict[int, Any] = {}
        installed_signals = False
        if threading.current_thread() is threading.main_thread():

            def _handle_stop(signum: int, frame: Any) -> None:
                _ = signum
                _ = frame
                event.set()

            for sig in (signal.SIGINT, getattr(signal, "SIGTERM", None)):
                if sig is not None:
                    previous_handlers[sig] = signal.getsignal(sig)
                    signal.signal(sig, _handle_stop)
            installed_signals = True

        reconciled = processed = succeeded = retried = dead_lettered = lease_lost = 0
        try:
            while not event.is_set():
                remaining = None if max_jobs is None else max(0, max_jobs - processed)
                if remaining == 0:
                    break
                cycle = self.run_once(
                    reconcile=reconcile,
                    max_jobs=remaining,
                    tenant_id=tenant_id,
                )
                reconciled += cycle.reconciled_dead_letters
                processed += cycle.processed
                succeeded += cycle.succeeded
                retried += cycle.retried
                dead_lettered += cycle.dead_lettered
                lease_lost += cycle.lease_lost
                if max_jobs is not None and processed >= max_jobs:
                    break
                if cycle.processed == 0:
                    event.wait(max(0.05, poll_interval))
        finally:
            if installed_signals:
                for sig, prev in previous_handlers.items():
                    signal.signal(sig, prev)

        return WorkerRunStats(
            reconciled_dead_letters=reconciled,
            processed=processed,
            succeeded=succeeded,
            retried=retried,
            dead_lettered=dead_lettered,
            lease_lost=lease_lost,
        )

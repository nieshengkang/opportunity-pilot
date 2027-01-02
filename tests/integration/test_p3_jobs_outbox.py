"""T16 PostgreSQL integration tests: 0004 migration, langgraph_ckpt, leases, DLQ and CLI."""

import hashlib
import os
import subprocess
import sys
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from threading import Barrier
from typing import Any, TypedDict
from uuid import uuid4

import psycopg
import pytest
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from psycopg import sql
from psycopg.rows import dict_row
from sqlalchemy import Connection, Engine, create_engine, delete, select, text
from sqlalchemy.exc import IntegrityError

from pilot.adapters import tables as t
from pilot.adapters import workflow_store
from pilot.adapters.database import database_url
from pilot.application import audit, jobs
from pilot.application.context import Member
from pilot.application.errors import Problem
from pilot.application.jobs import JobExecutionError, LeaseLostError
from pilot.config import Settings
from pilot.domain.workflow import api_inbox_key, card_outbox_key, resume_outbox_key
from pilot.worker import JobContext, WorkerRunner

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(os.getenv("PILOT_TEST_POSTGRES") != "1", reason="PostgreSQL opt-in"),
]

ROOT = Path(__file__).resolve().parents[2]
HASH_1 = "421cf87c889c5dd2d2159612d843ee430fb12ee16d76779cbe2eb532a80ea441"


def _uid() -> str:
    return uuid4().hex


def _engine_or_skip() -> Engine:
    url = database_url(Settings())
    if url is None:
        pytest.skip("PILOT_DB_PASSWORD not configured")
    return create_engine(url, pool_size=6, max_overflow=4, pool_pre_ping=True, hide_parameters=True)


def _seed_review_context(
    conn: Connection,
    *,
    tenant_id: str,
    quote_status: str = "IN_REVIEW",
    round_status: str = "PENDING",
    run_status: str = "QUEUED",
) -> dict[str, Any]:
    sales_id = f"sales_{_uid()[:8]}"
    tech_id = f"tech_{_uid()[:8]}"
    account_id = f"ACC-{_uid()[:8]}"
    opp_id = f"OP-{_uid()[:8]}"
    req_id = f"REQ-{_uid()[:8]}"
    match_id = f"MAT-{_uid()[:8]}"
    prop_id = f"PRP-{_uid()[:8]}"
    quote_id = f"QT-{_uid()[:8]}"
    round_id = f"RR-{_uid()[:8]}"
    task_id = f"RT-{_uid()[:8]}"
    run_id = workflow_store.new_run_id()
    thread_id = workflow_store.new_thread_id()
    now = workflow_store.db_clock(conn)

    conn.execute(t.tenants.insert().values(id=tenant_id, name=tenant_id))
    conn.execute(t.users.insert().values([{"id": sales_id}, {"id": tech_id}]))
    conn.execute(
        t.memberships.insert().values(
            [
                {"tenant_id": tenant_id, "user_id": sales_id, "role": "sales", "active": True},
                {"tenant_id": tenant_id, "user_id": tech_id, "role": "technical", "active": True},
            ]
        )
    )
    conn.execute(
        t.accounts.insert().values(tenant_id=tenant_id, id=account_id, name="Test Account")
    )
    conn.execute(
        t.opportunities.insert().values(
            tenant_id=tenant_id,
            id=opp_id,
            account_id=account_id,
            owner_id=sales_id,
            title="T16 Test Opp",
            budget_incl_tax=Decimal("360000.00"),
            currency="CNY",
        )
    )
    conn.execute(
        t.products.insert().values(
            tenant_id=tenant_id,
            sku="READER",
            name="门禁读头",
            unit="个",
            capacity_per_controller=None,
        )
    )
    conn.execute(
        t.price_books.insert().values(
            tenant_id=tenant_id,
            id="PL-01",
            currency="CNY",
            tax_rate=Decimal("0.130000"),
            effective_from=datetime(2026, 1, 1, tzinfo=UTC),
            effective_to=datetime(2028, 12, 31, tzinfo=UTC),
        )
    )
    conn.execute(
        t.price_items.insert().values(
            tenant_id=tenant_id,
            price_book_id="PL-01",
            sku="READER",
            unit_price_excl_tax=Decimal("800.00"),
        )
    )
    conn.execute(
        t.requirements.insert().values(
            tenant_id=tenant_id,
            id=req_id,
            opportunity_id=opp_id,
            rev=1,
            base_rev=None,
            status="CONFIRMED",
            fields={"site_readers": [80, 80, 80]},
            confirmed_by=sales_id,
            confirmed_at=now,
            created_by=sales_id,
        )
    )
    conn.execute(
        t.product_matches.insert().values(
            tenant_id=tenant_id,
            id=match_id,
            opportunity_id=opp_id,
            requirement_rev=1,
            release_id="K1",
            capacity_result={"controllers_total": 12},
            dependency_path=[],
            created_by=sales_id,
        )
    )
    conn.execute(
        t.proposals.insert().values(
            tenant_id=tenant_id,
            id=prop_id,
            opportunity_id=opp_id,
            rev=1,
            match_id=match_id,
            requirement_rev=1,
            release_id="K1",
            lines=[{"sku": "READER", "qty": 240}],
            citations=[],
            created_by=sales_id,
        )
    )
    content_hash = HASH_1
    conn.execute(
        t.quotes.insert().values(
            tenant_id=tenant_id,
            id=quote_id,
            rev=1,
            base_rev=None,
            opportunity_id=opp_id,
            status=quote_status,
            requirement_rev=1,
            proposal_rev=1,
            match_id=match_id,
            price_book_id="PL-01",
            release_id="K1",
            budget_incl_tax=Decimal("360000.00"),
            discount_rate=Decimal("0.080000"),
            tax_rate=Decimal("0.130000"),
            subtotal_excl_tax=Decimal("192000.00"),
            net_total=Decimal("176640.00"),
            tax_total=Decimal("22963.20"),
            gross_total=Decimal("199603.20"),
            over_budget_by=Decimal("0.00"),
            can_submit=True,
            required_roles=["technical"],
            content_hash=content_hash,
            valid_until=now + timedelta(days=30),
            submitted_by=sales_id if quote_status != "DRAFT" else None,
            submitted_at=now if quote_status != "DRAFT" else None,
            created_by=sales_id,
        )
    )
    conn.execute(
        t.review_rounds.insert().values(
            tenant_id=tenant_id,
            id=round_id,
            quote_id=quote_id,
            quote_rev=1,
            round_no=1,
            subject_type="QUOTE",
            subject_id=quote_id,
            subject_rev=1,
            content_hash=content_hash,
            approval_policy_version="P2-AP-1",
            required_roles=["technical"],
            status=round_status,
            submitted_by=sales_id,
            deadline_at=now + timedelta(hours=48),
            resolved_at=now if round_status != "PENDING" else None,
        )
    )
    conn.execute(
        t.review_tasks.insert().values(
            tenant_id=tenant_id,
            id=task_id,
            opportunity_id=opp_id,
            assignee_id=tech_id,
            status="PENDING" if round_status == "PENDING" else round_status,
            round_id=round_id,
            quote_id=quote_id,
            quote_rev=1,
            required_role="technical",
            content_hash=content_hash,
            deadline_at=now + timedelta(hours=48),
        )
    )
    resolved_at = now if run_status in ("SUCCEEDED", "FAILED", "CANCELLED") else None
    conn.execute(
        t.workflow_runs.insert().values(
            tenant_id=tenant_id,
            id=run_id,
            thread_id=thread_id,
            quote_id=quote_id,
            quote_rev=1,
            round_id=round_id,
            status=run_status,
            error_code="db_unavailable" if run_status == "FAILED" else None,
            started_at=now if run_status in ("RUNNING", "WAITING", "FAILED") else None,
            resolved_at=resolved_at,
        )
    )
    return {
        "tenant_id": tenant_id,
        "sales_id": sales_id,
        "tech_id": tech_id,
        "account_id": account_id,
        "opp_id": opp_id,
        "req_id": req_id,
        "match_id": match_id,
        "prop_id": prop_id,
        "quote_id": quote_id,
        "round_id": round_id,
        "task_id": task_id,
        "run_id": run_id,
        "thread_id": thread_id,
        "content_hash": content_hash,
    }


def _cleanup_tenant(conn: Connection, tenant_id: str, users: list[str] | None = None) -> None:
    for table in (
        t.review_task_forms,
        t.outbox,
        t.inbox,
        t.jobs,
        t.run_events,
        t.workflow_runs,
        t.artifacts,
        t.delivery_packages,
        t.review_decisions,
        t.review_tasks,
        t.review_rounds,
        t.quote_lines,
        t.quotes,
        t.proposals,
        t.product_matches,
        t.requirements,
        t.opportunity_messages,
        t.price_items,
        t.price_books,
        t.products,
        t.opportunities,
        t.accounts,
        t.idempotency_records,
        t.audit_events,
        t.memberships,
    ):
        conn.execute(delete(table).where(table.c.tenant_id == tenant_id))
    conn.execute(delete(t.tenants).where(t.tenants.c.id == tenant_id))
    if users:
        conn.execute(delete(t.users).where(t.users.c.id.in_(users)))


@pytest.fixture()
def pg_engine() -> Iterator[Engine]:
    engine = _engine_or_skip()
    try:
        yield engine
    finally:
        engine.dispose()


class _CheckpointDemoState(TypedDict):
    value: int
    decision: str | None


def test_ac1_disposable_db_0004_roundtrip_and_langgraph_ckpt_isolation() -> None:
    cfg = Settings()
    if cfg.db_host not in ("127.0.0.1", "::1", "localhost") or cfg.db_password is None:
        pytest.skip("Local PostgreSQL engine required for disposable DB verification")

    temp_db = "pilot_t16_" + _uid()[:12]
    db_ident = sql.Identifier(temp_db)
    env = dict(os.environ, PILOT_DB_NAME=temp_db, PYTHONUTF8="1")

    def run_module(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", *args],
            env=env,
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )

    with psycopg.connect(
        dbname="postgres",
        host=cfg.db_host,
        port=cfg.db_port,
        user=cfg.db_user,
        password=cfg.db_password.get_secret_value(),
        connect_timeout=5,
        autocommit=True,
    ) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(db_ident))
        try:
            # 1. upgrade head -> check schema, 27 tables, inbox.event_key width=320
            run_module("alembic", "upgrade", "head")
            with psycopg.connect(
                dbname=temp_db,
                host=cfg.db_host,
                port=cfg.db_port,
                user=cfg.db_user,
                password=cfg.db_password.get_secret_value(),
            ) as conn:
                schemas = {
                    r[0]
                    for r in conn.execute(
                        "SELECT schema_name FROM information_schema.schemata"
                    ).fetchall()
                }
                assert "langgraph_ckpt" in schemas

                public_tables = {
                    r[0]
                    for r in conn.execute(
                        "SELECT table_name FROM information_schema.tables "
                        "WHERE table_schema = 'public'"
                    ).fetchall()
                }
                assert {
                    "workflow_runs",
                    "run_events",
                    "jobs",
                    "inbox",
                    "outbox",
                    "review_task_forms",
                } <= public_tables

                char_len = conn.execute(
                    "SELECT character_maximum_length FROM information_schema.columns "
                    "WHERE table_schema='public' AND table_name='inbox' "
                    "AND column_name='event_key'"
                ).fetchone()
                assert char_len == (320,)

            # 2. downgrade -1 -> verify langgraph_ckpt & 6 tables removed
            run_module("alembic", "downgrade", "-1")
            with psycopg.connect(
                dbname=temp_db,
                host=cfg.db_host,
                port=cfg.db_port,
                user=cfg.db_user,
                password=cfg.db_password.get_secret_value(),
            ) as conn:
                schemas_after = {
                    r[0]
                    for r in conn.execute(
                        "SELECT schema_name FROM information_schema.schemata"
                    ).fetchall()
                }
                assert "langgraph_ckpt" not in schemas_after
                public_after = {
                    r[0]
                    for r in conn.execute(
                        "SELECT table_name FROM information_schema.tables "
                        "WHERE table_schema = 'public'"
                    ).fetchall()
                }
                assert public_after.isdisjoint(
                    {"workflow_runs", "run_events", "jobs", "inbox", "outbox", "review_task_forms"}
                )

            # 3. upgrade head again + alembic check == zero diff
            run_module("alembic", "upgrade", "head")
            chk1 = run_module("alembic", "check")
            assert "No new upgrade operations detected" in chk1.stdout

            # 4. PostgresSaver setup + interrupt/resume across separate connections
            def _build_demo_graph(saver: PostgresSaver) -> Any:
                def step_one(state: _CheckpointDemoState) -> dict[str, Any]:
                    approved = interrupt({"step": "wait", "value": state["value"]})
                    return {"decision": str(approved)}

                builder = StateGraph(_CheckpointDemoState)
                builder.add_node("step_one", step_one)
                builder.add_edge(START, "step_one")
                builder.add_edge("step_one", END)
                return builder.compile(checkpointer=saver)

            thread_id = f"thr-{_uid()}"
            config: dict[str, Any] = {"configurable": {"thread_id": thread_id}}

            with psycopg.connect(
                dbname=temp_db,
                host=cfg.db_host,
                port=cfg.db_port,
                user=cfg.db_user,
                password=cfg.db_password.get_secret_value(),
                autocommit=True,
                row_factory=dict_row,
                options="-c search_path=langgraph_ckpt",
            ) as ckpt_conn1:
                saver1 = PostgresSaver(ckpt_conn1)
                saver1.setup()
                graph1 = _build_demo_graph(saver1)
                interrupted = graph1.invoke({"value": 42, "decision": None}, config=config)
                assert "__interrupt__" in interrupted

                ckpt_tables = {
                    r["table_name"]
                    for r in ckpt_conn1.execute(
                        "SELECT table_name FROM information_schema.tables "
                        "WHERE table_schema = 'langgraph_ckpt'"
                    ).fetchall()
                }
                assert {
                    "checkpoints",
                    "checkpoint_blobs",
                    "checkpoint_writes",
                    "checkpoint_migrations",
                } <= ckpt_tables

                public_with_ckpt = {
                    r["table_name"]
                    for r in ckpt_conn1.execute(
                        "SELECT table_name FROM information_schema.tables "
                        "WHERE table_schema = 'public'"
                    ).fetchall()
                }
                assert "checkpoints" not in public_with_ckpt
                assert "checkpoint_blobs" not in public_with_ckpt

            # Reconnect on a brand-new connection and resume from persisted checkpoint
            with psycopg.connect(
                dbname=temp_db,
                host=cfg.db_host,
                port=cfg.db_port,
                user=cfg.db_user,
                password=cfg.db_password.get_secret_value(),
                autocommit=True,
                row_factory=dict_row,
                options="-c search_path=langgraph_ckpt",
            ) as ckpt_conn2:
                saver2 = PostgresSaver(ckpt_conn2)
                pending = saver2.get_tuple({"configurable": {"thread_id": thread_id}})
                assert pending is not None
                graph2 = _build_demo_graph(saver2)
                resumed = graph2.invoke(Command(resume="APPROVED"), config=config)
                assert resumed["value"] == 42
                assert resumed["decision"] == "APPROVED"

            # alembic check must STILL show zero diff after PostgresSaver.setup()!
            chk2 = run_module("alembic", "check")
            assert "No new upgrade operations detected" in chk2.stdout
        finally:
            admin.execute(sql.SQL("DROP DATABASE {}").format(db_ident))


def test_ac1_cascade_delete_preserves_p2_cleanup_pattern(pg_engine: Engine) -> None:
    tenant_id = f"t_cas_{_uid()[:10]}"
    users: list[str] = []
    try:
        with pg_engine.begin() as conn:
            ctx = _seed_review_context(conn, tenant_id=tenant_id)
            users = [ctx["sales_id"], ctx["tech_id"]]

            workflow_store.append_run_event(
                conn,
                tenant_id=tenant_id,
                run_id=ctx["run_id"],
                event_type="run.queued",
                node_name="api",
                payload={
                    "quote_id": ctx["quote_id"],
                    "quote_rev": 1,
                    "round_id": ctx["round_id"],
                    "round_no": 1,
                },
                trace_id=f"tr-{_uid()[:8]}",
            )
            workflow_store.enqueue_job(
                conn,
                tenant_id=tenant_id,
                kind="WORKFLOW_START",
                dedupe_key=f"start:{ctx['run_id']}",
                run_id=ctx["run_id"],
                round_id=ctx["round_id"],
            )
            workflow_store.insert_inbox_event(
                conn,
                tenant_id=tenant_id,
                event_key=f"evt-{_uid()[:8]}",
                source="CALLBACK_SIM",
                target_id=ctx["task_id"],
                actor_id=ctx["tech_id"],
                payload_hash=HASH_1,
                status="PROCESSED",
                trace_id=f"tr-{_uid()[:8]}",
            )
            workflow_store.insert_outbox_event(
                conn,
                tenant_id=tenant_id,
                event_key=resume_outbox_key(tenant_id, ctx["round_id"]),
                kind="WORKFLOW_RESUME",
                run_id=ctx["run_id"],
                round_id=ctx["round_id"],
                payload={"round_id": ctx["round_id"], "outcome": "APPROVED"},
                trace_id=f"tr-{_uid()[:8]}",
            )
            workflow_store.upsert_review_task_form(
                conn,
                tenant_id=tenant_id,
                task_id=ctx["task_id"],
                round_id=ctx["round_id"],
                required_role="technical",
                form_payload={"quote_id": ctx["quote_id"]},
                prepared_by_run_id=ctx["run_id"],
            )

            # Simulate P2 cleanup deleting ONLY parent tables (never explicitly touching P3 tables).
            for table in (
                t.review_tasks,
                t.review_rounds,
                t.quotes,
                t.proposals,
                t.product_matches,
                t.requirements,
                t.price_items,
                t.price_books,
                t.products,
                t.opportunities,
                t.accounts,
                t.memberships,
            ):
                conn.execute(delete(table).where(table.c.tenant_id == tenant_id))
            conn.execute(delete(t.tenants).where(t.tenants.c.id == tenant_id))

            for child in (
                t.workflow_runs,
                t.run_events,
                t.jobs,
                t.inbox,
                t.outbox,
                t.review_task_forms,
            ):
                remaining = conn.scalar(
                    select(child.c.tenant_id).where(child.c.tenant_id == tenant_id).limit(1)
                )
                assert remaining is None, f"{child.name} was not cascade-deleted"
    finally:
        with pg_engine.begin() as conn:
            _cleanup_tenant(conn, tenant_id, users)


def test_ac2_concurrent_claim_lease_expiry_and_epoch_split_brain(pg_engine: Engine) -> None:
    tenant_id = f"t_ac2_{_uid()[:10]}"
    users: list[str] = []
    try:
        with pg_engine.begin() as conn:
            ctx = _seed_review_context(conn, tenant_id=tenant_id)
            users = [ctx["sales_id"], ctx["tech_id"]]
            job = workflow_store.enqueue_job(
                conn,
                tenant_id=tenant_id,
                kind="WORKFLOW_START",
                dedupe_key=f"start:{ctx['run_id']}",
                run_id=ctx["run_id"],
                round_id=ctx["round_id"],
                max_attempts=3,
            )
            assert job is not None
            job_id = job.id

        # 1. Two workers race FOR UPDATE SKIP LOCKED on one queued job
        barrier = Barrier(2)

        def _claim(worker_name: str) -> workflow_store.JobRow | None:
            barrier.wait(timeout=5)
            with pg_engine.begin() as c:
                return jobs.claim_job(
                    c, worker_id=worker_name, lease_seconds=30, tenant_id=tenant_id
                )

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(_claim, "worker-A")
            f2 = pool.submit(_claim, "worker-B")
            r1, r2 = f1.result(timeout=10), f2.result(timeout=10)

        winners = [r for r in (r1, r2) if r is not None]
        assert len(winners) == 1
        worker_a_job = winners[0]
        assert worker_a_job.id == job_id
        assert worker_a_job.attempt == 1
        assert worker_a_job.claim_epoch == 1

        # 2. Simulate Worker A crash + lease expiry -> Worker B reclaims (claim_epoch=2)
        with pg_engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE jobs SET lease_until = clock_timestamp() - interval '5 seconds' "
                    "WHERE tenant_id = :t AND id = :id"
                ),
                {"t": tenant_id, "id": job_id},
            )
        with pg_engine.begin() as conn:
            worker_b_job = jobs.claim_job(
                conn, worker_id="worker-B", lease_seconds=30, tenant_id=tenant_id
            )
        assert worker_b_job is not None
        assert worker_b_job.id == job_id
        assert worker_b_job.claimed_by == "worker-B"
        assert worker_b_job.attempt == 2
        assert worker_b_job.claim_epoch == 2

        # 3. Stale Worker A (claim_epoch=1) fails renew_lease and rolls back business write
        with pg_engine.begin() as conn:
            with pytest.raises(LeaseLostError):
                jobs.renew_lease(conn, job=worker_a_job, lease_seconds=30)

        with pytest.raises(LeaseLostError):
            with pg_engine.begin() as conn:
                workflow_store.append_run_event(
                    conn,
                    tenant_id=tenant_id,
                    run_id=ctx["run_id"],
                    event_type="run.started",
                    node_name="worker",
                    payload={"attempt_no": 1, "graph_version": "p3.v1"},
                    trace_id=f"tr-{_uid()[:8]}",
                )
                jobs.finish_job_succeeded(conn, job=worker_a_job)

        with pg_engine.begin() as conn:
            # Verify the business write from stale Worker A rolled back completely
            assert workflow_store.list_run_events(conn, tenant_id, ctx["run_id"]) == []
            current = workflow_store.get_job(conn, tenant_id, job_id)
            assert current is not None
            assert current.status == "CLAIMED"
            assert current.claim_epoch == 2

            # 4. Worker B (claim_epoch=2) finishes cleanly
            done = jobs.finish_job_succeeded(conn, job=worker_b_job)
            assert done.status == "SUCCEEDED"
            assert done.claim_epoch == 2
    finally:
        with pg_engine.begin() as conn:
            _cleanup_tenant(conn, tenant_id, users)


def test_ac3_backoff_dlq_reconcile_and_cli_replay_subprocess(pg_engine: Engine) -> None:
    tenant_id = f"t_ac3_{_uid()[:10]}"
    users: list[str] = []
    try:
        with pg_engine.begin() as conn:
            ctx = _seed_review_context(conn, tenant_id=tenant_id, run_status="RUNNING")
            users = [ctx["sales_id"], ctx["tech_id"]]
            outbox_row = workflow_store.insert_outbox_event(
                conn,
                tenant_id=tenant_id,
                event_key=card_outbox_key(tenant_id, ctx["task_id"]),
                kind="CARD_DISPATCH_SIM",
                run_id=ctx["run_id"],
                round_id=ctx["round_id"],
                payload={"task_id": ctx["task_id"]},
                trace_id=f"tr-{_uid()[:8]}",
                on_conflict="raise",
            )
            assert outbox_row is not None
            job = workflow_store.enqueue_job(
                conn,
                tenant_id=tenant_id,
                kind="OUTBOX_DISPATCH",
                dedupe_key=f"dispatch:{outbox_row.id}",
                run_id=ctx["run_id"],
                round_id=ctx["round_id"],
                payload_ref={"outbox_id": outbox_row.id},
                max_attempts=2,
            )
            assert job is not None

        # 1. Transient failure with backoff_base=2 -> RETRYABLE, available_at > clock_timestamp()
        def _always_fail(conn: Connection, jctx: JobContext) -> None:
            _ = (conn, jctx)
            raise JobExecutionError("db_unavailable", retryable=True)

        runner_retry = WorkerRunner(
            pg_engine,
            settings=Settings(job_lease_seconds=30, job_retry_base_seconds=2),
            worker_id="w-retry",
            handlers={"OUTBOX_DISPATCH": _always_fail},
        )
        outcome1 = runner_retry.process_one(tenant_id=tenant_id)
        assert outcome1 is not None and outcome1.status == "RETRYABLE"

        with pg_engine.begin() as conn:
            j1 = workflow_store.get_job(conn, tenant_id, job.id)
            assert j1 is not None
            assert j1.status == "RETRYABLE"
            assert j1.attempt == 1
            assert j1.available_at > workflow_store.db_clock(conn)
            # Immediate claim respects backoff window
            assert (
                jobs.claim_job(conn, worker_id="w-early", lease_seconds=30, tenant_id=tenant_id)
                is None
            )
            run1 = workflow_store.get_workflow_run(conn, tenant_id, ctx["run_id"])
            assert run1 is not None and run1.status == "RETRYABLE"
            events1 = workflow_store.list_run_events(conn, tenant_id, ctx["run_id"])
            assert [e.event_type for e in events1] == ["run.retry_scheduled"]

            # Fast-forward available_at for attempt #2
            conn.execute(
                text(
                    "UPDATE jobs SET available_at = clock_timestamp() - interval '1 second' "
                    "WHERE tenant_id = :t AND id = :id"
                ),
                {"t": tenant_id, "id": job.id},
            )

        # 2. Second failure reaches max_attempts=2 -> DEAD_LETTER + workflow_runs FAILED
        outcome2 = runner_retry.process_one(tenant_id=tenant_id)
        assert outcome2 is not None and outcome2.status == "DEAD_LETTER"
        with pg_engine.begin() as conn:
            j2 = workflow_store.get_job(conn, tenant_id, job.id)
            assert j2 is not None and j2.status == "DEAD_LETTER" and j2.attempt == 2
            run2 = workflow_store.get_workflow_run(conn, tenant_id, ctx["run_id"])
            assert run2 is not None and run2.status == "FAILED" and run2.resolved_at is not None
            events2 = workflow_store.list_run_events(conn, tenant_id, ctx["run_id"])
            assert [e.event_type for e in events2] == ["run.retry_scheduled", "run.failed"]
            audits = (
                conn.execute(
                    select(t.audit_events.c.action).where(t.audit_events.c.tenant_id == tenant_id)
                )
                .scalars()
                .all()
            )
            assert "job.dead_lettered" in audits
            assert "workflow.failed" in audits

        # 3. Subprocess CLI replay-dlq exit codes (2 missing, 3 non-DLQ/closed, 0 success)
        def _cli(*args: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                [sys.executable, "-m", "pilot.cli", *args],
                cwd=ROOT,
                env=dict(os.environ, PYTHONUTF8="1"),
                capture_output=True,
                text=True,
            )

        missing_res = _cli("worker", "replay-dlq", "--tenant", tenant_id, "--job-id", "JOB-missing")
        assert missing_res.returncode == 2

        # Create a non-DLQ job to verify exit code 3
        with pg_engine.begin() as conn:
            queued_job = workflow_store.enqueue_job(
                conn,
                tenant_id=tenant_id,
                kind="OUTBOX_DISPATCH",
                dedupe_key=f"other:{_uid()[:8]}",
                run_id=ctx["run_id"],
                round_id=ctx["round_id"],
                payload_ref={"outbox_id": outbox_row.id},
            )
            assert queued_job is not None

        non_dlq_res = _cli("worker", "replay-dlq", "--tenant", tenant_id, "--job-id", queued_job.id)
        assert non_dlq_res.returncode == 3

        # Cancel the queued helper job so `pilot worker --once` only processes our replayed job
        with pg_engine.begin() as conn:
            conn.execute(
                text("UPDATE jobs SET status = 'CANCELLED' WHERE tenant_id = :t AND id = :id"),
                {"t": tenant_id, "id": queued_job.id},
            )

        # Replay the DEAD_LETTER job via CLI -> exit 0
        replay_res = _cli(
            "worker",
            "replay-dlq",
            "--tenant",
            tenant_id,
            "--job-id",
            job.id,
            "--actor",
            ctx["sales_id"],
        )
        assert replay_res.returncode == 0, replay_res.stderr

        with pg_engine.begin() as conn:
            j3 = workflow_store.get_job(conn, tenant_id, job.id)
            assert j3 is not None and j3.status == "QUEUED" and j3.max_attempts == 3
            run3 = workflow_store.get_workflow_run(conn, tenant_id, ctx["run_id"])
            assert run3 is not None and run3.status == "RETRYABLE" and run3.resolved_at is None

        # 4. Run real `pilot worker --once` subprocess -> completes OUTBOX_DISPATCH -> DISPATCHED
        worker_res = _cli("worker", "--once", "--worker-id", "cli-once-test")
        assert worker_res.returncode == 0, worker_res.stderr

        with pg_engine.begin() as conn:
            j4 = workflow_store.get_job(conn, tenant_id, job.id)
            assert j4 is not None and j4.status == "SUCCEEDED"
            ob4 = workflow_store.get_outbox_event(conn, tenant_id, outbox_row.id)
            assert ob4 is not None and ob4.status == "DISPATCHED" and ob4.dispatched_at is not None
            audits_after = (
                conn.execute(
                    select(t.audit_events.c.action).where(t.audit_events.c.tenant_id == tenant_id)
                )
                .scalars()
                .all()
            )
            assert "job.replayed" in audits_after

        # 5. Reconcile expired lease at max_attempts + reject replay on non-PENDING round
        with pg_engine.begin() as conn:
            stuck = workflow_store.enqueue_job(
                conn,
                tenant_id=tenant_id,
                kind="WORKFLOW_START",
                dedupe_key=f"stuck:{_uid()[:8]}",
                run_id=ctx["run_id"],
                round_id=ctx["round_id"],
                max_attempts=1,
            )
            assert stuck is not None
            conn.execute(
                text(
                    "UPDATE jobs SET status = 'CLAIMED', attempt = 1, claim_epoch = 1, "
                    "claimed_by = 'crashed-w', lease_until = clock_timestamp() - interval '5s' "
                    "WHERE tenant_id = :t AND id = :id"
                ),
                {"t": tenant_id, "id": stuck.id},
            )
        reconciled_count = WorkerRunner(pg_engine).run_reconcile(tenant_id=tenant_id)
        assert reconciled_count == 1
        with pg_engine.begin() as conn:
            stuck_after = workflow_store.get_job(conn, tenant_id, stuck.id)
            assert stuck_after is not None and stuck_after.status == "DEAD_LETTER"
            conn.execute(
                text(
                    "UPDATE review_rounds "
                    "SET status = 'CANCELLED', resolved_at = clock_timestamp() "
                    "WHERE tenant_id = :t AND id = :id"
                ),
                {"t": tenant_id, "id": ctx["round_id"]},
            )
        closed_res = _cli("worker", "replay-dlq", "--tenant", tenant_id, "--job-id", stuck.id)
        assert closed_res.returncode == 3
    finally:
        with pg_engine.begin() as conn:
            _cleanup_tenant(conn, tenant_id, users)


def test_ac4_inbox_outbox_uniqueness_task_forms_and_audit_rollback(pg_engine: Engine) -> None:
    tenant_id = f"t_ac4_{_uid()[:10]}"
    users: list[str] = []
    try:
        with pg_engine.begin() as conn:
            ctx = _seed_review_context(conn, tenant_id=tenant_id)
            users = [ctx["sales_id"], ctx["tech_id"]]

            # 1. inbox: 320-char event_key + duplicate increment + payload_hash conflict
            long_key = api_inbox_key("RT-" + "a" * 125, "k" * 128)
            assert len(long_key) <= 320
            max_key = "api:" + ("x" * 316)
            assert len(max_key) == 320
            digest_a = hashlib.sha256(b'{"decision":"approve"}').hexdigest()
            digest_b = hashlib.sha256(b'{"decision":"reject"}').hexdigest()

            first = jobs.record_inbox_event(
                conn,
                tenant_id=tenant_id,
                event_key=max_key,
                source="API",
                target_id=ctx["task_id"],
                actor_id=ctx["tech_id"],
                payload_hash=digest_a,
                status="PROCESSED",
                trace_id=f"tr-{_uid()[:8]}",
                cached_status=200,
                cached_response={"applied": True},
            )
            assert not first.is_duplicate
            assert first.row.duplicate_count == 0

            dup = jobs.record_inbox_event(
                conn,
                tenant_id=tenant_id,
                event_key=max_key,
                source="API",
                target_id=ctx["task_id"],
                actor_id=ctx["tech_id"],
                payload_hash=digest_a,
                status="PROCESSED",
                trace_id=f"tr-{_uid()[:8]}",
            )
            assert dup.is_duplicate
            assert dup.row.duplicate_count == 1

            with pytest.raises(Problem) as conflict:
                jobs.record_inbox_event(
                    conn,
                    tenant_id=tenant_id,
                    event_key=max_key,
                    source="API",
                    target_id=ctx["task_id"],
                    actor_id=ctx["tech_id"],
                    payload_hash=digest_b,
                    status="PROCESSED",
                    trace_id=f"tr-{_uid()[:8]}",
                )
            assert conflict.value.code == "idempotency_conflict"

            with pytest.raises(IntegrityError):
                with conn.begin_nested():
                    workflow_store.insert_inbox_event(
                        conn,
                        tenant_id=tenant_id,
                        event_key=max_key,
                        source="API",
                        target_id=ctx["task_id"],
                        actor_id=ctx["tech_id"],
                        payload_hash=digest_a,
                        status="PROCESSED",
                        trace_id=f"tr-{_uid()[:8]}",
                        on_conflict="raise",
                    )

            # 2. outbox unique (tenant_id, event_key)
            r_key = resume_outbox_key(tenant_id, ctx["round_id"])
            ob1 = jobs.enqueue_outbox_event(
                conn,
                tenant_id=tenant_id,
                event_key=r_key,
                kind="WORKFLOW_RESUME",
                run_id=ctx["run_id"],
                round_id=ctx["round_id"],
                payload={"round_id": ctx["round_id"], "outcome": "APPROVED"},
                trace_id=f"tr-{_uid()[:8]}",
            )
            ob2 = jobs.enqueue_outbox_event(
                conn,
                tenant_id=tenant_id,
                event_key=r_key,
                kind="WORKFLOW_RESUME",
                run_id=ctx["run_id"],
                round_id=ctx["round_id"],
                payload={"round_id": ctx["round_id"], "outcome": "REJECTED"},
                trace_id=f"tr-{_uid()[:8]}",
            )
            assert ob1 is not None and ob2 is None

            with pytest.raises(IntegrityError):
                with conn.begin_nested():
                    workflow_store.insert_outbox_event(
                        conn,
                        tenant_id=tenant_id,
                        event_key=r_key,
                        kind="WORKFLOW_RESUME",
                        run_id=ctx["run_id"],
                        round_id=ctx["round_id"],
                        payload={"round_id": ctx["round_id"], "outcome": "REJECTED"},
                        trace_id=f"tr-{_uid()[:8]}",
                        on_conflict="raise",
                    )

            # 3. review_task_forms idempotent upsert by (tenant_id, task_id)
            workflow_store.upsert_review_task_form(
                conn,
                tenant_id=tenant_id,
                task_id=ctx["task_id"],
                round_id=ctx["round_id"],
                required_role="technical",
                form_payload={"quote_id": ctx["quote_id"], "step": 1},
                prepared_by_run_id=ctx["run_id"],
            )
            workflow_store.upsert_review_task_form(
                conn,
                tenant_id=tenant_id,
                task_id=ctx["task_id"],
                round_id=ctx["round_id"],
                required_role="technical",
                form_payload={"quote_id": ctx["quote_id"], "step": 2},
                prepared_by_run_id=ctx["run_id"],
            )
            forms = workflow_store.list_review_task_forms_for_round(
                conn, tenant_id, ctx["round_id"]
            )
            assert len(forms) == 1
            assert forms[0].form_payload["step"] == 2

        # 4. Audit fail-closed rolls back the entire transaction including prior writes
        bad_key = f"rollback-{_uid()[:8]}"
        actor = Member(tenant_id=tenant_id, user_id=ctx["sales_id"], role="sales")
        with pytest.raises(RuntimeError):
            with pg_engine.begin() as conn:
                workflow_store.insert_inbox_event(
                    conn,
                    tenant_id=tenant_id,
                    event_key=bad_key,
                    source="API",
                    target_id=ctx["task_id"],
                    actor_id=ctx["tech_id"],
                    payload_hash=HASH_1,
                    status="PROCESSED",
                    trace_id=f"tr-{_uid()[:8]}",
                )
                audit.record_audit(
                    conn,
                    actor,
                    "workflow.failed",
                    ctx["run_id"],
                    f"tr-{_uid()[:8]}",
                    {"round_id": ctx["round_id"], "reason": "forbidden_text"},
                )

        with pg_engine.begin() as conn:
            assert workflow_store.get_inbox_event(conn, tenant_id, bad_key) is None
    finally:
        with pg_engine.begin() as conn:
            _cleanup_tenant(conn, tenant_id, users)

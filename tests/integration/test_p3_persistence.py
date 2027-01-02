"""T17 PostgreSQL integration tests: checkpointer isolation, E08 sync enqueue,
cross-process restart recovery, zero-lock WAITING, mismatch fail-closed and GET /v1/runs/{run_id}.
"""

import os
import secrets
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import uuid4

import jwt
import psycopg
import pytest
from fastapi.testclient import TestClient
from langchain_core.runnables import RunnableConfig
from langgraph.types import Command
from psycopg import sql
from pydantic import SecretStr
from sqlalchemy import Connection, Engine, create_engine, delete, select, text, update

from pilot.adapters import checkpointer, workflow_store
from pilot.adapters import tables as t
from pilot.adapters.checkpointer import CheckpointerParams, thread_lock_key
from pilot.adapters.database import database_url
from pilot.api.main import create_app
from pilot.application import jobs, runs
from pilot.application.jobs import JobExecutionError, ReplayJobRejectedError
from pilot.config import Settings
from pilot.domain.workflow import (
    SALES_REVIEW_GRAPH_VERSION,
    SALES_REVIEW_STATE_SCHEMA_VERSION,
    card_outbox_key,
    resume_outbox_key,
    validate_sales_review_state,
)
from pilot.worker import JobContext, WorkerRunner
from pilot.workflows.sales_review import build_sales_review_graph

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(os.getenv("PILOT_TEST_POSTGRES") != "1", reason="PostgreSQL opt-in"),
]

ROOT = Path(__file__).resolve().parents[2]
RAW_SECRET = "SENSITIVE-T17-RAW-CUSTOMER-REQUEST"
REJECT_SECRET = "SENSITIVE-T17-REJECTION-REASON"
MONEY_SNIPPETS = (
    "353464.00",
    "360000.00",
    "312800.00",
    "0.080000",
    "0.130000",
    "800.00",
    "4600.00",
    "68000.00",
    "24800.00",
)

PRODUCT_ROWS = [
    ("READER", "门禁读头", "个", None),
    ("CTRL", "控制器", "台", 20),
    ("PLATFORM", "统一管理平台", "套", None),
    ("INSTALL", "安装调试", "项", None),
]
PRICE_ROWS = [
    ("READER", "800.00"),
    ("CTRL", "4600.00"),
    ("PLATFORM", "68000.00"),
    ("INSTALL", "24800.00"),
]


def _uid() -> str:
    return uuid4().hex


def _seed_catalog(conn: Connection, tenant: str) -> None:
    conn.execute(
        t.products.insert(),
        [
            {
                "tenant_id": tenant,
                "sku": sku,
                "name": name,
                "unit": unit,
                "capacity_per_controller": capacity,
                "active": True,
            }
            for sku, name, unit, capacity in PRODUCT_ROWS
        ],
    )
    conn.execute(
        text(
            "INSERT INTO price_books (tenant_id, id, currency, tax_rate, rounding, quantum, "
            "effective_from, effective_to) VALUES "
            "(:tenant_id, 'PL-01', 'CNY', 0.130000, 'ROUND_HALF_UP', 0.010000, "
            "now() - interval '30 days', now() + interval '30 days')"
        ),
        {"tenant_id": tenant},
    )
    conn.execute(
        t.price_items.insert(),
        [
            {
                "tenant_id": tenant,
                "price_book_id": "PL-01",
                "sku": sku,
                "unit_price_excl_tax": Decimal(price),
            }
            for sku, price in PRICE_ROWS
        ],
    )


def _advisory_lock_held(conn: Connection, *, tenant_id: str, thread_id: str) -> bool:
    """Inspect pg_locks for a session-level advisory lock matching hashtextextended(key, 0)."""
    key = thread_lock_key(tenant_id, thread_id)
    found = conn.scalar(
        text(
            """
            SELECT 1
            FROM pg_locks
            WHERE locktype = 'advisory'
              AND granted = true
              AND ((classid::bigint << 32) | (objid::bigint & 4294967295))
                  = hashtextextended(:lock_key, 0)
            LIMIT 1
            """
        ),
        {"lock_key": key},
    )
    return found is not None


def _cleanup_checkpoints(params: CheckpointerParams, thread_ids: list[str]) -> None:
    if not thread_ids:
        return
    with psycopg.connect(
        host=params.host,
        port=params.port,
        dbname=params.dbname,
        user=params.user,
        password=params.password,
        autocommit=True,
        options="-c search_path=langgraph_ckpt",
    ) as conn:
        for table_name in ("checkpoint_writes", "checkpoint_blobs", "checkpoints"):
            exists = conn.execute(
                "SELECT to_regclass(%s)", (f"langgraph_ckpt.{table_name}",)
            ).fetchone()
            if exists is not None and exists[0] is not None:
                conn.execute(
                    sql.SQL("DELETE FROM {} WHERE thread_id = ANY(%s)").format(
                        sql.Identifier(table_name)
                    ),
                    (thread_ids,),
                )


@dataclass
class T17Scenario:
    db: Engine
    client: TestClient
    settings: Settings
    signing_key: str = field(repr=False)
    tenant: str = field(default_factory=lambda: f"t17_{_uid()[:10]}")
    other_tenant: str = field(default_factory=lambda: f"t17o_{_uid()[:10]}")
    owner: str = field(default_factory=lambda: f"sales_{_uid()[:8]}")
    colleague: str = field(default_factory=lambda: f"sales2_{_uid()[:8]}")
    technician: str = field(default_factory=lambda: f"tech_{_uid()[:8]}")
    accountant: str = field(default_factory=lambda: f"fin_{_uid()[:8]}")
    manager: str = field(default_factory=lambda: f"pm_{_uid()[:8]}")
    disabled_user: str = field(default_factory=lambda: f"dis_{_uid()[:8]}")
    outsider: str = field(default_factory=lambda: f"out_{_uid()[:8]}")
    other_tech: str = field(default_factory=lambda: f"otech_{_uid()[:8]}")
    tracked_threads: list[str] = field(default_factory=list)

    def headers(self, actor: str) -> dict[str, str]:
        now = int(time.time())
        tid = self.other_tenant if actor in (self.outsider, self.other_tech) else self.tenant
        token = jwt.encode(
            {
                "sub": actor,
                "tenant_id": tid,
                "iss": "opportunity-pilot",
                "aud": "pilot-api",
                "iat": now - 60,
                "exp": now + 600,
            },
            self.signing_key,
            algorithm="HS256",
        )
        return {"Authorization": f"Bearer {token}"}

    def create_and_submit_quote(
        self,
        *,
        discount: str = "0.08",
        budget: str = "360000.00",
        key: str | None = None,
    ) -> dict[str, Any]:
        h_owner = self.headers(self.owner)
        opp_resp = self.client.post(
            "/v1/opportunities",
            headers=h_owner | {"Idempotency-Key": _uid()},
            json={
                "account_id": "ACME",
                "title": f"T17-Opp-{_uid()[:6]}",
                "budget_incl_tax": budget,
                "currency": "CNY",
                "raw_request": RAW_SECRET,
            },
        )
        assert opp_resp.status_code == 201, opp_resp.text
        opp_id = str(opp_resp.json()["id"])

        req_resp = self.client.put(
            f"/v1/opportunities/{opp_id}/requirements",
            headers=h_owner | {"Idempotency-Key": _uid(), "If-Match": '"0"'},
            json={
                "fields": {
                    "site_readers": [80, 80, 80],
                    "readers_total": 240,
                    "budget_incl_tax": budget,
                    "currency": "CNY",
                    "needs_platform": True,
                    "needs_install": True,
                    "discount_requested": discount,
                },
                "confirm": True,
            },
        )
        assert req_resp.status_code == 200, req_resp.text

        match_resp = self.client.post(
            f"/v1/opportunities/{opp_id}/matches",
            headers=h_owner | {"Idempotency-Key": _uid()},
            json={"requirement_rev": 1},
        )
        assert match_resp.status_code == 201, match_resp.text
        match_id = str(match_resp.json()["id"])

        prop_resp = self.client.post(
            f"/v1/opportunities/{opp_id}/proposals",
            headers=h_owner | {"Idempotency-Key": _uid()},
            json={"match_id": match_id, "requirement_rev": 1},
        )
        assert prop_resp.status_code == 201, prop_resp.text

        quote_resp = self.client.post(
            f"/v1/opportunities/{opp_id}/quotes",
            headers=h_owner | {"Idempotency-Key": _uid()},
            json={"proposal_rev": 1, "match_id": match_id, "discount_requested": discount},
        )
        assert quote_resp.status_code == 201, quote_resp.text
        quote = quote_resp.json()
        quote_id = str(quote["quote_id"])

        idem_key = key or _uid()
        submit_resp = self.client.post(
            f"/v1/quotes/{quote_id}/reviews",
            headers=h_owner | {"Idempotency-Key": idem_key, "If-Match": '"1"'},
            json={"revision": 1, "content_hash": quote["content_hash"]},
        )
        assert submit_resp.status_code == 201, submit_resp.text
        submitted = dict(submit_resp.json())
        self.tracked_threads.append(str(submitted["thread_id"]))
        submitted["opportunity_id"] = opp_id
        submitted["idempotency_key"] = idem_key
        submitted["etag"] = submit_resp.headers["ETag"]
        return submitted

    def decide_task(
        self,
        task_id: str,
        *,
        actor: str,
        content_hash: str,
        decision: str = "approve",
        reason: str | None = None,
        round_no: int = 1,
    ) -> dict[str, Any]:
        resp = self.client.post(
            f"/v1/review-tasks/{task_id}/decisions",
            headers=self.headers(actor) | {"Idempotency-Key": _uid()},
            json={
                "round_no": round_no,
                "content_hash": content_hash,
                "decision": decision,
                "reason": reason,
            },
        )
        assert resp.status_code == 200, resp.text
        return dict(resp.json())


@pytest.fixture()
def env() -> Iterator[T17Scenario]:
    key = secrets.token_hex(32)
    settings = Settings(jwt_secret=SecretStr(key), job_retry_base_seconds=0)
    url = database_url(settings)
    if url is None:
        pytest.skip("PILOT_DB_PASSWORD not configured")
    db = create_engine(url, pool_size=6, max_overflow=4, pool_pre_ping=True, hide_parameters=True)
    params = CheckpointerParams.from_engine(db, settings=settings)
    try:
        with TestClient(create_app(settings)) as client:
            sc = T17Scenario(db=db, client=client, settings=settings, signing_key=key)
            tenants = [sc.tenant, sc.other_tenant]
            users_roles: list[tuple[str, str, str, bool]] = [
                (sc.tenant, sc.owner, "sales", True),
                (sc.tenant, sc.colleague, "sales", True),
                (sc.tenant, sc.technician, "technical", True),
                (sc.tenant, sc.accountant, "finance", True),
                (sc.tenant, sc.manager, "product_manager", True),
                (sc.tenant, sc.disabled_user, "technical", False),
                (sc.other_tenant, sc.outsider, "sales", True),
                (sc.other_tenant, sc.other_tech, "technical", True),
            ]
            with db.begin() as conn:
                conn.execute(t.tenants.insert(), [{"id": tid, "name": tid} for tid in tenants])
                conn.execute(t.users.insert(), [{"id": u} for _, u, _, _ in users_roles])
                conn.execute(
                    t.memberships.insert(),
                    [
                        {"tenant_id": tid, "user_id": uid, "role": role, "active": active}
                        for tid, uid, role, active in users_roles
                    ],
                )
                conn.execute(
                    t.accounts.insert(),
                    [
                        {"tenant_id": sc.tenant, "id": "ACME", "name": "ACME"},
                        {"tenant_id": sc.other_tenant, "id": "ACME", "name": "ACME"},
                    ],
                )
                _seed_catalog(conn, sc.tenant)
                _seed_catalog(conn, sc.other_tenant)
            try:
                yield sc
            finally:
                _cleanup_checkpoints(params, sc.tracked_threads)
                with db.begin() as conn:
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
                        t.audit_events,
                        t.idempotency_records,
                        t.opportunities,
                        t.accounts,
                        t.memberships,
                    ):
                        conn.execute(delete(table).where(table.c.tenant_id.in_(tenants)))
                    conn.execute(
                        delete(t.users).where(t.users.c.id.in_([u for _, u, _, _ in users_roles]))
                    )
                    conn.execute(delete(t.tenants).where(t.tenants.c.id.in_(tenants)))
    finally:
        db.dispose()


def test_ac1_checkpointer_langgraph_ckpt_isolation_and_alembic_zero_diff() -> None:
    """AC1: PostgresSaver.setup() isolates all internal tables in langgraph_ckpt;
    public has zero extra tables and `alembic check` remains zero-diff.
    """
    cfg = Settings()
    if cfg.db_host not in ("127.0.0.1", "::1", "localhost") or cfg.db_password is None:
        pytest.skip("Local PostgreSQL required for disposable DB checkpointer verification")

    temp_db = "pilot_t17_" + _uid()[:12]
    db_ident = sql.Identifier(temp_db)
    proc_env = dict(os.environ, PILOT_DB_NAME=temp_db, PYTHONUTF8="1")

    def _alembic(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            env=proc_env,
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
            _alembic("upgrade", "head")
            temp_settings = Settings(
                db_host=cfg.db_host,
                db_port=cfg.db_port,
                db_name=temp_db,
                db_user=cfg.db_user,
                db_password=cfg.db_password,
            )
            checkpointer.setup_checkpointer(temp_settings)

            with psycopg.connect(
                dbname=temp_db,
                host=cfg.db_host,
                port=cfg.db_port,
                user=cfg.db_user,
                password=cfg.db_password.get_secret_value(),
            ) as conn:
                ckpt_tables = {
                    r[0]
                    for r in conn.execute(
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

                public_tables = {
                    r[0]
                    for r in conn.execute(
                        "SELECT table_name FROM information_schema.tables "
                        "WHERE table_schema = 'public'"
                    ).fetchall()
                }
                assert public_tables.isdisjoint(
                    {
                        "checkpoints",
                        "checkpoint_blobs",
                        "checkpoint_writes",
                        "checkpoint_migrations",
                    }
                )
                assert len(public_tables) == len(t.metadata.tables) + 1  # + alembic_version

            checked = _alembic("check")
            assert "No new upgrade operations detected" in checked.stdout
        finally:
            admin.execute(sql.SQL("DROP DATABASE {}").format(db_ident))


def test_ac2_e08_submit_enqueues_workflow_atomically_and_preserves_p2_contract(
    env: T17Scenario,
) -> None:
    """AC2: POST /v1/quotes/{id}/reviews returns 201 + P2 fields + run_id/thread_id/run_status
    and atomically inserts workflow_runs(QUEUED), run_events(seq=1,'run.queued') and WORKFLOW_START.
    """
    submitted = env.create_and_submit_quote(discount="0.08")
    assert submitted["etag"] == '"2"'
    assert submitted["status"] == "PENDING"
    assert submitted["required_roles"] == ["technical", "finance"]
    assert submitted["run_status"] == "QUEUED"
    assert str(submitted["run_id"]).startswith("RUN-")
    assert str(submitted["thread_id"]).startswith("thr-")

    run_id = str(submitted["run_id"])
    round_id = str(submitted["round_id"])

    with env.db.connect() as conn:
        run_row = workflow_store.get_workflow_run(conn, env.tenant, run_id)
        assert run_row is not None
        assert run_row.thread_id == submitted["thread_id"]
        assert run_row.status == "QUEUED"
        assert run_row.graph_name == "sales_review"
        assert run_row.graph_version == "p3.v1"
        assert run_row.round_id == round_id
        assert run_row.last_seq == 1

        events = workflow_store.list_run_events(conn, env.tenant, run_id)
        assert len(events) == 1
        assert events[0].seq == 1
        assert events[0].event_type == "run.queued"
        assert events[0].node_name == "api"
        assert events[0].payload == {
            "quote_id": submitted["quote_id"],
            "quote_rev": 1,
            "round_id": round_id,
            "round_no": 1,
        }

        job_rows = (
            conn.execute(
                select(t.jobs).where(t.jobs.c.tenant_id == env.tenant, t.jobs.c.run_id == run_id)
            )
            .mappings()
            .all()
        )
        assert len(job_rows) == 1
        assert job_rows[0]["kind"] == "WORKFLOW_START"
        assert job_rows[0]["status"] == "QUEUED"
        assert job_rows[0]["dedupe_key"] == f"start:{run_id}"

        # P3-R1: synchronous submit writes only review.submitted audit, never workflow.started
        audits = (
            conn.execute(
                select(t.audit_events.c.action).where(t.audit_events.c.tenant_id == env.tenant)
            )
            .scalars()
            .all()
        )
        assert "review.submitted" in audits
        assert "workflow.started" not in audits
        assert "workflow.waiting" not in audits

    # Replay with the same Idempotency-Key returns exact cached 201 payload with zero extra rows
    replay = env.client.post(
        f"/v1/quotes/{submitted['quote_id']}/reviews",
        headers=env.headers(env.owner)
        | {"Idempotency-Key": submitted["idempotency_key"], "If-Match": '"1"'},
        json={"revision": 1, "content_hash": submitted["content_hash"]},
    )
    assert replay.status_code == 201, replay.text
    replayed = replay.json()
    assert replayed["run_id"] == run_id
    assert replayed["thread_id"] == submitted["thread_id"]
    assert replayed["run_status"] == "QUEUED"


def test_ac3_cross_process_restart_recovery_and_zero_waiting_advisory_locks(
    env: T17Scenario,
) -> None:
    """AC3: Subprocess Worker #1 runs to WAITING with zero held advisory locks;
    non-workflow OUTBOX_DISPATCH failures never clobber WAITING; brand-new Subprocess Worker #2
    recovers via persisted PostgresSaver checkpoint and completes to SUCCEEDED.
    """
    submitted = env.create_and_submit_quote(discount="0.08")
    run_id = str(submitted["run_id"])
    thread_id = str(submitted["thread_id"])
    round_id = str(submitted["round_id"])
    tasks_by_role = {task["required_role"]: str(task["task_id"]) for task in submitted["tasks"]}

    def _run_worker_subprocess(worker_name: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                "-m",
                "pilot.cli",
                "worker",
                "--once",
                "--no-reconcile",
                "--worker-id",
                worker_name,
            ],
            cwd=ROOT,
            env=dict(os.environ, PYTHONUTF8="1", PILOT_JOB_RETRY_BASE_SECONDS="0"),
            capture_output=True,
            text=True,
        )

    # 1. Subprocess Worker #1 consumes WORKFLOW_START -> pauses at interrupt -> WAITING
    proc1 = _run_worker_subprocess("t17-proc-1")
    assert proc1.returncode == 0, proc1.stderr

    with env.db.connect() as conn:
        run_waiting = workflow_store.get_workflow_run(conn, env.tenant, run_id)
        assert run_waiting is not None
        assert run_waiting.status == "WAITING"
        assert run_waiting.live_interrupt_id is not None
        assert run_waiting.checkpoint_ref is not None
        assert run_waiting.waiting_since is not None
        assert run_waiting.started_at is not None
        assert run_waiting.resolved_at is None
        saved_interrupt_id = run_waiting.live_interrupt_id

        # Verify ZERO lingering session advisory locks in pg_locks during WAITING
        assert _advisory_lock_held(conn, tenant_id=env.tenant, thread_id=thread_id) is False

        # Verify idempotent post-interrupt CARD_DISPATCH_SIM outbox entries
        outbox_rows = (
            conn.execute(
                select(t.outbox).where(
                    t.outbox.c.tenant_id == env.tenant, t.outbox.c.run_id == run_id
                )
            )
            .mappings()
            .all()
        )
        assert {r["event_key"] for r in outbox_rows} == {
            card_outbox_key(env.tenant, tasks_by_role["technical"]),
            card_outbox_key(env.tenant, tasks_by_role["finance"]),
        }
        assert all(r["kind"] == "CARD_DISPATCH_SIM" for r in outbox_rows)

        # Verify audit and ordered run_events
        events_waiting = workflow_store.list_run_events(conn, env.tenant, run_id)
        assert [e.event_type for e in events_waiting] == [
            "run.queued",
            "run.started",
            "run.waiting",
        ]
        audits_waiting = (
            conn.execute(
                select(t.audit_events.c.action).where(t.audit_events.c.tenant_id == env.tenant)
            )
            .scalars()
            .all()
        )
        assert {"workflow.started", "workflow.waiting"} <= set(audits_waiting)

    # 2. T16 carry-over #1: failing OUTBOX_DISPATCH while WAITING never clobbers WAITING
    with env.db.begin() as conn:
        card_outbox = workflow_store.get_outbox_event_by_key(
            conn, env.tenant, card_outbox_key(env.tenant, tasks_by_role["technical"])
        )
        assert card_outbox is not None
        card_job = workflow_store.enqueue_job(
            conn,
            tenant_id=env.tenant,
            kind="OUTBOX_DISPATCH",
            dedupe_key=f"dispatch:{card_outbox.id}",
            run_id=run_id,
            round_id=round_id,
            payload_ref={"outbox_id": card_outbox.id},
            max_attempts=2,
        )
        assert card_job is not None

    def _boom(conn: Connection, jctx: JobContext) -> None:
        _ = (conn, jctx)
        raise JobExecutionError("db_unavailable", retryable=True)

    failing_runner = WorkerRunner(
        env.db,
        settings=env.settings,
        worker_id="w-card-fail",
        handlers={"OUTBOX_DISPATCH": _boom},
    )
    out_retry = failing_runner.process_one(tenant_id=env.tenant)
    assert out_retry is not None and out_retry.status == "RETRYABLE"
    with env.db.connect() as conn:
        still_waiting_1 = workflow_store.get_workflow_run(conn, env.tenant, run_id)
        assert still_waiting_1 is not None and still_waiting_1.status == "WAITING"

    out_dlq = failing_runner.process_one(tenant_id=env.tenant)
    assert out_dlq is not None and out_dlq.status == "DEAD_LETTER"
    with env.db.connect() as conn:
        still_waiting_2 = workflow_store.get_workflow_run(conn, env.tenant, run_id)
        assert still_waiting_2 is not None and still_waiting_2.status == "WAITING"

    # 3. Verify advisory lock contention defers cleanly without blocking or clobbering WAITING
    env.decide_task(
        tasks_by_role["technical"],
        actor=env.technician,
        content_hash=submitted["content_hash"],
        decision="approve",
    )
    env.decide_task(
        tasks_by_role["finance"],
        actor=env.accountant,
        content_hash=submitted["content_hash"],
        decision="approve",
    )
    with env.db.begin() as conn:
        runs.enqueue_workflow_resume(
            conn,
            tenant_id=env.tenant,
            run_id=run_id,
            round_id=round_id,
            outcome="APPROVED",
            trace_id=jobs.new_trace_id(),
            interrupt_id=saved_interrupt_id,
            max_attempts=3,
        )

    params = CheckpointerParams.from_engine(env.db, settings=env.settings)
    with checkpointer.thread_advisory_lock(params, tenant_id=env.tenant, thread_id=thread_id) as ok:
        assert ok is True
        with env.db.connect() as conn:
            assert _advisory_lock_held(conn, tenant_id=env.tenant, thread_id=thread_id) is True
        contended = WorkerRunner(
            env.db, settings=env.settings, worker_id="w-contended"
        ).process_one(tenant_id=env.tenant)
        assert contended is not None
        assert contended.status == "RETRYABLE"
        assert contended.error_code == "thread_locked"
        with env.db.connect() as conn:
            still_waiting_3 = workflow_store.get_workflow_run(conn, env.tenant, run_id)
            assert still_waiting_3 is not None and still_waiting_3.status == "WAITING"

    with env.db.connect() as conn:
        assert _advisory_lock_held(conn, tenant_id=env.tenant, thread_id=thread_id) is False

    # 4. Brand-new OS Subprocess Worker #2 resumes original thread_id -> SUCCEEDED(APPROVED)
    proc2 = _run_worker_subprocess("t17-proc-2")
    assert proc2.returncode == 0, proc2.stderr

    with env.db.connect() as conn:
        done = workflow_store.get_workflow_run(conn, env.tenant, run_id)
        assert done is not None
        assert done.status == "SUCCEEDED"
        assert done.outcome == "APPROVED"
        assert done.resolved_at is not None
        assert done.live_interrupt_id == saved_interrupt_id
        assert _advisory_lock_held(conn, tenant_id=env.tenant, thread_id=thread_id) is False

        resume_ob = workflow_store.get_outbox_event_by_key(
            conn, env.tenant, resume_outbox_key(env.tenant, round_id)
        )
        assert resume_ob is not None
        assert resume_ob.status == "DISPATCHED"
        assert resume_ob.dispatched_at is not None

        events_done = workflow_store.list_run_events(conn, env.tenant, run_id)
        assert [e.event_type for e in events_done] == [
            "run.queued",
            "run.started",
            "run.waiting",
            "run.resumed",
            "run.succeeded",
        ]
        assert [e.seq for e in events_done] == [1, 2, 3, 4, 5]

        audits_done = (
            conn.execute(
                select(t.audit_events.c.action).where(t.audit_events.c.tenant_id == env.tenant)
            )
            .scalars()
            .all()
        )
        assert {
            "workflow.started",
            "workflow.waiting",
            "workflow.resumed",
            "workflow.succeeded",
        } <= set(audits_done)

        decisions = (
            conn.execute(
                select(t.review_decisions).where(
                    t.review_decisions.c.tenant_id == env.tenant,
                    t.review_decisions.c.round_id == round_id,
                )
            )
            .mappings()
            .all()
        )
        assert len(decisions) == 2


def test_ac3_interrupt_and_graph_version_mismatch_fail_closed_and_dlq_dedupe_conflict(
    env: T17Scenario,
) -> None:
    """AC3 negative guards: interrupt_id mismatch & graph_version mismatch -> FAILED;
    also verifies T16 carry-over #2 (replay-dlq active dedupe_key conflict -> exit 3).
    """
    # Scenario A: interrupt_id mismatch (DB live_interrupt_id diverges from checkpoint)
    sub_a = env.create_and_submit_quote(discount="0.05", budget="370000.00")
    run_a = str(sub_a["run_id"])
    thread_a = str(sub_a["thread_id"])
    round_a = str(sub_a["round_id"])
    tech_task_a = str(sub_a["tasks"][0]["task_id"])

    runner_a1 = WorkerRunner(env.db, settings=env.settings, worker_id="w-a1")
    assert runner_a1.run_once(reconcile=False, tenant_id=env.tenant).succeeded == 1

    env.decide_task(
        tech_task_a,
        actor=env.technician,
        content_hash=sub_a["content_hash"],
        decision="approve",
    )
    with env.db.begin() as conn:
        conn.execute(
            update(t.workflow_runs)
            .where(t.workflow_runs.c.tenant_id == env.tenant, t.workflow_runs.c.id == run_a)
            .values(live_interrupt_id="forged-wrong-interrupt-id")
        )
        runs.enqueue_workflow_resume(
            conn,
            tenant_id=env.tenant,
            run_id=run_a,
            round_id=round_a,
            outcome="APPROVED",
            trace_id=jobs.new_trace_id(),
        )

    # Fresh runner instance rejects mismatched interrupt_id -> DEAD_LETTER + workflow_runs FAILED
    runner_a2 = WorkerRunner(env.db, settings=env.settings, worker_id="w-a2")
    stats_a2 = runner_a2.run_once(reconcile=False, tenant_id=env.tenant)
    assert stats_a2.dead_lettered == 1

    with env.db.connect() as conn:
        failed_a = workflow_store.get_workflow_run(conn, env.tenant, run_a)
        assert failed_a is not None
        assert failed_a.status == "FAILED"
        assert failed_a.error_code == "interrupt_mismatch"
        assert failed_a.resolved_at is not None
        assert _advisory_lock_held(conn, tenant_id=env.tenant, thread_id=thread_a) is False

    # Scenario B: graph_version mismatch
    sub_b = env.create_and_submit_quote(discount="0.05", budget="370000.00")
    run_b = str(sub_b["run_id"])
    thread_b = str(sub_b["thread_id"])
    round_b = str(sub_b["round_id"])
    tech_task_b = str(sub_b["tasks"][0]["task_id"])

    assert (
        WorkerRunner(env.db, settings=env.settings, worker_id="w-b1")
        .run_once(reconcile=False, tenant_id=env.tenant)
        .succeeded
        == 1
    )
    env.decide_task(
        tech_task_b,
        actor=env.technician,
        content_hash=sub_b["content_hash"],
        decision="approve",
    )
    with env.db.begin() as conn:
        conn.execute(
            update(t.workflow_runs)
            .where(t.workflow_runs.c.tenant_id == env.tenant, t.workflow_runs.c.id == run_b)
            .values(graph_version="p3.v0-legacy")
        )
        runs.enqueue_workflow_resume(
            conn,
            tenant_id=env.tenant,
            run_id=run_b,
            round_id=round_b,
            outcome="APPROVED",
            trace_id=jobs.new_trace_id(),
        )

    stats_b2 = WorkerRunner(env.db, settings=env.settings, worker_id="w-b2").run_once(
        reconcile=False, tenant_id=env.tenant
    )
    assert stats_b2.dead_lettered == 1

    with env.db.connect() as conn:
        failed_b = workflow_store.get_workflow_run(conn, env.tenant, run_b)
        assert failed_b is not None
        assert failed_b.status == "FAILED"
        assert failed_b.error_code == "graph_version_mismatch"
        assert failed_b.resolved_at is not None
        assert _advisory_lock_held(conn, tenant_id=env.tenant, thread_id=thread_b) is False

    # Scenario C: T16 carry-over #2 — replay-dlq rejects active dedupe_key conflict cleanly (exit 3)
    sub_c = env.create_and_submit_quote(discount="0.05", budget="370000.00")
    run_c = str(sub_c["run_id"])
    round_c = str(sub_c["round_id"])
    shared_key = f"conflict:{_uid()[:8]}"
    with env.db.begin() as conn:
        dlq_job = workflow_store.enqueue_job(
            conn,
            tenant_id=env.tenant,
            kind="OUTBOX_DISPATCH",
            dedupe_key=shared_key,
            run_id=run_c,
            round_id=round_c,
            payload_ref={"outbox_id": "OUT-none"},
            max_attempts=1,
            on_conflict="raise",
        )
        assert dlq_job is not None
        conn.execute(
            update(t.jobs)
            .where(t.jobs.c.tenant_id == env.tenant, t.jobs.c.id == dlq_job.id)
            .values(status="DEAD_LETTER", attempt=1, last_error_code="outbox_missing")
        )
        active_job = workflow_store.enqueue_job(
            conn,
            tenant_id=env.tenant,
            kind="OUTBOX_DISPATCH",
            dedupe_key=shared_key,
            run_id=run_c,
            round_id=round_c,
            payload_ref={"outbox_id": "OUT-none-2"},
            max_attempts=1,
            on_conflict="raise",
        )
        assert active_job is not None

    with env.db.begin() as conn:
        with pytest.raises(ReplayJobRejectedError):
            jobs.replay_dead_letter_job(conn, tenant_id=env.tenant, job_id=dlq_job.id)

    cli_conflict = subprocess.run(
        [
            sys.executable,
            "-m",
            "pilot.cli",
            "worker",
            "replay-dlq",
            "--tenant",
            env.tenant,
            "--job-id",
            dlq_job.id,
        ],
        cwd=ROOT,
        env=dict(os.environ, PYTHONUTF8="1"),
        capture_output=True,
        text=True,
    )
    assert cli_conflict.returncode == 3


def test_ac4_get_run_detail_permissions_and_strict_sanitization(env: T17Scenario) -> None:
    """AC4: GET /v1/runs/{run_id} enforces C1 owner/assigned-role permissions,
    404 cross-tenant/unrelated, 403 disabled/role-changed, and strict sanitization.
    """
    submitted = env.create_and_submit_quote(discount="0.08")
    run_id = str(submitted["run_id"])
    round_id = str(submitted["round_id"])
    tasks_by_role = {task["required_role"]: str(task["task_id"]) for task in submitted["tasks"]}

    assert (
        WorkerRunner(env.db, settings=env.settings, worker_id="w-ac4-1")
        .run_once(reconcile=False, tenant_id=env.tenant)
        .succeeded
        == 1
    )

    expected_keys = {
        "run_id",
        "thread_id",
        "graph_name",
        "graph_version",
        "status",
        "outcome",
        "attempt_no",
        "opportunity_id",
        "quote_id",
        "quote_rev",
        "round_id",
        "round_no",
        "round_status",
        "waiting_roles",
        "last_seq",
        "error_code",
        "started_at",
        "waiting_since",
        "resolved_at",
        "created_at",
        "updated_at",
    }

    # 1. Owner + assigned technical + assigned finance all get 200 with strict sanitization
    for actor in (env.owner, env.technician, env.accountant):
        resp = env.client.get(f"/v1/runs/{run_id}", headers=env.headers(actor))
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert set(data.keys()) == expected_keys
        assert data["run_id"] == run_id
        assert data["thread_id"] == submitted["thread_id"]
        assert data["status"] == "WAITING"
        assert data["outcome"] is None
        assert data["round_status"] == "PENDING"
        assert data["waiting_roles"] == ["technical", "finance"]
        assert data["last_seq"] == 3
        assert str(data["started_at"]).endswith("Z")
        assert str(data["waiting_since"]).endswith("Z")
        assert data["resolved_at"] is None
        assert RAW_SECRET not in resp.text
        for money in MONEY_SNIPPETS:
            assert money not in resp.text
        assert "checkpoint_ref" not in resp.text
        assert "live_interrupt_id" not in resp.text

    # 2. Unauthenticated -> 401
    assert env.client.get(f"/v1/runs/{run_id}").status_code == 401

    # 3. Cross-tenant & same-tenant unrelated members -> 404
    for hidden_actor in (env.colleague, env.manager, env.outsider, env.other_tech):
        hidden_resp = env.client.get(f"/v1/runs/{run_id}", headers=env.headers(hidden_actor))
        assert hidden_resp.status_code == 404, f"{hidden_actor}: {hidden_resp.text}"
        assert hidden_resp.json()["code"] == "not_found"

    # 4. Deactivated member -> 403
    disabled_resp = env.client.get(f"/v1/runs/{run_id}", headers=env.headers(env.disabled_user))
    assert disabled_resp.status_code == 403
    assert disabled_resp.json()["code"] == "forbidden"

    # 5. Role-changed assigned reviewer (technical -> finance) -> 403
    with env.db.begin() as conn:
        conn.execute(
            update(t.memberships)
            .where(
                t.memberships.c.tenant_id == env.tenant,
                t.memberships.c.user_id == env.technician,
            )
            .values(role="finance")
        )
    moved_resp = env.client.get(f"/v1/runs/{run_id}", headers=env.headers(env.technician))
    assert moved_resp.status_code == 403
    assert moved_resp.json()["code"] == "forbidden"

    # Deactivate assigned finance reviewer -> 403
    with env.db.begin() as conn:
        conn.execute(
            update(t.memberships)
            .where(
                t.memberships.c.tenant_id == env.tenant,
                t.memberships.c.user_id == env.accountant,
            )
            .values(active=False)
        )
    deact_resp = env.client.get(f"/v1/runs/{run_id}", headers=env.headers(env.accountant))
    assert deact_resp.status_code == 403

    # Restore memberships and verify waiting_roles updates + rejection reason never leaks
    with env.db.begin() as conn:
        conn.execute(
            update(t.memberships)
            .where(
                t.memberships.c.tenant_id == env.tenant,
                t.memberships.c.user_id == env.technician,
            )
            .values(role="technical")
        )
        conn.execute(
            update(t.memberships)
            .where(
                t.memberships.c.tenant_id == env.tenant,
                t.memberships.c.user_id == env.accountant,
            )
            .values(active=True)
        )

    env.decide_task(
        tasks_by_role["technical"],
        actor=env.technician,
        content_hash=submitted["content_hash"],
        decision="approve",
    )
    mid_resp = env.client.get(f"/v1/runs/{run_id}", headers=env.headers(env.owner))
    assert mid_resp.status_code == 200
    assert mid_resp.json()["waiting_roles"] == ["finance"]

    env.decide_task(
        tasks_by_role["finance"],
        actor=env.accountant,
        content_hash=submitted["content_hash"],
        decision="reject",
        reason=REJECT_SECRET,
    )
    with env.db.begin() as conn:
        runs.enqueue_workflow_resume(
            conn,
            tenant_id=env.tenant,
            run_id=run_id,
            round_id=round_id,
            outcome="REJECTED",
            trace_id=jobs.new_trace_id(),
        )
    assert (
        WorkerRunner(env.db, settings=env.settings, worker_id="w-ac4-2")
        .run_once(reconcile=False, tenant_id=env.tenant)
        .succeeded
        == 1
    )

    final_resp = env.client.get(f"/v1/runs/{run_id}", headers=env.headers(env.owner))
    assert final_resp.status_code == 200, final_resp.text
    final_data = final_resp.json()
    assert final_data["status"] == "SUCCEEDED"
    assert final_data["outcome"] == "REJECTED"
    assert final_data["round_status"] == "REJECTED"
    assert final_data["waiting_roles"] == []
    assert str(final_data["resolved_at"]).endswith("Z")
    assert REJECT_SECRET not in final_resp.text
    assert RAW_SECRET not in final_resp.text

    # 6. Ownership transfer -> former sales owner receives hidden 404
    with env.db.begin() as conn:
        conn.execute(
            update(t.opportunities)
            .where(
                t.opportunities.c.tenant_id == env.tenant,
                t.opportunities.c.id == submitted["opportunity_id"],
            )
            .values(owner_id=env.colleague)
        )
    former_owner_resp = env.client.get(f"/v1/runs/{run_id}", headers=env.headers(env.owner))
    assert former_owner_resp.status_code == 404
    new_owner_resp = env.client.get(f"/v1/runs/{run_id}", headers=env.headers(env.colleague))
    assert new_owner_resp.status_code == 200


def test_ac3_r1_edge_cases_mid_superstep_crash_end_projection_c1_and_queued_outbox(
    env: T17Scenario,
) -> None:
    """R1 regression: (1) mid-superstep pre-interrupt checkpoint crash recovery,
    (2) crash-after-END projection without re-running Command(resume),
    (3) OUTBOX_DISPATCH failure during QUEUED never clobbers workflow_runs,
    (4) Worker C1 live membership deactivation fails closed.
    """
    params = CheckpointerParams.from_engine(env.db, settings=env.settings)
    checkpointer.setup_checkpointer(params)

    # 1. Mid-superstep pre-interrupt checkpoint crash recovery (M1) + crash-after-END projection
    sub = env.create_and_submit_quote(discount="0.05", budget="370000.00")
    run_id = str(sub["run_id"])
    thread_id = str(sub["thread_id"])
    round_id = str(sub["round_id"])
    tech_task_id = str(sub["tasks"][0]["task_id"])
    cfg: RunnableConfig = {"configurable": {"thread_id": thread_id}}

    # Persist only the post-load_round_context superstep (snap.next non-empty, interrupts empty)
    with checkpointer.open_checkpointer(params, setup=False) as saver:
        graph = build_sales_review_graph(
            checkpointer=saver, round_outcome_loader=lambda _t, _r: "APPROVED"
        )
        init_state = validate_sales_review_state(
            {
                "schema_version": SALES_REVIEW_STATE_SCHEMA_VERSION,
                "tenant_id": env.tenant,
                "run_id": run_id,
                "thread_id": thread_id,
                "graph_version": SALES_REVIEW_GRAPH_VERSION,
                "opportunity_id": sub["opportunity_id"],
                "quote_id": sub["quote_id"],
                "quote_rev": 1,
                "round_id": round_id,
                "round_no": 1,
                "content_hash": sub["content_hash"],
                "release_id": "K1",
                "price_book_id": "PL-01",
                "required_roles": ["technical"],
                "task_ids": [tech_task_id],
                "prepared_task_ids": [],
                "resolved_round_id": None,
                "outcome": None,
            }
        )
        graph.invoke(init_state, config=cfg, interrupt_before=["collect_forms_and_wait"])
        mid_snap = graph.get_state(cfg)
        assert mid_snap.next == ("collect_forms_and_wait",)
        assert mid_snap.interrupts == ()

    # Worker continues from pre-interrupt checkpoint smoothly into WAITING
    w1 = WorkerRunner(env.db, settings=env.settings, worker_id="w-r1-mid")
    assert w1.run_once(reconcile=False, tenant_id=env.tenant).succeeded == 1
    with env.db.connect() as conn:
        waiting_run = workflow_store.get_workflow_run(conn, env.tenant, run_id)
        assert waiting_run is not None
        assert waiting_run.status == "WAITING"
        assert waiting_run.live_interrupt_id is not None
        live_intr = waiting_run.live_interrupt_id

    # Approve round, then simulate crash AFTER graph reached END and BEFORE DB projection committed
    env.decide_task(
        tech_task_id,
        actor=env.technician,
        content_hash=sub["content_hash"],
        decision="approve",
    )
    with checkpointer.open_checkpointer(params, setup=False) as saver:
        graph2 = build_sales_review_graph(
            checkpointer=saver, round_outcome_loader=lambda _t, _r: "APPROVED"
        )
        graph2.invoke(Command(resume={live_intr: {"round_id": round_id}}), config=cfg)
        end_snap = graph2.get_state(cfg)
        assert end_snap.next == ()
        assert end_snap.interrupts == ()

    with env.db.begin() as conn:
        runs.enqueue_workflow_resume(
            conn,
            tenant_id=env.tenant,
            run_id=run_id,
            round_id=round_id,
            outcome="APPROVED",
            trace_id=jobs.new_trace_id(),
        )
    w2 = WorkerRunner(env.db, settings=env.settings, worker_id="w-r1-end")
    assert w2.run_once(reconcile=False, tenant_id=env.tenant).succeeded == 1
    with env.db.connect() as conn:
        done_run = workflow_store.get_workflow_run(conn, env.tenant, run_id)
        assert done_run is not None
        assert done_run.status == "SUCCEEDED"
        assert done_run.outcome == "APPROVED"

    # 2. M2: OUTBOX_DISPATCH failing while workflow_runs is QUEUED never clobbers QUEUED
    sub_q = env.create_and_submit_quote(discount="0.05", budget="370000.00")
    run_q = str(sub_q["run_id"])
    round_q = str(sub_q["round_id"])
    with env.db.begin() as conn:
        # Delay WORKFLOW_START so our OUTBOX_DISPATCH job runs first while run is QUEUED
        conn.execute(
            text(
                "UPDATE jobs SET available_at = clock_timestamp() + interval '1 hour' "
                "WHERE tenant_id = :t AND run_id = :r"
            ),
            {"t": env.tenant, "r": run_q},
        )
        bad_outbox_job = workflow_store.enqueue_job(
            conn,
            tenant_id=env.tenant,
            kind="OUTBOX_DISPATCH",
            dedupe_key=f"bad-queued-ob:{_uid()[:8]}",
            run_id=run_q,
            round_id=round_q,
            payload_ref={"outbox_id": "OUT-missing"},
            max_attempts=1,
            on_conflict="raise",
        )
        assert bad_outbox_job is not None

    w_ob = WorkerRunner(env.db, settings=env.settings, worker_id="w-r1-ob")
    assert w_ob.process_one(tenant_id=env.tenant) is not None
    with env.db.connect() as conn:
        queued_still = workflow_store.get_workflow_run(conn, env.tenant, run_q)
        assert queued_still is not None
        assert queued_still.status == "QUEUED"

    # 3. Worker C1 live membership check: deactivated assignee fails closed
    with env.db.begin() as conn:
        conn.execute(
            text(
                "UPDATE jobs SET available_at = clock_timestamp() - interval '1 second' "
                "WHERE tenant_id = :t AND run_id = :r AND kind = 'WORKFLOW_START'"
            ),
            {"t": env.tenant, "r": run_q},
        )
        conn.execute(
            update(t.memberships)
            .where(
                t.memberships.c.tenant_id == env.tenant,
                t.memberships.c.user_id == env.technician,
            )
            .values(active=False)
        )
    try:
        w_c1 = WorkerRunner(env.db, settings=env.settings, worker_id="w-r1-c1")
        stats_c1 = w_c1.run_once(reconcile=False, tenant_id=env.tenant)
        assert stats_c1.dead_lettered == 1
        with env.db.connect() as conn:
            c1_failed = workflow_store.get_workflow_run(conn, env.tenant, run_q)
            assert c1_failed is not None
            assert c1_failed.status == "FAILED"
            assert c1_failed.error_code == "member_inactive_or_conflict"
    finally:
        with env.db.begin() as conn:
            conn.execute(
                update(t.memberships)
                .where(
                    t.memberships.c.tenant_id == env.tenant,
                    t.memberships.c.user_id == env.technician,
                )
                .values(active=True)
            )

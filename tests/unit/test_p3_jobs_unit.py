"""Offline T16 unit tests: config defaults, P3 audit whitelist, schema metadata, CLI and purity."""

import ast
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from pilot.adapters import tables as t
from pilot.application import audit
from pilot.application.context import Member
from pilot.cli import build_parser
from pilot.config import Settings

ROOT = Path(__file__).resolve().parents[2]
DOMAIN_DIR = ROOT / "src" / "pilot" / "domain"

ALLOWED_DOMAIN_TOP_LEVEL = {
    "collections",
    "dataclasses",
    "decimal",
    "enum",
    "hashlib",
    "json",
    "typing",
    "pilot",
}
FORBIDDEN_DOMAIN_IMPORTS = {
    "fastapi",
    "pydantic",
    "sqlalchemy",
    "psycopg",
    "langgraph",
    "jinja2",
    "starlette",
}

P3_AUDIT_SAMPLES: dict[str, dict[str, Any]] = {
    "workflow.started": {
        "round_id": "RR-1",
        "quote_id": "QT-1",
        "quote_rev": 1,
        "attempt_no": 1,
        "graph_version": "p3.v1",
    },
    "workflow.waiting": {
        "round_id": "RR-1",
        "quote_id": "QT-1",
        "quote_rev": 1,
        "required_roles": ["technical", "finance"],
    },
    "workflow.resumed": {
        "round_id": "RR-1",
        "outcome": "APPROVED",
        "attempt_no": 1,
    },
    "workflow.succeeded": {
        "round_id": "RR-1",
        "outcome": "APPROVED",
    },
    "workflow.cancelled": {
        "round_id": "RR-1",
        "quote_id": "QT-1",
        "quote_rev": 1,
        "cause": "withdrawn",
    },
    "workflow.failed": {
        "round_id": "RR-1",
        "error_code": "interrupt_mismatch",
        "attempt": 3,
    },
    "workflow.reconciled": {
        "round_id": "RR-1",
        "repair_kind": "expired_lease_dead_letter",
    },
    "review.callback_ignored": {
        "event_key": "evt-01",
        "quote_rev": 1,
        "round_no": 1,
        "ignore_reason": "version_superseded",
    },
    "job.dead_lettered": {
        "kind": "WORKFLOW_START",
        "run_id": "RUN-0123456789abcdef",
        "attempt": 3,
        "error_code": "db_unavailable",
    },
    "job.replayed": {
        "kind": "WORKFLOW_START",
        "run_id": "RUN-0123456789abcdef",
        "previous_attempt": 3,
    },
}


def test_p3_settings_defaults_and_bounds(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    for env_key in (
        "PILOT_JOB_LEASE_SECONDS",
        "PILOT_JOB_MAX_ATTEMPTS",
        "PILOT_JOB_RETRY_BASE_SECONDS",
        "PILOT_SSE_POLL_INTERVAL_MS",
        "PILOT_SSE_MAX_STREAM_SECONDS",
    ):
        monkeypatch.delenv(env_key, raising=False)

    cfg = Settings()
    assert cfg.job_lease_seconds == 30
    assert cfg.job_max_attempts == 3
    assert cfg.job_retry_base_seconds == 2
    assert cfg.sse_poll_interval_ms == 500
    assert cfg.sse_max_stream_seconds == 15

    monkeypatch.setenv("PILOT_JOB_LEASE_SECONDS", "45")
    monkeypatch.setenv("PILOT_JOB_MAX_ATTEMPTS", "5")
    monkeypatch.setenv("PILOT_JOB_RETRY_BASE_SECONDS", "0")
    monkeypatch.setenv("PILOT_SSE_POLL_INTERVAL_MS", "100")
    monkeypatch.setenv("PILOT_SSE_MAX_STREAM_SECONDS", "20")
    overridden = Settings()
    assert overridden.job_lease_seconds == 45
    assert overridden.job_max_attempts == 5
    assert overridden.job_retry_base_seconds == 0
    assert overridden.sse_poll_interval_ms == 100
    assert overridden.sse_max_stream_seconds == 20

    with pytest.raises(ValidationError):
        Settings(job_lease_seconds=0)
    with pytest.raises(ValidationError):
        Settings(job_max_attempts=0)
    with pytest.raises(ValidationError):
        Settings(job_retry_base_seconds=-1)
    with pytest.raises(ValidationError):
        Settings(sse_poll_interval_ms=49)
    with pytest.raises(ValidationError):
        Settings(sse_max_stream_seconds=0)


def test_p3_audit_actions_whitelist_and_fail_closed() -> None:
    assert set(P3_AUDIT_SAMPLES) <= set(audit.AUDIT_ACTIONS)
    for action, sample in P3_AUDIT_SAMPLES.items():
        cleaned = audit.validate_details(action, sample)
        assert cleaned == sample

    # Unknown action fails closed
    with pytest.raises(RuntimeError):
        audit.validate_details("workflow.unknown", {"round_id": "RR-1"})

    # Forbidden free-text / raw / path / token keys fail closed
    for forbidden_key in ("reason", "raw_request", "path", "file_path", "object_key", "token"):
        dirty = dict(P3_AUDIT_SAMPLES["workflow.failed"])
        dirty[forbidden_key] = "sensitive"
        with pytest.raises(RuntimeError):
            audit.validate_details("workflow.failed", dirty)

    # Control characters / newlines / bool-as-int / oversized payload fail closed
    with pytest.raises(RuntimeError):
        audit.validate_details(
            "workflow.reconciled",
            {"round_id": "RR-1\nline2", "repair_kind": "expired_lease_dead_letter"},
        )
    with pytest.raises(RuntimeError):
        audit.validate_details(
            "workflow.failed",
            {"round_id": "RR-1", "error_code": "lease_lost", "attempt": True},
        )
    with pytest.raises(RuntimeError):
        audit.validate_details(
            "workflow.waiting",
            {
                "round_id": "RR-1",
                "quote_id": "QT-1",
                "quote_rev": 1,
                "required_roles": [f"role_{idx}" for idx in range(17)],
            },
        )
    with pytest.raises(RuntimeError):
        audit.validate_details(
            "workflow.reconciled",
            {"round_id": "R" * 256, "repair_kind": "X" * 257},
        )

    # Ensure Member construction doesn't bypass audit validation
    _ = Member(tenant_id="t1", user_id="u1", role="sales")


def test_p3_tables_metadata_cascade_and_widths() -> None:
    expected_new_tables = {
        "workflow_runs",
        "run_events",
        "jobs",
        "inbox",
        "outbox",
        "review_task_forms",
    }
    assert expected_new_tables <= set(t.metadata.tables)
    assert len(t.metadata.tables) == 27

    # inbox.event_key width must be varchar(320)
    event_key_col = t.inbox.c.event_key
    assert getattr(event_key_col.type, "length", None) == 320

    # Every FK on the 6 new tables must carry ON DELETE CASCADE
    for table_name in expected_new_tables:
        tbl = t.metadata.tables[table_name]
        assert tbl.foreign_key_constraints, f"{table_name} must define FKs"
        for fk in tbl.foreign_key_constraints:
            assert fk.ondelete == "CASCADE", f"{table_name}.{fk.name} missing ON DELETE CASCADE"

    # Key partial indexes exist in SQLAlchemy metadata
    wr_indexes = {idx.name for idx in t.workflow_runs.indexes}
    assert "uq_workflow_runs_active_round" in wr_indexes
    job_indexes = {idx.name for idx in t.jobs.indexes}
    assert {"uq_jobs_active_dedupe", "ix_jobs_claimable", "ix_jobs_expired_lease"} <= job_indexes
    outbox_indexes = {idx.name for idx in t.outbox.indexes}
    assert "ix_outbox_pending" in outbox_indexes


def test_cli_parser_worker_and_replay_dlq() -> None:
    parser = build_parser()

    seed_args = parser.parse_args(["seed", "--fixture", "fixtures/park.json", "--stage", "p2"])
    assert seed_args.command == "seed"
    assert seed_args.stage == "p2"

    once_args = parser.parse_args(
        ["worker", "--once", "--no-reconcile", "--worker-id", "w-1", "--max-jobs", "5"]
    )
    assert once_args.command == "worker"
    assert once_args.worker_command is None
    assert once_args.once is True
    assert once_args.reconcile is False
    assert once_args.worker_id == "w-1"
    assert once_args.max_jobs == 5

    default_worker = parser.parse_args(["worker"])
    assert default_worker.once is False
    assert default_worker.reconcile is True
    assert default_worker.poll_interval == 1.0

    replay_args = parser.parse_args(
        [
            "worker",
            "replay-dlq",
            "--tenant",
            "t_demo",
            "--job-id",
            "JOB-123",
            "--actor",
            "sales_1",
        ]
    )
    assert replay_args.command == "worker"
    assert replay_args.worker_command == "replay-dlq"
    assert replay_args.tenant == "t_demo"
    assert replay_args.job_id == "JOB-123"
    assert replay_args.actor == "sales_1"

    with pytest.raises(SystemExit):
        parser.parse_args(["worker", "--reconcile", "--no-reconcile"])


def test_domain_package_remains_pure_after_langgraph_install() -> None:
    imported: set[str] = set()
    for path in sorted(DOMAIN_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                imported.add(node.module.split(".")[0])

    assert imported.isdisjoint(FORBIDDEN_DOMAIN_IMPORTS)
    assert imported <= ALLOWED_DOMAIN_TOP_LEVEL

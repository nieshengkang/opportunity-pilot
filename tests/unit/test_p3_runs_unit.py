"""Offline T17 unit tests: checkpointer isolation/redaction, graph skeleton, schema & boundaries."""

import ast
from pathlib import Path
from typing import Any

import pytest
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command, Interrupt
from pydantic import SecretStr, ValidationError
from sqlalchemy import create_engine

from pilot.adapters.checkpointer import (
    CHECKPOINT_OPTIONS,
    CHECKPOINT_SCHEMA,
    CheckpointerParams,
    thread_lock_key,
)
from pilot.api.reviews import ReviewSubmittedOut
from pilot.api.runs import RunDetailOut
from pilot.config import Settings
from pilot.domain.workflow import (
    SALES_REVIEW_GRAPH_VERSION,
    SALES_REVIEW_STATE_SCHEMA_VERSION,
    WorkflowContractError,
)
from pilot.workflows.sales_review import build_sales_review_graph, extract_interrupt_ids

ROOT = Path(__file__).resolve().parents[2]
DOMAIN_DIR = ROOT / "src" / "pilot" / "domain"
ADAPTERS_DIR = ROOT / "src" / "pilot" / "adapters"
HASH_64 = "421cf87c889c5dd2d2159612d843ee430fb12ee16d76779cbe2eb532a80ea441"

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
    "langchain_core",
    "jinja2",
    "starlette",
}


def _sample_state(**overrides: Any) -> dict[str, Any]:
    state: dict[str, Any] = {
        "schema_version": SALES_REVIEW_STATE_SCHEMA_VERSION,
        "tenant_id": "t_demo",
        "run_id": "RUN-0123456789abcdef",
        "thread_id": "thr-0123456789abcdef",
        "graph_version": SALES_REVIEW_GRAPH_VERSION,
        "opportunity_id": "OP-001",
        "quote_id": "QT-001",
        "quote_rev": 1,
        "round_id": "RR-001",
        "round_no": 1,
        "content_hash": HASH_64,
        "release_id": "K1",
        "price_book_id": "PL-01",
        "required_roles": ["technical", "finance"],
        "task_ids": ["RT-002", "RT-001"],
        "prepared_task_ids": [],
        "resolved_round_id": None,
        "outcome": None,
    }
    state.update(overrides)
    return state


def test_checkpointer_params_isolation_and_secret_redaction(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    assert CHECKPOINT_SCHEMA == "langgraph_ckpt"
    assert CHECKPOINT_OPTIONS == "-c search_path=langgraph_ckpt"
    assert thread_lock_key("tenant-a", "thr-abcdef12") == "tenant-a:wf:thr-abcdef12"

    secret = "super-secret-password-never-log"
    cfg = Settings(
        db_host="127.0.0.1",
        db_port=55432,
        db_name="pilot_test",
        db_user="pilot",
        db_password=SecretStr(secret),
    )
    params = CheckpointerParams.from_settings(cfg)
    assert params.host == "127.0.0.1"
    assert params.port == 55432
    assert params.dbname == "pilot_test"
    assert params.user == "pilot"
    assert secret not in repr(params)
    assert secret not in str(params)

    engine = create_engine(f"postgresql+psycopg://pilot:{secret}@127.0.0.1:55432/pilot_alt")
    try:
        from_eng = CheckpointerParams.from_engine(engine)
        assert from_eng.dbname == "pilot_alt"
        assert from_eng.port == 55432
        assert secret not in repr(from_eng)
    finally:
        engine.dispose()

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PILOT_DB_PASSWORD", raising=False)
    with pytest.raises(RuntimeError, match="password"):
        CheckpointerParams.from_settings(Settings(db_password=None))


def test_sales_review_graph_memory_saver_interrupt_and_resume_cycle() -> None:
    calls: list[tuple[str, str]] = []
    round_status = "APPROVED"

    def _loader(tenant_id: str, round_id: str) -> str:
        calls.append((tenant_id, round_id))
        return round_status

    saver = MemorySaver()
    graph = build_sales_review_graph(checkpointer=saver, round_outcome_loader=_loader)
    cfg: RunnableConfig = {"configurable": {"thread_id": "thr-0123456789abcdef"}}

    interrupted = graph.invoke(_sample_state(), config=cfg)
    intr_ids = extract_interrupt_ids(interrupted.get("__interrupt__"))
    assert len(intr_ids) == 1
    assert calls == []

    snap = graph.get_state(cfg)
    assert snap.next == ("collect_forms_and_wait",)
    assert extract_interrupt_ids(snap.interrupts) == intr_ids
    # task_ids are deterministically sorted in load_round_context
    assert snap.values["task_ids"] == ["RT-001", "RT-002"]

    resumed = graph.invoke(Command(resume={intr_ids[0]: {"round_id": "RR-001"}}), config=cfg)
    assert resumed["resolved_round_id"] == "RR-001"
    assert resumed["outcome"] == "APPROVED"
    assert calls == [("t_demo", "RR-001")]

    snap_after = graph.get_state(cfg)
    assert snap_after.next == ()
    assert snap_after.interrupts == ()


def test_sales_review_graph_rejects_bad_state_and_unresolved_round() -> None:
    saver = MemorySaver()
    graph = build_sales_review_graph(
        checkpointer=saver, round_outcome_loader=lambda _t, _r: "PENDING"
    )

    with pytest.raises(WorkflowContractError) as bad_ver:
        graph.invoke(
            _sample_state(graph_version="p3.v0"),
            config={"configurable": {"thread_id": "thr-badversion1"}},
        )
    assert bad_ver.value.code == "graph_version_mismatch"

    # Non-terminal round status fails closed in finalize_round_projection
    cfg: RunnableConfig = {"configurable": {"thread_id": "thr-unresolved1"}}
    interrupted = graph.invoke(_sample_state(thread_id="thr-unresolved1"), config=cfg)
    intr_id = extract_interrupt_ids(interrupted.get("__interrupt__"))[0]
    with pytest.raises(WorkflowContractError) as unresolved:
        graph.invoke(Command(resume={intr_id: {"round_id": "RR-001"}}), config=cfg)
    assert unresolved.value.code == "round_not_resolved"


def test_run_detail_out_and_review_submitted_out_schemas() -> None:
    valid_run: dict[str, Any] = {
        "run_id": "RUN-0123456789abcdef",
        "thread_id": "thr-0123456789abcdef",
        "graph_name": "sales_review",
        "graph_version": "p3.v1",
        "status": "WAITING",
        "outcome": None,
        "attempt_no": 1,
        "opportunity_id": "OP-001",
        "quote_id": "QT-001",
        "quote_rev": 1,
        "round_id": "RR-001",
        "round_no": 1,
        "round_status": "PENDING",
        "waiting_roles": ["technical", "finance"],
        "last_seq": 3,
        "error_code": None,
        "started_at": "2027-01-02T12:00:00Z",
        "waiting_since": "2027-01-02T12:00:01Z",
        "resolved_at": None,
        "created_at": "2027-01-02T11:59:59Z",
        "updated_at": "2027-01-02T12:00:01Z",
    }
    parsed = RunDetailOut.model_validate(valid_run)
    assert len(parsed.model_dump()) == 21

    for forbidden in (
        "raw_request",
        "gross_total",
        "discount_rate",
        "tax_rate",
        "budget_incl_tax",
        "reason",
        "checkpoint_ref",
        "live_interrupt_id",
    ):
        dirty = dict(valid_run)
        dirty[forbidden] = "secret"
        with pytest.raises(ValidationError):
            RunDetailOut.model_validate(dirty)

    submitted = ReviewSubmittedOut.model_validate(
        {
            "round_id": "RR-001",
            "round_no": 1,
            "quote_id": "QT-001",
            "quote_rev": 1,
            "status": "PENDING",
            "content_hash": HASH_64,
            "approval_policy_version": "P2-AP-1",
            "required_roles": ["technical"],
            "deadline_at": "2027-01-04T12:00:00Z",
            "resolved_at": None,
            "tasks": [
                {
                    "task_id": "RT-001",
                    "required_role": "technical",
                    "assignee_id": "tech_1",
                    "status": "PENDING",
                    "deadline_at": "2027-01-04T12:00:00Z",
                }
            ],
            "quote_row_version": 2,
            "run_id": "RUN-0123456789abcdef",
            "thread_id": "thr-0123456789abcdef",
            "run_status": "QUEUED",
        }
    )
    assert submitted.run_status == "QUEUED"


def test_extract_interrupt_ids_and_layer_purity() -> None:
    assert extract_interrupt_ids(None) == ()
    assert extract_interrupt_ids([]) == ()
    assert extract_interrupt_ids([Interrupt(value={"a": 1}, id="intr-1")]) == ("intr-1",)

    domain_imports: set[str] = set()
    for path in sorted(DOMAIN_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                domain_imports.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                domain_imports.add(node.module.split(".")[0])
    assert domain_imports.isdisjoint(FORBIDDEN_DOMAIN_IMPORTS)
    assert domain_imports <= ALLOWED_DOMAIN_TOP_LEVEL

    for adapter_name in ("checkpointer.py", "workflow_store.py"):
        path = ADAPTERS_DIR / adapter_name
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                assert not node.module.startswith(
                    ("pilot.application", "pilot.api", "pilot.web", "pilot.worker")
                ), f"{adapter_name} leaked upward import {node.module}"

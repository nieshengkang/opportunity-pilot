"""Offline T13 approval checks: module purity, R5 dispatch and the pure decision machine.

Zero HTTP and zero database: every rule under test lives in
``pilot.domain.review_rules`` / ``pilot.domain.approval`` and is exercised
directly, mirroring contract AC1/AC2/AC4-AC7 without any FastAPI transport.
"""

import ast
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import pilot.domain.approval as approval
from pilot.domain.reference_data import APPROVAL_POLICY_VERSION
from pilot.domain.review_rules import (
    REVIEWER_ROLES,
    ApproverCandidate,
    ApproverProblem,
    DecisionInputs,
    assign_approvers,
    closed_decision_code,
    content_hash_error,
    decide,
    decision_reason_error,
    reviewer_role_allowed,
    round_no_error,
    round_resolves_approved,
)

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "pilot"
PARK: dict[str, Any] = json.loads((ROOT / "fixtures" / "park.json").read_text(encoding="utf-8"))
POLICY: dict[str, Any] = PARK["approval_policy"]

FORBIDDEN_IMPORTS = {"fastapi", "pydantic", "sqlalchemy", "psycopg", "starlette"}
# T13 boundary modules; threshold literals must live only in domain/approval.py (AC1).
REVIEW_BOUNDARIES = ("api/reviews.py", "application/reviews.py", "domain/review_rules.py")
HASH_A = "a" * 64
HASH_B = "b" * 64
SUBMITTER = "sales_1"
OWNER = "sales_2"
TECH = "tech_1"
FIN = "fin_1"


def _tree(relative: str) -> ast.Module:
    return ast.parse((SRC / relative).read_text(encoding="utf-8"), filename=relative)


def _import_roots(tree: ast.Module) -> set[str]:
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def _import_modules(tree: ast.Module) -> set[str]:
    return {
        node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module
    }


def _string_constants(tree: ast.Module) -> set[str]:
    return {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }


def _float_constants(tree: ast.Module) -> set[float]:
    return {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, float)
    }


def _defined_names(tree: ast.Module) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names.update(target.id for target in node.targets if isinstance(target, ast.Name))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    return names


def _candidates(*pairs: tuple[str, str]) -> list[ApproverCandidate]:
    return [ApproverCandidate(user_id, role) for user_id, role in pairs]


def _inputs(**overrides: Any) -> DecisionInputs:
    values: dict[str, Any] = {
        "task_status": "PENDING",
        "round_status": "PENDING",
        "quote_status": "IN_REVIEW",
        "round_no_matches": True,
        "content_hash_matches": True,
        "self_approval": False,
        "task_decided": False,
        "verdict": "APPROVE",
        "reason": None,
    }
    values.update(overrides)
    return DecisionInputs(**values)


def _blocked(**overrides: Any) -> str:
    with pytest.raises(ApproverProblem) as exc:
        decide(_inputs(**overrides))
    return exc.value.code


def test_review_rules_module_imports_only_stdlib_and_domain() -> None:
    tree = _tree("domain/review_rules.py")
    roots = _import_roots(tree)
    assert roots.isdisjoint(FORBIDDEN_IMPORTS), sorted(roots & FORBIDDEN_IMPORTS)
    assert roots <= {"collections", "dataclasses", "typing", "pilot"}, sorted(roots)


def test_review_boundary_modules_define_no_duplicate_threshold_constants() -> None:
    for relative in REVIEW_BOUNDARIES:
        tree = _tree(relative)
        assert {"FINANCE_THRESHOLD", "BLOCK_THRESHOLD"}.isdisjoint(_defined_names(tree))
        constants = _string_constants(tree)
        assert "0.05" not in constants
        assert "0.10" not in constants
        floats = _float_constants(tree)
        assert 0.05 not in floats
        assert 0.1 not in floats
    approval_names = _defined_names(_tree("domain/approval.py"))
    assert {"FINANCE_THRESHOLD", "BLOCK_THRESHOLD"} <= approval_names


def test_review_api_routes_delegate_everything_to_application_use_cases() -> None:
    tree = _tree("api/reviews.py")
    modules = _import_modules(tree)
    assert "pilot.application.reviews" in modules
    imported = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == "pilot.application.reviews"
        for alias in node.names
    }
    assert {
        "submit_review",
        "list_review_tasks",
        "read_review_task",
        "record_decision",
    } <= imported
    assert modules.isdisjoint({"sqlalchemy"})
    assert not any(
        module == "pilot.adapters" or module.startswith("pilot.adapters.") for module in modules
    )
    constants = _string_constants(tree)
    assert "需管理员配置审批成员" not in constants
    assert "self_approval_forbidden" not in constants
    assert "quote_blocked" not in constants


def test_review_application_delegates_rules_to_the_pure_domain_module() -> None:
    tree = _tree("application/reviews.py")
    modules = _import_modules(tree)
    assert "pilot.domain" in modules
    domain_names = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == "pilot.domain"
        for alias in node.names
    }
    assert "review_rules" in domain_names
    application_names = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == "pilot.application"
        for alias in node.names
    }
    assert "audit" in application_names


def test_required_roles_follow_the_frozen_finance_threshold() -> None:
    assert approval.required_roles(Decimal("0")) == ["technical"]
    assert approval.required_roles(Decimal("0.05")) == ["technical"]
    assert approval.required_roles(Decimal("0.050001")) == ["technical", "finance"]
    assert approval.required_roles(Decimal("0.0501")) == ["technical", "finance"]
    assert approval.required_roles(Decimal("0.08")) == ["technical", "finance"]
    assert approval.required_roles(Decimal("0.10")) == ["technical", "finance"]
    assert approval.discount_out_of_range(Decimal("0.10")) is False
    assert approval.discount_out_of_range(Decimal("0.1001")) is True
    with pytest.raises(ValueError):
        approval.required_roles(Decimal("0.1001"))
    with pytest.raises(ValueError):
        approval.required_roles(Decimal("-0.01"))


def test_policy_flags_and_block_codes_come_from_the_frozen_strategy() -> None:
    assert POLICY["allow_self_approval"] is False
    assert POLICY["block_if_over_budget"] is True
    assert POLICY["finance_if_discount_above"] == "0.05"
    assert POLICY["block_if_discount_above"] == "0.10"
    assert POLICY["require_all_approvals"] is True
    assert APPROVAL_POLICY_VERSION == "P2-AP-1"

    over, can_submit, blockers = approval.over_budget(Decimal("364990.00"), Decimal("360000.00"))
    assert over == Decimal("4990.00")
    assert can_submit is False
    assert blockers == [
        {
            "code": "over_budget",
            "message": "超出预算 4990.00 元，禁止送审。",
            "over_budget_by": "4990.00",
        }
    ]
    assert approval.submission_block_code(can_submit, blockers) == "quote_blocked"
    assert approval.submission_block_code(True, []) is None


def test_review_task_reads_are_limited_to_reviewer_roles() -> None:
    assert REVIEWER_ROLES == ("technical", "finance")
    assert reviewer_role_allowed("technical") is True
    assert reviewer_role_allowed("finance") is True
    for role in ("sales", "product_manager", "knowledge_admin", "admin", ""):
        assert reviewer_role_allowed(role) is False


def test_assign_approvers_assigns_each_required_role_in_contract_order() -> None:
    assigned = assign_approvers(
        _candidates((TECH, "technical"), (FIN, "finance"), (SUBMITTER, "sales")),
        ["technical", "finance"],
        submitter_id=SUBMITTER,
        owner_id=OWNER,
    )
    assert assigned == [("technical", TECH), ("finance", FIN)]
    single = assign_approvers(
        _candidates((TECH, "technical")),
        ["technical"],
        submitter_id=SUBMITTER,
        owner_id=OWNER,
    )
    assert single == [("technical", TECH)]


def test_assign_approvers_blocks_every_r5_violation() -> None:
    def blocked(candidates: list[ApproverCandidate], roles: list[str]) -> None:
        with pytest.raises(ApproverProblem) as exc:
            assign_approvers(candidates, roles, submitter_id=SUBMITTER, owner_id=OWNER)
        assert exc.value.code == "no_eligible_approver"

    # A required role with zero active candidates never degrades to fewer reviews.
    blocked([], ["technical"])
    blocked(_candidates((TECH, "technical")), ["technical", "finance"])
    # Two active candidates for one role are ambiguous: block instead of picking one.
    blocked(_candidates((TECH, "technical"), ("tech_2", "technical")), ["technical"])
    # The submitter and the opportunity owner can never be approvers.
    blocked(_candidates((SUBMITTER, "technical")), ["technical"])
    blocked(_candidates((OWNER, "technical")), ["technical"])
    # One person holding both required roles breaks the dual-review invariant.
    blocked(_candidates((TECH, "technical"), (TECH, "finance")), ["technical", "finance"])


def test_decide_approve_keeps_round_open_until_every_role_approved() -> None:
    outcome = decide(_inputs())
    assert outcome.task_status == "APPROVED"
    assert outcome.round_status is None
    assert outcome.quote_status is None


def test_decide_reject_closes_round_and_quote() -> None:
    outcome = decide(_inputs(verdict="REJECT", reason=" 需调整折扣 "))
    assert outcome.task_status == "REJECTED"
    assert outcome.round_status == "REJECTED"
    assert outcome.quote_status == "REJECTED"


def test_reject_reason_boundaries() -> None:
    assert decision_reason_error("REJECT", None) is True
    assert decision_reason_error("REJECT", "") is True
    assert decision_reason_error("REJECT", "   ") is True
    assert decision_reason_error("REJECT", "x" * 101) is True
    assert decision_reason_error("REJECT", "x") is False
    assert decision_reason_error("REJECT", "x" * 100) is False
    assert decision_reason_error("REJECT", " 需调整折扣 ") is False

    assert _blocked(verdict="REJECT", reason=None) == "invalid_reason"
    assert _blocked(verdict="REJECT", reason="   ") == "invalid_reason"
    assert _blocked(verdict="REJECT", reason="x" * 101) == "invalid_reason"
    assert decide(_inputs(verdict="REJECT", reason="x" * 100)).round_status == "REJECTED"
    assert decide(_inputs(verdict="REJECT", reason="驳回")).quote_status == "REJECTED"


def test_approve_must_not_carry_a_reason() -> None:
    assert decision_reason_error("APPROVE", None) is False
    assert decision_reason_error("APPROVE", "  ") is False
    assert decision_reason_error("APPROVE", "通过") is True
    assert _blocked(reason="谢谢，同意") == "invalid_reason"
    assert decide(_inputs(reason="   ")).task_status == "APPROVED"


def test_decision_binding_rejects_stale_round_number_and_hash() -> None:
    assert round_no_error(1, 1) is None
    assert round_no_error(1, 2) == "version_mismatch"
    assert content_hash_error(HASH_A, HASH_A) is None
    assert content_hash_error(HASH_A, HASH_B) == "content_hash_mismatch"
    assert _blocked(round_no_matches=False) == "version_mismatch"
    assert _blocked(content_hash_matches=False) == "content_hash_mismatch"


def test_already_decided_outranks_stale_bindings() -> None:
    assert _blocked(task_status="APPROVED", task_decided=True) == "already_decided"
    assert _blocked(task_status="REJECTED", task_decided=True) == "already_decided"
    assert (
        _blocked(
            task_status="APPROVED",
            task_decided=True,
            round_no_matches=False,
            content_hash_matches=False,
        )
        == "already_decided"
    )


def test_closed_rounds_map_to_frozen_codes() -> None:
    assert closed_decision_code("APPROVED", "APPROVED") == "round_closed"
    assert closed_decision_code("REJECTED", "REJECTED") == "round_closed"
    assert closed_decision_code("EXPIRED", "EXPIRED") == "round_expired"
    assert closed_decision_code("CANCELLED", "SUPERSEDED") == "version_superseded"
    assert closed_decision_code("PENDING", "EXPIRED") == "quote_expired"
    assert closed_decision_code("PENDING", "IN_REVIEW") == "state_conflict"


def test_expired_round_code_follows_whether_the_deadline_really_passed() -> None:
    """M1: quote-validity expiry (deadline ahead) stays quote_expired on repeats."""
    assert closed_decision_code("EXPIRED", "EXPIRED", round_deadline_passed=False) == (
        "quote_expired"
    )
    assert closed_decision_code("EXPIRED", "EXPIRED", round_deadline_passed=True) == (
        "round_expired"
    )
    assert (
        _blocked(
            task_status="EXPIRED",
            round_status="EXPIRED",
            quote_status="EXPIRED",
            round_deadline_passed=False,
        )
        == "quote_expired"
    )
    assert (
        _blocked(
            task_status="EXPIRED",
            round_status="EXPIRED",
            quote_status="EXPIRED",
            round_deadline_passed=True,
        )
        == "round_expired"
    )

    assert (
        _blocked(
            task_status="CANCELLED",
            round_status="CANCELLED",
            quote_status="SUPERSEDED",
        )
        == "version_superseded"
    )
    assert _blocked(task_status="EXPIRED", round_status="EXPIRED", quote_status="EXPIRED") == (
        "round_expired"
    )
    assert _blocked(round_status="APPROVED", quote_status="APPROVED") == "round_closed"
    assert _blocked(round_status="REJECTED", quote_status="REJECTED") == "round_closed"
    assert _blocked(round_status="EXPIRED", quote_status="EXPIRED") == "round_expired"
    assert _blocked(round_status="CANCELLED", quote_status="SUPERSEDED") == "version_superseded"


def test_self_approval_is_refused() -> None:
    assert _blocked(self_approval=True) == "self_approval_forbidden"
    assert (
        _blocked(self_approval=True, verdict="REJECT", reason="我自己驳回")
        == "self_approval_forbidden"
    )
    assert _blocked(self_approval=True, round_no_matches=False) == "version_mismatch"


def test_round_resolves_only_when_every_required_role_approved() -> None:
    assert round_resolves_approved(["technical"], ["technical"], []) is True
    assert round_resolves_approved(["technical", "finance"], ["technical", "finance"], []) is True
    assert round_resolves_approved(["technical", "finance"], ["technical"], ["finance"]) is False
    assert round_resolves_approved(["technical", "finance"], ["finance"], ["technical"]) is False
    assert round_resolves_approved(["technical"], [], ["technical"]) is False
    assert (
        round_resolves_approved(["technical", "finance"], ["technical", "finance"], ["technical"])
        is False
    )

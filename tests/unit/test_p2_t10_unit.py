"""Offline T10 P2 checks: settings, audit whitelist, If-Match parsing and field rules."""

import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, cast

import pytest
from pydantic import ValidationError
from sqlalchemy import Connection

import pilot.cli as cli
from pilot.application.audit import record_audit, validate_details
from pilot.application.context import Member
from pilot.application.errors import Problem
from pilot.application.requirements import (
    ConfirmInput,
    DraftInput,
    RequirementFields,
    SourceRef,
    parse_if_match,
)
from pilot.application.validation import field_errors_from
from pilot.config import Settings

P2_ENV_NAMES = (
    "PILOT_DEMO_PRICE_EFFECTIVE_FROM",
    "PILOT_DEMO_PRICE_EFFECTIVE_TO",
    "PILOT_QUOTE_VALID_DAYS",
    "PILOT_REVIEW_DEADLINE_HOURS",
    "PILOT_ARTIFACT_DIR",
)


@pytest.fixture(autouse=True)
def _isolate_p2_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in P2_ENV_NAMES:
        monkeypatch.delenv(name, raising=False)


def make_settings(**overrides: Any) -> Settings:
    return Settings.model_validate(overrides)


def test_p2_settings_defaults_match_contract() -> None:
    settings = make_settings()
    assert settings.demo_price_effective_from == datetime(2026, 1, 1, tzinfo=UTC)
    assert settings.demo_price_effective_to == datetime(2028, 12, 31, 23, 59, 59, tzinfo=UTC)
    assert settings.quote_valid_days == 30
    assert settings.review_deadline_hours == 48
    assert settings.artifact_dir == Path("tmp/artifacts")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026-03-01", datetime(2026, 3, 1, tzinfo=UTC)),
        ("2026-03-01T08:00:00+08:00", datetime(2026, 3, 1, tzinfo=UTC)),
        ("2026-03-01T08:00:00", datetime(2026, 3, 1, 8, tzinfo=UTC)),
        ("2026-06-15T23:30:00-02:00", datetime(2026, 6, 16, 1, 30, tzinfo=UTC)),
    ],
)
def test_p2_price_window_normalizes_to_utc(raw: str, expected: datetime) -> None:
    settings = make_settings(demo_price_effective_from=raw)
    assert settings.demo_price_effective_from == expected
    assert settings.demo_price_effective_from.tzinfo is UTC


@pytest.mark.parametrize(
    "overrides",
    [
        {"demo_price_effective_from": "2028-12-31T23:59:59Z"},
        {"demo_price_effective_to": "2026-01-01T00:00:00Z"},
        {
            "demo_price_effective_from": "2027-01-01T00:00:00Z",
            "demo_price_effective_to": "2026-01-01T00:00:00Z",
        },
        {"quote_valid_days": 0},
        {"quote_valid_days": -1},
        {"review_deadline_hours": 0},
        {"review_deadline_hours": -2},
    ],
)
def test_p2_settings_reject_invalid_values(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        make_settings(**overrides)


def test_p2_settings_parse_environment_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PILOT_QUOTE_VALID_DAYS", "0")
    with pytest.raises(ValidationError):
        Settings()
    monkeypatch.setenv("PILOT_QUOTE_VALID_DAYS", "7")
    monkeypatch.setenv("PILOT_REVIEW_DEADLINE_HOURS", "12")
    monkeypatch.setenv("PILOT_ARTIFACT_DIR", "tmp/custom-artifacts")
    monkeypatch.setenv("PILOT_DEMO_PRICE_EFFECTIVE_FROM", "2026-02-01")
    settings = Settings()
    assert settings.quote_valid_days == 7
    assert settings.review_deadline_hours == 12
    assert settings.artifact_dir == Path("tmp/custom-artifacts")
    assert settings.demo_price_effective_from == datetime(2026, 2, 1, tzinfo=UTC)


def test_problem_field_errors_are_deduplicated_and_sorted() -> None:
    error = Problem(
        422,
        "invalid_request",
        "请检查请求字段。",
        field_errors=["site_readers", "readers_total", "site_readers"],
    )
    assert error.field_errors == ("readers_total", "site_readers")


@pytest.mark.parametrize(
    ("header", "expected"),
    [('"0"', 0), ('"1"', 1), ('"42"', 42), (' "7" ', 7)],
)
def test_parse_if_match_accepts_strong_etags(header: str, expected: int) -> None:
    assert parse_if_match(header) == expected


@pytest.mark.parametrize(
    "header",
    [None, "", "0", "1", 'W/"0"', '"01"', '"-1"', '"1", "2"', "*", '"1', '" 1 "', "abc"],
)
def test_parse_if_match_rejects_missing_or_malformed(header: str | None) -> None:
    with pytest.raises(Problem) as error:
        parse_if_match(header)
    assert error.value.status == 422
    assert error.value.code == "invalid_request"
    assert error.value.field_errors == ("if-match",)


def test_requirement_fields_default_to_null_and_forbid_extra() -> None:
    fields = RequirementFields()
    assert fields.model_dump() == {
        "site_readers": None,
        "readers_total": None,
        "budget_incl_tax": None,
        "currency": None,
        "needs_platform": None,
        "needs_install": None,
        "discount_requested": None,
    }
    with pytest.raises(ValidationError):
        RequirementFields.model_validate({"secret": "SENSITIVE-RAW"})


@pytest.mark.parametrize(
    "fields",
    [
        {"site_readers": []},
        {"site_readers": [0]},
        {"site_readers": [1_000_001]},
        {"site_readers": [80] * 101},
        {"site_readers": [True]},
        {"site_readers": [80, "80"]},
        {"site_readers": "80"},
        {"readers_total": 0},
        {"readers_total": 100_000_001},
        {"readers_total": True},
        {"readers_total": "240"},
        {"budget_incl_tax": "12.345"},
        {"budget_incl_tax": "-1"},
        {"budget_incl_tax": "01.00"},
        {"budget_incl_tax": 360000},
        {"currency": "USD"},
        {"needs_platform": "true"},
        {"needs_platform": 1},
        {"needs_install": 0},
        {"discount_requested": "-0.01"},
        {"discount_requested": "0.1234567"},
        {"discount_requested": "abc"},
        {"discount_requested": 0.08},
    ],
)
def test_requirement_fields_reject_invalid_values(fields: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        RequirementFields.model_validate(fields)


def test_requirement_fields_accept_valid_boundaries() -> None:
    fields = RequirementFields.model_validate(
        {
            "site_readers": [80, 80, 80],
            "readers_total": 240,
            "budget_incl_tax": "360000.00",
            "currency": "CNY",
            "needs_platform": True,
            "needs_install": False,
            "discount_requested": "0.100000",
        }
    )
    assert fields.site_readers == [80, 80, 80]
    assert fields.readers_total == 240
    assert fields.needs_platform is True
    assert fields.needs_install is False
    edge = RequirementFields.model_validate(
        {"site_readers": [1_000_000], "readers_total": 100_000_000, "discount_requested": "0.10"}
    )
    assert edge.site_readers == [1_000_000]
    assert edge.readers_total == 100_000_000
    assert edge.discount_requested == "0.10"


def test_draft_confirm_and_source_ref_models_enforce_contract() -> None:
    draft = DraftInput.model_validate({"fields": {}})
    assert draft.source_refs == []
    confirm = ConfirmInput.model_validate({"fields": {}})
    assert confirm.confirm is True
    with pytest.raises(ValidationError):
        DraftInput.model_validate({"fields": {}, "confirm": True})
    with pytest.raises(ValidationError):
        ConfirmInput.model_validate({"fields": {}, "reason": "SENSITIVE-RAW"})
    with pytest.raises(ValidationError):
        SourceRef.model_validate({"message_id": "m-1", "field": "readers_total", "extra": "x"})
    ref = SourceRef.model_validate({"message_id": "m-1", "field": "readers_total"})
    assert ref.span is None


def test_field_errors_from_maps_nested_locations_to_whitelist() -> None:
    with pytest.raises(ValidationError) as error:
        RequirementFields.model_validate({"site_readers": [80, "bad"]})
    assert field_errors_from(error.value.errors()) == ["site_readers"]
    with pytest.raises(ValidationError) as error:
        RequirementFields.model_validate({"secret_extra": "SENSITIVE-RAW"})
    mapped = field_errors_from(error.value.errors())
    assert mapped == ["request"]
    assert "SENSITIVE-RAW" not in str(mapped)


def test_audit_whitelist_accepts_catalog_actions_and_keys() -> None:
    assert validate_details("opportunity.create", {}) == {}
    requirement = {"opportunity_id": "OP-001", "rev": 2}
    assert validate_details("requirement.draft_saved", requirement) == requirement
    assert validate_details("requirement.confirmed", requirement) == requirement
    quote = {
        "opportunity_id": "OP-001",
        "revision": 1,
        "content_hash": "a" * 64,
        "discount_rate": "0.080000",
        "gross_total": "353464.00",
        "required_roles": ["technical", "finance"],
        "can_submit": True,
    }
    assert validate_details("quote.created", quote) == quote
    delivered = {
        "revision": 1,
        "package_id": "PKG-1",
        "content_hash": "b" * 64,
        "template_version": "P2-TPL-1",
    }
    assert validate_details("quote.delivered", delivered) == delivered


@pytest.mark.parametrize(
    ("action", "details"),
    [
        ("unknown.action", {}),
        ("opportunity.create", {"raw_request": "SENSITIVE-RAW"}),
        ("opportunity.create", {"unknown_key": 1}),
        (
            "requirement.confirmed",
            {"opportunity_id": "OP-001", "rev": 1, "reason": "SENSITIVE-RAW"},
        ),
        (
            "requirement.confirmed",
            {"opportunity_id": "OP-001", "rev": 1, "token": "SENSITIVE-RAW"},
        ),
        (
            "requirement.confirmed",
            {"opportunity_id": "OP-001", "rev": 1, "span": "SENSITIVE-RAW"},
        ),
        ("requirement.confirmed", {"opportunity_id": "OP-001\nSENSITIVE", "rev": 1}),
        ("requirement.confirmed", {"opportunity_id": "x" * 257, "rev": 1}),
        ("requirement.confirmed", {"opportunity_id": "OP-001", "rev": True}),
        ("requirement.confirmed", {"opportunity_id": "OP-001", "rev": "1"}),
        ("requirement.confirmed", {"opportunity_id": "OP-001", "rev": 1.0}),
        ("quote.created", {"can_submit": 1}),
        ("quote.created", {"required_roles": "technical"}),
        ("quote.created", {"required_roles": ["technical", 1]}),
        ("quote.created", {"required_roles": ["technical"] * 17}),
        ("artifact.generated", {"artifact_ids": "not-a-list"}),
        (
            "artifact.generated",
            {
                "artifact_ids": ["a" * 250] * 16,
                "kinds": ["b" * 250] * 16,
                "formats": ["c" * 250] * 16,
            },
        ),
    ],
)
def test_audit_whitelist_fails_closed(action: str, details: dict[str, object]) -> None:
    with pytest.raises(RuntimeError):
        validate_details(action, details)


def test_record_audit_fails_closed_before_writing() -> None:
    actor = Member("t_demo", "sales_1", "sales")
    connection = cast(Connection, None)
    with pytest.raises(RuntimeError, match="action"):
        record_audit(connection, actor, "unknown.action", "OP-001", "trace-1", {})
    with pytest.raises(RuntimeError, match="keys"):
        record_audit(
            connection,
            actor,
            "requirement.confirmed",
            "REQ-1",
            "trace-1",
            {"opportunity_id": "OP-001", "rev": 1, "raw_request": "SENSITIVE-RAW"},
        )


def test_cli_seed_defaults_to_p1_and_accepts_p2(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[Path, str]] = []

    def fake_import_local(path: Path, stage: Literal["p1", "p2"] = "p1") -> None:
        calls.append((path, stage))

    monkeypatch.setattr("pilot.cli.import_local", fake_import_local)
    fixture = Path("fixtures/park.json")
    monkeypatch.setattr(sys, "argv", ["pilot", "seed", "--fixture", str(fixture)])
    cli.main()
    assert calls == [(fixture, "p1")]
    monkeypatch.setattr(sys, "argv", ["pilot", "seed", "--fixture", str(fixture), "--stage", "p2"])
    cli.main()
    assert calls[-1] == (fixture, "p2")
    monkeypatch.setattr(sys, "argv", ["pilot", "seed", "--fixture", str(fixture), "--stage", "p3"])
    with pytest.raises(SystemExit) as error:
        cli.main()
    assert error.value.code == 2

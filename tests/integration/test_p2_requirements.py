"""T10 P2 integration checks: E01-E03, C03/C07, permissions, audit, idempotency and 0003."""

import json
import os
import re
import secrets
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from unittest.mock import patch
from uuid import uuid4

import jwt
import psycopg
import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from httpx2 import Response
from psycopg import sql
from pydantic import SecretStr
from sqlalchemy import Engine, Table, create_engine, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

from pilot.adapters import tables as t
from pilot.adapters.database import database_url
from pilot.api.main import create_app
from pilot.config import Settings

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(os.getenv("PILOT_TEST_POSTGRES") != "1", reason="PostgreSQL opt-in"),
]

BASE = "/v1/opportunities"
SENSITIVE = "SENSITIVE-RAW"
ROOT = Path(__file__).resolve().parents[2]

P2_TABLES = {
    "opportunity_messages",
    "requirements",
    "products",
    "price_books",
    "price_items",
    "product_matches",
    "proposals",
    "quotes",
    "quote_lines",
    "review_rounds",
    "review_decisions",
    "delivery_packages",
    "artifacts",
}

P1_COLUMNS = {
    "opportunities": {
        "tenant_id",
        "id",
        "account_id",
        "owner_id",
        "title",
        "budget_incl_tax",
        "currency",
        "status",
        "row_version",
        "created_at",
    },
    "audit_events": {
        "id",
        "tenant_id",
        "actor_id",
        "action",
        "resource_id",
        "trace_id",
        "created_at",
    },
    "idempotency_records": {
        "tenant_id",
        "actor_id",
        "operation",
        "key",
        "request_hash",
        "response_json",
        "status_code",
        "created_at",
    },
    "review_tasks": {"tenant_id", "id", "opportunity_id", "assignee_id", "status"},
}


def uid() -> str:
    return uuid4().hex


def complete_fields(**overrides: object) -> dict[str, object]:
    fields: dict[str, object] = {
        "site_readers": [80, 80, 80],
        "readers_total": 240,
        "budget_incl_tax": "360000.00",
        "currency": "CNY",
        "needs_platform": True,
        "needs_install": True,
        "discount_requested": "0.08",
    }
    fields.update(overrides)
    return fields


@dataclass(frozen=True)
class Scenario:
    db: Engine
    client: TestClient
    signing_key: str = field(repr=False)
    tenant: str = field(default_factory=uid)
    other: str = field(default_factory=uid)
    owner: str = field(default_factory=uid)
    colleague: str = field(default_factory=uid)
    technician: str = field(default_factory=uid)
    accountant: str = field(default_factory=uid)
    manager: str = field(default_factory=uid)
    disabled: str = field(default_factory=uid)
    outsider: str = field(default_factory=uid)
    cross_account: str = field(default_factory=lambda: f"XA-{uuid4().hex[:12]}")

    def headers(self, actor: str, *, expired: bool = False) -> dict[str, str]:
        now = int(time.time())
        claims = {
            "sub": actor,
            "tenant_id": self.other if actor == self.outsider else self.tenant,
            "iss": "opportunity-pilot",
            "aud": "pilot-api",
            "iat": now - 600,
            "exp": now - 300 if expired else now + 300,
        }
        token = jwt.encode(claims, self.signing_key, algorithm="HS256")
        return {"Authorization": f"Bearer {token}"}

    def create(self, key: str | None = None, actor: str | None = None, **changes: Any) -> Response:
        headers = self.headers(actor or self.owner)
        headers["Idempotency-Key"] = key or uid()
        body: dict[str, Any] = {
            "account_id": "ACME",
            "title": f"园区门禁·P2测试-{uid()[:8]}",
            "budget_incl_tax": "360000.00",
            "currency": "CNY",
        }
        body.update(changes)
        return self.client.post(BASE, headers=headers, json=body)

    def opportunity(
        self,
        *,
        raw_request: str | None = None,
        message_id: str | None = None,
        account_id: str = "ACME",
    ) -> dict[str, Any]:
        changes: dict[str, Any] = {"account_id": account_id}
        if raw_request is not None:
            changes["raw_request"] = raw_request
        if message_id is not None:
            changes["message_id"] = message_id
        response = self.create(uid(), self.owner, **changes)
        assert response.status_code == 201, response.text
        created: dict[str, Any] = response.json()
        return created

    def fetch(self, table: Table, **where: Any) -> list[dict[str, Any]]:
        query = select(table)
        for column, value in where.items():
            query = query.where(table.c[column] == value)
        with self.db.connect() as conn:
            return [dict(row) for row in conn.execute(query).mappings().all()]

    def count(self, table: Table, **where: Any) -> int:
        query = select(func.count()).select_from(table)
        for column, value in where.items():
            query = query.where(table.c[column] == value)
        with self.db.connect() as conn:
            return int(conn.execute(query).scalar_one())

    def tenant_count(self, table: Table, **where: Any) -> int:
        return self.count(table, tenant_id=self.tenant, **where)

    def requirement_rows(self, opportunity_id: str) -> list[dict[str, Any]]:
        rows = self.fetch(t.requirements, tenant_id=self.tenant, opportunity_id=opportunity_id)
        return sorted(rows, key=lambda row: row["rev"])

    def audit_rows(
        self, *, action: str | None = None, resource_id: str | None = None
    ) -> list[dict[str, Any]]:
        where: dict[str, Any] = {"tenant_id": self.tenant}
        if resource_id is not None:
            where["resource_id"] = resource_id
        rows = self.fetch(t.audit_events, **where)
        if action is not None:
            rows = [row for row in rows if row["action"] == action]
        return sorted(rows, key=lambda row: row["id"])

    def idempotency_rows(self, **where: Any) -> list[dict[str, Any]]:
        return self.fetch(t.idempotency_records, tenant_id=self.tenant, **where)


@pytest.fixture
def case() -> Iterator[Scenario]:
    key = secrets.token_hex(32)
    settings = Settings(jwt_secret=SecretStr(key))
    url = database_url(settings)
    assert url is not None
    db = create_engine(url)
    try:
        with TestClient(create_app(settings)) as client:
            c = Scenario(db, client, key)
            tenants = [c.tenant, c.other]
            roles = {
                c.owner: ("sales", True),
                c.colleague: ("sales", True),
                c.technician: ("technical", True),
                c.accountant: ("finance", True),
                c.manager: ("product_manager", True),
                c.disabled: ("sales", False),
                c.outsider: ("sales", True),
            }
            with db.begin() as conn:
                conn.execute(t.tenants.insert(), [{"id": i, "name": i} for i in tenants])
                conn.execute(t.users.insert(), [{"id": u} for u in roles])
                conn.execute(
                    t.memberships.insert(),
                    [
                        {
                            "tenant_id": c.other if u == c.outsider else c.tenant,
                            "user_id": u,
                            "role": role,
                            "active": active,
                        }
                        for u, (role, active) in roles.items()
                    ],
                )
                conn.execute(
                    t.accounts.insert(),
                    [
                        {"tenant_id": c.tenant, "id": "ACME", "name": "ACME"},
                        {"tenant_id": c.tenant, "id": "BETA", "name": "BETA"},
                        {"tenant_id": c.other, "id": c.cross_account, "name": "Other"},
                    ],
                )
            try:
                yield c
            finally:
                with db.begin() as conn:
                    for table in (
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
                        conn.execute(table.delete().where(table.c.tenant_id.in_(tenants)))
                    conn.execute(t.users.delete().where(t.users.c.id.in_(list(roles))))
                    conn.execute(t.tenants.delete().where(t.tenants.c.id.in_(tenants)))
    finally:
        db.dispose()


def drafts_url(opportunity_id: str) -> str:
    return f"{BASE}/{opportunity_id}/requirements/drafts"


def requirement_url(opportunity_id: str) -> str:
    return f"{BASE}/{opportunity_id}/requirements"


def post_draft(
    case: Scenario,
    opportunity_id: str,
    payload: dict[str, object],
    *,
    key: str | None = None,
    if_match: str | None = '"0"',
    actor: str | None = None,
) -> Response:
    headers = case.headers(actor or case.owner)
    headers["Idempotency-Key"] = key or uid()
    if if_match is not None:
        headers["If-Match"] = if_match
    return case.client.post(drafts_url(opportunity_id), headers=headers, json=payload)


def put_requirement(
    case: Scenario,
    opportunity_id: str,
    payload: dict[str, object],
    *,
    key: str | None = None,
    if_match: str | None = '"0"',
    actor: str | None = None,
) -> Response:
    headers = case.headers(actor or case.owner)
    headers["Idempotency-Key"] = key or uid()
    if if_match is not None:
        headers["If-Match"] = if_match
    return case.client.put(requirement_url(opportunity_id), headers=headers, json=payload)


def assert_error(
    response: Response,
    status: int,
    *,
    code: str | None = None,
    fields: list[str] | None = None,
) -> dict[str, Any]:
    assert response.status_code == status, response.text
    body: dict[str, Any] = response.json()
    assert {"code", "message", "trace_id", "retryable", "field_errors"} <= body.keys()
    assert body["trace_id"] and body["trace_id"] == response.headers["X-Trace-ID"]
    assert body["message"]
    assert SENSITIVE not in response.text
    assert "Bearer " not in response.text
    if code is not None:
        assert body["code"] == code
    if fields is not None:
        assert body["field_errors"] == fields
    return body


def test_ac01_e01_creates_with_raw_request_and_p1_compatibility(case: Scenario) -> None:
    raw = f"{SENSITIVE}-{uid()}"
    message_id = f"m-{uid()[:12]}"
    response = case.create(uid(), raw_request=raw, message_id=message_id)
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    assert body["owner_id"] == case.owner
    assert body["tenant_id"] == case.tenant
    assert body["account_id"] == "ACME"
    assert body["budget_incl_tax"] == "360000.00"
    assert body["currency"] == "CNY"
    assert body["status"] == "NEW"
    assert body["row_version"] == 1
    assert body["revision"] == 0
    assert body["message_id"] == message_id
    assert body["updated_at"].endswith("Z")
    assert body["created_at"].endswith("Z")
    assert response.headers["ETag"] == '"1"'
    assert response.headers["X-Trace-ID"]
    assert "raw_request" not in body
    assert raw not in response.text

    opportunity_id = body["id"]
    messages = case.fetch(
        t.opportunity_messages, tenant_id=case.tenant, opportunity_id=opportunity_id
    )
    assert len(messages) == 1
    assert messages[0]["id"] == message_id
    assert messages[0]["body"] == raw
    assert messages[0]["created_by"] == case.owner
    audits = case.audit_rows(resource_id=opportunity_id)
    assert len(audits) == 1
    assert audits[0]["action"] == "opportunity.create"
    assert audits[0]["actor_id"] == case.owner
    assert audits[0]["details"] == {}
    assert audits[0]["trace_id"] == response.headers["X-Trace-ID"]

    generated = case.create(uid(), raw_request=f"{SENSITIVE}-{uid()}")
    assert generated.status_code == 201, generated.text
    generated_body: dict[str, Any] = generated.json()
    assert generated_body["message_id"] is not None
    assert re.fullmatch(r"m-[0-9a-f]{32}", generated_body["message_id"])
    assert (
        len(
            case.fetch(
                t.opportunity_messages,
                tenant_id=case.tenant,
                opportunity_id=generated_body["id"],
            )
        )
        == 1
    )

    compatible = case.create(uid())
    assert compatible.status_code == 201, compatible.text
    compat_body: dict[str, Any] = compatible.json()
    assert compat_body["message_id"] is None
    assert compat_body["revision"] == 0
    assert compatible.headers["ETag"] == '"1"'
    assert (
        case.fetch(t.opportunity_messages, tenant_id=case.tenant, opportunity_id=compat_body["id"])
        == []
    )
    assert len(case.audit_rows(resource_id=compat_body["id"])) == 1


def test_ac01_e01_message_id_validation_and_schema_errors(case: Scenario) -> None:
    response = case.client.post(
        BASE,
        headers=case.headers(case.owner) | {"Idempotency-Key": uid()},
        json={
            "account_id": "ACME",
            "title": "非法消息编号",
            "budget_incl_tax": "360000.00",
            "currency": "CNY",
            "message_id": "m-without-raw",
        },
    )
    body = assert_error(response, 422, code="invalid_request", fields=["message_id"])
    assert body["retryable"] is False
    assert case.tenant_count(t.opportunities) == 0
    assert case.tenant_count(t.opportunity_messages) == 0
    assert case.tenant_count(t.audit_events) == 0
    assert case.tenant_count(t.idempotency_records) == 0

    bad_cases: list[tuple[dict[str, Any], list[str], str | None]] = [
        ({"raw_request": ""}, ["raw_request"], None),
        ({"raw_request": "   "}, ["raw_request"], None),
        ({"raw_request": "x" * 4001}, ["raw_request"], None),
        ({"raw_request": "bad\x00text"}, ["raw_request"], None),
        ({"raw_request": "ok", "message_id": "bad id!"}, ["message_id"], "bad id!"),
        (
            {"raw_request": "ok", "owner_id": case.colleague},
            ["request"],
            case.colleague,
        ),
    ]
    for changes, expected_fields, echoed in bad_cases:
        bad = case.create(uid(), **changes)
        assert_error(bad, 422, code="invalid_request", fields=expected_fields)
        if echoed is not None:
            assert echoed not in bad.text
    assert case.tenant_count(t.opportunities) == 0
    assert case.tenant_count(t.opportunity_messages) == 0
    assert case.tenant_count(t.audit_events) == 0
    assert case.tenant_count(t.idempotency_records) == 0


def test_ac01_e01_idempotency_replay_conflict_and_c07_tenant_isolation(
    case: Scenario,
) -> None:
    key = uid()
    raw = f"{SENSITIVE}-{uid()}"
    message_id = f"m-{uid()[:12]}"
    title = f"园区门禁·重放-{uid()[:8]}"
    first = case.create(key, raw_request=raw, message_id=message_id, title=title)
    assert first.status_code == 201, first.text
    replay = case.create(key, raw_request=raw, message_id=message_id, title=title)
    assert replay.status_code == 201, replay.text
    assert replay.json() == first.json()
    assert replay.headers["ETag"] == first.headers["ETag"] == '"1"'
    assert replay.headers["X-Trace-ID"] != first.headers["X-Trace-ID"]
    assert case.tenant_count(t.opportunities) == 1
    assert case.tenant_count(t.opportunity_messages) == 1
    assert case.tenant_count(t.audit_events) == 1
    assert case.tenant_count(t.idempotency_records) == 1

    conflict = case.create(key, raw_request=f"{SENSITIVE}-{uid()}", title=title)
    assert_error(conflict, 409, code="idempotency_conflict")
    assert case.tenant_count(t.opportunities) == 1
    assert case.tenant_count(t.opportunity_messages) == 1
    assert case.tenant_count(t.audit_events) == 1

    scope = case.idempotency_rows(key=key)
    assert len(scope) == 1
    assert scope[0]["operation"] == "opportunity.create"
    assert scope[0]["route"] == "/v1/opportunities"
    assert scope[0]["resource_id"] == "-"
    assert scope[0]["actor_id"] == case.owner
    assert scope[0]["status_code"] == 201

    opportunity_id = first.json()["id"]
    for actor in (case.technician, case.accountant, case.manager):
        assert_error(case.create(uid(), actor), 403, code="forbidden")

    outsider_headers = case.headers(case.outsider)
    assert_error(
        case.client.get(f"{BASE}/{opportunity_id}", headers=outsider_headers),
        404,
        code="not_found",
    )
    outsider_list = case.client.get(BASE, headers=outsider_headers)
    assert outsider_list.status_code == 200
    assert outsider_list.json()["items"] == []
    assert_error(case.create(uid(), case.outsider), 404, code="not_found")

    colleague_headers = case.headers(case.colleague)
    assert_error(
        case.client.get(f"{BASE}/{opportunity_id}", headers=colleague_headers),
        404,
        code="not_found",
    )
    colleague_list = case.client.get(BASE, headers=colleague_headers)
    assert colleague_list.status_code == 200
    assert colleague_list.json()["items"] == []


def test_ac02_e02_get_missing_and_draft_create_roundtrip(case: Scenario) -> None:
    raw = f"{SENSITIVE}-{uid()}"
    message_id = f"m-{uid()[:12]}"
    opp = case.opportunity(raw_request=raw, message_id=message_id)
    opportunity_id = opp["id"]
    headers = case.headers(case.owner)

    missing = case.client.get(requirement_url(opportunity_id), headers=headers)
    assert_error(missing, 404, code="not_found")
    assert raw not in missing.text

    key = uid()
    payload: dict[str, object] = {
        "fields": {
            "readers_total": 240,
            "budget_incl_tax": "360000",
            "discount_requested": "0.08",
        },
        "source_refs": [{"message_id": message_id, "field": "readers_total", "span": "240 个读头"}],
    }
    created = post_draft(case, opportunity_id, payload, key=key, if_match='"0"')
    assert created.status_code == 201, created.text
    body: dict[str, Any] = created.json()
    assert created.headers["ETag"] == '"1"'
    assert created.headers["X-Trace-ID"]
    assert body["opportunity_id"] == opportunity_id
    assert body["revision"] == 1
    assert body["base_revision"] is None
    assert body["status"] == "DRAFT"
    assert body["confirmed"] is False
    assert body["confirmed_by"] is None
    assert body["confirmed_at"] is None
    assert body["created_by"] == case.owner
    assert body["created_at"].endswith("Z")
    assert body["requirement_id"]
    assert set(body["fields"]) == {
        "site_readers",
        "readers_total",
        "budget_incl_tax",
        "currency",
        "needs_platform",
        "needs_install",
        "discount_requested",
    }
    assert body["fields"] == {
        "site_readers": None,
        "readers_total": 240,
        "budget_incl_tax": "360000.00",
        "currency": None,
        "needs_platform": None,
        "needs_install": None,
        "discount_requested": "0.080000",
    }
    assert body["missing"] == ["site_readers", "currency", "needs_platform", "needs_install"]
    assert body["ask_for"] == body["missing"]
    assert body["source_refs"] == [
        {"message_id": message_id, "field": "readers_total", "span": "240 个读头"}
    ]
    assert raw not in created.text

    rows = case.requirement_rows(opportunity_id)
    assert len(rows) == 1
    row = rows[0]
    assert row["id"] == body["requirement_id"]
    assert row["rev"] == 1
    assert row["base_rev"] is None
    assert row["status"] == "DRAFT"
    assert row["confirmed_by"] is None
    assert row["confirmed_at"] is None
    assert row["fields"] == body["fields"]
    assert row["missing"] == body["missing"]

    audits = case.audit_rows(action="requirement.draft_saved")
    assert len(audits) == 1
    assert audits[0]["resource_id"] == body["requirement_id"]
    assert audits[0]["actor_id"] == case.owner
    assert audits[0]["trace_id"] == created.headers["X-Trace-ID"]
    assert audits[0]["details"] == {"opportunity_id": opportunity_id, "rev": 1}
    assert raw not in str(audits[0]["details"])

    latest = case.client.get(requirement_url(opportunity_id), headers=headers)
    assert latest.status_code == 200, latest.text
    assert latest.headers["ETag"] == '"1"'
    assert latest.json() == body
    explicit = case.client.get(f"{requirement_url(opportunity_id)}?rev=1", headers=headers)
    assert explicit.status_code == 200, explicit.text
    assert explicit.headers["ETag"] == '"1"'
    assert explicit.json() == body
    assert raw not in latest.text
    assert raw not in explicit.text
    assert_error(
        case.client.get(f"{requirement_url(opportunity_id)}?rev=99", headers=headers),
        404,
        code="not_found",
    )
    assert_error(
        case.client.get(f"{requirement_url(opportunity_id)}?rev=0", headers=headers),
        422,
        code="invalid_request",
        fields=["rev"],
    )


def test_ac02_e02_source_refs_must_belong_to_opportunity(case: Scenario) -> None:
    first_message = f"m-{uid()[:12]}"
    second_message = f"m-{uid()[:12]}"
    opp = case.opportunity(raw_request=f"{SENSITIVE}-{uid()}", message_id=first_message)
    other_opp = case.opportunity(raw_request=f"{SENSITIVE}-{uid()}", message_id=second_message)

    for ref_message in (second_message, f"m-missing-{uid()[:8]}"):
        response = post_draft(
            case,
            opp["id"],
            {
                "fields": {"readers_total": 240},
                "source_refs": [
                    {"message_id": ref_message, "field": "readers_total", "span": None}
                ],
            },
            key=uid(),
            if_match='"0"',
        )
        assert_error(response, 422, code="invalid_request", fields=["source_refs"])
    assert case.requirement_rows(opp["id"]) == []
    assert case.audit_rows(action="requirement.draft_saved") == []
    assert all(row["operation"] == "opportunity.create" for row in case.idempotency_rows())

    accepted = post_draft(
        case,
        other_opp["id"],
        {
            "fields": {"readers_total": 240},
            "source_refs": [{"message_id": second_message, "field": "readers_total"}],
        },
        key=uid(),
        if_match='"0"',
    )
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["source_refs"] == [
        {"message_id": second_message, "field": "readers_total", "span": None}
    ]


def test_ac02_e02_if_match_header_rules_and_version_mismatch(case: Scenario) -> None:
    opp = case.opportunity()
    opportunity_id = opp["id"]
    payload: dict[str, object] = {"fields": {"readers_total": 240}}

    missing = post_draft(case, opportunity_id, payload, key=uid(), if_match=None)
    assert_error(missing, 422, code="invalid_request", fields=["if-match"])
    for bad_header in ('W/"0"', "0", "*", '"01"', ""):
        response = post_draft(case, opportunity_id, payload, key=uid(), if_match=bad_header)
        assert_error(response, 422, code="invalid_request", fields=["if-match"])
    assert case.requirement_rows(opportunity_id) == []
    assert all(row["operation"] == "opportunity.create" for row in case.idempotency_rows())
    assert case.audit_rows(action="requirement.draft_saved") == []

    first = post_draft(case, opportunity_id, payload, key=uid(), if_match='"0"')
    assert first.status_code == 201, first.text
    assert first.headers["ETag"] == '"1"'
    assert first.json()["revision"] == 1
    for stale in ('"0"', '"2"'):
        mismatch = post_draft(case, opportunity_id, payload, key=uid(), if_match=stale)
        assert_error(mismatch, 412, code="version_mismatch")
    assert len(case.requirement_rows(opportunity_id)) == 1
    assert len(case.audit_rows(action="requirement.draft_saved")) == 1

    second = post_draft(
        case,
        opportunity_id,
        {"fields": {"readers_total": 241}},
        key=uid(),
        if_match='"1"',
    )
    assert second.status_code == 201, second.text
    assert second.headers["ETag"] == '"2"'
    assert second.json()["revision"] == 2
    assert second.json()["base_revision"] == 1

    complete_payload: dict[str, object] = {"fields": complete_fields()}
    assert_error(
        put_requirement(case, opportunity_id, complete_payload, key=uid(), if_match=None),
        422,
        code="invalid_request",
        fields=["if-match"],
    )
    assert_error(
        put_requirement(case, opportunity_id, complete_payload, key=uid(), if_match='W/"2"'),
        422,
        code="invalid_request",
        fields=["if-match"],
    )
    assert_error(
        put_requirement(case, opportunity_id, complete_payload, key=uid(), if_match='"1"'),
        412,
        code="version_mismatch",
    )
    assert [row["status"] for row in case.requirement_rows(opportunity_id)] == [
        "DRAFT",
        "DRAFT",
    ]


def test_ac02_e02_draft_idempotent_replay_and_conflict(case: Scenario) -> None:
    opp = case.opportunity()
    opportunity_id = opp["id"]
    key = uid()
    payload: dict[str, object] = {"fields": {"readers_total": 240, "discount_requested": "0.08"}}
    first = post_draft(case, opportunity_id, payload, key=key, if_match='"0"')
    assert first.status_code == 201, first.text
    replay = post_draft(case, opportunity_id, payload, key=key, if_match='"0"')
    assert replay.status_code == 201, replay.text
    assert replay.json() == first.json()
    assert replay.headers["ETag"] == first.headers["ETag"] == '"1"'
    assert replay.headers["X-Trace-ID"] != first.headers["X-Trace-ID"]
    assert len(case.requirement_rows(opportunity_id)) == 1
    assert len(case.audit_rows(action="requirement.draft_saved")) == 1

    records = case.idempotency_rows(key=key)
    assert len(records) == 1
    record = records[0]
    assert record["operation"] == "requirement.draft.create"
    assert record["route"] == "/v1/opportunities/{opportunity_id}/requirements/drafts"
    assert record["resource_id"] == opportunity_id
    assert record["status_code"] == 201
    assert record["response_json"]["revision"] == 1

    conflict = post_draft(
        case,
        opportunity_id,
        {"fields": {"readers_total": 241, "discount_requested": "0.08"}},
        key=key,
        if_match='"0"',
    )
    assert_error(conflict, 409, code="idempotency_conflict")
    assert len(case.requirement_rows(opportunity_id)) == 1
    assert len(case.audit_rows(action="requirement.draft_saved")) == 1


def test_ac03_ac04_c03_missing_site_readers_is_200_draft_without_side_effects(
    case: Scenario,
) -> None:
    raw = f"{SENSITIVE}-{uid()}"
    message_id = f"m-{uid()[:12]}"
    opp = case.opportunity(raw_request=raw, message_id=message_id)
    opportunity_id = opp["id"]
    payload: dict[str, object] = {
        "fields": complete_fields(site_readers=None),
        "source_refs": [{"message_id": message_id, "field": "readers_total", "span": "240 个读头"}],
        "confirm": True,
    }
    response = put_requirement(case, opportunity_id, payload, key=uid(), if_match='"0"')
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    assert body["status"] == "DRAFT"
    assert body["confirmed"] is False
    assert body["missing"] == ["site_readers"]
    assert body["ask_for"] == ["site_readers"]
    assert body["confirmed_by"] is None
    assert body["confirmed_at"] is None
    assert body["revision"] == 1
    assert body["base_revision"] is None
    assert body["fields"]["site_readers"] is None
    assert body["fields"]["readers_total"] == 240
    assert body["fields"]["budget_incl_tax"] == "360000.00"
    assert body["fields"]["discount_requested"] == "0.080000"
    assert response.headers["ETag"] == '"1"'
    assert raw not in response.text

    rows = case.requirement_rows(opportunity_id)
    assert len(rows) == 1
    assert rows[0]["status"] == "DRAFT"
    assert case.tenant_count(t.requirements, opportunity_id=opportunity_id, status="CONFIRMED") == 0
    assert case.tenant_count(t.quotes, opportunity_id=opportunity_id) == 0
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0

    drafts = case.audit_rows(action="requirement.draft_saved")
    assert len(drafts) == 1
    assert drafts[0]["resource_id"] == body["requirement_id"]
    assert drafts[0]["details"] == {"opportunity_id": opportunity_id, "rev": 1}
    assert case.audit_rows(action="requirement.confirmed") == []

    repeat = put_requirement(case, opportunity_id, payload, key=uid(), if_match='"1"')
    assert repeat.status_code == 200, repeat.text
    assert repeat.json() == body
    assert repeat.headers["ETag"] == '"1"'
    assert len(case.requirement_rows(opportunity_id)) == 1
    assert len(case.audit_rows(action="requirement.draft_saved")) == 1
    assert case.tenant_count(t.quotes, opportunity_id=opportunity_id) == 0
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0


def test_ac03_e03_confirm_creates_version_and_reconfirm_is_idempotent(
    case: Scenario,
) -> None:
    raw = f"{SENSITIVE}-{uid()}"
    message_id = f"m-{uid()[:12]}"
    opp = case.opportunity(raw_request=raw, message_id=message_id)
    opportunity_id = opp["id"]
    refs = [{"message_id": message_id, "field": "site_readers", "span": "各园区 80 个"}]
    payload: dict[str, object] = {
        "fields": complete_fields(),
        "source_refs": refs,
        "confirm": True,
    }
    response = put_requirement(case, opportunity_id, payload, key=uid(), if_match='"0"')
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    assert response.headers["ETag"] == '"1"'
    assert body["status"] == "CONFIRMED"
    assert body["confirmed"] is True
    assert body["missing"] == []
    assert body["ask_for"] == []
    assert body["confirmed_by"] == case.owner
    assert body["confirmed_at"] is not None
    assert body["confirmed_at"].endswith("Z")
    assert body["created_by"] == case.owner
    assert body["revision"] == 1
    assert body["base_revision"] is None
    assert body["fields"] == {
        "site_readers": [80, 80, 80],
        "readers_total": 240,
        "budget_incl_tax": "360000.00",
        "currency": "CNY",
        "needs_platform": True,
        "needs_install": True,
        "discount_requested": "0.080000",
    }
    assert body["source_refs"] == refs
    assert raw not in response.text

    rows = case.requirement_rows(opportunity_id)
    assert len(rows) == 1
    assert rows[0]["status"] == "CONFIRMED"
    assert rows[0]["confirmed_by"] == case.owner
    assert rows[0]["confirmed_at"] is not None
    assert rows[0]["missing"] == []
    audits = case.audit_rows(action="requirement.confirmed")
    assert len(audits) == 1
    assert audits[0]["resource_id"] == body["requirement_id"]
    assert audits[0]["details"] == {"opportunity_id": opportunity_id, "rev": 1}
    assert case.audit_rows(action="requirement.draft_saved") == []
    assert case.tenant_count(t.quotes, opportunity_id=opportunity_id) == 0
    assert case.tenant_count(t.review_tasks) == 0

    normalized: dict[str, object] = {
        "fields": complete_fields(budget_incl_tax="360000", discount_requested="0.08"),
        "source_refs": refs,
        "confirm": True,
    }
    repeat = put_requirement(case, opportunity_id, normalized, key=uid(), if_match='"1"')
    assert repeat.status_code == 200, repeat.text
    assert repeat.headers["ETag"] == '"1"'
    repeat_body: dict[str, Any] = repeat.json()
    assert repeat_body["revision"] == 1
    assert repeat_body["requirement_id"] == body["requirement_id"]
    assert repeat_body["confirmed_by"] == case.owner
    assert repeat_body["confirmed_at"] == body["confirmed_at"]
    assert len(case.requirement_rows(opportunity_id)) == 1
    assert len(case.audit_rows(action="requirement.confirmed")) == 1

    changed = put_requirement(
        case,
        opportunity_id,
        {
            "fields": complete_fields(discount_requested="0.10"),
            "source_refs": refs,
            "confirm": True,
        },
        key=uid(),
        if_match='"1"',
    )
    assert changed.status_code == 200, changed.text
    assert changed.headers["ETag"] == '"2"'
    changed_body: dict[str, Any] = changed.json()
    assert changed_body["revision"] == 2
    assert changed_body["base_revision"] == 1
    assert changed_body["status"] == "CONFIRMED"
    assert changed_body["fields"]["discount_requested"] == "0.100000"
    assert changed_body["confirmed_by"] == case.owner
    all_rows = case.requirement_rows(opportunity_id)
    assert [row["rev"] for row in all_rows] == [1, 2]
    assert all(row["status"] == "CONFIRMED" for row in all_rows)
    confirmed = case.audit_rows(action="requirement.confirmed")
    assert len(confirmed) == 2
    assert confirmed[-1]["details"] == {"opportunity_id": opportunity_id, "rev": 2}

    old = case.client.get(
        f"{requirement_url(opportunity_id)}?rev=1", headers=case.headers(case.owner)
    )
    assert old.status_code == 200
    assert old.headers["ETag"] == '"1"'
    assert old.json()["fields"]["discount_requested"] == "0.080000"
    latest = case.client.get(requirement_url(opportunity_id), headers=case.headers(case.owner))
    assert latest.status_code == 200
    assert latest.headers["ETag"] == '"2"'
    assert latest.json()["revision"] == 2


def test_ac03_e03_confirm_false_keeps_draft_and_missing_order(case: Scenario) -> None:
    opp = case.opportunity()
    opportunity_id = opp["id"]
    partial = put_requirement(
        case,
        opportunity_id,
        {"fields": {"readers_total": 240}, "confirm": True},
        key=uid(),
        if_match='"0"',
    )
    assert partial.status_code == 200, partial.text
    partial_body: dict[str, Any] = partial.json()
    expected_missing = [
        "site_readers",
        "budget_incl_tax",
        "currency",
        "needs_platform",
        "needs_install",
        "discount_requested",
    ]
    assert partial_body["status"] == "DRAFT"
    assert partial_body["confirmed"] is False
    assert partial_body["missing"] == expected_missing
    assert partial_body["ask_for"] == expected_missing
    assert partial.headers["ETag"] == '"1"'
    assert partial_body["fields"]["readers_total"] == 240
    assert all(partial_body["fields"][name] is None for name in expected_missing)
    assert case.tenant_count(t.requirements, opportunity_id=opportunity_id, status="CONFIRMED") == 0

    draft = put_requirement(
        case,
        opportunity_id,
        {"fields": complete_fields(), "confirm": False},
        key=uid(),
        if_match='"1"',
    )
    assert draft.status_code == 200, draft.text
    draft_body: dict[str, Any] = draft.json()
    assert draft.headers["ETag"] == '"2"'
    assert draft_body["status"] == "DRAFT"
    assert draft_body["confirmed"] is False
    assert draft_body["missing"] == []
    assert draft_body["ask_for"] == []
    assert draft_body["confirmed_by"] is None
    assert draft_body["confirmed_at"] is None
    assert draft_body["revision"] == 2
    assert draft_body["base_revision"] == 1
    rows = case.requirement_rows(opportunity_id)
    assert [row["status"] for row in rows] == ["DRAFT", "DRAFT"]
    audits = case.audit_rows(action="requirement.draft_saved")
    assert len(audits) == 2
    assert audits[-1]["details"] == {"opportunity_id": opportunity_id, "rev": 2}
    assert case.audit_rows(action="requirement.confirmed") == []


def test_ac03_e03_put_idempotent_replay_and_conflict(case: Scenario) -> None:
    opp = case.opportunity()
    opportunity_id = opp["id"]
    key = uid()
    payload: dict[str, object] = {"fields": complete_fields(), "confirm": True}
    first = put_requirement(case, opportunity_id, payload, key=key, if_match='"0"')
    assert first.status_code == 200, first.text
    assert first.json()["status"] == "CONFIRMED"
    replay = put_requirement(case, opportunity_id, payload, key=key, if_match='"0"')
    assert replay.status_code == 200, replay.text
    assert replay.json() == first.json()
    assert replay.headers["ETag"] == first.headers["ETag"] == '"1"'
    assert replay.headers["X-Trace-ID"] != first.headers["X-Trace-ID"]
    assert len(case.requirement_rows(opportunity_id)) == 1
    assert len(case.audit_rows(action="requirement.confirmed")) == 1

    records = case.idempotency_rows(key=key)
    assert len(records) == 1
    record = records[0]
    assert record["operation"] == "requirement.confirm"
    assert record["route"] == "/v1/opportunities/{opportunity_id}/requirements"
    assert record["resource_id"] == opportunity_id
    assert record["status_code"] == 200
    assert record["response_json"]["revision"] == 1

    conflict = put_requirement(
        case,
        opportunity_id,
        {"fields": complete_fields(discount_requested="0.10"), "confirm": True},
        key=key,
        if_match='"1"',
    )
    assert_error(conflict, 409, code="idempotency_conflict")
    assert len(case.requirement_rows(opportunity_id)) == 1
    assert len(case.audit_rows(action="requirement.confirmed")) == 1


def test_ac05_field_validation_rejects_without_writes_or_echo(case: Scenario) -> None:
    opp = case.opportunity()
    opportunity_id = opp["id"]
    validation_cases: list[tuple[str, dict[str, object], int, str, list[str]]] = [
        (
            "draft",
            {"fields": complete_fields(site_readers=[])},
            422,
            "invalid_request",
            ["site_readers"],
        ),
        (
            "draft",
            {"fields": complete_fields(site_readers=[0])},
            422,
            "invalid_request",
            ["site_readers"],
        ),
        (
            "draft",
            {"fields": complete_fields(site_readers=[80] * 101)},
            422,
            "invalid_request",
            ["site_readers"],
        ),
        (
            "draft",
            {"fields": complete_fields(readers_total=0)},
            422,
            "invalid_request",
            ["readers_total"],
        ),
        (
            "draft",
            {"fields": complete_fields(needs_platform="true")},
            422,
            "invalid_request",
            ["needs_platform"],
        ),
        (
            "draft",
            {"fields": complete_fields(site_readers=[80, 80, 79])},
            422,
            "site_total_mismatch",
            ["readers_total", "site_readers"],
        ),
        (
            "draft",
            {"fields": complete_fields(discount_requested="0.1001")},
            422,
            "discount_out_of_range",
            ["discount_requested"],
        ),
        (
            "put",
            {"fields": complete_fields(site_readers=[]), "confirm": False},
            422,
            "invalid_request",
            ["site_readers"],
        ),
        (
            "put",
            {"fields": complete_fields(site_readers=[80, 80, 79])},
            422,
            "site_total_mismatch",
            ["readers_total", "site_readers"],
        ),
        (
            "put",
            {"fields": complete_fields(discount_requested="0.15")},
            422,
            "discount_out_of_range",
            ["discount_requested"],
        ),
        (
            "put",
            {"fields": complete_fields(discount_requested="0.100001"), "confirm": False},
            422,
            "discount_out_of_range",
            ["discount_requested"],
        ),
        (
            "draft",
            {"fields": {**complete_fields(), "secret_key": f"{SENSITIVE}-extra"}},
            422,
            "invalid_request",
            ["request"],
        ),
        (
            "put",
            {"fields": complete_fields(), "unexpected": f"{SENSITIVE}-extra"},
            422,
            "invalid_request",
            ["request"],
        ),
    ]
    responses: list[Response] = []
    for method, payload, status, code, fields in validation_cases:
        if method == "draft":
            response = post_draft(case, opportunity_id, payload, key=uid(), if_match='"0"')
        else:
            response = put_requirement(case, opportunity_id, payload, key=uid(), if_match='"0"')
        assert_error(response, status, code=code, fields=fields)
        responses.append(response)
    for response in responses:
        assert SENSITIVE not in response.text
        assert "secret_key" not in response.text
        assert "unexpected" not in response.text

    assert case.requirement_rows(opportunity_id) == []
    assert case.audit_rows(action="requirement.draft_saved") == []
    assert case.audit_rows(action="requirement.confirmed") == []
    assert all(row["operation"] == "opportunity.create" for row in case.idempotency_rows())
    assert case.tenant_count(t.quotes, opportunity_id=opportunity_id) == 0
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0


def test_ac05_explicit_null_clears_previous_values(case: Scenario) -> None:
    opp = case.opportunity()
    opportunity_id = opp["id"]
    first = post_draft(
        case, opportunity_id, {"fields": complete_fields()}, key=uid(), if_match='"0"'
    )
    assert first.status_code == 201, first.text
    assert first.json()["fields"]["site_readers"] == [80, 80, 80]

    second = put_requirement(
        case,
        opportunity_id,
        {"fields": complete_fields(site_readers=None, needs_install=None), "confirm": False},
        key=uid(),
        if_match='"1"',
    )
    assert second.status_code == 200, second.text
    body: dict[str, Any] = second.json()
    assert body["revision"] == 2
    assert body["status"] == "DRAFT"
    assert body["confirmed"] is False
    assert body["fields"]["site_readers"] is None
    assert body["fields"]["needs_install"] is None
    assert body["fields"]["readers_total"] == 240
    assert body["missing"] == ["site_readers", "needs_install"]
    rows = case.requirement_rows(opportunity_id)
    assert rows[-1]["fields"]["site_readers"] is None
    assert rows[-1]["fields"]["needs_install"] is None


def test_ac05_discount_boundary_and_failed_key_is_reusable(case: Scenario) -> None:
    opp = case.opportunity()
    opportunity_id = opp["id"]
    shared_draft_key = uid()
    rejected_draft = post_draft(
        case,
        opportunity_id,
        {"fields": complete_fields(discount_requested="0.1001")},
        key=shared_draft_key,
        if_match='"0"',
    )
    assert_error(rejected_draft, 422, code="discount_out_of_range", fields=["discount_requested"])
    assert case.requirement_rows(opportunity_id) == []
    assert case.audit_rows(action="requirement.draft_saved") == []
    assert all(row["operation"] == "opportunity.create" for row in case.idempotency_rows())

    accepted_draft = post_draft(
        case,
        opportunity_id,
        {"fields": complete_fields(discount_requested="0.10")},
        key=shared_draft_key,
        if_match='"0"',
    )
    assert accepted_draft.status_code == 201, accepted_draft.text
    assert accepted_draft.json()["fields"]["discount_requested"] == "0.100000"
    assert len(case.requirement_rows(opportunity_id)) == 1

    shared_put_key = uid()
    rejected_put = put_requirement(
        case,
        opportunity_id,
        {"fields": complete_fields(discount_requested="0.15"), "confirm": True},
        key=shared_put_key,
        if_match='"1"',
    )
    assert_error(rejected_put, 422, code="discount_out_of_range", fields=["discount_requested"])
    assert len(case.requirement_rows(opportunity_id)) == 1
    assert case.audit_rows(action="requirement.confirmed") == []
    assert case.tenant_count(t.quotes, opportunity_id=opportunity_id) == 0

    accepted_put = put_requirement(
        case,
        opportunity_id,
        {"fields": complete_fields(discount_requested="0.10"), "confirm": True},
        key=shared_put_key,
        if_match='"1"',
    )
    assert accepted_put.status_code == 200, accepted_put.text
    accepted_body: dict[str, Any] = accepted_put.json()
    assert accepted_body["status"] == "CONFIRMED"
    assert accepted_body["revision"] == 2
    assert accepted_body["fields"]["discount_requested"] == "0.100000"
    assert len(case.audit_rows(action="requirement.confirmed")) == 1

    zero = put_requirement(
        case,
        opportunity_id,
        {"fields": complete_fields(discount_requested="0"), "confirm": True},
        key=uid(),
        if_match='"2"',
    )
    assert zero.status_code == 200, zero.text
    assert zero.json()["fields"]["discount_requested"] == "0.000000"


def test_ac06_account_history_respects_visible_scope(case: Scenario) -> None:
    owner_headers = case.headers(case.owner)
    colleague_headers = case.headers(case.colleague)
    first_raw = f"{SENSITIVE}-{uid()}"
    first_message = f"m-{uid()[:12]}"
    own_acme = case.create(uid(), raw_request=first_raw, message_id=first_message).json()
    own_beta = case.create(uid(), account_id="BETA").json()
    colleague_acme = case.create(uid(), case.colleague).json()
    draft = post_draft(
        case, own_acme["id"], {"fields": {"readers_total": 240}}, key=uid(), if_match='"0"'
    )
    assert draft.status_code == 201, draft.text

    listing = case.client.get(f"{BASE}?account_id=ACME", headers=owner_headers)
    assert listing.status_code == 200, listing.text
    body: dict[str, Any] = listing.json()
    assert body["limit"] == 20
    assert body["offset"] == 0
    assert [item["id"] for item in body["items"]] == [own_acme["id"]]
    item: dict[str, Any] = body["items"][0]
    assert {
        "id",
        "tenant_id",
        "account_id",
        "owner_id",
        "title",
        "budget_incl_tax",
        "currency",
        "status",
        "row_version",
        "revision",
        "message_id",
        "created_at",
    } <= item.keys()
    assert item["revision"] == 1
    assert item["message_id"] == first_message
    assert item["owner_id"] == case.owner
    assert item["tenant_id"] == case.tenant
    assert item["created_at"].endswith("Z")
    assert first_raw not in listing.text
    assert f'"{colleague_acme["id"]}"' not in listing.text
    assert f'"{case.colleague}"' not in listing.text
    assert f'"{case.other}"' not in listing.text

    beta_listing = case.client.get(f"{BASE}?account_id=BETA", headers=owner_headers).json()
    assert [entry["id"] for entry in beta_listing["items"]] == [own_beta["id"]]

    colleague_listing = case.client.get(f"{BASE}?account_id=ACME", headers=colleague_headers).json()
    assert [entry["id"] for entry in colleague_listing["items"]] == [colleague_acme["id"]]
    assert colleague_listing["items"][0]["message_id"] is None
    assert colleague_listing["items"][0]["revision"] == 0

    own_all = case.client.get(BASE, headers=owner_headers).json()["items"]
    assert {entry["id"] for entry in own_all} == {own_acme["id"], own_beta["id"]}

    for account_id in (f"NOPE-{uid()[:8]}", case.cross_account):
        empty = case.client.get(f"{BASE}?account_id={account_id}", headers=owner_headers)
        assert empty.status_code == 200
        assert empty.json() == {"items": [], "limit": 20, "offset": 0}

    outsider_listing = case.client.get(
        f"{BASE}?account_id=ACME", headers=case.headers(case.outsider)
    )
    assert outsider_listing.status_code == 200
    assert outsider_listing.json()["items"] == []

    page = case.client.get(f"{BASE}?account_id=ACME&limit=1&offset=0", headers=owner_headers)
    assert page.status_code == 200
    assert page.json()["limit"] == 1
    assert [entry["id"] for entry in page.json()["items"]] == [own_acme["id"]]
    full = case.client.get(f"{BASE}?limit=100", headers=owner_headers)
    assert full.status_code == 200
    assert full.json()["limit"] == 100
    assert_error(
        case.client.get(f"{BASE}?limit=0", headers=owner_headers),
        422,
        code="invalid_request",
        fields=["limit"],
    )
    assert_error(
        case.client.get(f"{BASE}?limit=101", headers=owner_headers),
        422,
        code="invalid_request",
        fields=["limit"],
    )
    assert_error(
        case.client.get(f"{BASE}?offset=-1", headers=owner_headers),
        422,
        code="invalid_request",
        fields=["offset"],
    )
    assert_error(
        case.client.get(f"{BASE}?account_id=" + "x" * 129, headers=owner_headers),
        422,
        code="invalid_request",
        fields=["account_id"],
    )


def test_ac07_permission_matrix_and_p1_review_tasks_compatibility(case: Scenario) -> None:
    raw = f"{SENSITIVE}-{uid()}"
    message_id = f"m-{uid()[:12]}"
    opp = case.opportunity(raw_request=raw, message_id=message_id)
    opportunity_id = opp["id"]
    valid_draft_payload: dict[str, object] = {"fields": {"readers_total": 240}}
    complete_payload: dict[str, object] = {"fields": complete_fields()}

    unauth_get = case.client.get(requirement_url(opportunity_id))
    body = assert_error(unauth_get, 401, code="unauthorized")
    assert unauth_get.headers["WWW-Authenticate"] == "Bearer"
    assert unauth_get.headers["X-Trace-ID"] == body["trace_id"]
    assert_error(
        case.client.post(
            drafts_url(opportunity_id),
            headers={"Idempotency-Key": uid(), "If-Match": '"0"'},
            json=valid_draft_payload,
        ),
        401,
        code="unauthorized",
    )
    assert_error(
        case.client.get(
            requirement_url(opportunity_id), headers=case.headers(case.owner, expired=True)
        ),
        401,
        code="unauthorized",
    )

    disabled_headers = case.headers(case.disabled)
    assert_error(
        case.client.get(requirement_url(opportunity_id), headers=disabled_headers),
        403,
        code="forbidden",
    )
    assert_error(
        case.client.post(
            drafts_url(opportunity_id),
            headers=disabled_headers | {"Idempotency-Key": uid(), "If-Match": '"0"'},
            json=valid_draft_payload,
        ),
        403,
        code="forbidden",
    )
    assert_error(
        case.client.put(
            requirement_url(opportunity_id),
            headers=disabled_headers | {"Idempotency-Key": uid(), "If-Match": '"0"'},
            json=complete_payload,
        ),
        403,
        code="forbidden",
    )
    assert_error(case.create(uid(), case.disabled), 403, code="forbidden")

    for actor in (case.colleague, case.technician, case.accountant, case.manager, case.outsider):
        actor_headers = case.headers(actor)
        assert_error(
            case.client.get(requirement_url(opportunity_id), headers=actor_headers),
            404,
            code="not_found",
        )
        assert_error(
            case.client.post(
                drafts_url(opportunity_id),
                headers=actor_headers | {"Idempotency-Key": uid(), "If-Match": '"0"'},
                json=valid_draft_payload,
            ),
            404,
            code="not_found",
        )
        assert_error(
            case.client.put(
                requirement_url(opportunity_id),
                headers=actor_headers | {"Idempotency-Key": uid(), "If-Match": '"0"'},
                json=complete_payload,
            ),
            404,
            code="not_found",
        )
    assert case.requirement_rows(opportunity_id) == []
    assert all(row["operation"] == "opportunity.create" for row in case.idempotency_rows())
    assert case.audit_rows(action="requirement.draft_saved") == []

    tasks = {case.technician: uid(), case.accountant: uid()}
    with case.db.begin() as conn:
        for actor, task_id in tasks.items():
            conn.execute(
                t.review_tasks.insert().values(
                    tenant_id=case.tenant,
                    id=task_id,
                    opportunity_id=opportunity_id,
                    assignee_id=actor,
                    status="PENDING",
                )
            )
    for actor, task_id in tasks.items():
        actor_headers = case.headers(actor)
        detail = case.client.get(f"{BASE}/{opportunity_id}", headers=actor_headers)
        assert detail.status_code == 200, detail.text
        detail_body: dict[str, Any] = detail.json()
        assert detail_body["id"] == opportunity_id
        assert detail_body["message_id"] == message_id
        assert detail_body["raw_request"] is None
        assert detail_body["revision"] == 0
        assert detail_body["latest_quote_id"] is None
        assert detail_body["latest_quote_rev"] is None
        assert detail_body["quote_status"] is None
        assert detail.headers["ETag"] == '"1"'
        assert raw not in detail.text
        task_response = case.client.get(f"/v1/review-tasks/{task_id}", headers=actor_headers)
        assert task_response.status_code == 200
        assert task_response.json()["status"] == "PENDING"
        assert_error(
            case.client.get(requirement_url(opportunity_id), headers=actor_headers),
            404,
            code="not_found",
        )
        assert_error(
            case.client.post(
                drafts_url(opportunity_id),
                headers=actor_headers | {"Idempotency-Key": uid(), "If-Match": '"0"'},
                json=valid_draft_payload,
            ),
            404,
            code="not_found",
        )
        assert_error(
            case.client.put(
                requirement_url(opportunity_id),
                headers=actor_headers | {"Idempotency-Key": uid(), "If-Match": '"0"'},
                json=complete_payload,
            ),
            404,
            code="not_found",
        )
    assert case.requirement_rows(opportunity_id) == []

    with case.db.begin() as conn:
        conn.execute(
            t.review_tasks.update()
            .where(
                t.review_tasks.c.tenant_id == case.tenant,
                t.review_tasks.c.id == tasks[case.technician],
            )
            .values(status="APPROVED")
        )
    assert_error(
        case.client.get(f"{BASE}/{opportunity_id}", headers=case.headers(case.technician)),
        404,
        code="not_found",
    )
    still_visible = case.client.get(
        f"{BASE}/{opportunity_id}", headers=case.headers(case.accountant)
    )
    assert still_visible.status_code == 200
    assert still_visible.json()["raw_request"] is None

    owner_detail = case.client.get(f"{BASE}/{opportunity_id}", headers=case.headers(case.owner))
    assert owner_detail.status_code == 200
    assert owner_detail.json()["raw_request"] == raw
    forged = case.create(uid(), owner_id=case.colleague)
    assert_error(forged, 422, code="invalid_request", fields=["request"])
    assert case.colleague not in forged.text


def test_ac08_audit_failure_rolls_back_business_rows_and_idempotency(
    case: Scenario,
) -> None:
    opp = case.opportunity()
    opportunity_id = opp["id"]
    draft_key = uid()
    draft_payload: dict[str, object] = {"fields": {"readers_total": 240}}
    with patch(
        "pilot.application.audit.record_audit",
        side_effect=SQLAlchemyError("private-audit-detail"),
    ):
        failed_draft = post_draft(
            case, opportunity_id, draft_payload, key=draft_key, if_match='"0"'
        )
    body = assert_error(failed_draft, 503, code="service_unavailable")
    assert body["retryable"] is True
    assert "private-audit-detail" not in failed_draft.text
    assert case.requirement_rows(opportunity_id) == []
    assert case.audit_rows(action="requirement.draft_saved") == []
    assert case.idempotency_rows(key=draft_key) == []

    retried_draft = post_draft(case, opportunity_id, draft_payload, key=draft_key, if_match='"0"')
    assert retried_draft.status_code == 201, retried_draft.text
    assert retried_draft.json()["revision"] == 1
    assert len(case.requirement_rows(opportunity_id)) == 1
    assert len(case.audit_rows(action="requirement.draft_saved")) == 1
    assert len(case.idempotency_rows(key=draft_key)) == 1

    confirm_key = uid()
    confirm_payload: dict[str, object] = {"fields": complete_fields(), "confirm": True}
    with patch(
        "pilot.application.audit.record_audit",
        side_effect=SQLAlchemyError("private-audit-detail"),
    ):
        failed_confirm = put_requirement(
            case, opportunity_id, confirm_payload, key=confirm_key, if_match='"1"'
        )
    body = assert_error(failed_confirm, 503, code="service_unavailable")
    assert body["retryable"] is True
    assert "private-audit-detail" not in failed_confirm.text
    assert len(case.requirement_rows(opportunity_id)) == 1
    assert case.audit_rows(action="requirement.confirmed") == []
    assert case.idempotency_rows(key=confirm_key) == []

    retried_confirm = put_requirement(
        case, opportunity_id, confirm_payload, key=confirm_key, if_match='"1"'
    )
    assert retried_confirm.status_code == 200, retried_confirm.text
    assert retried_confirm.json()["status"] == "CONFIRMED"
    assert retried_confirm.json()["revision"] == 2
    assert len(case.requirement_rows(opportunity_id)) == 2
    assert len(case.audit_rows(action="requirement.confirmed")) == 1
    assert len(case.idempotency_rows(key=confirm_key)) == 1

    runtime_key = uid()
    with patch(
        "pilot.application.audit.record_audit",
        side_effect=RuntimeError("private-stage-detail"),
    ):
        failed_runtime = put_requirement(
            case,
            opportunity_id,
            {"fields": complete_fields(discount_requested="0.10"), "confirm": True},
            key=runtime_key,
            if_match='"2"',
        )
    body = assert_error(failed_runtime, 500, code="internal_error")
    assert body["retryable"] is False
    assert "private-stage-detail" not in failed_runtime.text
    assert len(case.requirement_rows(opportunity_id)) == 2
    assert case.idempotency_rows(key=runtime_key) == []
    assert len(case.audit_rows(action="requirement.confirmed")) == 1


def test_ac08_idempotency_six_column_scope_and_audit_details(case: Scenario) -> None:
    opp_one = case.opportunity(raw_request=f"{SENSITIVE}-{uid()}", message_id=f"m-{uid()[:12]}")
    opp_two = case.opportunity(raw_request=f"{SENSITIVE}-{uid()}", message_id=f"m-{uid()[:12]}")
    shared_key = uid()
    first = post_draft(
        case,
        opp_one["id"],
        {"fields": {"readers_total": 240}},
        key=shared_key,
        if_match='"0"',
    )
    second = post_draft(
        case,
        opp_two["id"],
        {"fields": {"readers_total": 240}},
        key=shared_key,
        if_match='"0"',
    )
    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text

    records = sorted(case.idempotency_rows(key=shared_key), key=lambda row: row["resource_id"])
    assert [row["resource_id"] for row in records] == sorted([opp_one["id"], opp_two["id"]])
    for row in records:
        assert row["operation"] == "requirement.draft.create"
        assert row["route"] == "/v1/opportunities/{opportunity_id}/requirements/drafts"
        assert row["actor_id"] == case.owner
        assert row["status_code"] == 201

    confirm = put_requirement(
        case,
        opp_one["id"],
        {"fields": complete_fields(), "confirm": True},
        key=shared_key,
        if_match='"1"',
    )
    assert confirm.status_code == 200, confirm.text
    assert confirm.json()["status"] == "CONFIRMED"
    confirm_records = [
        row
        for row in case.idempotency_rows(key=shared_key)
        if row["operation"] == "requirement.confirm"
    ]
    assert len(confirm_records) == 1
    assert confirm_records[0]["route"] == "/v1/opportunities/{opportunity_id}/requirements"
    assert confirm_records[0]["resource_id"] == opp_one["id"]
    assert confirm_records[0]["status_code"] == 200

    create_records = [
        row for row in case.idempotency_rows() if row["operation"] == "opportunity.create"
    ]
    assert len(create_records) == 2
    assert all(
        row["route"] == "/v1/opportunities" and row["resource_id"] == "-" for row in create_records
    )

    audits = case.audit_rows()
    actions = [row["action"] for row in audits]
    assert actions.count("opportunity.create") == 2
    assert actions.count("requirement.draft_saved") == 2
    assert actions.count("requirement.confirmed") == 1
    for row in audits:
        if row["action"] == "opportunity.create":
            assert row["details"] == {}
        else:
            assert set(row["details"]) == {"opportunity_id", "rev"}
            assert isinstance(row["details"]["opportunity_id"], str)
            assert isinstance(row["details"]["rev"], int)
        details_text = json.dumps(row["details"], ensure_ascii=False)
        assert SENSITIVE not in details_text
        assert "raw_request" not in row["details"]
        assert "reason" not in row["details"]
        assert "span" not in row["details"]
        assert "token" not in row["details"]
    confirmed_audits = [row for row in audits if row["action"] == "requirement.confirmed"]
    assert confirmed_audits[0]["details"] == {"opportunity_id": opp_one["id"], "rev": 2}
    assert confirmed_audits[0]["resource_id"].startswith("REQ-")


def _run_module(arguments: list[str], env: dict[str, str]) -> None:
    completed = subprocess.run(
        [sys.executable, "-m", *arguments],
        cwd=ROOT,
        env=env,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
        check=False,
    )
    assert completed.returncode == 0, (
        f"command {arguments} failed with {completed.returncode}\n"
        f"stdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
    )


def test_ac10_migration_0003_roundtrip_in_isolated_database() -> None:
    settings = Settings()
    assert settings.db_host in {"127.0.0.1", "::1", "localhost"}
    assert settings.db_password is not None
    password = settings.db_password.get_secret_value()
    database = "pilot_qa_" + uuid4().hex
    identifier = sql.Identifier(database)
    env = dict(os.environ, PILOT_DB_NAME=database, PILOT_TEST_POSTGRES="1", PYTHONUTF8="1")
    admin = psycopg.connect(
        dbname="postgres",
        host=settings.db_host,
        port=settings.db_port,
        user=settings.db_user,
        password=password,
        connect_timeout=5,
        autocommit=True,
    )
    with admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(identifier))
        try:
            temp_settings = settings.model_copy(update={"db_name": database})
            temp_url = database_url(temp_settings)
            assert temp_url is not None

            def execute(
                query: str, params: dict[str, object] | None = None
            ) -> list[tuple[Any, ...]]:
                engine = create_engine(temp_url, hide_parameters=True, poolclass=NullPool)
                try:
                    with engine.begin() as conn:
                        result = conn.execute(sa.text(query), params or {})
                        if not result.returns_rows:
                            return []
                        return [tuple(row) for row in result.all()]
                finally:
                    engine.dispose()

            def scalar(query: str, params: dict[str, object] | None = None) -> Any:
                rows = execute(query, params)
                assert len(rows) == 1
                return rows[0][0]

            def public_tables() -> set[str]:
                rows = execute(
                    "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
                )
                return {str(row[0]) for row in rows}

            def columns(table_name: str) -> set[str]:
                rows = execute(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema = 'public' AND table_name = :table_name",
                    {"table_name": table_name},
                )
                return {str(row[0]) for row in rows}

            _run_module(["alembic", "upgrade", "0002_tenant_foundation"], env)
            assert scalar("SELECT version_num FROM alembic_version") == "0002_tenant_foundation"
            _run_module(["pilot.adapters.seed", "--fixture", "fixtures/park.json"], env)
            execute(
                "INSERT INTO review_tasks "
                "(tenant_id, id, opportunity_id, assignee_id, status) "
                "VALUES (:tenant_id, :id, :opportunity_id, :assignee_id, :status)",
                {
                    "tenant_id": "t_demo",
                    "id": "QA-LEGACY-TASK",
                    "opportunity_id": "OP-001",
                    "assignee_id": "tech_1",
                    "status": "PENDING",
                },
            )
            execute(
                "INSERT INTO audit_events "
                "(tenant_id, actor_id, action, resource_id, trace_id) "
                "VALUES (:tenant_id, :actor_id, :action, :resource_id, :trace_id)",
                {
                    "tenant_id": "t_demo",
                    "actor_id": "sales_1",
                    "action": "opportunity.create",
                    "resource_id": "OP-001",
                    "trace_id": "trace-p1",
                },
            )
            execute(
                "INSERT INTO idempotency_records "
                "(tenant_id, actor_id, operation, key, request_hash) "
                "VALUES (:tenant_id, :actor_id, :operation, :key, :request_hash)",
                {
                    "tenant_id": "t_demo",
                    "actor_id": "sales_1",
                    "operation": "opportunity.create",
                    "key": "qa-p1-key",
                    "request_hash": "hash-p1",
                },
            )
            assert scalar("SELECT count(*) FROM opportunities WHERE tenant_id = 't_demo'") == 1

            _run_module(["alembic", "upgrade", "0003_p2_sales_loop"], env)
            assert scalar("SELECT version_num FROM alembic_version") == "0003_p2_sales_loop"
            assert P2_TABLES <= public_tables()
            assert "updated_at" in columns("opportunities")
            assert "details" in columns("audit_events")
            assert {"route", "resource_id"} <= columns("idempotency_records")
            assert (
                scalar(
                    "SELECT conname FROM pg_constraint "
                    "WHERE conrelid = 'idempotency_records'::regclass AND contype = 'p'"
                )
                == "pk_idempotency_records"
            )
            assert execute(
                "SELECT status, round_id, required_role, quote_id FROM review_tasks "
                "WHERE tenant_id = 't_demo' AND id = 'QA-LEGACY-TASK'"
            ) == [("PENDING", None, None, None)]
            assert execute(
                "SELECT route, resource_id FROM idempotency_records "
                "WHERE tenant_id = 't_demo' AND key = 'qa-p1-key'"
            ) == [("", "")]

            _run_module(
                ["pilot.adapters.seed", "--fixture", "fixtures/park.json", "--stage", "p2"], env
            )
            assert scalar("SELECT count(*) FROM products WHERE tenant_id = 't_demo'") == 4
            assert scalar("SELECT count(*) FROM price_books WHERE tenant_id = 't_demo'") == 1
            assert scalar("SELECT count(*) FROM price_items WHERE tenant_id = 't_demo'") == 4
            _run_module(
                ["pilot.adapters.seed", "--fixture", "fixtures/park.json", "--stage", "p2"], env
            )
            assert scalar("SELECT count(*) FROM products WHERE tenant_id = 't_demo'") == 4
            assert scalar("SELECT count(*) FROM price_items WHERE tenant_id = 't_demo'") == 4

            execute(
                "INSERT INTO requirements "
                "(tenant_id, id, opportunity_id, rev, status, fields, missing, "
                "source_refs, created_by) VALUES "
                "(:tenant_id, :id, :opportunity_id, :rev, :status, CAST(:fields AS jsonb), "
                "CAST(:missing AS jsonb), CAST(:source_refs AS jsonb), :created_by)",
                {
                    "tenant_id": "t_demo",
                    "id": "QA-REQ-1",
                    "opportunity_id": "OP-001",
                    "rev": 1,
                    "status": "DRAFT",
                    "fields": "{}",
                    "missing": "[]",
                    "source_refs": "[]",
                    "created_by": "sales_1",
                },
            )
            execute(
                "INSERT INTO idempotency_records "
                "(tenant_id, actor_id, operation, route, resource_id, key, request_hash) "
                "VALUES (:tenant_id, :actor_id, :operation, :route, :resource_id, :key, "
                ":request_hash)",
                {
                    "tenant_id": "t_demo",
                    "actor_id": "sales_1",
                    "operation": "requirement.draft.create",
                    "route": "/v1/opportunities/{opportunity_id}/requirements/drafts",
                    "resource_id": "OP-001",
                    "key": "qa-p2-key",
                    "request_hash": "hash-p2",
                },
            )

            _run_module(["alembic", "downgrade", "-1"], env)
            assert scalar("SELECT version_num FROM alembic_version") == "0002_tenant_foundation"
            tables_now = public_tables()
            assert not (P2_TABLES & tables_now)
            assert {
                "tenants",
                "users",
                "memberships",
                "accounts",
                "opportunities",
                "review_tasks",
                "idempotency_records",
                "audit_events",
            } <= tables_now
            for table_name, expected_columns in P1_COLUMNS.items():
                assert columns(table_name) == expected_columns
            assert execute(
                "SELECT status FROM review_tasks "
                "WHERE tenant_id = 't_demo' AND id = 'QA-LEGACY-TASK'"
            ) == [("PENDING",)]
            assert scalar("SELECT count(*) FROM opportunities WHERE tenant_id = 't_demo'") == 1
            assert execute(
                "SELECT action FROM audit_events WHERE tenant_id = 't_demo' ORDER BY id"
            ) == [("opportunity.create",)]
            assert execute("SELECT key FROM idempotency_records WHERE tenant_id = 't_demo'") == [
                ("qa-p1-key",)
            ]
            assert (
                scalar(
                    "SELECT conname FROM pg_constraint "
                    "WHERE conrelid = 'idempotency_records'::regclass AND contype = 'p'"
                )
                == "idempotency_records_pkey"
            )

            _run_module(["alembic", "upgrade", "0003_p2_sales_loop"], env)
            assert scalar("SELECT version_num FROM alembic_version") == "0003_p2_sales_loop"
            assert P2_TABLES <= public_tables()
            assert execute(
                "SELECT status, round_id FROM review_tasks "
                "WHERE tenant_id = 't_demo' AND id = 'QA-LEGACY-TASK'"
            ) == [("PENDING", None)]
            assert scalar("SELECT count(*) FROM products WHERE tenant_id = 't_demo'") == 0
            _run_module(
                ["pilot.adapters.seed", "--fixture", "fixtures/park.json", "--stage", "p2"], env
            )
            assert scalar("SELECT count(*) FROM price_items WHERE tenant_id = 't_demo'") == 4
        finally:
            admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(identifier))

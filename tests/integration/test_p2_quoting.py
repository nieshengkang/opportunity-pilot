"""T11 PostgreSQL integration checks: E04 matches, E05 proposals, E06 quotes."""

import json
import os
import re
import secrets
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from threading import Barrier
from typing import Any
from unittest.mock import patch
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from pydantic import SecretStr
from sqlalchemy import Connection, Engine, Table, create_engine, func, select, text
from sqlalchemy.exc import SQLAlchemyError

import pilot.domain.content_hash as content_hash
import pilot.domain.reference_data as reference_data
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
PARK: dict[str, Any] = json.loads((ROOT / "fixtures" / "park.json").read_text(encoding="utf-8"))
C01: dict[str, Any] = next(case for case in PARK["cases"] if case["id"] == "C01")
C01_LINES: dict[str, dict[str, Any]] = {str(row["sku"]): row for row in C01["expected"]["lines"]}
KNOWLEDGE_DOCS: dict[str, dict[str, Any]] = {
    str(doc["id"]): doc for doc in PARK["knowledge"]["documents"]
}
K1_ACTIVE: list[str] = list(PARK["knowledge"]["releases"]["K1"]["active_documents"])

VECTOR_1 = "421cf87c889c5dd2d2159612d843ee430fb12ee16d76779cbe2eb532a80ea441"
VECTOR_2 = "de89fa899faa4ec2cd61c34ce19091d3ca74143efc84e464e1e5f6aed37fb186"
VECTOR_3 = "376f8a3e750c480beb54d3de268b0cc89b23543455e21322422787f77f90a163"
QUOTE_VALID_DAYS = 30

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


def quote_payload(
    match_id: str, *, discount: str = "0.08", proposal_rev: int = 1
) -> dict[str, object]:
    return {
        "proposal_rev": proposal_rev,
        "match_id": match_id,
        "discount_requested": discount,
    }


def _seed_p2_catalog(conn: Connection, tenant: str) -> None:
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


def _set_price_window(conn: Connection, tenant: str, mode: str) -> None:
    windows = {
        "expired": ("now() - interval '2 days'", "now() - interval '1 day'"),
        "future": ("now() + interval '1 day'", "now() + interval '5 days'"),
        "valid": ("now() - interval '1 day'", "now() + interval '30 days'"),
    }
    start, end = windows[mode]
    conn.execute(
        text(
            f"UPDATE price_books SET effective_from = {start}, effective_to = {end} "
            "WHERE tenant_id = :tenant AND id = 'PL-01'"
        ),
        {"tenant": tenant},
    )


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
    technician_other: str = field(default_factory=uid)
    accountant_other: str = field(default_factory=uid)
    manager: str = field(default_factory=uid)
    disabled: str = field(default_factory=uid)
    outsider: str = field(default_factory=uid)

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

    def audits_for(self, action: str, opportunity_id: str) -> list[dict[str, Any]]:
        return [
            row
            for row in self.audit_rows(action=action)
            if isinstance(row["details"], dict)
            and row["details"].get("opportunity_id") == opportunity_id
        ]

    def idempotency_rows(self, **where: Any) -> list[dict[str, Any]]:
        return self.fetch(t.idempotency_records, tenant_id=self.tenant, **where)

    def post_opportunity(
        self,
        *,
        budget: str = "360000.00",
        key: str | None = None,
        actor: str | None = None,
    ) -> Response:
        headers = self.headers(actor or self.owner)
        headers["Idempotency-Key"] = key or uid()
        return self.client.post(
            BASE,
            headers=headers,
            json={
                "account_id": "ACME",
                "title": f"园区门禁·T11-{uid()[:8]}",
                "budget_incl_tax": budget,
                "currency": "CNY",
            },
        )

    def confirm_requirement(
        self,
        opportunity_id: str,
        fields: dict[str, object],
        *,
        key: str | None = None,
        if_match: str = '"0"',
    ) -> Response:
        headers = self.headers(self.owner)
        headers["Idempotency-Key"] = key or uid()
        headers["If-Match"] = if_match
        return self.client.put(
            f"{BASE}/{opportunity_id}/requirements",
            headers=headers,
            json={"fields": fields, "confirm": True},
        )

    def post_match(
        self,
        opportunity_id: str,
        payload: dict[str, object],
        *,
        key: str | None = None,
        actor: str | None = None,
        with_key: bool = True,
    ) -> Response:
        headers = self.headers(actor or self.owner)
        if with_key:
            headers["Idempotency-Key"] = key or uid()
        return self.client.post(f"{BASE}/{opportunity_id}/matches", headers=headers, json=payload)

    def post_proposal(
        self,
        opportunity_id: str,
        payload: dict[str, object],
        *,
        key: str | None = None,
        actor: str | None = None,
        with_key: bool = True,
    ) -> Response:
        headers = self.headers(actor or self.owner)
        if with_key:
            headers["Idempotency-Key"] = key or uid()
        return self.client.post(f"{BASE}/{opportunity_id}/proposals", headers=headers, json=payload)

    def post_quote(
        self,
        opportunity_id: str,
        payload: dict[str, object],
        *,
        key: str | None = None,
        actor: str | None = None,
        with_key: bool = True,
    ) -> Response:
        headers = self.headers(actor or self.owner)
        if with_key:
            headers["Idempotency-Key"] = key or uid()
        return self.client.post(f"{BASE}/{opportunity_id}/quotes", headers=headers, json=payload)

    def opportunity(
        self,
        *,
        budget: str = "360000.00",
        fields: dict[str, object] | None = None,
    ) -> str:
        created = self.post_opportunity(budget=budget)
        assert created.status_code == 201, created.text
        opportunity_id = str(created.json()["id"])
        payload = complete_fields(budget_incl_tax=budget) if fields is None else fields
        confirmed = self.confirm_requirement(opportunity_id, payload)
        assert confirmed.status_code == 200, confirmed.text
        assert confirmed.json()["status"] == "CONFIRMED"
        return opportunity_id

    def chain(
        self,
        *,
        budget: str = "360000.00",
        fields: dict[str, object] | None = None,
    ) -> tuple[str, str]:
        opportunity_id = self.opportunity(budget=budget, fields=fields)
        matched = self.post_match(opportunity_id, {"requirement_rev": 1})
        assert matched.status_code == 201, matched.text
        match_id = str(matched.json()["id"])
        proposed = self.post_proposal(opportunity_id, {"match_id": match_id, "requirement_rev": 1})
        assert proposed.status_code == 201, proposed.text
        return opportunity_id, match_id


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
            roles: dict[str, tuple[str, bool]] = {
                c.owner: ("sales", True),
                c.colleague: ("sales", True),
                c.technician: ("technical", True),
                c.accountant: ("finance", True),
                c.technician_other: ("technical", True),
                c.accountant_other: ("finance", True),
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
                        {"tenant_id": c.other, "id": "ACME", "name": "ACME"},
                    ],
                )
                _seed_p2_catalog(conn, c.tenant)
                _seed_p2_catalog(conn, c.other)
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


def _assert_k1_citations(citations: list[dict[str, Any]]) -> None:
    assert [str(c["document_id"]) for c in citations] == K1_ACTIVE == ["D1@2", "D2@1"]
    for citation in citations:
        fixture = KNOWLEDGE_DOCS[str(citation["document_id"])]
        assert citation["release_id"] == "K1"
        assert citation["title"] == fixture["title"]
        assert citation["page"] == fixture["page"]
        assert citation["paragraph"] == fixture["paragraph"]
        assert citation["quote"] == fixture["text"]
    assert "D1@1" not in json.dumps(citations, ensure_ascii=False)


def test_e04_matches_confirmation_version_permissions_and_idempotency(
    case: Scenario,
) -> None:
    assert_error(
        case.client.post(
            f"{BASE}/unknown/matches",
            headers={"Idempotency-Key": uid()},
            json={"requirement_rev": 1},
        ),
        401,
        code="unauthorized",
    )

    created = case.post_opportunity()
    assert created.status_code == 201, created.text
    opp = str(created.json()["id"])
    assert_error(
        case.post_match(opp, {"requirement_rev": 1}, key=uid()),
        409,
        code="requirement_not_confirmed",
    )
    assert case.tenant_count(t.product_matches, opportunity_id=opp) == 0
    assert case.audits_for("match.created", opp) == []

    draft = case.confirm_requirement(opp, complete_fields(site_readers=None))
    assert draft.status_code == 200, draft.text
    assert draft.json()["status"] == "DRAFT"
    assert draft.json()["missing"] == ["site_readers"]
    assert draft.json()["revision"] == 1
    assert_error(
        case.post_match(opp, {"requirement_rev": 1}, key=uid()),
        409,
        code="requirement_not_confirmed",
    )
    assert case.tenant_count(t.product_matches, opportunity_id=opp) == 0
    assert case.audits_for("match.created", opp) == []

    confirmed = case.confirm_requirement(opp, complete_fields(), if_match='"1"')
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "CONFIRMED"
    assert confirmed.json()["revision"] == 2

    assert_error(
        case.post_match(opp, {"requirement_rev": 1}, key=uid()),
        412,
        code="version_mismatch",
    )
    missing_key = case.post_match(opp, {"requirement_rev": 2}, actor=case.owner, with_key=False)
    assert_error(missing_key, 422, code="invalid_request", fields=["idempotency-key"])
    extra_field = case.post_match(opp, {"requirement_rev": 2, "unit_price": "1.00"}, key=uid())
    assert_error(extra_field, 422, code="invalid_request", fields=["request"])
    assert "unit_price" not in extra_field.text

    for actor in (case.technician, case.accountant, case.manager, case.disabled):
        assert_error(
            case.post_match(opp, {"requirement_rev": 2}, actor=actor, key=uid()),
            403,
            code="forbidden",
        )
    for actor in (case.colleague, case.outsider):
        assert_error(
            case.post_match(opp, {"requirement_rev": 2}, actor=actor, key=uid()),
            404,
            code="not_found",
        )
    assert_error(
        case.client.post(
            f"{BASE}/{opp}/matches",
            headers={"Authorization": case.headers(case.owner)["Authorization"]},
            json={"requirement_rev": 2},
        ),
        422,
        code="invalid_request",
        fields=["idempotency-key"],
    )
    assert_error(
        case.client.post(
            f"{BASE}/{opp}/matches",
            headers={"Idempotency-Key": uid()},
            json={"requirement_rev": 2},
        ),
        401,
        code="unauthorized",
    )
    assert case.tenant_count(t.product_matches, opportunity_id=opp) == 0
    assert case.audits_for("match.created", opp) == []
    assert [row for row in case.idempotency_rows() if row["operation"] == "match.create"] == []

    key = uid()
    first = case.post_match(opp, {"requirement_rev": 2}, key=key)
    assert first.status_code == 201, first.text
    body: dict[str, Any] = first.json()
    match_id = str(body["id"])
    assert re.fullmatch(r"M-[0-9a-f]{32}", match_id)
    assert body["opportunity_id"] == opp
    assert body["requirement_rev"] == 2
    assert body["release_id"] == "K1"
    assert body["capacity_result"] == {
        "sites": 3,
        "readers_per_controller": 20,
        "site_readers": [80, 80, 80],
        "controllers_by_site": [4, 4, 4],
        "controllers_total": 12,
    }
    assert body["dependency_path"] == [["READER", "CTRL", "PLATFORM"]]
    assert body["unknowns"] == []
    assert body["items"] == [
        {"sku": "READER", "name": "门禁读头", "qty": 240, "unit": "个"},
        {"sku": "CTRL", "name": "控制器", "qty": 12, "unit": "台"},
        {"sku": "PLATFORM", "name": "统一管理平台", "qty": 1, "unit": "套"},
        {"sku": "INSTALL", "name": "安装调试", "qty": 1, "unit": "项"},
    ]
    assert body["created_at"].endswith("Z")

    rows = case.fetch(t.product_matches, tenant_id=case.tenant, id=match_id)
    assert len(rows) == 1
    row = rows[0]
    assert row["opportunity_id"] == opp
    assert row["requirement_rev"] == 2
    assert row["release_id"] == "K1"
    assert row["capacity_result"] == body["capacity_result"]
    assert row["dependency_path"] == body["dependency_path"]
    assert row["unknowns"] == []
    assert row["created_by"] == case.owner

    audits = case.audit_rows(action="match.created", resource_id=match_id)
    assert len(audits) == 1
    assert audits[0]["actor_id"] == case.owner
    assert audits[0]["trace_id"] == first.headers["X-Trace-ID"]
    assert audits[0]["details"] == {
        "opportunity_id": opp,
        "requirement_rev": 2,
        "release_id": "K1",
    }

    records = case.idempotency_rows(key=key)
    assert len(records) == 1
    assert records[0]["tenant_id"] == case.tenant
    assert records[0]["actor_id"] == case.owner
    assert records[0]["operation"] == "match.create"
    assert records[0]["route"] == "/v1/opportunities/{opportunity_id}/matches"
    assert records[0]["resource_id"] == opp
    assert records[0]["status_code"] == 201
    assert records[0]["response_json"]["id"] == match_id

    replay = case.post_match(opp, {"requirement_rev": 2}, key=key)
    assert replay.status_code == 201, replay.text
    assert replay.json() == body
    assert replay.headers["X-Trace-ID"] != first.headers["X-Trace-ID"]
    assert case.tenant_count(t.product_matches, opportunity_id=opp) == 1
    assert len(case.audit_rows(action="match.created")) == 1

    conflict = case.post_match(opp, {"requirement_rev": 1}, key=key)
    assert_error(conflict, 409, code="idempotency_conflict")
    assert case.tenant_count(t.product_matches, opportunity_id=opp) == 1
    assert len(case.audit_rows(action="match.created")) == 1

    other_key = uid()
    reused = case.post_match(opp, {"requirement_rev": 2}, key=other_key)
    assert reused.status_code == 200, reused.text
    assert reused.json() == body
    assert case.tenant_count(t.product_matches, opportunity_id=opp) == 1
    assert len(case.audit_rows(action="match.created")) == 1
    other_records = case.idempotency_rows(key=other_key)
    assert len(other_records) == 1
    assert other_records[0]["status_code"] == 200
    assert other_records[0]["response_json"] == body
    replayed_other = case.post_match(opp, {"requirement_rev": 2}, key=other_key)
    assert replayed_other.status_code == 200, replayed_other.text
    assert replayed_other.json() == body
    assert len(case.audit_rows(action="match.created")) == 1
    assert len([row for row in case.idempotency_rows() if row["operation"] == "match.create"]) == 2


def test_e04_capacity_distribution_conditional_items_and_catalog_fail_closed(
    case: Scenario,
) -> None:
    fields_79 = complete_fields(site_readers=[79, 80, 81], readers_total=240)
    opp_a = case.opportunity(fields=fields_79)
    response_a = case.post_match(opp_a, {"requirement_rev": 1})
    assert response_a.status_code == 201, response_a.text
    body_a = response_a.json()
    assert body_a["capacity_result"] == {
        "sites": 3,
        "readers_per_controller": 20,
        "site_readers": [79, 80, 81],
        "controllers_by_site": [4, 4, 5],
        "controllers_total": 13,
    }
    assert body_a["dependency_path"] == [["READER", "CTRL", "PLATFORM"]]
    assert body_a["unknowns"] == []
    assert body_a["items"] == [
        {"sku": "READER", "name": "门禁读头", "qty": 240, "unit": "个"},
        {"sku": "CTRL", "name": "控制器", "qty": 13, "unit": "台"},
        {"sku": "PLATFORM", "name": "统一管理平台", "qty": 1, "unit": "套"},
        {"sku": "INSTALL", "name": "安装调试", "qty": 1, "unit": "项"},
    ]

    optional_off = complete_fields(needs_platform=False, needs_install=False)
    opp_b = case.opportunity(fields=optional_off)
    response_b = case.post_match(opp_b, {"requirement_rev": 1})
    assert response_b.status_code == 201, response_b.text
    body_b = response_b.json()
    assert body_b["capacity_result"] == {
        "sites": 3,
        "readers_per_controller": 20,
        "site_readers": [80, 80, 80],
        "controllers_by_site": [4, 4, 4],
        "controllers_total": 12,
    }
    assert body_b["dependency_path"] == [["READER", "CTRL", "PLATFORM"]]
    assert [item["sku"] for item in body_b["items"]] == ["READER", "CTRL"]
    assert body_b["unknowns"] == []

    with case.db.begin() as conn:
        conn.execute(
            t.products.insert().values(
                tenant_id=case.tenant,
                sku="EXTRA-SKU",
                name="未知产品",
                unit="个",
                capacity_per_controller=None,
                active=True,
            )
        )
    fields_single = complete_fields(
        site_readers=[20],
        readers_total=20,
        needs_platform=True,
        needs_install=False,
    )
    opp_c = case.opportunity(fields=fields_single)
    response_c = case.post_match(opp_c, {"requirement_rev": 1})
    assert response_c.status_code == 201, response_c.text
    body_c = response_c.json()
    assert body_c["capacity_result"] == {
        "sites": 1,
        "readers_per_controller": 20,
        "site_readers": [20],
        "controllers_by_site": [1],
        "controllers_total": 1,
    }
    assert [item["sku"] for item in body_c["items"]] == [
        "READER",
        "CTRL",
        "PLATFORM",
    ]
    assert "EXTRA-SKU" not in response_c.text

    with case.db.begin() as conn:
        conn.execute(
            t.products.update()
            .where(
                t.products.c.tenant_id == case.tenant,
                t.products.c.sku == "CTRL",
            )
            .values(active=False)
        )
    opp_d = case.opportunity(fields=fields_single)
    failed_key = uid()
    failed = case.post_match(opp_d, {"requirement_rev": 1}, key=failed_key)
    error = assert_error(failed, 503, code="service_unavailable")
    assert error["retryable"] is True
    assert case.tenant_count(t.product_matches, opportunity_id=opp_d) == 0
    assert case.audits_for("match.created", opp_d) == []
    assert [
        row for row in case.idempotency_rows(key=failed_key) if row["operation"] == "match.create"
    ] == []
    assert len(case.audit_rows(action="match.created")) == 3


def test_e05_proposal_k1_whitelist_lines_audit_and_idempotency(case: Scenario) -> None:
    opp = case.opportunity()
    match_response = case.post_match(opp, {"requirement_rev": 1})
    assert match_response.status_code == 201, match_response.text
    match_id = str(match_response.json()["id"])
    other_opp = case.opportunity()
    other_match = case.post_match(other_opp, {"requirement_rev": 1})
    assert other_match.status_code == 201, other_match.text
    other_match_id = str(other_match.json()["id"])

    payload: dict[str, object] = {"match_id": match_id, "requirement_rev": 1}
    assert_error(
        case.client.post(
            f"{BASE}/{opp}/proposals",
            headers={"Idempotency-Key": uid()},
            json=payload,
        ),
        401,
        code="unauthorized",
    )
    for actor in (case.technician, case.accountant, case.manager, case.disabled):
        assert_error(
            case.post_proposal(opp, payload, actor=actor, key=uid()),
            403,
            code="forbidden",
        )
    for actor in (case.colleague, case.outsider):
        assert_error(
            case.post_proposal(opp, payload, actor=actor, key=uid()),
            404,
            code="not_found",
        )
    assert_error(
        case.post_proposal(opp, payload, actor=case.owner, with_key=False),
        422,
        code="invalid_request",
        fields=["idempotency-key"],
    )
    assert_error(
        case.post_proposal(
            opp,
            {"match_id": match_id, "requirement_rev": 1, "unit_price": "1.00"},
            key=uid(),
        ),
        422,
        code="invalid_request",
        fields=["request"],
    )
    assert_error(
        case.post_proposal(
            opp, {"match_id": f"M-missing-{uid()}", "requirement_rev": 1}, key=uid()
        ),
        404,
        code="not_found",
    )
    assert_error(
        case.post_proposal(opp, {"match_id": other_match_id, "requirement_rev": 1}, key=uid()),
        404,
        code="not_found",
    )
    assert case.tenant_count(t.proposals, opportunity_id=opp) == 0
    assert case.audits_for("proposal.created", opp) == []
    assert [row for row in case.idempotency_rows() if row["operation"] == "proposal.create"] == []

    key = uid()
    first = case.post_proposal(opp, payload, key=key)
    assert first.status_code == 201, first.text
    body: dict[str, Any] = first.json()
    proposal_id = str(body["proposal_id"])
    assert re.fullmatch(r"P-[0-9a-f]{32}", proposal_id)
    assert body["opportunity_id"] == opp
    assert body["revision"] == 1
    assert body["match_id"] == match_id
    assert body["requirement_rev"] == 1
    assert body["release_id"] == "K1"
    assert body["created_by"] == case.owner
    assert body["created_at"].endswith("Z")
    assert body["lines"] == [
        {
            "line_no": 1,
            "sku": "READER",
            "name": "门禁读头",
            "qty": 240,
            "unit": "个",
            "basis": "sum(site_readers)",
            "source_refs": [{"document_id": "D1@2", "page": 4, "paragraph": 2}],
        },
        {
            "line_no": 2,
            "sku": "CTRL",
            "name": "控制器",
            "qty": 12,
            "unit": "台",
            "basis": "sum(ceil(site_readers/20))",
            "source_refs": [{"document_id": "D1@2", "page": 4, "paragraph": 2}],
        },
        {
            "line_no": 3,
            "sku": "PLATFORM",
            "name": "统一管理平台",
            "qty": 1,
            "unit": "套",
            "basis": "needs_platform",
            "source_refs": [{"document_id": "D2@1", "page": 2, "paragraph": 3}],
        },
        {
            "line_no": 4,
            "sku": "INSTALL",
            "name": "安装调试",
            "qty": 1,
            "unit": "项",
            "basis": "needs_install",
            "source_refs": [{"document_id": "D2@1", "page": 2, "paragraph": 3}],
        },
    ]
    _assert_k1_citations(body["citations"])
    assert "D1@1" not in first.text

    rows = case.fetch(t.proposals, tenant_id=case.tenant, id=proposal_id)
    assert len(rows) == 1
    row = rows[0]
    assert row["opportunity_id"] == opp
    assert row["rev"] == 1
    assert row["match_id"] == match_id
    assert row["requirement_rev"] == 1
    assert row["release_id"] == "K1"
    assert row["lines"] == body["lines"]
    assert row["citations"] == body["citations"]
    assert row["created_by"] == case.owner

    audits = case.audit_rows(action="proposal.created", resource_id=proposal_id)
    assert len(audits) == 1
    assert audits[0]["actor_id"] == case.owner
    assert audits[0]["trace_id"] == first.headers["X-Trace-ID"]
    assert audits[0]["details"] == {
        "opportunity_id": opp,
        "requirement_rev": 1,
        "match_id": match_id,
        "release_id": "K1",
        "rev": 1,
    }

    records = case.idempotency_rows(key=key)
    assert len(records) == 1
    assert records[0]["tenant_id"] == case.tenant
    assert records[0]["actor_id"] == case.owner
    assert records[0]["operation"] == "proposal.create"
    assert records[0]["route"] == "/v1/opportunities/{opportunity_id}/proposals"
    assert records[0]["resource_id"] == opp
    assert records[0]["status_code"] == 201
    assert records[0]["response_json"]["proposal_id"] == proposal_id

    replay = case.post_proposal(opp, payload, key=key)
    assert replay.status_code == 201, replay.text
    assert replay.json() == body
    assert replay.headers["X-Trace-ID"] != first.headers["X-Trace-ID"]
    assert case.tenant_count(t.proposals, opportunity_id=opp) == 1
    assert len(case.audit_rows(action="proposal.created")) == 1

    conflict = case.post_proposal(opp, {"match_id": match_id, "requirement_rev": 2}, key=key)
    assert_error(conflict, 409, code="idempotency_conflict")
    assert case.tenant_count(t.proposals, opportunity_id=opp) == 1
    assert len(case.audit_rows(action="proposal.created")) == 1

    other_key = uid()
    reused = case.post_proposal(opp, payload, key=other_key)
    assert reused.status_code == 200, reused.text
    assert reused.json() == body
    assert case.tenant_count(t.proposals, opportunity_id=opp) == 1
    assert len(case.audit_rows(action="proposal.created")) == 1
    other_records = case.idempotency_rows(key=other_key)
    assert len(other_records) == 1
    assert other_records[0]["status_code"] == 200
    assert other_records[0]["response_json"] == body
    replayed_other = case.post_proposal(opp, payload, key=other_key)
    assert replayed_other.status_code == 200, replayed_other.text
    assert replayed_other.json() == body
    assert len(case.audit_rows(action="proposal.created")) == 1


def test_e05_conditional_lines_and_version_gates(case: Scenario) -> None:
    fields_79 = complete_fields(
        site_readers=[79, 80, 81],
        readers_total=240,
        needs_platform=False,
        needs_install=True,
    )
    opp_a = case.opportunity(fields=fields_79)
    match_a = case.post_match(opp_a, {"requirement_rev": 1})
    assert match_a.status_code == 201, match_a.text
    match_a_id = str(match_a.json()["id"])
    proposal_a = case.post_proposal(opp_a, {"match_id": match_a_id, "requirement_rev": 1})
    assert proposal_a.status_code == 201, proposal_a.text
    body_a = proposal_a.json()
    assert [(line["line_no"], line["sku"], line["qty"]) for line in body_a["lines"]] == [
        (1, "READER", 240),
        (2, "CTRL", 13),
        (3, "INSTALL", 1),
    ]
    assert [line["basis"] for line in body_a["lines"]] == [
        "sum(site_readers)",
        "sum(ceil(site_readers/20))",
        "needs_install",
    ]
    assert body_a["lines"][2]["source_refs"] == [{"document_id": "D2@1", "page": 2, "paragraph": 3}]
    _assert_k1_citations(body_a["citations"])
    assert "PLATFORM" not in [line["sku"] for line in body_a["lines"]]

    fields_20 = complete_fields(
        site_readers=[20],
        readers_total=20,
        needs_platform=False,
        needs_install=False,
    )
    opp_b = case.opportunity(fields=fields_20)
    match_b = case.post_match(opp_b, {"requirement_rev": 1})
    assert match_b.status_code == 201, match_b.text
    match_b_id = str(match_b.json()["id"])
    proposal_b = case.post_proposal(opp_b, {"match_id": match_b_id, "requirement_rev": 1})
    assert proposal_b.status_code == 201, proposal_b.text
    body_b = proposal_b.json()
    assert [(line["line_no"], line["sku"], line["qty"]) for line in body_b["lines"]] == [
        (1, "READER", 20),
        (2, "CTRL", 1),
    ]
    _assert_k1_citations(body_b["citations"])

    empty_opp = str(case.post_opportunity().json()["id"])
    assert_error(
        case.post_proposal(empty_opp, {"match_id": f"M-{uid()}", "requirement_rev": 1}, key=uid()),
        409,
        code="requirement_not_confirmed",
    )

    before_proposals = case.tenant_count(t.proposals)
    before_audits = len(case.audit_rows(action="proposal.created"))
    newer = case.confirm_requirement(
        opp_a, complete_fields(discount_requested="0.10"), if_match='"1"'
    )
    assert newer.status_code == 200, newer.text
    assert newer.json()["status"] == "CONFIRMED"
    assert newer.json()["revision"] == 2
    assert_error(
        case.post_proposal(opp_a, {"match_id": match_a_id, "requirement_rev": 1}, key=uid()),
        412,
        code="version_mismatch",
    )
    assert_error(
        case.post_proposal(opp_a, {"match_id": match_a_id, "requirement_rev": 2}, key=uid()),
        412,
        code="version_mismatch",
    )
    assert case.tenant_count(t.proposals) == before_proposals
    assert len(case.audit_rows(action="proposal.created")) == before_audits


def test_e06_c01_eight_percent_quote_persists_all_fields_hash_and_summary(
    case: Scenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    opp, match_id = case.chain()
    key = uid()
    payload = quote_payload(match_id, discount="0.08")
    created = case.post_quote(opp, payload, key=key)
    assert created.status_code == 201, created.text
    assert created.headers["ETag"] == '"1"'
    body: dict[str, Any] = created.json()
    quote_id = str(body["quote_id"])
    assert re.fullmatch(r"[A-Za-z0-9_-]{1,128}", quote_id)
    assert body["opportunity_id"] == opp
    assert body["revision"] == 1
    assert body["base_revision"] is None
    assert body["status"] == "DRAFT"
    assert body["requirement_rev"] == 1
    assert body["proposal_rev"] == 1
    assert body["match_id"] == match_id
    assert body["price_version"] == "PL-01"
    assert body["release_id"] == "K1"
    assert body["approval_policy_version"] == "P2-AP-1"
    assert body["template_version"] == "P2-TPL-1"
    assert body["currency"] == "CNY"
    assert body["budget_incl_tax"] == "360000.00"
    assert body["discount_rate"] == "0.080000"
    assert body["tax_rate"] == "0.130000"
    assert body["rounding"] == "ROUND_HALF_UP"
    assert body["quantum"] == "0.010000"
    assert body["subtotal_excl_tax"] == "340000.00"
    assert body["net_total"] == "312800.00"
    assert body["tax_total"] == "40664.00"
    assert body["gross_total"] == "353464.00"
    assert body["over_budget_by"] == "0.00"
    assert body["can_submit"] is True
    assert body["blockers"] == []
    assert body["required_roles"] == ["technical", "finance"]
    assert body["content_hash"] == VECTOR_1
    assert body["valid_until"].endswith("Z")
    assert body["valid_until"] > body["created_at"]
    assert body["created_at"].endswith("Z")
    assert body["updated_at"].endswith("Z")
    assert body["change_reason"] is None
    assert body["submitted_by"] is None
    assert body["submitted_at"] is None
    assert body["superseded_by_rev"] is None
    assert body["row_version"] == 1
    assert body["created_by"] == case.owner
    assert body["review_progress"] is None
    assert body["lines"] == [
        {
            "line_no": 1,
            "sku": "READER",
            "name": "门禁读头",
            "qty": 240,
            "unit_price_excl_tax": "800.00",
            "line_subtotal_excl_tax": "192000.00",
            "net": "176640.00",
            "tax": "22963.20",
            "gross": "199603.20",
        },
        {
            "line_no": 2,
            "sku": "CTRL",
            "name": "控制器",
            "qty": 12,
            "unit_price_excl_tax": "4600.00",
            "line_subtotal_excl_tax": "55200.00",
            "net": "50784.00",
            "tax": "6601.92",
            "gross": "57385.92",
        },
        {
            "line_no": 3,
            "sku": "PLATFORM",
            "name": "统一管理平台",
            "qty": 1,
            "unit_price_excl_tax": "68000.00",
            "line_subtotal_excl_tax": "68000.00",
            "net": "62560.00",
            "tax": "8132.80",
            "gross": "70692.80",
        },
        {
            "line_no": 4,
            "sku": "INSTALL",
            "name": "安装调试",
            "qty": 1,
            "unit_price_excl_tax": "24800.00",
            "line_subtotal_excl_tax": "24800.00",
            "net": "22816.00",
            "tax": "2966.08",
            "gross": "25782.08",
        },
    ]
    for line in body["lines"]:
        fixture = C01_LINES[line["sku"]]
        assert line["qty"] == fixture["qty"]
        assert line["net"] == fixture["net"]
        assert line["tax"] == fixture["tax"]
        assert line["gross"] == fixture["gross"]
    _assert_k1_citations(body["citations"])
    assert "D1@1" not in created.text

    quote_rows = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id)
    assert len(quote_rows) == 1
    row = quote_rows[0]
    assert row["rev"] == 1
    assert row["base_rev"] is None
    assert row["status"] == "DRAFT"
    assert row["opportunity_id"] == opp
    assert row["requirement_rev"] == 1
    assert row["proposal_rev"] == 1
    assert row["match_id"] == match_id
    assert row["price_book_id"] == "PL-01"
    assert row["release_id"] == "K1"
    assert row["approval_policy_version"] == "P2-AP-1"
    assert row["template_version"] == "P2-TPL-1"
    assert row["currency"] == "CNY"
    assert row["budget_incl_tax"] == Decimal("360000.00")
    assert row["discount_rate"] == Decimal("0.080000")
    assert row["tax_rate"] == Decimal("0.130000")
    assert row["rounding"] == "ROUND_HALF_UP"
    assert row["quantum"] == Decimal("0.010000")
    assert row["subtotal_excl_tax"] == Decimal("340000.00")
    assert row["net_total"] == Decimal("312800.00")
    assert row["tax_total"] == Decimal("40664.00")
    assert row["gross_total"] == Decimal("353464.00")
    assert row["over_budget_by"] == Decimal("0.00")
    assert row["can_submit"] is True
    assert row["blockers"] == []
    assert row["required_roles"] == ["technical", "finance"]
    assert row["content_hash"] == VECTOR_1
    assert row["change_reason"] is None
    assert row["submitted_by"] is None
    assert row["submitted_at"] is None
    assert row["superseded_by_rev"] is None
    assert row["row_version"] == 1
    assert row["created_by"] == case.owner
    assert row["valid_until"] > row["created_at"]
    assert row["valid_until"] - row["created_at"] == timedelta(days=QUOTE_VALID_DAYS)

    line_rows = sorted(
        case.fetch(t.quote_lines, tenant_id=case.tenant, quote_id=quote_id),
        key=lambda item: item["line_no"],
    )
    assert len(line_rows) == 4
    for line_row, expected_line in zip(line_rows, body["lines"], strict=True):
        assert line_row["quote_rev"] == 1
        assert line_row["line_no"] == expected_line["line_no"]
        assert line_row["sku"] == expected_line["sku"]
        assert line_row["name"] == expected_line["name"]
        assert line_row["qty"] == expected_line["qty"]
        for field_name in (
            "unit_price_excl_tax",
            "line_subtotal_excl_tax",
            "net",
            "tax",
            "gross",
        ):
            assert line_row[field_name] == Decimal(expected_line[field_name])

    audits = case.audit_rows(action="quote.created", resource_id=quote_id)
    assert len(audits) == 1
    assert audits[0]["actor_id"] == case.owner
    assert audits[0]["trace_id"] == created.headers["X-Trace-ID"]
    assert audits[0]["details"] == {
        "opportunity_id": opp,
        "revision": 1,
        "content_hash": VECTOR_1,
        "discount_rate": "0.080000",
        "gross_total": "353464.00",
        "required_roles": ["technical", "finance"],
        "can_submit": True,
    }

    records = case.idempotency_rows(key=key)
    assert len(records) == 1
    assert records[0]["tenant_id"] == case.tenant
    assert records[0]["actor_id"] == case.owner
    assert records[0]["operation"] == "quote.create"
    assert records[0]["route"] == "/v1/opportunities/{opportunity_id}/quotes"
    assert records[0]["resource_id"] == opp
    assert records[0]["status_code"] == 201
    assert records[0]["response_json"]["quote_id"] == quote_id

    owner_detail = case.client.get(f"{BASE}/{opp}", headers=case.headers(case.owner))
    assert owner_detail.status_code == 200, owner_detail.text
    detail_body: dict[str, Any] = owner_detail.json()
    assert detail_body["latest_quote_id"] == quote_id
    assert detail_body["latest_quote_rev"] == 1
    assert detail_body["quote_status"] == "DRAFT"
    assert detail_body["latest_quote_summary"] == {
        "quote_id": quote_id,
        "revision": 1,
        "status": "DRAFT",
        "gross_total": "353464.00",
        "discount_rate": "0.080000",
        "can_submit": True,
        "valid_until": body["valid_until"],
    }

    with case.db.begin() as conn:
        conn.execute(
            t.review_tasks.insert().values(
                tenant_id=case.tenant,
                id=f"RT-{uid()}",
                opportunity_id=opp,
                assignee_id=case.technician,
                status="PENDING",
            )
        )
    non_owner_detail = case.client.get(f"{BASE}/{opp}", headers=case.headers(case.technician))
    assert non_owner_detail.status_code == 200, non_owner_detail.text
    assert non_owner_detail.json()["latest_quote_summary"] is None
    assert non_owner_detail.json()["latest_quote_id"] == quote_id
    assert non_owner_detail.json()["latest_quote_rev"] == 1
    assert non_owner_detail.json()["quote_status"] == "DRAFT"

    read = case.client.get(f"/v1/quotes/{quote_id}", headers=case.headers(case.owner))
    assert read.status_code == 200, read.text
    assert read.headers["ETag"] == '"1"'
    assert read.json() == body
    explicit = case.client.get(
        f"/v1/quotes/{quote_id}?revision=1", headers=case.headers(case.owner)
    )
    assert explicit.status_code == 200, explicit.text
    assert explicit.headers["ETag"] == '"1"'
    assert explicit.json() == body
    assert_error(
        case.client.get(f"/v1/quotes/{quote_id}?revision=2", headers=case.headers(case.owner)),
        404,
        code="not_found",
    )
    assert_error(
        case.client.get(f"/v1/quotes/{quote_id}?revision=0", headers=case.headers(case.owner)),
        422,
        code="invalid_request",
        fields=["revision"],
    )

    def fake_citations() -> list[dict[str, Any]]:
        return [
            {
                "document_id": "D1@1",
                "release_id": "K1",
                "title": "旧版容量说明",
                "page": 3,
                "paragraph": 1,
                "quote": "旧版文本",
            }
        ]

    monkeypatch.setattr(reference_data, "k1_citations", fake_citations)
    after_constant_change = case.client.get(
        f"/v1/quotes/{quote_id}", headers=case.headers(case.owner)
    )
    assert after_constant_change.status_code == 200, after_constant_change.text
    assert after_constant_change.json() == body
    assert "D1@1" not in after_constant_change.text


def test_e06_quotes_create_permissions_missing_key_and_idempotency_conflict(
    case: Scenario,
) -> None:
    opp, match_id = case.chain()
    payload = quote_payload(match_id)

    unauth = case.client.post(
        f"{BASE}/{opp}/quotes",
        headers={"Idempotency-Key": uid()},
        json=payload,
    )
    assert_error(unauth, 401, code="unauthorized")
    assert unauth.headers["WWW-Authenticate"] == "Bearer"

    for actor in (case.technician, case.accountant, case.manager, case.disabled):
        assert_error(
            case.post_quote(opp, payload, actor=actor, key=uid()),
            403,
            code="forbidden",
        )
    for actor in (case.colleague, case.outsider):
        assert_error(
            case.post_quote(opp, payload, actor=actor, key=uid()),
            404,
            code="not_found",
        )
    assert_error(
        case.post_quote(opp, payload, actor=case.owner, with_key=False),
        422,
        code="invalid_request",
        fields=["idempotency-key"],
    )
    assert case.tenant_count(t.quotes, opportunity_id=opp) == 0
    assert case.tenant_count(t.quote_lines) == 0
    assert case.audits_for("quote.created", opp) == []
    assert [row for row in case.idempotency_rows() if row["operation"] == "quote.create"] == []

    key = uid()
    created = case.post_quote(opp, payload, key=key)
    assert created.status_code == 201, created.text
    created_body: dict[str, Any] = created.json()
    quote_id = str(created_body["quote_id"])
    assert case.tenant_count(t.quotes, opportunity_id=opp) == 1
    assert case.tenant_count(t.quote_lines, quote_id=quote_id) == 4
    assert len(case.audits_for("quote.created", opp)) == 1
    assert (
        len([row for row in case.idempotency_rows(key=key) if row["operation"] == "quote.create"])
        == 1
    )

    quote_count_before = case.tenant_count(t.quotes)
    line_count_before = case.tenant_count(t.quote_lines)
    audit_count_before = case.tenant_count(t.audit_events)
    idempotency_count_before = case.tenant_count(t.idempotency_records)

    conflict = case.post_quote(opp, quote_payload(match_id, discount="0.10"), key=key)
    assert_error(conflict, 409, code="idempotency_conflict")
    assert case.tenant_count(t.quotes) == quote_count_before
    assert case.tenant_count(t.quote_lines) == line_count_before
    assert case.tenant_count(t.audit_events) == audit_count_before
    assert case.tenant_count(t.idempotency_records) == idempotency_count_before
    assert case.tenant_count(t.quotes, opportunity_id=opp) == 1
    assert case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id)[0]["rev"] == 1
    assert len(case.audits_for("quote.created", opp)) == 1

    replay = case.post_quote(opp, payload, key=key)
    assert replay.status_code == 201, replay.text
    assert replay.json() == created_body
    assert case.tenant_count(t.quotes) == quote_count_before
    assert case.tenant_count(t.quote_lines) == line_count_before
    assert case.tenant_count(t.audit_events) == audit_count_before
    assert case.tenant_count(t.idempotency_records) == idempotency_count_before


def test_e06_c02_five_percent_over_budget_draft_and_blockers(case: Scenario) -> None:
    opp, match_id = case.chain()
    response = case.post_quote(opp, quote_payload(match_id, discount="0.05"))
    assert response.status_code == 201, response.text
    assert response.headers["ETag"] == '"1"'
    body: dict[str, Any] = response.json()
    quote_id = str(body["quote_id"])
    assert body["status"] == "DRAFT"
    assert body["discount_rate"] == "0.050000"
    assert body["net_total"] == "323000.00"
    assert body["tax_total"] == "41990.00"
    assert body["gross_total"] == "364990.00"
    assert body["over_budget_by"] == "4990.00"
    assert body["can_submit"] is False
    assert body["blockers"] == [
        {
            "code": "over_budget",
            "message": "超出预算 4990.00 元，禁止送审。",
            "over_budget_by": "4990.00",
        }
    ]
    assert body["required_roles"] == ["technical"]
    assert body["content_hash"] == VECTOR_3
    assert body["lines"] == [
        {
            "line_no": 1,
            "sku": "READER",
            "name": "门禁读头",
            "qty": 240,
            "unit_price_excl_tax": "800.00",
            "line_subtotal_excl_tax": "192000.00",
            "net": "182400.00",
            "tax": "23712.00",
            "gross": "206112.00",
        },
        {
            "line_no": 2,
            "sku": "CTRL",
            "name": "控制器",
            "qty": 12,
            "unit_price_excl_tax": "4600.00",
            "line_subtotal_excl_tax": "55200.00",
            "net": "52440.00",
            "tax": "6817.20",
            "gross": "59257.20",
        },
        {
            "line_no": 3,
            "sku": "PLATFORM",
            "name": "统一管理平台",
            "qty": 1,
            "unit_price_excl_tax": "68000.00",
            "line_subtotal_excl_tax": "68000.00",
            "net": "64600.00",
            "tax": "8398.00",
            "gross": "72998.00",
        },
        {
            "line_no": 4,
            "sku": "INSTALL",
            "name": "安装调试",
            "qty": 1,
            "unit_price_excl_tax": "24800.00",
            "line_subtotal_excl_tax": "24800.00",
            "net": "23560.00",
            "tax": "3062.80",
            "gross": "26622.80",
        },
    ]
    assert body["valid_until"] > body["created_at"]

    row = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id)[0]
    assert row["can_submit"] is False
    assert row["over_budget_by"] == Decimal("4990.00")
    assert row["blockers"] == body["blockers"]
    assert row["required_roles"] == ["technical"]
    assert row["content_hash"] == VECTOR_3
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0

    audits = case.audit_rows(action="quote.created", resource_id=quote_id)
    assert len(audits) == 1
    assert audits[0]["details"] == {
        "opportunity_id": opp,
        "revision": 1,
        "content_hash": VECTOR_3,
        "discount_rate": "0.050000",
        "gross_total": "364990.00",
        "required_roles": ["technical"],
        "can_submit": False,
    }
    owner_detail = case.client.get(f"{BASE}/{opp}", headers=case.headers(case.owner))
    assert owner_detail.status_code == 200
    summary = owner_detail.json()["latest_quote_summary"]
    assert summary["gross_total"] == "364990.00"
    assert summary["can_submit"] is False
    assert summary["discount_rate"] == "0.050000"


def test_e06_c06_ten_percent_and_budget_400k_boundaries(case: Scenario) -> None:
    opp_ten, match_ten = case.chain()
    response_ten = case.post_quote(opp_ten, quote_payload(match_ten, discount="0.10"))
    assert response_ten.status_code == 201, response_ten.text
    ten: dict[str, Any] = response_ten.json()
    assert ten["discount_rate"] == "0.100000"
    assert ten["net_total"] == "306000.00"
    assert ten["tax_total"] == "39780.00"
    assert ten["gross_total"] == "345780.00"
    assert ten["over_budget_by"] == "0.00"
    assert ten["can_submit"] is True
    assert ten["blockers"] == []
    assert ten["required_roles"] == ["technical", "finance"]
    assert ten["content_hash"] == VECTOR_2
    assert ten["lines"] == [
        {
            "line_no": 1,
            "sku": "READER",
            "name": "门禁读头",
            "qty": 240,
            "unit_price_excl_tax": "800.00",
            "line_subtotal_excl_tax": "192000.00",
            "net": "172800.00",
            "tax": "22464.00",
            "gross": "195264.00",
        },
        {
            "line_no": 2,
            "sku": "CTRL",
            "name": "控制器",
            "qty": 12,
            "unit_price_excl_tax": "4600.00",
            "line_subtotal_excl_tax": "55200.00",
            "net": "49680.00",
            "tax": "6458.40",
            "gross": "56138.40",
        },
        {
            "line_no": 3,
            "sku": "PLATFORM",
            "name": "统一管理平台",
            "qty": 1,
            "unit_price_excl_tax": "68000.00",
            "line_subtotal_excl_tax": "68000.00",
            "net": "61200.00",
            "tax": "7956.00",
            "gross": "69156.00",
        },
        {
            "line_no": 4,
            "sku": "INSTALL",
            "name": "安装调试",
            "qty": 1,
            "unit_price_excl_tax": "24800.00",
            "line_subtotal_excl_tax": "24800.00",
            "net": "22320.00",
            "tax": "2901.60",
            "gross": "25221.60",
        },
    ]

    opp_five, match_five = case.chain(budget="400000.00")
    response_five = case.post_quote(opp_five, quote_payload(match_five, discount="0.05"))
    assert response_five.status_code == 201, response_five.text
    five: dict[str, Any] = response_five.json()
    assert five["gross_total"] == "364990.00"
    assert five["over_budget_by"] == "0.00"
    assert five["can_submit"] is True
    assert five["blockers"] == []
    assert five["required_roles"] == ["technical"]
    assert five["content_hash"] != VECTOR_3
    assert len(five["content_hash"]) == 64

    opp_five_01, match_five_01 = case.chain(budget="400000.00")
    response_five_01 = case.post_quote(opp_five_01, quote_payload(match_five_01, discount="0.0501"))
    assert response_five_01.status_code == 201, response_five_01.text
    five_01: dict[str, Any] = response_five_01.json()
    assert five_01["discount_rate"] == "0.050100"
    assert five_01["required_roles"] == ["technical", "finance"]
    assert five_01["can_submit"] is True
    assert five_01["over_budget_by"] == "0.00"

    opp_zero, match_zero = case.chain(budget="400000.00")
    response_zero = case.post_quote(opp_zero, quote_payload(match_zero, discount="0"))
    assert response_zero.status_code == 201, response_zero.text
    zero: dict[str, Any] = response_zero.json()
    assert zero["discount_rate"] == "0.000000"
    assert zero["gross_total"] == "384200.00"
    assert zero["over_budget_by"] == "0.00"
    assert zero["can_submit"] is True
    assert zero["blockers"] == []
    assert zero["required_roles"] == ["technical"]


def test_e06_r2_discount_out_of_range_is_rejected_and_key_is_reusable(
    case: Scenario,
) -> None:
    opp, match_id = case.chain()
    key = uid()
    rejected = case.post_quote(opp, quote_payload(match_id, discount="0.1001"), key=key)
    body = assert_error(rejected, 422, code="discount_out_of_range", fields=["discount_requested"])
    assert body["retryable"] is False
    assert "0.1001" not in rejected.text
    assert case.tenant_count(t.quotes, opportunity_id=opp) == 0
    assert case.tenant_count(t.quote_lines) == 0
    assert case.audits_for("quote.created", opp) == []
    assert [
        row for row in case.idempotency_rows(key=key) if row["operation"] == "quote.create"
    ] == []

    retried = case.post_quote(opp, quote_payload(match_id, discount="0.10"), key=key)
    assert retried.status_code == 201, retried.text
    retried_body: dict[str, Any] = retried.json()
    assert retried_body["content_hash"] == VECTOR_2
    assert retried_body["gross_total"] == "345780.00"
    assert case.tenant_count(t.quotes, opportunity_id=opp) == 1
    assert case.tenant_count(t.quote_lines) == 4
    assert len(case.audits_for("quote.created", opp)) == 1
    assert (
        len([row for row in case.idempotency_rows(key=key) if row["operation"] == "quote.create"])
        == 1
    )

    opp2, match_id2 = case.chain()
    for extra_key, extra_value, expected_fields in (
        ("unit_price", "1.00", ["request"]),
        ("tax_rate", "0.130000", ["request"]),
        ("lines", [], ["request"]),
        ("content_hash", "0" * 64, ["content_hash"]),
    ):
        payload = quote_payload(match_id2, discount="0.08")
        payload[extra_key] = extra_value
        response = case.post_quote(opp2, payload, key=uid())
        assert_error(response, 422, code="invalid_request", fields=expected_fields)
        if expected_fields == ["request"]:
            assert extra_key not in response.text
    for bad_discount in ("0.1234567", "-0.01", "abc", ""):
        response = case.post_quote(opp2, quote_payload(match_id2, discount=bad_discount), key=uid())
        assert_error(
            response,
            422,
            code="invalid_request",
            fields=["discount_requested"],
        )
    missing_discount: dict[str, object] = {
        "proposal_rev": 1,
        "match_id": match_id2,
    }
    assert_error(
        case.post_quote(opp2, missing_discount, key=uid()),
        422,
        code="invalid_request",
        fields=["discount_requested"],
    )
    assert_error(
        case.post_quote(
            opp2,
            {"proposal_rev": 0, "match_id": match_id2, "discount_requested": "0.08"},
            key=uid(),
        ),
        422,
        code="invalid_request",
        fields=["proposal_rev"],
    )
    assert case.tenant_count(t.quotes, opportunity_id=opp2) == 0
    assert case.tenant_count(t.quote_lines) == 4
    assert case.audits_for("quote.created", opp2) == []
    assert [
        row
        for row in case.idempotency_rows()
        if row["operation"] == "quote.create" and row["resource_id"] == opp2
    ] == []


def test_e06_quote_preconditions_missing_objects_and_versions(case: Scenario) -> None:
    no_requirement = str(case.post_opportunity().json()["id"])
    assert_error(
        case.post_quote(no_requirement, quote_payload(f"M-{uid()}"), key=uid()),
        409,
        code="requirement_not_confirmed",
    )
    draft = case.confirm_requirement(no_requirement, complete_fields(site_readers=None))
    assert draft.status_code == 200, draft.text
    assert draft.json()["status"] == "DRAFT"
    assert_error(
        case.post_quote(no_requirement, quote_payload(f"M-{uid()}"), key=uid()),
        409,
        code="requirement_not_confirmed",
    )
    assert case.tenant_count(t.quotes) == 0
    assert case.tenant_count(t.quote_lines) == 0
    assert case.audit_rows(action="quote.created") == []

    confirmed_no_match = case.opportunity()
    assert_error(
        case.post_quote(confirmed_no_match, quote_payload(f"M-{uid()}"), key=uid()),
        404,
        code="not_found",
    )

    confirmed_match_no_proposal = case.opportunity()
    match_only = case.post_match(confirmed_match_no_proposal, {"requirement_rev": 1})
    assert match_only.status_code == 201, match_only.text
    match_only_id = str(match_only.json()["id"])
    assert_error(
        case.post_quote(confirmed_match_no_proposal, quote_payload(match_only_id), key=uid()),
        404,
        code="not_found",
    )

    opp, match_id = case.chain()
    assert_error(
        case.post_quote(opp, quote_payload(match_id, proposal_rev=2), key=uid()),
        412,
        code="version_mismatch",
    )
    assert_error(
        case.post_quote(opp, quote_payload(match_only_id), key=uid()),
        404,
        code="not_found",
    )
    assert_error(
        case.post_quote(opp, quote_payload(f"M-{uid()}"), key=uid()),
        404,
        code="not_found",
    )
    assert case.tenant_count(t.quotes) == 0
    assert case.tenant_count(t.quote_lines) == 0
    assert case.audit_rows(action="quote.created") == []
    assert [row for row in case.idempotency_rows() if row["operation"] == "quote.create"] == []

    valid = case.post_quote(opp, quote_payload(match_id), key=uid())
    assert valid.status_code == 201, valid.text
    assert valid.json()["content_hash"] == VECTOR_1
    assert valid.json()["gross_total"] == "353464.00"


def test_e06_quote_exists_second_key_and_concurrent_first_creation(
    case: Scenario,
) -> None:
    opp, match_id = case.chain()
    first_key = uid()
    first = case.post_quote(opp, quote_payload(match_id), key=first_key)
    assert first.status_code == 201, first.text
    first_body = first.json()
    quote_id = str(first_body["quote_id"])

    second_key = uid()
    duplicate = case.post_quote(opp, quote_payload(match_id), key=second_key)
    assert_error(duplicate, 409, code="quote_exists")
    assert case.tenant_count(t.quotes, opportunity_id=opp) == 1
    assert case.tenant_count(t.quote_lines, quote_id=quote_id) == 4
    assert len(case.audits_for("quote.created", opp)) == 1
    assert [
        row for row in case.idempotency_rows(key=second_key) if row["operation"] == "quote.create"
    ] == []

    third_key = uid()
    changed = case.post_quote(opp, quote_payload(match_id, discount="0.10"), key=third_key)
    assert_error(changed, 409, code="quote_exists")
    assert case.tenant_count(t.quotes, opportunity_id=opp) == 1
    assert case.tenant_count(t.quote_lines, quote_id=quote_id) == 4
    assert len(case.audits_for("quote.created", opp)) == 1

    replay = case.post_quote(opp, quote_payload(match_id), key=first_key)
    assert replay.status_code == 201, replay.text
    assert replay.json() == first_body
    assert case.tenant_count(t.quotes, opportunity_id=opp) == 1
    assert case.tenant_count(t.quote_lines, quote_id=quote_id) == 4
    assert len(case.audits_for("quote.created", opp)) == 1
    assert (
        len(
            [
                row
                for row in case.idempotency_rows()
                if row["operation"] == "quote.create" and row["resource_id"] == opp
            ]
        )
        == 1
    )

    opp2, match2 = case.chain()
    key_a = uid()
    key_b = uid()
    barrier = Barrier(2, timeout=10)

    def send(key: str) -> Response:
        barrier.wait()
        return case.post_quote(opp2, quote_payload(match2), key=key)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(send, key) for key in (key_a, key_b)]
        responses = [future.result(timeout=20) for future in futures]
    assert sorted(response.status_code for response in responses) == [201, 409]
    success = next(response for response in responses if response.status_code == 201)
    conflict = next(response for response in responses if response.status_code == 409)
    assert_error(conflict, 409, code="quote_exists")
    concurrent_id = str(success.json()["quote_id"])
    assert case.tenant_count(t.quotes, opportunity_id=opp2) == 1
    concurrent_rows = case.fetch(t.quotes, tenant_id=case.tenant, opportunity_id=opp2)
    assert len(concurrent_rows) == 1
    assert concurrent_rows[0]["rev"] == 1
    assert concurrent_rows[0]["id"] == concurrent_id
    assert case.tenant_count(t.quote_lines, quote_id=concurrent_id) == 4
    assert len(case.audit_rows(action="quote.created", resource_id=concurrent_id)) == 1
    concurrent_records = [
        row for row in case.idempotency_rows(operation="quote.create") if row["resource_id"] == opp2
    ]
    assert len(concurrent_records) == 1
    assert concurrent_records[0]["key"] in {key_a, key_b}
    assert concurrent_records[0]["status_code"] == 201


def test_e06_price_book_window_expired_and_recovery_r3(case: Scenario) -> None:
    opp, match_id = case.chain()
    key = uid()
    with case.db.begin() as conn:
        _set_price_window(conn, case.tenant, "expired")
    expired = case.post_quote(opp, quote_payload(match_id), key=key)
    assert_error(expired, 409, code="price_expired")
    assert case.tenant_count(t.quotes, opportunity_id=opp) == 0
    assert case.tenant_count(t.quote_lines) == 0
    assert case.audits_for("quote.created", opp) == []
    assert [
        row for row in case.idempotency_rows(key=key) if row["operation"] == "quote.create"
    ] == []

    with case.db.begin() as conn:
        _set_price_window(conn, case.tenant, "future")
    future = case.post_quote(opp, quote_payload(match_id), key=key)
    assert_error(future, 409, code="price_expired")
    assert case.tenant_count(t.quotes, opportunity_id=opp) == 0
    assert case.tenant_count(t.quote_lines) == 0
    assert case.audits_for("quote.created", opp) == []
    assert [
        row for row in case.idempotency_rows(key=key) if row["operation"] == "quote.create"
    ] == []

    with case.db.begin() as conn:
        _set_price_window(conn, case.tenant, "valid")
    recovered = case.post_quote(opp, quote_payload(match_id), key=key)
    assert recovered.status_code == 201, recovered.text
    body: dict[str, Any] = recovered.json()
    assert body["content_hash"] == VECTOR_1
    assert body["gross_total"] == "353464.00"
    assert body["valid_until"].endswith("Z")
    assert body["valid_until"] > body["created_at"]
    row = case.fetch(t.quotes, tenant_id=case.tenant, id=body["quote_id"])[0]
    assert row["valid_until"] > row["created_at"]
    assert row["valid_until"] - row["created_at"] == timedelta(days=QUOTE_VALID_DAYS)
    assert case.tenant_count(t.quote_lines) == 4
    assert len(case.audits_for("quote.created", opp)) == 1
    assert (
        len([row for row in case.idempotency_rows(key=key) if row["operation"] == "quote.create"])
        == 1
    )


def test_e06_audit_failure_rolls_back_quotes_lines_and_idempotency(
    case: Scenario,
) -> None:
    opp, match_id = case.chain()
    key = uid()
    with patch(
        "pilot.application.audit.record_audit",
        side_effect=SQLAlchemyError("private-audit-detail"),
    ):
        failed = case.post_quote(opp, quote_payload(match_id), key=key)
    body = assert_error(failed, 503, code="service_unavailable")
    assert body["retryable"] is True
    assert "private-audit-detail" not in failed.text
    assert case.tenant_count(t.quotes, opportunity_id=opp) == 0
    assert case.tenant_count(t.quote_lines) == 0
    assert case.audits_for("quote.created", opp) == []
    assert [
        row for row in case.idempotency_rows(key=key) if row["operation"] == "quote.create"
    ] == []

    retried = case.post_quote(opp, quote_payload(match_id), key=key)
    assert retried.status_code == 201, retried.text
    retried_body: dict[str, Any] = retried.json()
    assert retried_body["content_hash"] == VECTOR_1
    assert case.tenant_count(t.quotes, opportunity_id=opp) == 1
    assert case.tenant_count(t.quote_lines) == 4
    assert len(case.audits_for("quote.created", opp)) == 1
    assert (
        len([row for row in case.idempotency_rows(key=key) if row["operation"] == "quote.create"])
        == 1
    )


def test_e04_and_e05_audit_failure_rolls_back_rows_and_idempotency(
    case: Scenario,
) -> None:
    opp = case.opportunity()
    match_key = uid()
    with patch(
        "pilot.application.audit.record_audit",
        side_effect=SQLAlchemyError("private-audit-detail"),
    ):
        failed_match = case.post_match(opp, {"requirement_rev": 1}, key=match_key)
    error = assert_error(failed_match, 503, code="service_unavailable")
    assert error["retryable"] is True
    assert "private-audit-detail" not in failed_match.text
    assert case.tenant_count(t.product_matches, opportunity_id=opp) == 0
    assert case.audits_for("match.created", opp) == []
    assert [
        row for row in case.idempotency_rows(key=match_key) if row["operation"] == "match.create"
    ] == []

    retried_match = case.post_match(opp, {"requirement_rev": 1}, key=match_key)
    assert retried_match.status_code == 201, retried_match.text
    match_id = str(retried_match.json()["id"])
    assert case.tenant_count(t.product_matches, opportunity_id=opp) == 1
    assert len(case.audits_for("match.created", opp)) == 1
    assert (
        len(
            [
                row
                for row in case.idempotency_rows(key=match_key)
                if row["operation"] == "match.create"
            ]
        )
        == 1
    )

    proposal_key = uid()
    proposal_payload: dict[str, object] = {"match_id": match_id, "requirement_rev": 1}
    with patch(
        "pilot.application.audit.record_audit",
        side_effect=SQLAlchemyError("private-audit-detail"),
    ):
        failed_proposal = case.post_proposal(opp, proposal_payload, key=proposal_key)
    error = assert_error(failed_proposal, 503, code="service_unavailable")
    assert error["retryable"] is True
    assert "private-audit-detail" not in failed_proposal.text
    assert case.tenant_count(t.proposals, opportunity_id=opp) == 0
    assert case.audits_for("proposal.created", opp) == []
    assert [
        row
        for row in case.idempotency_rows(key=proposal_key)
        if row["operation"] == "proposal.create"
    ] == []

    retried_proposal = case.post_proposal(opp, proposal_payload, key=proposal_key)
    assert retried_proposal.status_code == 201, retried_proposal.text
    assert case.tenant_count(t.proposals, opportunity_id=opp) == 1
    assert len(case.audits_for("proposal.created", opp)) == 1
    assert (
        len(
            [
                row
                for row in case.idempotency_rows(key=proposal_key)
                if row["operation"] == "proposal.create"
            ]
        )
        == 1
    )


def test_get_quote_permissions_assigned_reviewers_and_cross_tenant(
    case: Scenario,
) -> None:
    opp, match_id = case.chain()
    created = case.post_quote(opp, quote_payload(match_id))
    assert created.status_code == 201, created.text
    created_body: dict[str, Any] = created.json()
    quote_id = str(created_body["quote_id"])
    quote_hash = str(created_body["content_hash"])

    owner_read = case.client.get(f"/v1/quotes/{quote_id}", headers=case.headers(case.owner))
    assert owner_read.status_code == 200, owner_read.text
    assert owner_read.headers["ETag"] == '"1"'
    assert owner_read.json() == created_body
    assert (
        case.client.get(
            f"/v1/quotes/{quote_id}?revision=1", headers=case.headers(case.owner)
        ).json()
        == created_body
    )
    assert_error(
        case.client.get(f"/v1/quotes/{quote_id}?revision=2", headers=case.headers(case.owner)),
        404,
        code="not_found",
    )
    assert_error(
        case.client.get(f"/v1/quotes/{quote_id}?revision=0", headers=case.headers(case.owner)),
        422,
        code="invalid_request",
        fields=["revision"],
    )
    assert_error(
        case.client.get(f"/v1/quotes/{quote_id}?revision=abc", headers=case.headers(case.owner)),
        422,
        code="invalid_request",
        fields=["revision"],
    )
    unauthorized = case.client.get(f"/v1/quotes/{quote_id}")
    assert_error(unauthorized, 401, code="unauthorized")
    assert unauthorized.headers["WWW-Authenticate"] == "Bearer"
    assert_error(
        case.client.get(f"/v1/quotes/{quote_id}", headers=case.headers(case.disabled)),
        403,
        code="forbidden",
    )
    for actor in (
        case.technician,
        case.accountant,
        case.technician_other,
        case.accountant_other,
        case.colleague,
        case.manager,
        case.outsider,
    ):
        assert_error(
            case.client.get(f"/v1/quotes/{quote_id}", headers=case.headers(actor)),
            404,
            code="not_found",
        )
    assert_error(
        case.client.get(f"/v1/quotes/{uid()}", headers=case.headers(case.owner)),
        404,
        code="not_found",
    )

    round_id = f"RR-{uid()}"
    with case.db.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO review_rounds (tenant_id, id, quote_id, quote_rev, round_no, "
                "subject_type, subject_id, subject_rev, content_hash, approval_policy_version, "
                "required_roles, status, submitted_by, deadline_at, row_version) VALUES "
                "(:tenant_id, :id, :quote_id, 1, 1, 'QUOTE', :quote_id, 1, :content_hash, "
                "'P2-AP-1', '[\"technical\",\"finance\"]'::jsonb, 'PENDING', :submitted_by, "
                "now() + interval '48 hours', 1)"
            ),
            {
                "tenant_id": case.tenant,
                "id": round_id,
                "quote_id": quote_id,
                "content_hash": quote_hash,
                "submitted_by": case.owner,
            },
        )
        for actor, role in ((case.technician, "technical"), (case.accountant, "finance")):
            conn.execute(
                text(
                    "INSERT INTO review_tasks (tenant_id, id, opportunity_id, assignee_id, "
                    "status, round_id, quote_id, quote_rev, required_role, content_hash, "
                    "deadline_at, row_version) VALUES (:tenant_id, :id, :opportunity_id, "
                    ":assignee_id, 'PENDING', :round_id, :quote_id, 1, :required_role, "
                    ":content_hash, now() + interval '48 hours', 1)"
                ),
                {
                    "tenant_id": case.tenant,
                    "id": f"RT-{uid()}",
                    "opportunity_id": opp,
                    "assignee_id": actor,
                    "round_id": round_id,
                    "quote_id": quote_id,
                    "required_role": role,
                    "content_hash": quote_hash,
                },
            )
    for actor in (case.technician, case.accountant):
        forbidden = case.client.get(f"/v1/quotes/{quote_id}", headers=case.headers(actor))
        assert_error(forbidden, 403, code="forbidden")
        assert quote_hash not in forbidden.text
        assert "353464" not in forbidden.text
        assert "gross_total" not in forbidden.text
    for actor in (
        case.technician_other,
        case.accountant_other,
        case.colleague,
        case.manager,
        case.outsider,
    ):
        assert_error(
            case.client.get(f"/v1/quotes/{quote_id}", headers=case.headers(actor)),
            404,
            code="not_found",
        )
    still_owner = case.client.get(f"/v1/quotes/{quote_id}", headers=case.headers(case.owner))
    assert still_owner.status_code == 200
    assert still_owner.headers["ETag"] == '"1"'
    assert still_owner.json() == created_body


def test_e06_optional_lines_keep_contiguous_line_no_and_hash(
    case: Scenario,
) -> None:
    fields = complete_fields(
        site_readers=[79, 80, 81],
        readers_total=240,
        budget_incl_tax="400000.00",
        needs_platform=False,
        needs_install=True,
    )
    opp, match_id = case.chain(budget="400000.00", fields=fields)
    response = case.post_quote(opp, quote_payload(match_id, discount="0"))
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    assert [line["line_no"] for line in body["lines"]] == [1, 2, 3]
    assert [line["sku"] for line in body["lines"]] == ["READER", "CTRL", "INSTALL"]
    assert body["lines"] == [
        {
            "line_no": 1,
            "sku": "READER",
            "name": "门禁读头",
            "qty": 240,
            "unit_price_excl_tax": "800.00",
            "line_subtotal_excl_tax": "192000.00",
            "net": "192000.00",
            "tax": "24960.00",
            "gross": "216960.00",
        },
        {
            "line_no": 2,
            "sku": "CTRL",
            "name": "控制器",
            "qty": 13,
            "unit_price_excl_tax": "4600.00",
            "line_subtotal_excl_tax": "59800.00",
            "net": "59800.00",
            "tax": "7774.00",
            "gross": "67574.00",
        },
        {
            "line_no": 3,
            "sku": "INSTALL",
            "name": "安装调试",
            "qty": 1,
            "unit_price_excl_tax": "24800.00",
            "line_subtotal_excl_tax": "24800.00",
            "net": "24800.00",
            "tax": "3224.00",
            "gross": "28024.00",
        },
    ]
    assert body["subtotal_excl_tax"] == "276600.00"
    assert body["net_total"] == "276600.00"
    assert body["tax_total"] == "35958.00"
    assert body["gross_total"] == "312558.00"
    assert body["discount_rate"] == "0.000000"
    assert body["over_budget_by"] == "0.00"
    assert body["can_submit"] is True
    assert body["required_roles"] == ["technical"]
    _assert_k1_citations(body["citations"])
    assert "D1@1" not in response.text

    expected_payload = content_hash.build_quote_hash_payload(
        requirement_rev=1,
        proposal_rev=1,
        price_version="PL-01",
        release_id="K1",
        approval_policy_version="P2-AP-1",
        template_version="P2-TPL-1",
        currency="CNY",
        budget_incl_tax="400000.00",
        discount_rate="0",
        tax_rate="0.130000",
        rounding="ROUND_HALF_UP",
        quantum="0.010000",
        required_roles=["technical"],
        lines=[
            {
                "sku": "READER",
                "qty": 240,
                "unit_price_excl_tax": "800.00",
                "net": "192000.00",
                "tax": "24960.00",
                "gross": "216960.00",
            },
            {
                "sku": "CTRL",
                "qty": 13,
                "unit_price_excl_tax": "4600.00",
                "net": "59800.00",
                "tax": "7774.00",
                "gross": "67574.00",
            },
            {
                "sku": "INSTALL",
                "qty": 1,
                "unit_price_excl_tax": "24800.00",
                "net": "24800.00",
                "tax": "3224.00",
                "gross": "28024.00",
            },
        ],
        subtotal_excl_tax="276600.00",
        net_total="276600.00",
        tax_total="35958.00",
        gross_total="312558.00",
        citations=[
            {"document_id": "D1@2", "release_id": "K1", "page": 4, "paragraph": 2},
            {"document_id": "D2@1", "release_id": "K1", "page": 2, "paragraph": 3},
        ],
    )
    expected_hash = content_hash.quote_content_hash(expected_payload)
    assert body["content_hash"] == expected_hash
    row = case.fetch(t.quotes, tenant_id=case.tenant, id=body["quote_id"])[0]
    assert row["content_hash"] == expected_hash

    fields_two = complete_fields(
        site_readers=[20],
        readers_total=20,
        budget_incl_tax="400000.00",
        needs_platform=False,
        needs_install=False,
    )
    opp_two, match_two = case.chain(budget="400000.00", fields=fields_two)
    response_two = case.post_quote(opp_two, quote_payload(match_two, discount="0.05"))
    assert response_two.status_code == 201, response_two.text
    two: dict[str, Any] = response_two.json()
    assert [line["line_no"] for line in two["lines"]] == [1, 2]
    assert [line["sku"] for line in two["lines"]] == ["READER", "CTRL"]
    assert [line["qty"] for line in two["lines"]] == [20, 1]
    assert two["lines"][0]["net"] == "15200.00"
    assert two["lines"][0]["tax"] == "1976.00"
    assert two["lines"][0]["gross"] == "17176.00"
    assert two["lines"][1]["net"] == "4370.00"
    assert two["lines"][1]["tax"] == "568.10"
    assert two["lines"][1]["gross"] == "4938.10"
    assert two["required_roles"] == ["technical"]
    _assert_k1_citations(two["citations"])
    assert "D1@1" not in response_two.text

"""T12 PostgreSQL integration checks: E07 revisions, budget guards, compare views, lazy expiry."""

import json
import os
import re
import secrets
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from threading import Barrier
from typing import Any
from unittest.mock import patch
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from pydantic import SecretStr
from sqlalchemy import Connection, Engine, Table, create_engine, func, select, text, update
from sqlalchemy.exc import SQLAlchemyError

from pilot.adapters import tables as t
from pilot.adapters.database import database_url
from pilot.api.main import create_app
from pilot.application import lifecycle
from pilot.application.context import Member
from pilot.application.errors import Problem
from pilot.config import Settings

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(os.getenv("PILOT_TEST_POSTGRES") != "1", reason="PostgreSQL opt-in"),
]

SENSITIVE = "SENSITIVE-RAW"
VECTOR_1 = "421cf87c889c5dd2d2159612d843ee430fb12ee16d76779cbe2eb532a80ea441"
VECTOR_2 = "de89fa899faa4ec2cd61c34ce19091d3ca74143efc84e464e1e5f6aed37fb186"
VECTOR_3 = "376f8a3e750c480beb54d3de268b0cc89b23543455e21322422787f77f90a163"
QUOTE_VALID_DAYS = 30
COMPARISON_KEYS = {
    "quote_id",
    "opportunity_id",
    "from_revision",
    "to_revision",
    "old_status",
    "new_status",
    "approval_invalidated",
    "currency",
    "discount_rate",
    "required_roles",
    "totals",
    "lines",
    "added_lines",
    "removed_lines",
    "requirement_rev",
    "proposal_rev",
    "evidence_changed",
}
MONEY_FIELDS = (
    "unit_price_excl_tax",
    "line_subtotal_excl_tax",
    "net",
    "tax",
    "gross",
)
REVISION_ROUTE = "/v1/quotes/{quote_id}/revisions"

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
V2_LINES = [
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
    knowledge_admin: str = field(default_factory=uid)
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
        self,
        *,
        action: str | None = None,
        resource_id: str | None = None,
        tenant_id: str | None = None,
    ) -> list[dict[str, Any]]:
        where: dict[str, Any] = {"tenant_id": tenant_id or self.tenant}
        if resource_id is not None:
            where["resource_id"] = resource_id
        rows = self.fetch(t.audit_events, **where)
        if action is not None:
            rows = [row for row in rows if row["action"] == action]
        return sorted(rows, key=lambda row: row["id"])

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
            "/v1/opportunities",
            headers=headers,
            json={
                "account_id": "ACME",
                "title": f"园区门禁·T12-{uid()[:8]}",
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
            f"/v1/opportunities/{opportunity_id}/requirements",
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
    ) -> Response:
        headers = self.headers(actor or self.owner)
        headers["Idempotency-Key"] = key or uid()
        return self.client.post(
            f"/v1/opportunities/{opportunity_id}/matches", headers=headers, json=payload
        )

    def post_proposal(
        self,
        opportunity_id: str,
        payload: dict[str, object],
        *,
        key: str | None = None,
        actor: str | None = None,
    ) -> Response:
        headers = self.headers(actor or self.owner)
        headers["Idempotency-Key"] = key or uid()
        return self.client.post(
            f"/v1/opportunities/{opportunity_id}/proposals", headers=headers, json=payload
        )

    def post_quote(
        self,
        opportunity_id: str,
        payload: dict[str, object],
        *,
        key: str | None = None,
        actor: str | None = None,
    ) -> Response:
        headers = self.headers(actor or self.owner)
        headers["Idempotency-Key"] = key or uid()
        return self.client.post(
            f"/v1/opportunities/{opportunity_id}/quotes", headers=headers, json=payload
        )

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

    def make_quote(
        self, *, discount: str = "0.08", budget: str = "360000.00"
    ) -> tuple[str, str, dict[str, Any]]:
        opportunity_id, match_id = self.chain(budget=budget)
        response = self.post_quote(opportunity_id, quote_payload(match_id, discount=discount))
        assert response.status_code == 201, response.text
        body: dict[str, Any] = response.json()
        return opportunity_id, match_id, body

    def revision_payload(
        self,
        *,
        base_rev: int = 1,
        changes: dict[str, object] | None = None,
        reason: str = "按客户要求调整折扣",
    ) -> dict[str, object]:
        return {
            "base_rev": base_rev,
            "changes": {"discount_requested": "0.10"} if changes is None else changes,
            "reason": reason,
        }

    def post_revision(
        self,
        quote_id: str,
        payload: dict[str, object],
        *,
        actor: str | None = None,
        key: str | None = None,
        if_match: str | None = '"1"',
        with_key: bool = True,
        with_if_match: bool = True,
    ) -> Response:
        headers = self.headers(actor or self.owner)
        if with_key:
            headers["Idempotency-Key"] = key or uid()
        if with_if_match and if_match is not None:
            headers["If-Match"] = if_match
        return self.client.post(f"/v1/quotes/{quote_id}/revisions", headers=headers, json=payload)

    def get_quote(
        self, quote_id: str, *, actor: str | None = None, revision: int | None = None
    ) -> Response:
        params = {"revision": revision} if revision is not None else None
        return self.client.get(
            f"/v1/quotes/{quote_id}",
            headers=self.headers(actor or self.owner),
            params=params,
        )

    def get_compare(
        self,
        quote_id: str,
        *,
        actor: str | None = None,
        params: dict[str, str | int] | None = None,
    ) -> Response:
        return self.client.get(
            f"/v1/quotes/{quote_id}/compare",
            headers=self.headers(actor or self.owner),
            params=params,
        )

    def set_quote_state(
        self,
        quote_id: str,
        rev: int,
        *,
        status: str,
        row_version: int,
        superseded_by_rev: int | None = None,
        submitted_by: str | None = None,
        submitted_at: datetime | None = None,
        created_at: datetime | None = None,
        valid_until: datetime | None = None,
    ) -> None:
        values: dict[str, Any] = {
            "status": status,
            "row_version": row_version,
            "superseded_by_rev": superseded_by_rev,
        }
        if submitted_by is not None:
            assert submitted_at is not None
            values["submitted_by"] = submitted_by
            values["submitted_at"] = submitted_at
        if created_at is not None:
            values["created_at"] = created_at
        if valid_until is not None:
            values["valid_until"] = valid_until
        with self.db.begin() as conn:
            conn.execute(
                update(t.quotes)
                .where(
                    t.quotes.c.tenant_id == self.tenant,
                    t.quotes.c.id == quote_id,
                    t.quotes.c.rev == rev,
                )
                .values(**values)
            )

    def expire_quote_clock(self, quote_id: str, rev: int = 1) -> None:
        with self.db.begin() as conn:
            conn.execute(
                text(
                    "UPDATE quotes SET created_at = now() - interval '40 days', "
                    "updated_at = now() - interval '40 days', "
                    "valid_until = now() - interval '10 days' "
                    "WHERE tenant_id = :tenant_id AND id = :quote_id AND rev = :rev"
                ),
                {"tenant_id": self.tenant, "quote_id": quote_id, "rev": rev},
            )

    def make_round(
        self,
        *,
        quote_id: str,
        quote_rev: int,
        content_hash: str = VECTOR_1,
        status: str = "PENDING",
        round_no: int = 1,
        required_roles: list[str] | None = None,
        created_at: datetime | None = None,
        deadline_at: datetime | None = None,
        resolved_at: datetime | None = None,
        row_version: int = 1,
    ) -> str:
        round_id = f"RR-{uid()}"
        now = datetime.now(UTC)
        created = created_at or now
        deadline = deadline_at or (created + timedelta(hours=48))
        resolved = resolved_at
        if status != "PENDING" and resolved is None:
            resolved = now
        with self.db.begin() as conn:
            conn.execute(
                t.review_rounds.insert().values(
                    tenant_id=self.tenant,
                    id=round_id,
                    quote_id=quote_id,
                    quote_rev=quote_rev,
                    round_no=round_no,
                    subject_type="QUOTE",
                    subject_id=quote_id,
                    subject_rev=quote_rev,
                    content_hash=content_hash,
                    approval_policy_version="P2-AP-1",
                    required_roles=["technical", "finance"]
                    if required_roles is None
                    else required_roles,
                    status=status,
                    submitted_by=self.owner,
                    deadline_at=deadline,
                    resolved_at=resolved,
                    row_version=row_version,
                    created_at=created,
                    updated_at=created,
                )
            )
        return round_id

    def make_task(
        self,
        *,
        round_id: str,
        quote_id: str,
        quote_rev: int,
        opportunity_id: str,
        assignee_id: str,
        required_role: str,
        content_hash: str = VECTOR_1,
        status: str = "PENDING",
        deadline_at: datetime | None = None,
        decided_at: datetime | None = None,
        row_version: int = 1,
    ) -> str:
        task_id = f"RT-{uid()}"
        now = datetime.now(UTC)
        with self.db.begin() as conn:
            conn.execute(
                t.review_tasks.insert().values(
                    tenant_id=self.tenant,
                    id=task_id,
                    opportunity_id=opportunity_id,
                    assignee_id=assignee_id,
                    status=status,
                    round_id=round_id,
                    quote_id=quote_id,
                    quote_rev=quote_rev,
                    required_role=required_role,
                    content_hash=content_hash,
                    deadline_at=deadline_at or (now + timedelta(hours=48)),
                    decided_at=decided_at,
                    row_version=row_version,
                )
            )
        return task_id

    def make_decision(
        self,
        *,
        round_id: str,
        task_id: str,
        quote_id: str,
        quote_rev: int,
        actor_id: str,
        role: str,
        verdict: str = "APPROVE",
        reason: str | None = None,
        content_hash: str = VECTOR_1,
        trace_id: str = "setup-trace",
    ) -> str:
        decision_id = f"RD-{uid()}"
        with self.db.begin() as conn:
            conn.execute(
                t.review_decisions.insert().values(
                    tenant_id=self.tenant,
                    id=decision_id,
                    round_id=round_id,
                    task_id=task_id,
                    quote_id=quote_id,
                    quote_rev=quote_rev,
                    actor_id=actor_id,
                    role=role,
                    verdict=verdict,
                    reason=reason,
                    content_hash=content_hash,
                    event_key=None,
                    trace_id=trace_id,
                )
            )
        return decision_id

    def assign_reviewers_history(
        self, *, quote_id: str, opportunity_id: str, quote_rev: int = 1
    ) -> str:
        now = datetime.now(UTC)
        deadline = now + timedelta(days=1)
        round_id = self.make_round(
            quote_id=quote_id,
            quote_rev=quote_rev,
            status="CANCELLED",
            created_at=now - timedelta(days=1),
            deadline_at=deadline,
            resolved_at=now - timedelta(hours=1),
        )
        for actor, role in ((self.technician, "technical"), (self.accountant, "finance")):
            self.make_task(
                round_id=round_id,
                quote_id=quote_id,
                quote_rev=quote_rev,
                opportunity_id=opportunity_id,
                assignee_id=actor,
                required_role=role,
                status="CANCELLED",
                deadline_at=deadline,
            )
        return round_id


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
                c.knowledge_admin: ("knowledge_admin", True),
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
    assert "private-audit-detail" not in response.text
    if code is not None:
        assert body["code"] == code
    if fields is not None:
        assert body["field_errors"] == fields
    return body


def _assert_v2_lines_in_db(case: Scenario, quote_id: str) -> None:
    rows = sorted(
        case.fetch(t.quote_lines, tenant_id=case.tenant, quote_id=quote_id, quote_rev=2),
        key=lambda row: row["line_no"],
    )
    assert len(rows) == 4
    for row, expected in zip(rows, V2_LINES, strict=True):
        assert row["line_no"] == expected["line_no"]
        assert row["sku"] == expected["sku"]
        assert row["name"] == expected["name"]
        assert row["qty"] == expected["qty"]
        for field_name in MONEY_FIELDS:
            assert row[field_name] == Decimal(str(expected[field_name]))


def test_budget_blocks_submission_before_tasks(case: Scenario) -> None:
    _, _, quote_body = case.make_quote(discount="0.05")
    quote_id = str(quote_body["quote_id"])
    assert quote_body["discount_rate"] == "0.050000"
    assert quote_body["net_total"] == "323000.00"
    assert quote_body["tax_total"] == "41990.00"
    assert quote_body["gross_total"] == "364990.00"
    assert quote_body["over_budget_by"] == "4990.00"
    assert quote_body["can_submit"] is False
    assert quote_body["blockers"] == [
        {
            "code": "over_budget",
            "message": "超出预算 4990.00 元，禁止送审。",
            "over_budget_by": "4990.00",
        }
    ]
    assert quote_body["required_roles"] == ["technical"]
    assert quote_body["content_hash"] == VECTOR_3
    row = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id)[0]
    assert row["can_submit"] is False
    assert row["over_budget_by"] == Decimal("4990.00")
    assert row["blockers"] == quote_body["blockers"]
    assert row["required_roles"] == ["technical"]
    assert row["content_hash"] == VECTOR_3

    actor = Member(case.tenant, case.owner, "sales")
    with case.db.begin() as conn:
        with pytest.raises(Problem) as exc:
            lifecycle.assert_quote_submittable(conn, actor, quote_id, trace_id="c02-guard")
    assert exc.value.status == 409
    assert exc.value.code == "quote_blocked"
    assert exc.value.retryable is False
    assert "4990.00" not in exc.value.message
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0
    assert case.audit_rows(action="review.submitted") == []
    assert len(case.audit_rows(action="quote.created", resource_id=quote_id)) == 1

    key = uid()
    payload = {
        "base_rev": 1,
        "changes": {"discount_requested": "0.1001"},
        "reason": "超过折扣上限",
    }
    rejected = case.post_revision(quote_id, payload, key=key, if_match='"1"')
    error = assert_error(rejected, 422, code="discount_out_of_range", fields=["discount_requested"])
    assert error["retryable"] is False
    assert "0.1001" not in rejected.text
    source_rows = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id)
    assert len(source_rows) == 1
    assert source_rows[0]["rev"] == 1
    assert source_rows[0]["status"] == "DRAFT"
    assert source_rows[0]["row_version"] == 1
    assert source_rows[0]["content_hash"] == VECTOR_3
    assert source_rows[0]["gross_total"] == Decimal("364990.00")
    assert case.tenant_count(t.quote_lines, quote_id=quote_id) == 4
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0
    assert [
        record for record in case.idempotency_rows(key=key) if record["operation"] == "quote.revise"
    ] == []
    assert len(case.audit_rows(action="quote.revised", resource_id=quote_id)) == 0


def test_revision_eight_to_ten_percent_versions_compare_hash_audit_and_superseded_guard(
    case: Scenario,
) -> None:
    opp, _, v1 = case.make_quote(discount="0.08")
    quote_id = str(v1["quote_id"])
    assert v1["revision"] == 1
    assert v1["row_version"] == 1
    assert v1["content_hash"] == VECTOR_1
    assert v1["gross_total"] == "353464.00"
    v1_lines = v1["lines"]
    v1_row_before = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id)[0]
    v1_lines_before = sorted(
        case.fetch(t.quote_lines, tenant_id=case.tenant, quote_id=quote_id, quote_rev=1),
        key=lambda row: row["line_no"],
    )

    key = uid()
    reason = "  按客户要求调整折扣  "
    payload = {"base_rev": 1, "changes": {"discount_requested": "0.10"}, "reason": reason}
    response = case.post_revision(quote_id, payload, key=key, if_match='"1"')
    assert response.status_code == 201, response.text
    assert response.headers["ETag"] == '"1"'
    body: dict[str, Any] = response.json()
    assert set(body) == {"quote", "comparison", "approval_invalidated"}
    assert body["approval_invalidated"] is False

    quote = body["quote"]
    assert quote["quote_id"] == quote_id
    assert quote["opportunity_id"] == opp
    assert quote["revision"] == 2
    assert quote["base_revision"] == 1
    assert quote["status"] == "DRAFT"
    assert quote["row_version"] == 1
    assert quote["discount_rate"] == "0.100000"
    assert quote["net_total"] == "306000.00"
    assert quote["tax_total"] == "39780.00"
    assert quote["gross_total"] == "345780.00"
    assert quote["over_budget_by"] == "0.00"
    assert quote["can_submit"] is True
    assert quote["blockers"] == []
    assert quote["required_roles"] == ["technical", "finance"]
    assert quote["content_hash"] == VECTOR_2
    assert quote["change_reason"] == "按客户要求调整折扣"
    assert quote["submitted_by"] is None
    assert quote["submitted_at"] is None
    assert quote["superseded_by_rev"] is None
    assert quote["valid_until"] > quote["created_at"]
    assert quote["lines"] == V2_LINES

    v1_row = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=1)[0]
    assert v1_row["status"] == "SUPERSEDED"
    assert v1_row["superseded_by_rev"] == 2
    assert v1_row["row_version"] == 2
    assert v1_row["discount_rate"] == Decimal("0.080000")
    assert v1_row["subtotal_excl_tax"] == Decimal("340000.00")
    assert v1_row["net_total"] == Decimal("312800.00")
    assert v1_row["tax_total"] == Decimal("40664.00")
    assert v1_row["gross_total"] == Decimal("353464.00")
    assert v1_row["content_hash"] == VECTOR_1
    assert v1_row["updated_at"] >= v1_row_before["updated_at"]
    v1_lines_after = sorted(
        case.fetch(t.quote_lines, tenant_id=case.tenant, quote_id=quote_id, quote_rev=1),
        key=lambda row: row["line_no"],
    )
    assert v1_lines_after == v1_lines_before
    assert [line["sku"] for line in v1_lines_after] == [
        "READER",
        "CTRL",
        "PLATFORM",
        "INSTALL",
    ]

    v2_row = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=2)[0]
    assert v2_row["base_rev"] == 1
    assert v2_row["status"] == "DRAFT"
    assert v2_row["row_version"] == 1
    assert v2_row["gross_total"] == Decimal("345780.00")
    assert v2_row["discount_rate"] == Decimal("0.100000")
    assert v2_row["required_roles"] == ["technical", "finance"]
    assert v2_row["can_submit"] is True
    assert v2_row["content_hash"] == VECTOR_2
    assert v2_row["change_reason"] == "按客户要求调整折扣"
    assert v2_row["created_by"] == case.owner
    assert v2_row["valid_until"] - v2_row["created_at"] == timedelta(days=QUOTE_VALID_DAYS)
    _assert_v2_lines_in_db(case, quote_id)

    comparison = body["comparison"]
    assert set(comparison) == COMPARISON_KEYS
    assert comparison["quote_id"] == quote_id
    assert comparison["opportunity_id"] == opp
    assert comparison["from_revision"] == 1
    assert comparison["to_revision"] == 2
    assert comparison["old_status"] == "DRAFT"
    assert comparison["new_status"] == "DRAFT"
    assert comparison["approval_invalidated"] is False
    assert comparison["currency"] == "CNY"
    assert comparison["discount_rate"] == {
        "from": "0.080000",
        "to": "0.100000",
        "delta": "0.020000",
    }
    assert comparison["required_roles"] == {
        "from": ["technical", "finance"],
        "to": ["technical", "finance"],
    }
    assert comparison["totals"] == {
        "budget_incl_tax": "360000.00",
        "subtotal_excl_tax": {"from": "340000.00", "to": "340000.00", "delta": "0.00"},
        "net_total": {"from": "312800.00", "to": "306000.00", "delta": "-6800.00"},
        "tax_total": {"from": "40664.00", "to": "39780.00", "delta": "-884.00"},
        "gross_total": {"from": "353464.00", "to": "345780.00", "delta": "-7684.00"},
        "over_budget_by": {"from": "0.00", "to": "0.00", "delta": "0.00"},
        "can_submit": {"from": True, "to": True},
    }
    assert [line["sku"] for line in comparison["lines"]] == [
        "READER",
        "CTRL",
        "PLATFORM",
        "INSTALL",
    ]
    for line in comparison["lines"]:
        assert line["change"] == "changed"
        assert line["qty"]["delta"] == 0
        assert line["unit_price_excl_tax"]["delta"] == "0.00"
        assert line["line_subtotal_excl_tax"]["delta"] == "0.00"
    reader_line = comparison["lines"][0]
    assert reader_line["net"] == {
        "from": "176640.00",
        "to": "172800.00",
        "delta": "-3840.00",
    }
    assert reader_line["tax"] == {
        "from": "22963.20",
        "to": "22464.00",
        "delta": "-499.20",
    }
    assert reader_line["gross"] == {
        "from": "199603.20",
        "to": "195264.00",
        "delta": "-4339.20",
    }
    assert comparison["lines"][1]["net"]["delta"] == "-1104.00"
    assert comparison["lines"][2]["tax"]["delta"] == "-176.80"
    assert comparison["lines"][3]["gross"]["delta"] == "-560.48"
    assert comparison["added_lines"] == []
    assert comparison["removed_lines"] == []
    assert comparison["requirement_rev"] == {"from": 1, "to": 1}
    assert comparison["proposal_rev"] == {"from": 1, "to": 1}
    assert comparison["evidence_changed"] is False

    assert case.tenant_count(t.review_rounds, quote_id=quote_id) == 0
    assert case.tenant_count(t.review_rounds, quote_id=quote_id, quote_rev=2) == 0
    assert case.tenant_count(t.review_tasks, quote_id=quote_id) == 0
    assert case.tenant_count(t.delivery_packages, quote_id=quote_id) == 0

    audits = case.audit_rows(action="quote.revised", resource_id=quote_id)
    assert len(audits) == 1
    audit = audits[0]
    assert audit["actor_id"] == case.owner
    assert audit["trace_id"] == response.headers["X-Trace-ID"]
    assert set(audit["details"]) == {
        "opportunity_id",
        "base_revision",
        "revision",
        "content_hash",
        "discount_rate",
        "gross_total",
        "approval_invalidated",
    }
    assert audit["details"] == {
        "opportunity_id": opp,
        "base_revision": 1,
        "revision": 2,
        "content_hash": VECTOR_2,
        "discount_rate": "0.100000",
        "gross_total": "345780.00",
        "approval_invalidated": False,
    }
    assert reason.strip() not in json.dumps(audit["details"], ensure_ascii=False)
    assert case.audit_rows(action="review.round_cancelled") == []

    records = [
        record for record in case.idempotency_rows(key=key) if record["operation"] == "quote.revise"
    ]
    assert len(records) == 1
    record = records[0]
    assert record["tenant_id"] == case.tenant
    assert record["actor_id"] == case.owner
    assert record["route"] == REVISION_ROUTE
    assert record["resource_id"] == quote_id
    assert record["status_code"] == 201
    assert record["response_json"] == body

    latest_read = case.get_quote(quote_id)
    assert latest_read.status_code == 200, latest_read.text
    assert latest_read.headers["ETag"] == '"1"'
    assert latest_read.json()["revision"] == 2
    assert latest_read.json()["status"] == "DRAFT"
    assert latest_read.json()["content_hash"] == VECTOR_2

    old_read = case.get_quote(quote_id, revision=1)
    assert old_read.status_code == 200, old_read.text
    assert old_read.headers["ETag"] == '"2"'
    old_body: dict[str, Any] = old_read.json()
    assert old_body["revision"] == 1
    assert old_body["status"] == "SUPERSEDED"
    assert old_body["superseded_by_rev"] == 2
    assert old_body["row_version"] == 2
    assert old_body["discount_rate"] == "0.080000"
    assert old_body["subtotal_excl_tax"] == "340000.00"
    assert old_body["net_total"] == "312800.00"
    assert old_body["tax_total"] == "40664.00"
    assert old_body["gross_total"] == "353464.00"
    assert old_body["content_hash"] == VECTOR_1
    assert old_body["lines"] == v1_lines

    compare_response = case.get_compare(quote_id)
    assert compare_response.status_code == 200, compare_response.text
    compare_body: dict[str, Any] = compare_response.json()
    assert compare_body["approval_invalidated"] is False
    assert compare_body["old_status"] == "SUPERSEDED"
    assert compare_body["new_status"] == "DRAFT"
    assert compare_body["from_revision"] == 1
    assert compare_body["to_revision"] == 2
    assert compare_body["totals"]["gross_total"]["delta"] == "-7684.00"

    actor = Member(case.tenant, case.owner, "sales")
    with case.db.begin() as conn:
        with pytest.raises(Problem) as exc:
            lifecycle.assert_quote_submittable(conn, actor, quote_id, revision=1)
    assert exc.value.status == 409
    assert exc.value.code == "version_superseded"
    with case.db.begin() as conn:
        locked = lifecycle.assert_quote_submittable(conn, actor, quote_id)
        assert int(locked["rev"]) == 2
        assert locked["status"] == "DRAFT"
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0


def test_revision_from_in_review_cancels_pending_round_and_tasks_and_audits(
    case: Scenario,
) -> None:
    opp, _, v1 = case.make_quote()
    quote_id = str(v1["quote_id"])
    now = datetime.now(UTC)
    case.set_quote_state(
        quote_id,
        1,
        status="IN_REVIEW",
        row_version=2,
        submitted_by=case.owner,
        submitted_at=now,
    )
    round_id = case.make_round(
        quote_id=quote_id,
        quote_rev=1,
        content_hash=VECTOR_1,
        status="PENDING",
        created_at=now,
        deadline_at=now + timedelta(hours=48),
    )
    approved_task_id = case.make_task(
        round_id=round_id,
        quote_id=quote_id,
        quote_rev=1,
        opportunity_id=opp,
        assignee_id=case.technician,
        required_role="technical",
        status="APPROVED",
        deadline_at=now + timedelta(hours=48),
        decided_at=now,
        row_version=2,
    )
    pending_task_id = case.make_task(
        round_id=round_id,
        quote_id=quote_id,
        quote_rev=1,
        opportunity_id=opp,
        assignee_id=case.accountant,
        required_role="finance",
        status="PENDING",
        deadline_at=now + timedelta(hours=48),
        row_version=1,
    )
    decision_id = case.make_decision(
        round_id=round_id,
        task_id=approved_task_id,
        quote_id=quote_id,
        quote_rev=1,
        actor_id=case.technician,
        role="technical",
        verdict="APPROVE",
    )
    approved_before = case.fetch(t.review_tasks, tenant_id=case.tenant, id=approved_task_id)[0]
    decision_before = case.fetch(t.review_decisions, tenant_id=case.tenant, id=decision_id)[0]

    key = uid()
    payload = {
        "base_rev": 1,
        "changes": {"discount_requested": "0.10"},
        "reason": "客户要求重新报价",
    }
    response = case.post_revision(quote_id, payload, key=key, if_match='"2"')
    assert response.status_code == 201, response.text
    assert response.headers["ETag"] == '"1"'
    body: dict[str, Any] = response.json()
    assert body["approval_invalidated"] is True
    assert body["quote"]["revision"] == 2
    assert body["quote"]["status"] == "DRAFT"
    assert body["comparison"]["old_status"] == "IN_REVIEW"
    assert body["comparison"]["new_status"] == "DRAFT"
    assert body["comparison"]["approval_invalidated"] is True

    v1_row = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=1)[0]
    assert v1_row["status"] == "SUPERSEDED"
    assert v1_row["superseded_by_rev"] == 2
    assert v1_row["row_version"] == 3
    assert v1_row["gross_total"] == Decimal("353464.00")
    assert v1_row["content_hash"] == VECTOR_1

    round_row = case.fetch(t.review_rounds, tenant_id=case.tenant, id=round_id)[0]
    assert round_row["status"] == "CANCELLED"
    assert round_row["resolved_at"] is not None
    assert round_row["row_version"] == 2
    pending_task = case.fetch(t.review_tasks, tenant_id=case.tenant, id=pending_task_id)[0]
    assert pending_task["status"] == "CANCELLED"
    assert pending_task["row_version"] == 2
    approved_after = case.fetch(t.review_tasks, tenant_id=case.tenant, id=approved_task_id)[0]
    assert approved_after["status"] == "APPROVED"
    assert approved_after["row_version"] == approved_before["row_version"] == 2
    assert approved_after["decided_at"] == approved_before["decided_at"]
    assert case.fetch(t.review_decisions, tenant_id=case.tenant, id=decision_id) == [
        decision_before
    ]

    round_audits = case.audit_rows(action="review.round_cancelled", resource_id=round_id)
    assert len(round_audits) == 1
    round_audit = round_audits[0]
    assert round_audit["actor_id"] == case.owner
    assert round_audit["trace_id"] == response.headers["X-Trace-ID"]
    assert set(round_audit["details"]) == {
        "quote_id",
        "quote_rev",
        "round_no",
        "cause",
        "cancelled_at",
    }
    assert round_audit["details"]["quote_id"] == quote_id
    assert round_audit["details"]["quote_rev"] == 1
    assert round_audit["details"]["round_no"] == 1
    assert round_audit["details"]["cause"] == "superseded"
    assert str(round_audit["details"]["cancelled_at"]).endswith("Z")
    assert "客户要求重新报价" not in json.dumps(round_audit["details"], ensure_ascii=False)

    revised_audits = case.audit_rows(action="quote.revised", resource_id=quote_id)
    assert len(revised_audits) == 1
    assert revised_audits[0]["trace_id"] == response.headers["X-Trace-ID"]
    assert revised_audits[0]["details"] == {
        "opportunity_id": opp,
        "base_revision": 1,
        "revision": 2,
        "content_hash": VECTOR_2,
        "discount_rate": "0.100000",
        "gross_total": "345780.00",
        "approval_invalidated": True,
    }

    compare_response = case.get_compare(quote_id)
    assert compare_response.status_code == 200, compare_response.text
    compare_body: dict[str, Any] = compare_response.json()
    assert compare_body["old_status"] == "SUPERSEDED"
    assert compare_body["new_status"] == "DRAFT"
    assert compare_body["approval_invalidated"] is True


def test_revision_from_approved_source_marks_invalidated_and_keeps_round(
    case: Scenario,
) -> None:
    opp, _, v1 = case.make_quote()
    quote_id = str(v1["quote_id"])
    now = datetime.now(UTC)
    case.set_quote_state(
        quote_id,
        1,
        status="APPROVED",
        row_version=2,
        submitted_by=case.owner,
        submitted_at=now,
    )
    round_id = case.make_round(
        quote_id=quote_id,
        quote_rev=1,
        status="APPROVED",
        created_at=now - timedelta(hours=2),
        deadline_at=now + timedelta(hours=46),
        resolved_at=now - timedelta(hours=1),
    )
    for actor, role in ((case.technician, "technical"), (case.accountant, "finance")):
        case.make_task(
            round_id=round_id,
            quote_id=quote_id,
            quote_rev=1,
            opportunity_id=opp,
            assignee_id=actor,
            required_role=role,
            status="APPROVED",
            deadline_at=now + timedelta(hours=46),
            decided_at=now - timedelta(hours=1),
        )

    response = case.post_revision(
        quote_id, case.revision_payload(reason="批准后调整"), key=uid(), if_match='"2"'
    )
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    assert body["approval_invalidated"] is True
    assert body["quote"]["status"] == "DRAFT"
    assert body["quote"]["revision"] == 2
    assert body["comparison"]["old_status"] == "APPROVED"
    assert body["comparison"]["approval_invalidated"] is True

    v1_row = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=1)[0]
    assert v1_row["status"] == "SUPERSEDED"
    assert v1_row["superseded_by_rev"] == 2
    assert v1_row["row_version"] == 3
    round_row = case.fetch(t.review_rounds, tenant_id=case.tenant, id=round_id)[0]
    assert round_row["status"] == "APPROVED"
    assert round_row["row_version"] == 1
    assert round_row["resolved_at"] is not None
    assert case.audit_rows(action="review.round_cancelled") == []
    audits = case.audit_rows(action="quote.revised", resource_id=quote_id)
    assert len(audits) == 1
    assert audits[0]["details"]["approval_invalidated"] is True
    assert audits[0]["details"]["base_revision"] == 1

    compare_response = case.get_compare(quote_id)
    assert compare_response.status_code == 200, compare_response.text
    compare_body: dict[str, Any] = compare_response.json()
    assert compare_body["old_status"] == "SUPERSEDED"
    assert compare_body["new_status"] == "DRAFT"
    assert compare_body["approval_invalidated"] is True


def test_revision_from_rejected_source_keeps_rejected_and_records_superseded_by(
    case: Scenario,
) -> None:
    opp, _, v1 = case.make_quote()
    quote_id = str(v1["quote_id"])
    now = datetime.now(UTC)
    case.set_quote_state(
        quote_id,
        1,
        status="REJECTED",
        row_version=2,
        submitted_by=case.owner,
        submitted_at=now - timedelta(hours=1),
    )
    round_id = case.make_round(
        quote_id=quote_id,
        quote_rev=1,
        status="REJECTED",
        created_at=now - timedelta(hours=2),
        deadline_at=now + timedelta(hours=46),
        resolved_at=now - timedelta(minutes=30),
    )
    rejected_task_id = case.make_task(
        round_id=round_id,
        quote_id=quote_id,
        quote_rev=1,
        opportunity_id=opp,
        assignee_id=case.accountant,
        required_role="finance",
        status="REJECTED",
        deadline_at=now + timedelta(hours=46),
        decided_at=now - timedelta(minutes=30),
    )
    cancelled_task_id = case.make_task(
        round_id=round_id,
        quote_id=quote_id,
        quote_rev=1,
        opportunity_id=opp,
        assignee_id=case.technician,
        required_role="technical",
        status="CANCELLED",
        deadline_at=now + timedelta(hours=46),
    )
    decision_id = case.make_decision(
        round_id=round_id,
        task_id=rejected_task_id,
        quote_id=quote_id,
        quote_rev=1,
        actor_id=case.accountant,
        role="finance",
        verdict="REJECT",
        reason="需调整折扣",
    )
    decision_before = case.fetch(t.review_decisions, tenant_id=case.tenant, id=decision_id)[0]

    response = case.post_revision(
        quote_id, case.revision_payload(reason="按驳回意见修订"), key=uid(), if_match='"2"'
    )
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    assert body["approval_invalidated"] is False
    assert body["quote"]["status"] == "DRAFT"
    assert body["quote"]["revision"] == 2
    assert body["comparison"]["old_status"] == "REJECTED"
    assert body["comparison"]["approval_invalidated"] is False

    v1_row = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=1)[0]
    assert v1_row["status"] == "REJECTED"
    assert v1_row["superseded_by_rev"] == 2
    assert v1_row["row_version"] == 3
    assert v1_row["gross_total"] == Decimal("353464.00")
    assert v1_row["content_hash"] == VECTOR_1
    round_row = case.fetch(t.review_rounds, tenant_id=case.tenant, id=round_id)[0]
    assert round_row["status"] == "REJECTED"
    assert round_row["row_version"] == 1
    rejected_task = case.fetch(t.review_tasks, tenant_id=case.tenant, id=rejected_task_id)[0]
    assert rejected_task["status"] == "REJECTED"
    assert rejected_task["row_version"] == 1
    cancelled_task = case.fetch(t.review_tasks, tenant_id=case.tenant, id=cancelled_task_id)[0]
    assert cancelled_task["status"] == "CANCELLED"
    assert case.fetch(t.review_decisions, tenant_id=case.tenant, id=decision_id) == [
        decision_before
    ]
    audits = case.audit_rows(action="quote.revised", resource_id=quote_id)
    assert len(audits) == 1
    assert audits[0]["details"]["approval_invalidated"] is False
    assert case.audit_rows(action="review.round_cancelled") == []
    assert case.audit_rows(action="quote.expired", resource_id=quote_id) == []

    compare_response = case.get_compare(quote_id)
    assert compare_response.status_code == 200, compare_response.text
    compare_body: dict[str, Any] = compare_response.json()
    assert compare_body["old_status"] == "REJECTED"
    assert compare_body["new_status"] == "DRAFT"
    assert compare_body["approval_invalidated"] is False


def test_revision_from_expired_source_keeps_expired_and_records_superseded_by(
    case: Scenario,
) -> None:
    _, _, v1 = case.make_quote()
    quote_id = str(v1["quote_id"])
    now = datetime.now(UTC)
    case.set_quote_state(
        quote_id,
        1,
        status="EXPIRED",
        row_version=2,
        created_at=now - timedelta(days=40),
        valid_until=now - timedelta(days=10),
    )

    response = case.post_revision(
        quote_id, case.revision_payload(reason="过期后重开"), key=uid(), if_match='"2"'
    )
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    assert body["approval_invalidated"] is False
    assert body["quote"]["status"] == "DRAFT"
    assert body["quote"]["revision"] == 2
    assert body["quote"]["content_hash"] == VECTOR_2
    assert body["quote"]["valid_until"] > body["quote"]["created_at"]
    assert body["comparison"]["old_status"] == "EXPIRED"
    assert body["comparison"]["new_status"] == "DRAFT"
    assert body["comparison"]["approval_invalidated"] is False

    v1_row = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=1)[0]
    assert v1_row["status"] == "EXPIRED"
    assert v1_row["superseded_by_rev"] == 2
    assert v1_row["row_version"] == 3
    assert v1_row["gross_total"] == Decimal("353464.00")
    assert v1_row["content_hash"] == VECTOR_1
    v2_row = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=2)[0]
    assert v2_row["status"] == "DRAFT"
    assert v2_row["valid_until"] > v2_row["created_at"]
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0
    audits = case.audit_rows(action="quote.revised", resource_id=quote_id)
    assert len(audits) == 1
    assert audits[0]["details"]["approval_invalidated"] is False
    assert case.audit_rows(action="quote.expired", resource_id=quote_id) == []

    compare_response = case.get_compare(quote_id)
    assert compare_response.status_code == 200, compare_response.text
    compare_body: dict[str, Any] = compare_response.json()
    assert compare_body["old_status"] == "EXPIRED"
    assert compare_body["new_status"] == "DRAFT"
    assert compare_body["approval_invalidated"] is False


def test_revision_from_delivered_or_cancelled_is_state_conflict(case: Scenario) -> None:
    for source_status in ("DELIVERED", "CANCELLED"):
        _, _, v1 = case.make_quote()
        quote_id = str(v1["quote_id"])
        now = datetime.now(UTC)
        case.set_quote_state(
            quote_id,
            1,
            status=source_status,
            row_version=2,
            submitted_by=case.owner,
            submitted_at=now - timedelta(hours=1),
        )
        before = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id)[0]
        key = uid()
        response = case.post_revision(
            quote_id, case.revision_payload(reason="终态不可修订"), key=key, if_match='"2"'
        )
        assert_error(response, 409, code="state_conflict")
        assert case.tenant_count(t.quotes, id=quote_id) == 1
        assert case.tenant_count(t.quote_lines, quote_id=quote_id) == 4
        after = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id)[0]
        assert after["status"] == source_status
        assert after["row_version"] == before["row_version"] == 2
        assert after["superseded_by_rev"] is None
        assert after["content_hash"] == VECTOR_1
        assert after["gross_total"] == Decimal("353464.00")
        assert after["updated_at"] == before["updated_at"]
        assert case.audit_rows(action="quote.revised", resource_id=quote_id) == []
        assert [
            record
            for record in case.idempotency_rows(key=key)
            if record["operation"] == "quote.revise"
        ] == []


def test_revision_preconditions_changes_reason_and_inherit_empty_changes(
    case: Scenario,
) -> None:
    opp, match_id, v1 = case.make_quote()
    quote_id = str(v1["quote_id"])
    v1_lines = v1["lines"]
    base_payload = case.revision_payload(reason="调整折扣")

    for malformed in (None, "", 'W/"1"', '"abc"', "*", '"1", "2"', "1", '"01"'):
        response = case.post_revision(
            quote_id,
            base_payload,
            key=uid(),
            if_match=malformed,
            with_if_match=malformed is not None,
        )
        assert_error(response, 422, code="invalid_request", fields=["if-match"])

    mismatch_header = case.post_revision(quote_id, base_payload, key=uid(), if_match='"2"')
    assert_error(mismatch_header, 412, code="version_mismatch")
    stale_zero = case.post_revision(quote_id, base_payload, key=uid(), if_match='"0"')
    assert_error(stale_zero, 412, code="version_mismatch")
    base_rev_mismatch = case.post_revision(
        quote_id,
        case.revision_payload(base_rev=2, reason="调整折扣"),
        key=uid(),
        if_match='"1"',
    )
    assert_error(base_rev_mismatch, 412, code="version_mismatch")
    base_rev_zero = case.post_revision(
        quote_id,
        case.revision_payload(base_rev=0, reason="调整折扣"),
        key=uid(),
        if_match='"1"',
    )
    assert_error(base_rev_zero, 422, code="invalid_request", fields=["base_rev"])
    missing_base_rev_payload: dict[str, object] = {
        "changes": {"discount_requested": "0.10"},
        "reason": "调整折扣",
    }
    missing_base_rev = case.post_revision(
        quote_id, missing_base_rev_payload, key=uid(), if_match='"1"'
    )
    assert_error(missing_base_rev, 422, code="invalid_request", fields=["base_rev"])

    for bad_reason in ("", "   ", "x" * 201):
        response = case.post_revision(
            quote_id,
            case.revision_payload(reason=bad_reason),
            key=uid(),
            if_match='"1"',
        )
        assert_error(response, 422, code="invalid_request", fields=["reason"])
        if bad_reason.strip():
            assert bad_reason.strip() not in response.text
    missing_reason_payload: dict[str, object] = {
        "base_rev": 1,
        "changes": {"discount_requested": "0.10"},
    }
    missing_reason = case.post_revision(quote_id, missing_reason_payload, key=uid(), if_match='"1"')
    assert_error(missing_reason, 422, code="invalid_request", fields=["reason"])

    extra_cases = [
        ("unit_price", "1.00", ["request"]),
        ("lines", [], ["request"]),
        ("total", "1.00", ["request"]),
        ("discount_rate", "0.100000", ["discount_rate"]),
        ("content_hash", VECTOR_2, ["content_hash"]),
    ]
    for extra_key, extra_value, expected_fields in extra_cases:
        changes: dict[str, object] = {"discount_requested": "0.10", extra_key: extra_value}
        response = case.post_revision(
            quote_id,
            case.revision_payload(changes=changes, reason="非法额外字段"),
            key=uid(),
            if_match='"1"',
        )
        assert_error(response, 422, code="invalid_request", fields=expected_fields)
        if expected_fields == ["request"]:
            assert extra_key not in response.text

    for null_name in ("discount_requested", "requirement_rev", "proposal_rev", "match_id"):
        response = case.post_revision(
            quote_id,
            case.revision_payload(changes={null_name: None}, reason="显式空值"),
            key=uid(),
            if_match='"1"',
        )
        assert_error(response, 422, code="invalid_request", fields=[null_name])

    bad_changes_cases: list[list[object] | None] = [None, []]
    for bad_changes in bad_changes_cases:
        payload: dict[str, object] = {"base_rev": 1, "reason": "调整折扣"}
        if bad_changes is not None:
            payload["changes"] = bad_changes
        response = case.post_revision(quote_id, payload, key=uid(), if_match='"1"')
        assert_error(response, 422, code="invalid_request", fields=["changes"])

    assert case.tenant_count(t.quotes, id=quote_id) == 1
    assert case.tenant_count(t.quote_lines, quote_id=quote_id) == 4
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0
    assert len(case.audit_rows(action="quote.created", resource_id=quote_id)) == 1
    assert case.audit_rows(action="quote.revised", resource_id=quote_id) == []
    assert [
        record for record in case.idempotency_rows() if record["operation"] == "quote.revise"
    ] == []

    key = uid()
    reason = "  仅保留基线不变  "
    response = case.post_revision(
        quote_id,
        {"base_rev": 1, "changes": {}, "reason": reason},
        key=key,
        if_match='"1"',
    )
    assert response.status_code == 201, response.text
    assert response.headers["ETag"] == '"1"'
    body: dict[str, Any] = response.json()
    assert body["approval_invalidated"] is False
    quote = body["quote"]
    assert quote["revision"] == 2
    assert quote["base_revision"] == 1
    assert quote["status"] == "DRAFT"
    assert quote["discount_rate"] == "0.080000"
    assert quote["net_total"] == "312800.00"
    assert quote["tax_total"] == "40664.00"
    assert quote["gross_total"] == "353464.00"
    assert quote["content_hash"] == VECTOR_1
    assert quote["change_reason"] == "仅保留基线不变"
    assert quote["lines"] == v1_lines
    comparison = body["comparison"]
    assert comparison["old_status"] == "DRAFT"
    assert comparison["new_status"] == "DRAFT"
    assert comparison["approval_invalidated"] is False
    assert comparison["discount_rate"] == {
        "from": "0.080000",
        "to": "0.080000",
        "delta": "0.000000",
    }
    assert comparison["totals"]["gross_total"] == {
        "from": "353464.00",
        "to": "353464.00",
        "delta": "0.00",
    }
    assert comparison["totals"]["net_total"] == {
        "from": "312800.00",
        "to": "312800.00",
        "delta": "0.00",
    }
    assert comparison["totals"]["tax_total"] == {
        "from": "40664.00",
        "to": "40664.00",
        "delta": "0.00",
    }
    assert comparison["added_lines"] == []
    assert comparison["removed_lines"] == []
    assert len(comparison["lines"]) == 4
    for line in comparison["lines"]:
        assert line["change"] == "unchanged"
        assert line["qty"]["delta"] == 0
        for field_name in ("unit_price_excl_tax", "line_subtotal_excl_tax", "net", "tax", "gross"):
            assert line[field_name]["delta"] == "0.00"
    assert comparison["evidence_changed"] is False

    v1_row = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=1)[0]
    assert v1_row["status"] == "SUPERSEDED"
    assert v1_row["superseded_by_rev"] == 2
    assert v1_row["row_version"] == 2
    v2_row = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=2)[0]
    assert v2_row["content_hash"] == VECTOR_1
    assert v2_row["change_reason"] == "仅保留基线不变"
    audits = case.audit_rows(action="quote.revised", resource_id=quote_id)
    assert len(audits) == 1
    assert audits[0]["details"] == {
        "opportunity_id": opp,
        "base_revision": 1,
        "revision": 2,
        "content_hash": VECTOR_1,
        "discount_rate": "0.080000",
        "gross_total": "353464.00",
        "approval_invalidated": False,
    }
    records = [
        record for record in case.idempotency_rows(key=key) if record["operation"] == "quote.revise"
    ]
    assert len(records) == 1
    assert records[0]["status_code"] == 201
    assert records[0]["response_json"] == body


def test_revision_price_book_window_expired_rolls_back_and_recovers(
    case: Scenario,
) -> None:
    _, _, v1 = case.make_quote()
    quote_id = str(v1["quote_id"])
    before = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id)[0]
    with case.db.begin() as conn:
        _set_price_window(conn, case.tenant, "expired")

    key = uid()
    payload = case.revision_payload(reason="价表过期不可修订")
    expired = case.post_revision(quote_id, payload, key=key, if_match='"1"')
    error = assert_error(expired, 409, code="price_expired")
    assert error["retryable"] is False
    assert case.tenant_count(t.quotes, id=quote_id) == 1
    assert case.tenant_count(t.quote_lines, quote_id=quote_id) == 4
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0
    assert case.audit_rows(action="quote.revised", resource_id=quote_id) == []
    assert case.audit_rows(action="quote.expired", resource_id=quote_id) == []
    assert [
        record for record in case.idempotency_rows(key=key) if record["operation"] == "quote.revise"
    ] == []
    after = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id)[0]
    assert after == before

    with case.db.begin() as conn:
        _set_price_window(conn, case.tenant, "valid")
    retried = case.post_revision(quote_id, payload, key=key, if_match='"1"')
    assert retried.status_code == 201, retried.text
    body: dict[str, Any] = retried.json()
    assert body["quote"]["revision"] == 2
    assert body["quote"]["status"] == "DRAFT"
    assert body["quote"]["gross_total"] == "345780.00"
    assert body["quote"]["content_hash"] == VECTOR_2
    v1_row = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=1)[0]
    assert v1_row["status"] == "SUPERSEDED"
    assert v1_row["superseded_by_rev"] == 2
    assert v1_row["row_version"] == 2
    assert case.tenant_count(t.quote_lines, quote_id=quote_id) == 8
    assert len(case.audit_rows(action="quote.revised", resource_id=quote_id)) == 1
    records = [
        record for record in case.idempotency_rows(key=key) if record["operation"] == "quote.revise"
    ]
    assert len(records) == 1
    assert records[0]["status_code"] == 201
    assert records[0]["response_json"] == body


def test_revision_reference_changes_and_confirmation_gates(case: Scenario) -> None:
    opp, match_id, v1 = case.make_quote()
    quote_id = str(v1["quote_id"])

    bad_refs: list[tuple[dict[str, object], int, str]] = [
        ({"requirement_rev": 99}, 412, "version_mismatch"),
        ({"proposal_rev": 99}, 412, "version_mismatch"),
        ({"match_id": f"M-{uid()}"}, 404, "not_found"),
    ]
    for changes, status, code in bad_refs:
        response = case.post_revision(
            quote_id,
            case.revision_payload(changes=changes, reason="非法引用"),
            key=uid(),
            if_match='"1"',
        )
        assert_error(response, status, code=code)
        assert case.tenant_count(t.quotes, id=quote_id) == 1
        assert case.audit_rows(action="quote.revised", resource_id=quote_id) == []

    valid_changes: dict[str, object] = {
        "discount_requested": "0.10",
        "requirement_rev": 1,
        "proposal_rev": 1,
        "match_id": match_id,
    }
    response = case.post_revision(
        quote_id,
        case.revision_payload(changes=valid_changes, reason="显式引用最新版本"),
        key=uid(),
        if_match='"1"',
    )
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    from_quote = body["quote"]
    assert from_quote["revision"] == 2
    assert from_quote["requirement_rev"] == 1
    assert from_quote["proposal_rev"] == 1
    assert from_quote["match_id"] == match_id
    assert from_quote["content_hash"] == VECTOR_2
    assert from_quote["gross_total"] == "345780.00"
    assert body["comparison"]["requirement_rev"] == {"from": 1, "to": 1}
    assert body["comparison"]["proposal_rev"] == {"from": 1, "to": 1}
    assert body["comparison"]["evidence_changed"] is False

    drafts = case.client.post(
        f"/v1/opportunities/{opp}/requirements/drafts",
        headers={
            **case.headers(case.owner),
            "Idempotency-Key": uid(),
            "If-Match": '"1"',
        },
        json={"fields": complete_fields(), "source_refs": []},
    )
    assert drafts.status_code == 201, drafts.text
    assert drafts.json()["revision"] == 2
    assert drafts.json()["status"] == "DRAFT"

    key = uid()
    unconfirmed_changes: dict[str, object] = {"requirement_rev": 2}
    unconfirmed = case.post_revision(
        quote_id,
        case.revision_payload(base_rev=2, changes=unconfirmed_changes, reason="引用草稿需求"),
        key=key,
        if_match='"1"',
    )
    assert_error(unconfirmed, 409, code="requirement_not_confirmed")
    assert case.tenant_count(t.quotes, id=quote_id) == 2
    assert (
        case.audit_rows(action="quote.revised", resource_id=quote_id)[0]["details"]["revision"] == 2
    )
    assert len(case.audit_rows(action="quote.revised", resource_id=quote_id)) == 1
    assert [
        record for record in case.idempotency_rows(key=key) if record["operation"] == "quote.revise"
    ] == []


def test_compare_three_views_permissions_parameters_and_cropping(case: Scenario) -> None:
    opp, _, v1 = case.make_quote(discount="0.08")
    quote_id = str(v1["quote_id"])
    revised = case.post_revision(
        quote_id,
        case.revision_payload(reason="八折改一折"),
        key=uid(),
        if_match='"1"',
    )
    assert revised.status_code == 201, revised.text
    case.assign_reviewers_history(quote_id=quote_id, opportunity_id=opp, quote_rev=1)

    sales = case.get_compare(quote_id)
    assert sales.status_code == 200, sales.text
    sales_body: dict[str, Any] = sales.json()
    assert set(sales_body) == COMPARISON_KEYS
    assert "technical_changes" not in sales_body
    assert sales_body["quote_id"] == quote_id
    assert sales_body["opportunity_id"] == opp
    assert sales_body["from_revision"] == 1
    assert sales_body["to_revision"] == 2
    assert sales_body["old_status"] == "SUPERSEDED"
    assert sales_body["new_status"] == "DRAFT"
    assert sales_body["approval_invalidated"] is True
    assert sales_body["currency"] == "CNY"
    assert sales_body["discount_rate"] == {
        "from": "0.080000",
        "to": "0.100000",
        "delta": "0.020000",
    }
    assert sales_body["required_roles"] == {
        "from": ["technical", "finance"],
        "to": ["technical", "finance"],
    }
    assert sales_body["totals"] == {
        "budget_incl_tax": "360000.00",
        "subtotal_excl_tax": {"from": "340000.00", "to": "340000.00", "delta": "0.00"},
        "net_total": {"from": "312800.00", "to": "306000.00", "delta": "-6800.00"},
        "tax_total": {"from": "40664.00", "to": "39780.00", "delta": "-884.00"},
        "gross_total": {"from": "353464.00", "to": "345780.00", "delta": "-7684.00"},
        "over_budget_by": {"from": "0.00", "to": "0.00", "delta": "0.00"},
        "can_submit": {"from": True, "to": True},
    }
    assert [line["sku"] for line in sales_body["lines"]] == [
        "READER",
        "CTRL",
        "PLATFORM",
        "INSTALL",
    ]
    assert all(line["change"] == "changed" for line in sales_body["lines"])
    assert sales_body["lines"][0]["net"]["delta"] == "-3840.00"
    assert sales_body["lines"][3]["gross"]["delta"] == "-560.48"
    assert sales_body["added_lines"] == []
    assert sales_body["removed_lines"] == []
    assert sales_body["requirement_rev"] == {"from": 1, "to": 1}
    assert sales_body["proposal_rev"] == {"from": 1, "to": 1}
    assert sales_body["evidence_changed"] is False

    explicit = case.get_compare(quote_id, params={"from_rev": 1, "to_rev": 2})
    assert explicit.status_code == 200, explicit.text
    assert explicit.json() == sales_body

    finance = case.get_compare(quote_id, actor=case.accountant)
    assert finance.status_code == 200, finance.text
    finance_body: dict[str, Any] = finance.json()
    assert finance_body == sales_body
    assert "technical_changes" not in finance_body
    assert finance_body["totals"]["gross_total"]["to"] == "345780.00"
    assert finance_body["discount_rate"]["delta"] == "0.020000"
    assert finance_body["lines"][0]["unit_price_excl_tax"]["from"] == "800.00"

    technical = case.get_compare(quote_id, actor=case.technician)
    assert technical.status_code == 200, technical.text
    technical_body: dict[str, Any] = technical.json()
    assert set(technical_body) == COMPARISON_KEYS
    assert technical_body["discount_rate"] is None
    technical_totals = technical_body["totals"]
    assert technical_totals["budget_incl_tax"] is None
    for key in (
        "subtotal_excl_tax",
        "net_total",
        "tax_total",
        "gross_total",
        "over_budget_by",
    ):
        assert technical_totals[key] is None
    assert technical_totals["can_submit"] == {"from": True, "to": True}
    assert technical_body["quote_id"] == quote_id
    assert technical_body["opportunity_id"] == opp
    assert technical_body["from_revision"] == 1
    assert technical_body["to_revision"] == 2
    assert technical_body["old_status"] == "SUPERSEDED"
    assert technical_body["new_status"] == "DRAFT"
    assert technical_body["approval_invalidated"] is True
    assert technical_body["currency"] == "CNY"
    assert technical_body["required_roles"] == sales_body["required_roles"]
    assert technical_body["requirement_rev"] == {"from": 1, "to": 1}
    assert technical_body["proposal_rev"] == {"from": 1, "to": 1}
    assert technical_body["evidence_changed"] is False
    assert technical_body["added_lines"] == []
    assert technical_body["removed_lines"] == []
    expected_technical_lines = [
        ("READER", "门禁读头", 1, "changed", 240),
        ("CTRL", "控制器", 2, "changed", 12),
        ("PLATFORM", "统一管理平台", 3, "changed", 1),
        ("INSTALL", "安装调试", 4, "changed", 1),
    ]
    for line, (sku, name, line_no, change, qty) in zip(
        technical_body["lines"], expected_technical_lines, strict=True
    ):
        assert line["sku"] == sku
        assert line["name"] == name
        assert line["line_no"] == line_no
        assert line["change"] == change
        assert line["qty"] == {"from": qty, "to": qty, "delta": 0}
        for field_name in MONEY_FIELDS:
            assert line[field_name] is None
    technical_text = json.dumps(technical_body, ensure_ascii=False)
    assert re.search(r"\d+\.\d+", technical_text) is None
    for money_text in (
        "353464.00",
        "345780.00",
        "312800.00",
        "306000.00",
        "340000.00",
        "360000.00",
        "0.080000",
        "0.100000",
        "199603.20",
        "195264.00",
    ):
        assert money_text not in technical_text
    assert "technical_changes" not in technical_text

    unauthenticated = case.client.get(f"/v1/quotes/{quote_id}/compare")
    assert_error(unauthenticated, 401, code="unauthorized")
    assert unauthenticated.headers["WWW-Authenticate"] == "Bearer"
    assert "353464.00" not in unauthenticated.text
    assert_error(case.get_compare(quote_id, actor=case.disabled), 403, code="forbidden")
    for actor in (
        case.technician_other,
        case.accountant_other,
        case.colleague,
        case.outsider,
        case.manager,
        case.knowledge_admin,
    ):
        denied = case.get_compare(quote_id, actor=actor)
        assert_error(denied, 404, code="not_found")
        assert "353464.00" not in denied.text

    _, _, single = case.make_quote()
    single_id = str(single["quote_id"])
    single_compare = case.get_compare(single_id)
    assert_error(single_compare, 409, code="state_conflict")

    only_from = case.get_compare(quote_id, params={"from_rev": 1})
    assert_error(only_from, 422, code="invalid_request", fields=["to_rev"])
    only_to = case.get_compare(quote_id, params={"to_rev": 2})
    assert_error(only_to, 422, code="invalid_request", fields=["from_rev"])
    equal_revs = case.get_compare(quote_id, params={"from_rev": 2, "to_rev": 2})
    assert_error(equal_revs, 422, code="invalid_request", fields=["from_rev", "to_rev"])
    descending = case.get_compare(quote_id, params={"from_rev": 2, "to_rev": 1})
    assert_error(descending, 422, code="invalid_request", fields=["from_rev", "to_rev"])
    zero_from = case.get_compare(quote_id, params={"from_rev": 0, "to_rev": 2})
    assert_error(zero_from, 422, code="invalid_request", fields=["from_rev"])
    zero_to = case.get_compare(quote_id, params={"from_rev": 1, "to_rev": 0})
    assert_error(zero_to, 422, code="invalid_request", fields=["to_rev"])
    bad_type = case.get_compare(quote_id, params={"from_rev": "abc", "to_rev": 2})
    assert_error(bad_type, 422, code="invalid_request", fields=["from_rev"])
    missing_rev = case.get_compare(quote_id, params={"from_rev": 1, "to_rev": 3})
    assert_error(missing_rev, 404, code="not_found")
    missing_from_rev = case.get_compare(quote_id, params={"from_rev": 99, "to_rev": 100})
    assert_error(missing_from_rev, 404, code="not_found")

    latest_row = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=2)[0]
    assert latest_row["status"] == "DRAFT"
    assert latest_row["row_version"] == 1


def test_revision_permissions_tenant_isolation_and_idempotency(case: Scenario) -> None:
    opp, _, v1 = case.make_quote()
    quote_id = str(v1["quote_id"])
    case.assign_reviewers_history(quote_id=quote_id, opportunity_id=opp, quote_rev=1)
    reason_text = "权限与幂等测试"
    payload = case.revision_payload(reason=reason_text)
    baseline = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id)[0]
    rounds_before = case.tenant_count(t.review_rounds)
    tasks_before = case.tenant_count(t.review_tasks)
    audits_before = case.tenant_count(t.audit_events)
    lines_before = case.tenant_count(t.quote_lines)

    unauthenticated = case.client.post(
        f"/v1/quotes/{quote_id}/revisions",
        headers={"Idempotency-Key": uid(), "If-Match": '"1"'},
        json=payload,
    )
    assert_error(unauthenticated, 401, code="unauthorized")
    assert unauthenticated.headers["WWW-Authenticate"] == "Bearer"

    for actor in (case.technician, case.accountant, case.disabled):
        denied = case.post_revision(quote_id, payload, actor=actor, key=uid())
        assert_error(denied, 403, code="forbidden")
        assert reason_text not in denied.text
    for actor in (
        case.technician_other,
        case.accountant_other,
        case.colleague,
        case.outsider,
        case.manager,
        case.knowledge_admin,
    ):
        hidden = case.post_revision(quote_id, payload, actor=actor, key=uid())
        assert_error(hidden, 404, code="not_found")
        assert reason_text not in hidden.text

    missing_key = case.post_revision(quote_id, payload, key=uid(), with_key=False, if_match='"1"')
    assert_error(missing_key, 422, code="invalid_request", fields=["idempotency-key"])

    assert case.tenant_count(t.quotes, id=quote_id) == 1
    assert case.tenant_count(t.quote_lines) == lines_before == 4
    assert case.tenant_count(t.audit_events) == audits_before
    assert case.tenant_count(t.review_rounds) == rounds_before
    assert case.tenant_count(t.review_tasks) == tasks_before
    assert [
        record for record in case.idempotency_rows() if record["operation"] == "quote.revise"
    ] == []
    unchanged = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id)[0]
    assert unchanged == baseline

    key = uid()
    first = case.post_revision(quote_id, payload, key=key, if_match='"1"')
    assert first.status_code == 201, first.text
    assert first.headers["ETag"] == '"1"'
    first_body: dict[str, Any] = first.json()
    assert first_body["quote"]["revision"] == 2
    assert first_body["quote"]["content_hash"] == VECTOR_2
    assert case.tenant_count(t.quotes, id=quote_id) == 2
    assert case.tenant_count(t.quote_lines) == 8
    assert len(case.audit_rows(action="quote.created", resource_id=quote_id)) == 1
    assert len(case.audit_rows(action="quote.revised", resource_id=quote_id)) == 1
    audits_after_first = case.tenant_count(t.audit_events)
    records = [
        record for record in case.idempotency_rows(key=key) if record["operation"] == "quote.revise"
    ]
    assert len(records) == 1
    assert records[0]["route"] == REVISION_ROUTE
    assert records[0]["resource_id"] == quote_id
    assert records[0]["status_code"] == 201
    assert records[0]["response_json"] == first_body

    replay = case.post_revision(quote_id, payload, key=key, if_match='"1"')
    assert replay.status_code == 201, replay.text
    assert replay.headers["ETag"] == '"1"'
    assert replay.headers["X-Trace-ID"] != first.headers["X-Trace-ID"]
    assert replay.json() == first_body
    assert case.tenant_count(t.quotes, id=quote_id) == 2
    assert case.tenant_count(t.quote_lines) == 8
    assert case.tenant_count(t.audit_events) == audits_after_first
    assert len(case.audit_rows(action="quote.revised", resource_id=quote_id)) == 1
    rows = sorted(
        case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id), key=lambda row: row["rev"]
    )
    assert rows[0]["status"] == "SUPERSEDED"
    assert rows[0]["row_version"] == 2
    assert rows[1]["status"] == "DRAFT"
    assert rows[1]["row_version"] == 1
    assert (
        len([record for record in case.idempotency_rows() if record["operation"] == "quote.revise"])
        == 1
    )

    conflict_discount = case.post_revision(
        quote_id,
        {
            "base_rev": 1,
            "changes": {"discount_requested": "0.05"},
            "reason": reason_text,
        },
        key=key,
        if_match='"1"',
    )
    assert_error(conflict_discount, 409, code="idempotency_conflict")
    conflict_reason = case.post_revision(
        quote_id,
        {
            "base_rev": 1,
            "changes": {"discount_requested": "0.10"},
            "reason": "其他修订理由",
        },
        key=key,
        if_match='"1"',
    )
    assert_error(conflict_reason, 409, code="idempotency_conflict")
    assert case.tenant_count(t.quotes, id=quote_id) == 2
    assert case.tenant_count(t.quote_lines) == 8
    assert case.tenant_count(t.audit_events) == audits_after_first
    assert len(case.audit_rows(action="quote.revised", resource_id=quote_id)) == 1


def test_revision_concurrent_requests_only_one_wins(case: Scenario) -> None:
    _, _, v1 = case.make_quote()
    quote_id = str(v1["quote_id"])
    payload = case.revision_payload(reason="并发修订")
    key_a = uid()
    key_b = uid()
    barrier = Barrier(2, timeout=15)

    def send(key: str) -> Response:
        barrier.wait()
        return case.post_revision(quote_id, payload, key=key, if_match='"1"')

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(send, key) for key in (key_a, key_b)]
        responses = [future.result(timeout=30) for future in futures]

    assert sorted(response.status_code for response in responses) == [201, 412]
    winner = next(response for response in responses if response.status_code == 201)
    loser = next(response for response in responses if response.status_code == 412)
    assert_error(loser, 412, code="version_mismatch")
    assert winner.headers["ETag"] == '"1"'
    winner_body: dict[str, Any] = winner.json()
    assert winner_body["quote"]["revision"] == 2
    assert winner_body["quote"]["status"] == "DRAFT"
    assert winner_body["quote"]["content_hash"] == VECTOR_2
    assert winner_body["quote"]["gross_total"] == "345780.00"

    rows = sorted(
        case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id), key=lambda row: row["rev"]
    )
    assert len(rows) == 2
    assert rows[0]["rev"] == 1
    assert rows[0]["status"] == "SUPERSEDED"
    assert rows[0]["superseded_by_rev"] == 2
    assert rows[0]["row_version"] == 2
    assert rows[1]["rev"] == 2
    assert rows[1]["base_rev"] == 1
    assert rows[1]["status"] == "DRAFT"
    assert rows[1]["row_version"] == 1
    assert rows[1]["content_hash"] == VECTOR_2
    assert case.tenant_count(t.quote_lines, quote_id=quote_id) == 8
    assert len(case.audit_rows(action="quote.created", resource_id=quote_id)) == 1
    assert len(case.audit_rows(action="quote.revised", resource_id=quote_id)) == 1
    records = [
        record for record in case.idempotency_rows() if record["operation"] == "quote.revise"
    ]
    assert len(records) == 1
    assert records[0]["key"] in {key_a, key_b}
    assert records[0]["status_code"] == 201
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0


def test_revision_audit_failure_rolls_back_all_and_key_is_reusable(
    case: Scenario,
) -> None:
    _, _, v1 = case.make_quote()
    quote_id = str(v1["quote_id"])
    key = uid()
    payload = case.revision_payload(reason="审计故障回滚")
    with patch(
        "pilot.application.audit.record_audit",
        side_effect=SQLAlchemyError("private-audit-detail"),
    ):
        failed = case.post_revision(quote_id, payload, key=key, if_match='"1"')
    error = assert_error(failed, 503, code="service_unavailable")
    assert error["retryable"] is True
    assert "private-audit-detail" not in failed.text
    rows = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id)
    assert len(rows) == 1
    assert rows[0]["status"] == "DRAFT"
    assert rows[0]["row_version"] == 1
    assert rows[0]["superseded_by_rev"] is None
    assert rows[0]["content_hash"] == VECTOR_1
    assert rows[0]["gross_total"] == Decimal("353464.00")
    assert case.tenant_count(t.quote_lines, quote_id=quote_id) == 4
    assert len(case.audit_rows(action="quote.created", resource_id=quote_id)) == 1
    assert case.audit_rows(action="quote.revised", resource_id=quote_id) == []
    assert [
        record for record in case.idempotency_rows(key=key) if record["operation"] == "quote.revise"
    ] == []
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0

    retried = case.post_revision(quote_id, payload, key=key, if_match='"1"')
    assert retried.status_code == 201, retried.text
    body: dict[str, Any] = retried.json()
    assert body["quote"]["revision"] == 2
    assert body["quote"]["status"] == "DRAFT"
    assert body["quote"]["content_hash"] == VECTOR_2
    assert body["quote"]["gross_total"] == "345780.00"
    rows_after = sorted(
        case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id), key=lambda row: row["rev"]
    )
    assert len(rows_after) == 2
    assert rows_after[0]["status"] == "SUPERSEDED"
    assert rows_after[0]["row_version"] == 2
    assert case.tenant_count(t.quote_lines, quote_id=quote_id) == 8
    assert len(case.audit_rows(action="quote.revised", resource_id=quote_id)) == 1
    records = [
        record for record in case.idempotency_rows(key=key) if record["operation"] == "quote.revise"
    ]
    assert len(records) == 1
    assert records[0]["status_code"] == 201
    assert records[0]["response_json"] == body


def test_submission_guard_state_matrix_preconditions_and_price_window(
    case: Scenario,
) -> None:
    _, _, v1 = case.make_quote()
    quote_id = str(v1["quote_id"])
    actor = Member(case.tenant, case.owner, "sales")

    def guard_problem(
        *,
        trace_id: str = "",
        revision: int | None = None,
        expected_revision: int | None = None,
        expected_content_hash: str | None = None,
        expected_row_version: int | None = None,
    ) -> Problem:
        with case.db.begin() as conn:
            with pytest.raises(Problem) as exc:
                lifecycle.assert_quote_submittable(
                    conn,
                    actor,
                    quote_id,
                    trace_id=trace_id,
                    revision=revision,
                    expected_revision=expected_revision,
                    expected_content_hash=expected_content_hash,
                    expected_row_version=expected_row_version,
                )
        return exc.value

    with case.db.begin() as conn:
        locked = lifecycle.assert_quote_submittable(conn, actor, quote_id)
        assert locked["id"] == quote_id
        assert int(locked["rev"]) == 1
        assert locked["status"] == "DRAFT"
        assert int(locked["row_version"]) == 1
    with case.db.begin() as conn:
        locked_expected = lifecycle.assert_quote_submittable(
            conn,
            actor,
            quote_id,
            expected_revision=1,
            expected_content_hash=VECTOR_1,
            expected_row_version=1,
        )
        assert locked_expected["id"] == quote_id

    problem = guard_problem(expected_row_version=2)
    assert problem.status == 412
    assert problem.code == "version_mismatch"
    problem = guard_problem(expected_revision=2)
    assert problem.status == 412
    assert problem.code == "version_mismatch"
    problem = guard_problem(expected_content_hash="0" * 64)
    assert problem.status == 412
    assert problem.code == "content_hash_mismatch"
    problem = guard_problem(revision=2)
    assert problem.status == 409
    assert problem.code == "version_superseded"

    missing_quote = f"Q-{uid()}"
    with case.db.begin() as conn:
        with pytest.raises(Problem) as exc:
            lifecycle.assert_quote_submittable(conn, actor, missing_quote)
    assert exc.value.status == 404
    assert exc.value.code == "not_found"

    status_matrix = {
        "SUPERSEDED": "version_superseded",
        "REJECTED": "quote_rejected",
        "EXPIRED": "quote_expired",
        "CANCELLED": "state_conflict",
        "DELIVERED": "state_conflict",
        "IN_REVIEW": "state_conflict",
        "APPROVED": "state_conflict",
    }
    for index, (status, expected_code) in enumerate(status_matrix.items(), start=1):
        with case.db.begin() as conn:
            conn.execute(
                update(t.quotes)
                .where(t.quotes.c.tenant_id == case.tenant, t.quotes.c.id == quote_id)
                .values(
                    status=status,
                    superseded_by_rev=2 if status == "SUPERSEDED" else None,
                    row_version=1 + index,
                    updated_at=func.now(),
                )
            )
        problem = guard_problem()
        assert problem.status == 409, status
        assert problem.code == expected_code, status
        assert problem.retryable is False
        assert case.tenant_count(t.review_rounds) == 0
        assert case.tenant_count(t.review_tasks) == 0
        assert len(case.audit_rows(action="quote.created", resource_id=quote_id)) == 1
        assert len(case.audit_rows(action="review.submitted")) == 0

    with case.db.begin() as conn:
        conn.execute(
            update(t.quotes)
            .where(t.quotes.c.tenant_id == case.tenant, t.quotes.c.id == quote_id)
            .values(status="DRAFT", superseded_by_rev=None, row_version=20, updated_at=func.now())
        )
        _set_price_window(conn, case.tenant, "expired")
    problem = guard_problem()
    assert problem.status == 409
    assert problem.code == "price_expired"
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0
    with case.db.begin() as conn:
        _set_price_window(conn, case.tenant, "valid")
    with case.db.begin() as conn:
        locked_again = lifecycle.assert_quote_submittable(conn, actor, quote_id)
        assert locked_again["status"] == "DRAFT"
        assert int(locked_again["row_version"]) == 20
    assert len(case.audit_rows(action="quote.created", resource_id=quote_id)) == 1
    assert len(case.audit_rows(action="quote.expired", resource_id=quote_id)) == 0
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0


def test_lazy_expiry_get_expires_draft_once(case: Scenario) -> None:
    _, _, v1 = case.make_quote()
    quote_id = str(v1["quote_id"])
    with case.db.begin() as conn:
        conn.execute(
            text(
                "UPDATE quotes SET created_at = now() - interval '40 days', "
                "updated_at = now() - interval '40 days', "
                "valid_until = now() - interval '10 days' "
                "WHERE tenant_id = :tenant_id AND id = :quote_id AND rev = 1"
            ),
            {"tenant_id": case.tenant, "quote_id": quote_id},
        )

    first = case.get_quote(quote_id)
    assert first.status_code == 200, first.text
    assert first.headers["ETag"] == '"2"'
    body: dict[str, Any] = first.json()
    assert body["status"] == "EXPIRED"
    assert body["revision"] == 1
    assert body["row_version"] == 2
    assert body["discount_rate"] == "0.080000"
    assert body["gross_total"] == "353464.00"
    assert body["content_hash"] == VECTOR_1
    row = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=1)[0]
    assert row["status"] == "EXPIRED"
    assert row["row_version"] == 2
    audits = case.audit_rows(action="quote.expired", resource_id=quote_id)
    assert len(audits) == 1
    audit = audits[0]
    assert audit["actor_id"] == case.owner
    assert audit["trace_id"] == first.headers["X-Trace-ID"]
    assert set(audit["details"]) == {"revision", "cause", "expired_at"}
    assert audit["details"]["revision"] == 1
    assert audit["details"]["cause"] == "quote_validity"
    assert str(audit["details"]["expired_at"]).endswith("Z")
    assert case.audit_rows(action="review.round_expired") == []
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0

    second = case.get_quote(quote_id)
    assert second.status_code == 200, second.text
    assert second.headers["ETag"] == '"2"'
    second_body: dict[str, Any] = second.json()
    assert second_body["status"] == "EXPIRED"
    assert second_body["revision"] == 1
    assert second_body["row_version"] == 2
    row_after = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=1)[0]
    assert row_after["row_version"] == 2
    assert row_after["updated_at"] == row["updated_at"]
    assert len(case.audit_rows(action="quote.expired", resource_id=quote_id)) == 1


def test_lazy_expiry_guard_commits_expiry_on_same_connection(case: Scenario) -> None:
    _, _, v1 = case.make_quote()
    quote_id = str(v1["quote_id"])
    case.expire_quote_clock(quote_id)
    actor = Member(case.tenant, case.owner, "sales")
    with case.db.begin() as conn:
        with pytest.raises(Problem) as exc:
            lifecycle.assert_quote_submittable(conn, actor, quote_id, trace_id="guard-lazy-trace")
        assert exc.value.status == 409
        assert exc.value.code == "quote_expired"

    row = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=1)[0]
    assert row["status"] == "EXPIRED"
    assert row["row_version"] == 2
    audits = case.audit_rows(action="quote.expired", resource_id=quote_id)
    assert len(audits) == 1
    assert audits[0]["details"]["cause"] == "quote_validity"
    assert audits[0]["details"]["revision"] == 1
    assert audits[0]["trace_id"] == "guard-lazy-trace"
    assert audits[0]["actor_id"] == case.owner
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0

    with case.db.begin() as conn:
        with pytest.raises(Problem) as second_exc:
            lifecycle.assert_quote_submittable(conn, actor, quote_id, trace_id="guard-lazy-trace-2")
        assert second_exc.value.status == 409
        assert second_exc.value.code == "quote_expired"
    row_after = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=1)[0]
    assert row_after["status"] == "EXPIRED"
    assert row_after["row_version"] == 2
    assert row_after["updated_at"] == row["updated_at"]
    audits_after = case.audit_rows(action="quote.expired", resource_id=quote_id)
    assert len(audits_after) == 1
    assert audits_after[0]["trace_id"] == "guard-lazy-trace"


def test_submission_guard_preconditions_take_priority_over_expired_quote(
    case: Scenario,
) -> None:
    _, _, v1 = case.make_quote()
    expired_quote_id = str(v1["quote_id"])
    case.expire_quote_clock(expired_quote_id)
    before = case.fetch(t.quotes, tenant_id=case.tenant, id=expired_quote_id, rev=1)[0]
    actor = Member(case.tenant, case.owner, "sales")

    def guard_problem(
        *,
        expected_row_version: int | None = None,
        expected_revision: int | None = None,
        expected_content_hash: str | None = None,
    ) -> Problem:
        with case.db.begin() as conn:
            with pytest.raises(Problem) as exc:
                lifecycle.assert_quote_submittable(
                    conn,
                    actor,
                    expired_quote_id,
                    expected_row_version=expected_row_version,
                    expected_revision=expected_revision,
                    expected_content_hash=expected_content_hash,
                )
        return exc.value

    def assert_unchanged_draft() -> None:
        after = case.fetch(t.quotes, tenant_id=case.tenant, id=expired_quote_id, rev=1)[0]
        assert after == before
        assert after["status"] == "DRAFT"
        assert after["row_version"] == 1
        assert case.audit_rows(action="quote.expired", resource_id=expired_quote_id) == []

    problem = guard_problem(expected_row_version=99)
    assert problem.status == 412
    assert problem.code == "version_mismatch"
    assert_unchanged_draft()
    problem = guard_problem(expected_revision=99)
    assert problem.status == 412
    assert problem.code == "version_mismatch"
    assert_unchanged_draft()
    problem = guard_problem(expected_content_hash="0" * 64)
    assert problem.status == 412
    assert problem.code == "content_hash_mismatch"
    assert_unchanged_draft()

    _, _, second_v1 = case.make_quote()
    second_quote_id = str(second_v1["quote_id"])
    revision = case.post_revision(
        second_quote_id,
        case.revision_payload(reason="构造过期的最新版本"),
        key=uid(),
        if_match='"1"',
    )
    assert revision.status_code == 201, revision.text
    case.expire_quote_clock(second_quote_id, rev=2)
    before_v2 = case.fetch(t.quotes, tenant_id=case.tenant, id=second_quote_id, rev=2)[0]
    assert before_v2["status"] == "DRAFT"
    assert before_v2["row_version"] == 1
    with case.db.begin() as conn:
        with pytest.raises(Problem) as old_exc:
            lifecycle.assert_quote_submittable(conn, actor, second_quote_id, revision=1)
    assert old_exc.value.status == 409
    assert old_exc.value.code == "version_superseded"
    after_v2 = case.fetch(t.quotes, tenant_id=case.tenant, id=second_quote_id, rev=2)[0]
    assert after_v2 == before_v2
    assert after_v2["status"] == "DRAFT"
    assert after_v2["row_version"] == 1
    assert case.audit_rows(action="quote.expired", resource_id=second_quote_id) == []


def test_submission_guard_requires_sales_owner_before_lazy_expiry(case: Scenario) -> None:
    _, _, v1 = case.make_quote()
    quote_id = str(v1["quote_id"])
    case.expire_quote_clock(quote_id)
    before = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=1)[0]
    actors = [
        Member(case.tenant, case.colleague, "sales"),
        Member(case.tenant, case.technician, "technical"),
        Member(case.tenant, case.accountant, "finance"),
        Member(case.tenant, case.manager, "product_manager"),
        Member(case.tenant, case.knowledge_admin, "knowledge_admin"),
        Member(case.other, case.outsider, "sales"),
    ]
    for actor in actors:
        with case.db.begin() as conn:
            with pytest.raises(Problem) as exc:
                lifecycle.assert_quote_submittable(conn, actor, quote_id, trace_id="owner-gate")
        assert exc.value.status == 404, actor
        assert exc.value.code == "not_found", actor
        after = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=1)[0]
        assert after == before
        assert after["status"] == "DRAFT"
        assert after["row_version"] == 1
        assert case.audit_rows(action="quote.expired", resource_id=quote_id) == []
        assert case.tenant_count(t.review_rounds) == 0
        assert case.tenant_count(t.review_tasks) == 0


def test_submission_guard_expiry_rolls_back_placeholder_without_deadlock(
    case: Scenario,
) -> None:
    opp, _, v1 = case.make_quote()
    quote_id = str(v1["quote_id"])
    case.expire_quote_clock(quote_id)
    actor = Member(case.tenant, case.owner, "sales")
    placeholder_key = uid()
    with case.db.begin() as conn:
        conn.execute(
            select(t.opportunities.c.id)
            .where(
                t.opportunities.c.tenant_id == case.tenant,
                t.opportunities.c.id == opp,
            )
            .with_for_update()
        )
        conn.execute(
            select(t.quotes.c.rev)
            .where(
                t.quotes.c.tenant_id == case.tenant,
                t.quotes.c.id == quote_id,
                t.quotes.c.rev == 1,
            )
            .with_for_update()
        )
        conn.execute(
            t.idempotency_records.insert().values(
                tenant_id=case.tenant,
                actor_id=case.owner,
                operation="quote.revise",
                route=REVISION_ROUTE,
                resource_id=quote_id,
                key=placeholder_key,
                request_hash="0" * 64,
            )
        )
        with pytest.raises(Problem) as exc:
            lifecycle.assert_quote_submittable(conn, actor, quote_id, trace_id="h1-prelock-trace")
    assert exc.value.status == 409
    assert exc.value.code == "quote_expired"

    assert case.fetch(t.idempotency_records, tenant_id=case.tenant, key=placeholder_key) == []
    row = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=1)[0]
    assert row["status"] == "EXPIRED"
    assert row["row_version"] == 2
    assert row["superseded_by_rev"] is None
    assert row["content_hash"] == VECTOR_1
    assert row["gross_total"] == Decimal("353464.00")
    audits = case.audit_rows(action="quote.expired", resource_id=quote_id)
    assert len(audits) == 1
    audit = audits[0]
    assert audit["actor_id"] == case.owner
    assert audit["trace_id"] == "h1-prelock-trace"
    assert set(audit["details"]) == {"revision", "cause", "expired_at"}
    assert audit["details"]["revision"] == 1
    assert audit["details"]["cause"] == "quote_validity"
    assert str(audit["details"]["expired_at"]).endswith("Z")
    assert len(case.audit_rows(action="quote.created", resource_id=quote_id)) == 1
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0

    with case.db.begin() as conn:
        with pytest.raises(Problem) as second_exc:
            lifecycle.assert_quote_submittable(conn, actor, quote_id, trace_id="h1-prelock-trace-2")
        assert second_exc.value.status == 409
        assert second_exc.value.code == "quote_expired"
    row_after = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=1)[0]
    assert row_after["status"] == "EXPIRED"
    assert row_after["row_version"] == 2
    assert row_after["updated_at"] == row["updated_at"]
    audits_after = case.audit_rows(action="quote.expired", resource_id=quote_id)
    assert len(audits_after) == 1
    assert audits_after[0]["trace_id"] == "h1-prelock-trace"


def test_revision_discount_out_of_range_precedes_idempotency_replay(case: Scenario) -> None:
    _, _, v1 = case.make_quote()
    quote_id = str(v1["quote_id"])
    key = uid()
    original_payload = case.revision_payload(reason="首次成功修订")
    first = case.post_revision(quote_id, original_payload, key=key, if_match='"1"')
    assert first.status_code == 201, first.text
    assert first.headers["ETag"] == '"1"'
    first_body: dict[str, Any] = first.json()
    audits_after_first = case.tenant_count(t.audit_events)
    records_after_first = [
        record for record in case.idempotency_rows(key=key) if record["operation"] == "quote.revise"
    ]
    assert len(records_after_first) == 1
    assert records_after_first[0]["response_json"] == first_body

    invalid_payload: dict[str, object] = {
        "base_rev": 2,
        "changes": {"discount_requested": "0.1001"},
        "reason": "复用幂等键但折扣越界",
    }
    rejected = case.post_revision(quote_id, invalid_payload, key=key, if_match='"1"')
    error = assert_error(rejected, 422, code="discount_out_of_range", fields=["discount_requested"])
    assert error["retryable"] is False
    assert "0.1001" not in rejected.text
    rows = sorted(
        case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id), key=lambda row: row["rev"]
    )
    assert len(rows) == 2
    assert rows[0]["status"] == "SUPERSEDED"
    assert rows[0]["row_version"] == 2
    assert rows[1]["status"] == "DRAFT"
    assert rows[1]["discount_rate"] == Decimal("0.100000")
    assert rows[1]["row_version"] == 1
    assert rows[1]["content_hash"] == VECTOR_2
    assert case.tenant_count(t.quote_lines, quote_id=quote_id) == 8
    assert case.tenant_count(t.audit_events) == audits_after_first
    assert len(case.audit_rows(action="quote.revised", resource_id=quote_id)) == 1
    records = [
        record for record in case.idempotency_rows(key=key) if record["operation"] == "quote.revise"
    ]
    assert len(records) == 1
    assert records[0]["status_code"] == 201
    assert records[0]["response_json"] == first_body

    replay = case.post_revision(quote_id, original_payload, key=key, if_match='"1"')
    assert replay.status_code == 201, replay.text
    assert replay.headers["ETag"] == '"1"'
    assert replay.json() == first_body
    assert case.tenant_count(t.quotes, id=quote_id) == 2
    assert case.tenant_count(t.quote_lines, quote_id=quote_id) == 8
    assert case.tenant_count(t.audit_events) == audits_after_first


def test_compare_triggers_lazy_expiry_and_audits_once(case: Scenario) -> None:
    _, _, v1 = case.make_quote()
    quote_id = str(v1["quote_id"])
    revision = case.post_revision(
        quote_id,
        case.revision_payload(reason="构造两版本比较"),
        key=uid(),
        if_match='"1"',
    )
    assert revision.status_code == 201, revision.text
    case.expire_quote_clock(quote_id, rev=2)

    response = case.get_compare(quote_id)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    assert body["quote_id"] == quote_id
    assert body["from_revision"] == 1
    assert body["to_revision"] == 2
    assert body["old_status"] == "SUPERSEDED"
    assert body["new_status"] == "EXPIRED"
    assert body["approval_invalidated"] is False
    assert body["totals"]["gross_total"]["to"] == "345780.00"
    v1_row = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=1)[0]
    assert v1_row["status"] == "SUPERSEDED"
    assert v1_row["row_version"] == 2
    v2_row = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=2)[0]
    assert v2_row["status"] == "EXPIRED"
    assert v2_row["row_version"] == 2
    audits = case.audit_rows(action="quote.expired", resource_id=quote_id)
    assert len(audits) == 1
    audit = audits[0]
    assert audit["actor_id"] == case.owner
    assert audit["trace_id"] == response.headers["X-Trace-ID"]
    assert set(audit["details"]) == {"revision", "cause", "expired_at"}
    assert audit["details"]["revision"] == 2
    assert audit["details"]["cause"] == "quote_validity"
    assert str(audit["details"]["expired_at"]).endswith("Z")
    assert case.audit_rows(action="review.round_expired") == []

    second = case.get_compare(quote_id)
    assert second.status_code == 200, second.text
    assert second.json()["new_status"] == "EXPIRED"
    v2_row_after = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=2)[0]
    assert v2_row_after["status"] == "EXPIRED"
    assert v2_row_after["row_version"] == 2
    assert v2_row_after["updated_at"] == v2_row["updated_at"]
    audits_after = case.audit_rows(action="quote.expired", resource_id=quote_id)
    assert len(audits_after) == 1
    assert audits_after[0]["trace_id"] == response.headers["X-Trace-ID"]


def test_revision_triggers_lazy_expiry_for_expired_in_review_round(case: Scenario) -> None:
    opp, _, v1 = case.make_quote()
    quote_id = str(v1["quote_id"])
    now = datetime.now(UTC)
    case.set_quote_state(
        quote_id,
        1,
        status="IN_REVIEW",
        row_version=2,
        submitted_by=case.owner,
        submitted_at=now,
    )
    round_id = case.make_round(
        quote_id=quote_id,
        quote_rev=1,
        content_hash=VECTOR_1,
        status="PENDING",
        created_at=now - timedelta(days=3),
        deadline_at=now - timedelta(days=1),
    )
    task_ids = [
        case.make_task(
            round_id=round_id,
            quote_id=quote_id,
            quote_rev=1,
            opportunity_id=opp,
            assignee_id=actor,
            required_role=role,
            status="PENDING",
            deadline_at=now - timedelta(days=1),
        )
        for actor, role in ((case.technician, "technical"), (case.accountant, "finance"))
    ]
    response = case.post_revision(
        quote_id,
        {
            "base_rev": 1,
            "changes": {"discount_requested": "0.10"},
            "reason": "轮次超时后修订",
        },
        key=uid(),
        if_match='"2"',
    )
    assert response.status_code == 201, response.text
    assert response.headers["ETag"] == '"1"'
    body: dict[str, Any] = response.json()
    assert body["approval_invalidated"] is False
    assert body["quote"]["revision"] == 2
    assert body["quote"]["status"] == "DRAFT"
    assert body["quote"]["content_hash"] == VECTOR_2
    assert body["quote"]["gross_total"] == "345780.00"
    assert body["comparison"]["old_status"] == "EXPIRED"
    assert body["comparison"]["new_status"] == "DRAFT"
    assert body["comparison"]["approval_invalidated"] is False

    v1_row = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=1)[0]
    assert v1_row["status"] == "EXPIRED"
    assert v1_row["superseded_by_rev"] == 2
    assert v1_row["row_version"] == 4
    assert v1_row["content_hash"] == VECTOR_1
    v2_row = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=2)[0]
    assert v2_row["status"] == "DRAFT"
    assert v2_row["base_rev"] == 1
    assert v2_row["row_version"] == 1
    assert v2_row["content_hash"] == VECTOR_2
    round_row = case.fetch(t.review_rounds, tenant_id=case.tenant, id=round_id)[0]
    assert round_row["status"] == "EXPIRED"
    assert round_row["resolved_at"] is not None
    assert round_row["row_version"] == 2
    for task_id in task_ids:
        task_row = case.fetch(t.review_tasks, tenant_id=case.tenant, id=task_id)[0]
        assert task_row["status"] == "EXPIRED"
        assert task_row["decided_at"] is None
        assert task_row["row_version"] == 2

    round_audits = case.audit_rows(action="review.round_expired", resource_id=round_id)
    assert len(round_audits) == 1
    round_audit = round_audits[0]
    assert round_audit["actor_id"] == case.owner
    assert round_audit["trace_id"] == response.headers["X-Trace-ID"]
    assert set(round_audit["details"]) == {
        "quote_id",
        "quote_rev",
        "round_no",
        "cause",
        "expired_at",
    }
    assert round_audit["details"]["quote_id"] == quote_id
    assert round_audit["details"]["quote_rev"] == 1
    assert round_audit["details"]["round_no"] == 1
    assert round_audit["details"]["cause"] == "deadline"
    assert str(round_audit["details"]["expired_at"]).endswith("Z")
    quote_audits = case.audit_rows(action="quote.expired", resource_id=quote_id)
    assert len(quote_audits) == 1
    quote_audit = quote_audits[0]
    assert quote_audit["actor_id"] == case.owner
    assert quote_audit["trace_id"] == response.headers["X-Trace-ID"]
    assert set(quote_audit["details"]) == {"revision", "cause", "expired_at"}
    assert quote_audit["details"]["revision"] == 1
    assert quote_audit["details"]["cause"] == "round_timeout"
    assert str(quote_audit["details"]["expired_at"]).endswith("Z")
    assert case.audit_rows(action="review.round_cancelled") == []
    revised_audits = case.audit_rows(action="quote.revised", resource_id=quote_id)
    assert len(revised_audits) == 1
    assert revised_audits[0]["trace_id"] == response.headers["X-Trace-ID"]
    assert revised_audits[0]["details"] == {
        "opportunity_id": opp,
        "base_revision": 1,
        "revision": 2,
        "content_hash": VECTOR_2,
        "discount_rate": "0.100000",
        "gross_total": "345780.00",
        "approval_invalidated": False,
    }


def test_revision_replay_by_disabled_member_is_forbidden(case: Scenario) -> None:
    _, _, v1 = case.make_quote()
    quote_id = str(v1["quote_id"])
    key = uid()
    payload = case.revision_payload(reason="停用后重放测试")
    first = case.post_revision(quote_id, payload, key=key, if_match='"1"')
    assert first.status_code == 201, first.text
    first_body: dict[str, Any] = first.json()
    audits_before = case.tenant_count(t.audit_events)
    with case.db.begin() as conn:
        conn.execute(
            update(t.memberships)
            .where(
                t.memberships.c.tenant_id == case.tenant,
                t.memberships.c.user_id == case.owner,
            )
            .values(active=False)
        )

    replay = case.post_revision(quote_id, payload, key=key, if_match='"1"')
    error = assert_error(replay, 403, code="forbidden")
    assert error["retryable"] is False
    assert "345780.00" not in replay.text
    assert "content_hash" not in replay.text
    assert VECTOR_2 not in replay.text
    assert first_body["quote"]["content_hash"] == VECTOR_2
    assert case.tenant_count(t.quotes, id=quote_id) == 2
    assert case.tenant_count(t.quote_lines, quote_id=quote_id) == 8
    assert case.tenant_count(t.audit_events) == audits_before
    assert len(case.audit_rows(action="quote.revised", resource_id=quote_id)) == 1
    records = [
        record for record in case.idempotency_rows(key=key) if record["operation"] == "quote.revise"
    ]
    assert len(records) == 1
    assert records[0]["status_code"] == 201
    rows = sorted(
        case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id), key=lambda row: row["rev"]
    )
    assert rows[0]["status"] == "SUPERSEDED"
    assert rows[0]["row_version"] == 2
    assert rows[1]["status"] == "DRAFT"
    assert rows[1]["row_version"] == 1


def test_revision_concurrent_same_key_returns_identical_201(case: Scenario) -> None:
    _, _, v1 = case.make_quote()
    quote_id = str(v1["quote_id"])
    key = uid()
    payload = case.revision_payload(reason="同键并发修订")
    barrier = Barrier(2, timeout=15)

    def send() -> Response:
        barrier.wait()
        return case.post_revision(quote_id, payload, key=key, if_match='"1"')

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(send), pool.submit(send)]
        responses = [future.result(timeout=30) for future in futures]

    assert [response.status_code for response in responses] == [201, 201]
    bodies = [response.json() for response in responses]
    assert bodies[0] == bodies[1]
    assert [response.headers["ETag"] for response in responses] == ['"1"', '"1"']
    assert all(response.headers["X-Trace-ID"] for response in responses)
    body = bodies[0]
    assert body["quote"]["revision"] == 2
    assert body["quote"]["status"] == "DRAFT"
    assert body["quote"]["content_hash"] == VECTOR_2
    assert body["quote"]["gross_total"] == "345780.00"

    rows = sorted(
        case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id), key=lambda row: row["rev"]
    )
    assert len(rows) == 2
    assert rows[0]["rev"] == 1
    assert rows[0]["status"] == "SUPERSEDED"
    assert rows[0]["superseded_by_rev"] == 2
    assert rows[0]["row_version"] == 2
    assert rows[1]["rev"] == 2
    assert rows[1]["base_rev"] == 1
    assert rows[1]["status"] == "DRAFT"
    assert rows[1]["row_version"] == 1
    assert rows[1]["content_hash"] == VECTOR_2
    assert case.tenant_count(t.quote_lines, quote_id=quote_id) == 8
    assert len(case.audit_rows(action="quote.created", resource_id=quote_id)) == 1
    assert len(case.audit_rows(action="quote.revised", resource_id=quote_id)) == 1
    records = [
        record for record in case.idempotency_rows(key=key) if record["operation"] == "quote.revise"
    ]
    assert len(records) == 1
    assert records[0]["status_code"] == 201
    assert records[0]["response_json"] == body


def test_lazy_expiry_in_review_round_deadline_expires_round_tasks_and_quote(
    case: Scenario,
) -> None:
    opp, _, v1 = case.make_quote()
    quote_id = str(v1["quote_id"])
    now = datetime.now(UTC)
    case.set_quote_state(
        quote_id,
        1,
        status="IN_REVIEW",
        row_version=2,
        submitted_by=case.owner,
        submitted_at=now,
    )
    round_id = case.make_round(
        quote_id=quote_id,
        quote_rev=1,
        content_hash=VECTOR_1,
        status="PENDING",
        created_at=now - timedelta(days=3),
        deadline_at=now - timedelta(days=1),
    )
    task_ids = [
        case.make_task(
            round_id=round_id,
            quote_id=quote_id,
            quote_rev=1,
            opportunity_id=opp,
            assignee_id=actor,
            required_role=role,
            status="PENDING",
            deadline_at=now - timedelta(days=1),
        )
        for actor, role in ((case.technician, "technical"), (case.accountant, "finance"))
    ]

    response = case.get_quote(quote_id)
    assert response.status_code == 200, response.text
    assert response.headers["ETag"] == '"3"'
    body: dict[str, Any] = response.json()
    assert body["status"] == "EXPIRED"
    assert body["revision"] == 1
    assert body["row_version"] == 3

    quote_row = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=1)[0]
    assert quote_row["status"] == "EXPIRED"
    assert quote_row["row_version"] == 3
    round_row = case.fetch(t.review_rounds, tenant_id=case.tenant, id=round_id)[0]
    assert round_row["status"] == "EXPIRED"
    assert round_row["resolved_at"] is not None
    assert round_row["row_version"] == 2
    for task_id in task_ids:
        task_row = case.fetch(t.review_tasks, tenant_id=case.tenant, id=task_id)[0]
        assert task_row["status"] == "EXPIRED"
        assert task_row["decided_at"] is None
        assert task_row["row_version"] == 2

    round_audits = case.audit_rows(action="review.round_expired", resource_id=round_id)
    assert len(round_audits) == 1
    round_audit = round_audits[0]
    assert round_audit["actor_id"] == case.owner
    assert round_audit["trace_id"] == response.headers["X-Trace-ID"]
    assert set(round_audit["details"]) == {
        "quote_id",
        "quote_rev",
        "round_no",
        "cause",
        "expired_at",
    }
    assert round_audit["details"]["quote_id"] == quote_id
    assert round_audit["details"]["quote_rev"] == 1
    assert round_audit["details"]["round_no"] == 1
    assert round_audit["details"]["cause"] == "deadline"
    assert str(round_audit["details"]["expired_at"]).endswith("Z")
    quote_audits = case.audit_rows(action="quote.expired", resource_id=quote_id)
    assert len(quote_audits) == 1
    quote_audit = quote_audits[0]
    assert quote_audit["actor_id"] == case.owner
    assert quote_audit["trace_id"] == response.headers["X-Trace-ID"]
    assert set(quote_audit["details"]) == {"revision", "cause", "expired_at"}
    assert quote_audit["details"]["revision"] == 1
    assert quote_audit["details"]["cause"] == "round_timeout"
    assert str(quote_audit["details"]["expired_at"]).endswith("Z")

    second = case.get_quote(quote_id)
    assert second.status_code == 200, second.text
    assert second.headers["ETag"] == '"3"'
    second_body: dict[str, Any] = second.json()
    assert second_body["status"] == "EXPIRED"
    assert second_body["row_version"] == 3
    quote_row_after = case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=1)[0]
    assert quote_row_after["row_version"] == 3
    round_row_after = case.fetch(t.review_rounds, tenant_id=case.tenant, id=round_id)[0]
    assert round_row_after["status"] == "EXPIRED"
    assert round_row_after["row_version"] == 2
    for task_id in task_ids:
        task_row = case.fetch(t.review_tasks, tenant_id=case.tenant, id=task_id)[0]
        assert task_row["status"] == "EXPIRED"
        assert task_row["row_version"] == 2
    assert len(case.audit_rows(action="review.round_expired", resource_id=round_id)) == 1
    assert len(case.audit_rows(action="quote.expired", resource_id=quote_id)) == 1


def test_submission_rechecks_expiry_after_transaction_start(case: Scenario) -> None:
    _, _, v1 = case.make_quote()
    quote_id = str(v1["quote_id"])
    actor = Member(case.tenant, case.owner, "sales")
    with case.db.begin() as conn:
        started = conn.scalar(text("SELECT now()"))
        # Set the boundary on another connection so guard rollback cannot undo it.
        with case.db.begin() as writer:
            deadline = writer.scalar(
                text(
                    "UPDATE quotes SET valid_until = clock_timestamp() "
                    "WHERE tenant_id = :tenant AND id = :qid AND rev = 1 RETURNING valid_until"
                ),
                {"tenant": case.tenant, "qid": quote_id},
            )
        assert started < deadline <= conn.scalar(text("SELECT clock_timestamp()"))
        with pytest.raises(Problem) as error:
            lifecycle.assert_quote_submittable(conn, actor, quote_id, trace_id="elapsed-guard")
        assert (error.value.status, error.value.code) == (409, "quote_expired")
    assert case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=1)[0]["status"] == "EXPIRED"
    assert len(case.audit_rows(action="quote.expired", resource_id=quote_id)) == 1
    assert case.tenant_count(t.review_rounds) == 0


@pytest.mark.parametrize("expire_before_revision", [False, True])
def test_expired_approval_is_not_invalidated_by_revision(
    case: Scenario, expire_before_revision: bool
) -> None:
    _, _, v1 = case.make_quote()
    quote_id = str(v1["quote_id"])
    now = datetime.now(UTC) - timedelta(days=20)
    case.set_quote_state(
        quote_id, 1, status="APPROVED", row_version=2, submitted_by=case.owner, submitted_at=now
    )
    case.make_round(
        quote_id=quote_id,
        quote_rev=1,
        status="APPROVED",
        created_at=now,
        deadline_at=now + timedelta(hours=48),
        resolved_at=now + timedelta(hours=1),
    )
    case.expire_quote_clock(quote_id)
    if expire_before_revision:
        assert case.get_quote(quote_id).json()["status"] == "EXPIRED"
    response = case.post_revision(
        quote_id,
        case.revision_payload(),
        key=uid(),
        if_match='"3"' if expire_before_revision else '"2"',
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["comparison"]["old_status"] == "EXPIRED"
    assert body["approval_invalidated"] is body["comparison"]["approval_invalidated"] is False
    assert (
        case.audit_rows(action="quote.revised", resource_id=quote_id)[0]["details"][
            "approval_invalidated"
        ]
        is False
    )
    assert case.get_compare(quote_id).json()["approval_invalidated"] is False

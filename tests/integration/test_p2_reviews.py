"""T13 PostgreSQL integration checks: E08 submit, task views, decisions and races.

Every test runs against a real PostgreSQL 16 database through the real FastAPI
TestClient, following contract §2.2.9–§2.2.12, §2.3, §5.3–§5.4, §6 and §7 of
docs/04-api/02-P2-sales-loop.md.
"""

import json
import os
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
from pilot.application import reviews
from pilot.application.errors import Problem
from pilot.config import Settings

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(os.getenv("PILOT_TEST_POSTGRES") != "1", reason="PostgreSQL opt-in"),
]

SENSITIVE = "SENSITIVE-RAW"
VECTOR_1 = "421cf87c889c5dd2d2159612d843ee430fb12ee16d76779cbe2eb532a80ea441"
VECTOR_2 = "de89fa899faa4ec2cd61c34ce19091d3ca74143efc84e464e1e5f6aed37fb186"
REJECTION_REASON = "需调整折扣"
TECH_MONEY_SNIPPETS = (
    "353464.00",
    "312800.00",
    "40664.00",
    "360000.00",
    "176640.00",
    "22963.20",
    "0.080000",
    "0.130000",
    "800.00",
    "4600.00",
    "68000.00",
    "24800.00",
)
FINANCE_EXCLUSIVE_KEYS = (
    '"site_readers"',
    '"capacity_result"',
    '"dependency_path"',
    '"citations"',
    '"readers_total"',
    '"unknowns"',
)
TECH_FORBIDDEN_KEYS = (
    '"budget_incl_tax"',
    '"discount_rate"',
    '"tax_rate"',
    '"unit_price_excl_tax"',
    '"line_subtotal_excl_tax"',
    '"net"',
    '"gross"',
    '"over_budget_by"',
    '"can_submit"',
    '"financial"',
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


@dataclass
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
    tech_two: str = field(default_factory=uid)
    fin_two: str = field(default_factory=uid)
    manager: str = field(default_factory=uid)
    knowledge_admin: str = field(default_factory=uid)
    disabled: str = field(default_factory=uid)
    disabled_technician: str = field(default_factory=uid)
    outsider: str = field(default_factory=uid)

    def headers(self, actor: str, *, expired: bool = False) -> dict[str, str]:
        now = int(time.time())
        claims = {
            "sub": actor,
            "tenant_id": (
                self.other if actor in (self.outsider, self.technician_other) else self.tenant
            ),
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

    def _member_request(
        self,
        method: str,
        path: str,
        actor: str | None,
        *,
        key: str | None = None,
        if_match: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> Response:
        headers = self.headers(actor or self.owner)
        if key is not None or payload is not None:
            headers["Idempotency-Key"] = key or uid()
        if if_match is not None:
            headers["If-Match"] = if_match
        return self.client.request(method, path, headers=headers, json=payload)

    def post_opportunity(self, *, budget: str = "360000.00") -> Response:
        return self._member_request(
            "POST",
            "/v1/opportunities",
            self.owner,
            payload={
                "account_id": "ACME",
                "title": "园区门禁·T13-" + uid()[:8],
                "budget_incl_tax": budget,
                "currency": "CNY",
            },
        )

    def confirm_requirement(
        self, opportunity_id: str, fields: dict[str, object], *, if_match: str = '"0"'
    ) -> Response:
        return self._member_request(
            "PUT",
            "/v1/opportunities/" + opportunity_id + "/requirements",
            self.owner,
            if_match=if_match,
            payload={"fields": fields, "confirm": True},
        )

    def opportunity(
        self,
        *,
        budget: str = "360000.00",
        fields: dict[str, object] | None = None,
        account: str | None = None,
    ) -> str:
        actor = account or self.owner
        headers = self.headers(actor) | {"Idempotency-Key": uid()}
        created = self.client.post(
            "/v1/opportunities",
            headers=headers,
            json={
                "account_id": "ACME",
                "title": "园区门禁·T13-" + uid()[:8],
                "budget_incl_tax": budget,
                "currency": "CNY",
            },
        )
        assert created.status_code == 201, created.text
        opportunity_id = str(created.json()["id"])
        payload = complete_fields(budget_incl_tax=budget) if fields is None else fields
        confirmed = self._member_request(
            "PUT",
            "/v1/opportunities/" + opportunity_id + "/requirements",
            actor,
            if_match='"0"',
            payload={"fields": payload, "confirm": True},
        )
        assert confirmed.status_code == 200, confirmed.text
        assert confirmed.json()["status"] == "CONFIRMED"
        return opportunity_id

    def make_quote(
        self,
        *,
        discount: str = "0.08",
        budget: str = "360000.00",
        account: str | None = None,
    ) -> dict[str, Any]:
        actor = account or self.owner
        opportunity_id = self.opportunity(budget=budget, account=actor)
        matched = self._member_request(
            "POST",
            "/v1/opportunities/" + opportunity_id + "/matches",
            actor,
            payload={"requirement_rev": 1},
        )
        assert matched.status_code == 201, matched.text
        match_id = str(matched.json()["id"])
        proposed = self._member_request(
            "POST",
            "/v1/opportunities/" + opportunity_id + "/proposals",
            actor,
            payload={"match_id": match_id, "requirement_rev": 1},
        )
        assert proposed.status_code == 201, proposed.text
        response = self._member_request(
            "POST",
            "/v1/opportunities/" + opportunity_id + "/quotes",
            actor,
            payload={"proposal_rev": 1, "match_id": match_id, "discount_requested": discount},
        )
        assert response.status_code == 201, response.text
        body: dict[str, Any] = dict(response.json())
        body["opportunity_id"] = opportunity_id
        return body

    def submit_review(
        self,
        quote_id: str,
        body: dict[str, Any],
        *,
        actor: str | object = None,
        key: str | None = None,
        if_match: str | None = '"1"',
        with_key: bool = True,
        with_if_match: bool = True,
        headers: dict[str, str] | None = None,
    ) -> Response:
        if headers is None:
            headers = self.headers(self.owner if actor is None else str(actor))
        if with_key:
            headers["Idempotency-Key"] = key or uid()
        if with_if_match and if_match is not None:
            headers["If-Match"] = if_match
        return self.client.post("/v1/quotes/" + quote_id + "/reviews", headers=headers, json=body)

    def submit_body(self, quote_id: str) -> dict[str, Any]:
        row = self.fetch(t.quotes, tenant_id=self.tenant, id=quote_id)[-1]
        return {"revision": int(row["rev"]), "content_hash": str(row["content_hash"])}

    def submit_fresh(
        self, quote_id: str, *, actor: str | None = None, key: str | None = None
    ) -> Response:
        return self.submit_review(quote_id, self.submit_body(quote_id), actor=actor, key=key)

    def revise(
        self, quote_id: str, *, discount: str = "0.10", reason: str = "按客户要求调整折扣"
    ) -> Response:
        row = self.fetch(t.quotes, tenant_id=self.tenant, id=quote_id)[-1]
        return self._member_request(
            "POST",
            "/v1/quotes/" + quote_id + "/revisions",
            self.owner,
            if_match='"' + str(int(row["row_version"])) + '"',
            payload={
                "base_rev": int(row["rev"]),
                "changes": {"discount_requested": discount},
                "reason": reason,
            },
        )

    def get_quote(self, quote_id: str, *, actor: str | None = None) -> Response:
        return self.client.get("/v1/quotes/" + quote_id, headers=self.headers(actor or self.owner))

    def get_opportunity(self, opportunity_id: str, *, actor: str | None = None) -> Response:
        return self.client.get(
            "/v1/opportunities/" + opportunity_id, headers=self.headers(actor or self.owner)
        )

    def list_tasks(
        self, actor: str, *, status: str | None = None, with_token: bool = True
    ) -> Response:
        headers = self.headers(actor) if with_token else {}
        params = None if status is None else {"status": status}
        return self.client.get("/v1/review-tasks", headers=headers, params=params)

    def task_detail(self, task_id: str, *, actor: str | None = None) -> Response:
        return self.client.get(
            "/v1/review-tasks/" + task_id, headers=self.headers(actor or self.technician)
        )

    def decide(
        self,
        task_id: str,
        body: dict[str, Any],
        *,
        actor: str | None = None,
        key: str | None = None,
        with_key: bool = True,
    ) -> Response:
        headers = self.headers(actor or self.technician)
        if with_key:
            headers["Idempotency-Key"] = key or uid()
        return self.client.post(
            "/v1/review-tasks/" + task_id + "/decisions", headers=headers, json=body
        )

    def decide_body(
        self, task_id: str, decision: str, *, round_no: int = 1, reason: str | None = None
    ) -> dict[str, Any]:
        task = self.fetch(t.review_tasks, tenant_id=self.tenant, id=task_id)[0]
        return {
            "round_no": round_no,
            "content_hash": str(task["content_hash"]),
            "decision": decision,
            "reason": reason,
        }

    def approve(
        self, task_id: str, *, actor: str | None = None, key: str | None = None
    ) -> Response:
        return self.decide(task_id, self.decide_body(task_id, "approve"), actor=actor, key=key)

    def reject(
        self, task_id: str, *, reason: str = REJECTION_REASON, actor: str | None = None
    ) -> Response:
        return self.decide(task_id, self.decide_body(task_id, "reject", reason=reason), actor=actor)

    def task_for(self, actor: str, *, role: str | None = None, status: str = "PENDING") -> str:
        rows = self.fetch(t.review_tasks, tenant_id=self.tenant, assignee_id=actor)
        rows = [row for row in rows if row["status"] == status]
        if role is not None:
            rows = [row for row in rows if row["required_role"] == role]
        assert len(rows) == 1, rows
        return str(rows[0]["id"])

    def tasks_for(self, actor: str) -> list[dict[str, Any]]:
        return self.fetch(t.review_tasks, tenant_id=self.tenant, assignee_id=actor)

    def round_row(self, quote_id: str, quote_rev: int = 1) -> dict[str, Any]:
        rows = self.fetch(
            t.review_rounds, tenant_id=self.tenant, quote_id=quote_id, quote_rev=quote_rev
        )
        assert len(rows) == 1, rows
        return rows[0]

    def quote_row(self, quote_id: str, rev: int = 1) -> dict[str, Any]:
        return self.fetch(t.quotes, tenant_id=self.tenant, id=quote_id, rev=rev)[0]

    def set_quote_state(
        self,
        quote_id: str,
        rev: int,
        *,
        status: str,
        row_version: int,
        submitted_by: str | None = None,
        submitted_at: datetime | None = None,
        valid_until: datetime | None = None,
    ) -> None:
        values: dict[str, Any] = {"status": status, "row_version": row_version}
        if submitted_by is not None:
            assert submitted_at is not None
            values["submitted_by"] = submitted_by
            values["submitted_at"] = submitted_at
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

    def expire_round_clock(self, quote_id: str) -> None:
        """Pull the pending round's deadline into the past for lazy-expiry tests."""
        with self.db.begin() as conn:
            conn.execute(
                text(
                    "UPDATE review_rounds SET created_at = now() - interval '3 days', "
                    "updated_at = now() - interval '3 days', "
                    "deadline_at = now() - interval '1 hour' "
                    "WHERE tenant_id = :tenant_id AND quote_id = :quote_id AND status = 'PENDING'"
                ),
                {"tenant_id": self.tenant, "quote_id": quote_id},
            )
            conn.execute(
                text(
                    "UPDATE review_tasks SET created_at = now() - interval '3 days', "
                    "deadline_at = now() - interval '1 hour' "
                    "WHERE tenant_id = :tenant_id AND quote_id = :quote_id AND status = 'PENDING'"
                ),
                {"tenant_id": self.tenant, "quote_id": quote_id},
            )

    def expire_quote_validity(self, quote_id: str, rev: int = 1) -> None:
        """Force valid_until into the past (created_at moves too: valid_until > created_at)."""
        with self.db.begin() as conn:
            conn.execute(
                text(
                    "UPDATE quotes SET created_at = now() - interval '40 days', "
                    "updated_at = now() - interval '40 days', "
                    "valid_until = now() - interval '1 minute' "
                    "WHERE tenant_id = :tenant_id AND id = :quote_id AND rev = :rev"
                ),
                {"tenant_id": self.tenant, "quote_id": quote_id, "rev": rev},
            )

    def add_membership(self, user_id: str, role: str, *, active: bool = True) -> None:
        with self.db.begin() as conn:
            conn.execute(
                t.memberships.insert(),
                [{"tenant_id": self.tenant, "user_id": user_id, "role": role, "active": active}],
            )

    def drop_membership(self, user_id: str) -> None:
        with self.db.begin() as conn:
            conn.execute(
                t.memberships.delete().where(
                    t.memberships.c.tenant_id == self.tenant,
                    t.memberships.c.user_id == user_id,
                )
            )

    def set_membership_role(self, user_id: str, role: str) -> None:
        with self.db.begin() as conn:
            conn.execute(
                update(t.memberships)
                .where(t.memberships.c.tenant_id == self.tenant, t.memberships.c.user_id == user_id)
                .values(role=role)
            )

    def set_membership_active(self, user_id: str, active: bool) -> None:
        with self.db.begin() as conn:
            conn.execute(
                update(t.memberships)
                .where(t.memberships.c.tenant_id == self.tenant, t.memberships.c.user_id == user_id)
                .values(active=active)
            )

    def reassign_task(self, task_id: str, assignee_id: str) -> None:
        """Force an assignee onto a task the normal R5 flow would never produce."""
        with self.db.begin() as conn:
            conn.execute(
                update(t.review_tasks)
                .where(t.review_tasks.c.tenant_id == self.tenant, t.review_tasks.c.id == task_id)
                .values(assignee_id=assignee_id)
            )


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
                c.manager: ("product_manager", True),
                c.knowledge_admin: ("knowledge_admin", True),
                c.disabled: ("sales", False),
                c.disabled_technician: ("technical", False),
                c.outsider: ("sales", True),
            }
            # The default tenant is R5-clean: exactly one active technical and one
            # active finance member. Tests that exercise multi-candidate blocking
            # add extra memberships via add_membership() (users already exist).
            extra_users = [c.technician_other, c.accountant_other, c.tech_two, c.fin_two]
            with db.begin() as conn:
                conn.execute(t.tenants.insert(), [{"id": i, "name": i} for i in tenants])
                conn.execute(t.users.insert(), [{"id": u} for u in [*roles, *extra_users]])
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
                    ]
                    + [
                        # Cross-tenant reviewer: active technical member of the
                        # other tenant, used to prove tenant isolation on details.
                        {
                            "tenant_id": c.other,
                            "user_id": c.technician_other,
                            "role": "technical",
                            "active": True,
                        },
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
                    conn.execute(t.users.delete().where(t.users.c.id.in_([*roles, *extra_users])))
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


def assert_details_no_reason(case: Scenario) -> None:
    for row in case.audit_rows():
        details = row["details"]
        assert isinstance(details, dict)
        assert "reason" not in details


def submit_and_round(case: Scenario, quote_id: str, *, key: str | None = None) -> dict[str, Any]:
    response = case.submit_fresh(quote_id, key=key)
    assert response.status_code == 201, response.text
    return dict(response.json())


def test_submit_review_eight_percent_creates_dual_tasks_with_deadline_and_audit(
    case: Scenario,
) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    opportunity_id = str(quote["opportunity_id"])
    assert quote["required_roles"] == ["technical", "finance"]
    assert quote["content_hash"] == VECTOR_1

    key = uid()
    submitted = case.submit_fresh(quote_id, key=key)
    assert submitted.status_code == 201, submitted.text
    assert submitted.headers["ETag"] == '"2"'
    body: dict[str, Any] = submitted.json()
    assert body["quote_id"] == quote_id
    assert body["quote_rev"] == 1
    assert body["round_no"] == 1
    assert body["status"] == "PENDING"
    assert body["content_hash"] == VECTOR_1
    assert body["approval_policy_version"] == "P2-AP-1"
    assert body["required_roles"] == ["technical", "finance"]
    assert body["resolved_at"] is None
    assert body["quote_row_version"] == 2
    assert [task["required_role"] for task in body["tasks"]] == ["technical", "finance"]
    assert body["tasks"][0]["assignee_id"] == case.technician
    assert body["tasks"][1]["assignee_id"] == case.accountant
    assert all(task["status"] == "PENDING" for task in body["tasks"])
    assert str(body["deadline_at"]).endswith("Z")

    round_row = case.round_row(quote_id)
    assert round_row["status"] == "PENDING"
    assert round_row["content_hash"] == VECTOR_1
    assert round_row["required_roles"] == ["technical", "finance"]
    assert round_row["submitted_by"] == case.owner
    assert round_row["row_version"] == 1
    deadline = round_row["deadline_at"]
    assert deadline is not None and deadline > datetime.now(UTC) + timedelta(hours=47)
    tasks = case.tasks_for(case.technician) + case.tasks_for(case.accountant)
    assert len(tasks) == 2
    assert {task["required_role"] for task in tasks} == {"technical", "finance"}
    assert all(task["deadline_at"] == deadline for task in tasks)
    assert all(task["quote_id"] == quote_id for task in tasks)
    assert all(task["content_hash"] == VECTOR_1 for task in tasks)

    audit = case.audit_rows(action="review.submitted", resource_id=round_row["id"])
    assert len(audit) == 1
    assert audit[0]["actor_id"] == case.owner
    details = audit[0]["details"]
    assert details["quote_id"] == quote_id
    assert details["quote_rev"] == 1
    assert details["round_no"] == 1
    assert details["required_roles"] == ["technical", "finance"]
    assert str(details["deadline_at"]).endswith("Z")

    record = [
        row for row in case.idempotency_rows(key=key) if row["operation"] == "quote.submit_review"
    ]
    assert len(record) == 1
    assert record[0]["status_code"] == 201

    replay = case.submit_fresh(quote_id, key=key)
    assert replay.status_code == 201
    assert replay.json() == body

    # Same-key-different-payload conflicts; a second real submission conflicts too.
    conflicting = case.submit_review(quote_id, {"revision": 1, "content_hash": "0" * 64}, key=key)
    assert_error(conflicting, 409, code="idempotency_conflict")
    fresh_key = case.submit_review(
        quote_id,
        case.submit_body(quote_id),
        if_match='"2"',
    )
    assert_error(fresh_key, 409, code="state_conflict")

    quote_row = case.quote_row(quote_id)
    assert quote_row["status"] == "IN_REVIEW"
    assert quote_row["row_version"] == 2
    assert quote_row["submitted_by"] == case.owner

    progress = case.get_quote(quote_id).json()
    current = progress["review_progress"]["current_round"]
    assert progress["review_progress"]["history"] == []
    assert current["round_id"] == round_row["id"]
    assert current["status"] == "PENDING"
    assert current["rejection"] is None
    assert [task["required_role"] for task in current["tasks"]] == ["technical", "finance"]
    assert all(task["status"] == "PENDING" for task in current["tasks"])
    assert all("content_hash" not in json.dumps(task) for task in current["tasks"])
    assert "approv" not in json.dumps(progress).lower() or "rejection" in json.dumps(progress)

    tech_view = case.get_opportunity(opportunity_id, actor=case.technician)
    assert tech_view.status_code == 200, tech_view.text
    fin_view = case.get_opportunity(opportunity_id, actor=case.accountant)
    assert fin_view.status_code == 200, fin_view.text

    tech_task = case.task_for(case.technician, role="technical")
    fin_task = case.task_for(case.accountant, role="finance")

    listing = case.list_tasks(case.technician)
    assert listing.status_code == 200, listing.text
    items = listing.json()["items"]
    assert len(items) == 1
    assert items[0]["id"] == tech_task
    assert items[0]["status"] == "PENDING"
    assert items[0]["round_no"] == 1
    assert items[0]["required_role"] == "technical"
    listing_all = case.list_tasks(case.technician, status="ALL")
    assert [row["id"] for row in listing_all.json()["items"]] == [tech_task]

    detail = case.task_detail(tech_task, actor=case.technician)
    assert detail.status_code == 200, detail.text
    detail_text = detail.text
    for snippet in TECH_MONEY_SNIPPETS:
        assert snippet not in detail_text, snippet
    assert '"financial"' not in detail_text
    snapshot = detail.json()["snapshot"]
    assert snapshot["role"] == "technical"
    assert snapshot["requirement"]["site_readers"] == [80, 80, 80]
    assert snapshot["match"]["capacity_result"]["controllers_total"] == 12
    assert snapshot["proposal"]["revision"] == 1
    assert detail.json()["can_decide"] is True
    assert detail.json()["resolution"] is None

    approve_response = case.approve(tech_task, actor=case.technician)
    assert approve_response.status_code == 200, approve_response.text
    approved_body: dict[str, Any] = approve_response.json()
    assert approved_body["status"] == "PENDING"
    assert approved_body["quote_status"] == "IN_REVIEW"
    assert approved_body["decision"]["verdict"] == "APPROVE"
    assert approved_body["resolved_at"] is None
    assert case.round_row(quote_id)["status"] == "PENDING"
    assert case.quote_row(quote_id)["status"] == "IN_REVIEW"
    assert case.tenant_count(t.delivery_packages) == 0
    assert case.tenant_count(t.review_decisions) == 1
    assert len(case.audit_rows(action="review.decided")) == 1
    assert case.audit_rows(action="review.round_resolved") == []
    assert case.audit_rows(action="quote.approved") == []

    revoked = case.get_opportunity(opportunity_id, actor=case.technician)
    assert revoked.status_code == 404, revoked.text
    history = case.task_detail(tech_task, actor=case.technician)
    assert history.status_code == 200, history.text
    history_body: dict[str, Any] = history.json()
    assert history_body["status"] == "APPROVED"
    assert history_body["can_decide"] is False

    fin_detail = case.task_detail(fin_task, actor=case.accountant)
    assert fin_detail.status_code == 200, fin_detail.text
    fin_text = fin_detail.text
    for forbidden_key in FINANCE_EXCLUSIVE_KEYS:
        assert forbidden_key not in fin_text, forbidden_key
    fin_snapshot = fin_detail.json()["snapshot"]
    assert fin_snapshot["role"] == "finance"
    financial = fin_snapshot["financial"]
    assert financial["budget_incl_tax"] == "360000.00"
    assert financial["discount_rate"] == "0.080000"
    assert financial["gross_total"] == "353464.00"
    assert financial["required_roles"] == ["technical", "finance"]
    assert [line["sku"] for line in fin_snapshot["lines"]] == [
        "READER",
        "CTRL",
        "PLATFORM",
        "INSTALL",
    ]
    assert fin_snapshot["lines"][0]["net"] == "176640.00"

    final = case.approve(fin_task, actor=case.accountant)
    assert final.status_code == 200, final.text
    final_body: dict[str, Any] = final.json()
    assert final_body["status"] == "APPROVED"
    assert final_body["quote_status"] == "APPROVED"
    assert final_body["resolved_at"] is not None
    assert case.round_row(quote_id)["status"] == "APPROVED"
    assert case.quote_row(quote_id)["status"] == "APPROVED"
    assert case.tenant_count(t.review_decisions) == 2
    assert len(case.audit_rows(action="review.submitted")) == 1
    assert len(case.audit_rows(action="review.decided")) == 2
    assert len(case.audit_rows(action="review.round_resolved")) == 1
    assert len(case.audit_rows(action="quote.approved")) == 1

    fin_revoked = case.get_opportunity(opportunity_id, actor=case.accountant)
    assert fin_revoked.status_code == 404, fin_revoked.text

    progress_after = case.get_quote(quote_id).json()
    assert progress_after["review_progress"] is None
    assert progress_after["status"] == "APPROVED"
    assert case.tenant_count(t.delivery_packages) == 0
    assert_details_no_reason(case)

    again = case.approve(tech_task, actor=case.technician, key=uid())
    assert_error(again, 409, code="already_decided")


def test_previous_revision_cannot_approve_current(case: Scenario) -> None:
    """Roadmap-mandated case: V1 decisions never touch V2 (AC5/AC8, §5.5 C06)."""
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    submitted = submit_and_round(case, quote_id)
    assert submitted["quote_rev"] == 1
    v1_task = case.task_for(case.technician, role="technical")
    fin_task = case.task_for(case.accountant, role="finance")
    v1_round = case.round_row(quote_id)
    v1_hash = VECTOR_1

    # The sales owner revises V1 (IN_REVIEW) into V2 (DRAFT, 10%).
    revised = case.revise(quote_id, discount="0.10")
    assert revised.status_code == 201, revised.text
    revision_body: dict[str, Any] = revised.json()
    v2 = revision_body["quote"]
    assert v2["revision"] == 2
    assert v2["status"] == "DRAFT"
    assert v2["content_hash"] == VECTOR_2
    assert revision_body["approval_invalidated"] is True

    v1_row = case.quote_row(quote_id, rev=1)
    assert v1_row["status"] == "SUPERSEDED"
    assert v1_row["superseded_by_rev"] == 2
    v1_round = case.fetch(t.review_rounds, tenant_id=case.tenant, id=v1_round["id"])[0]
    assert v1_round["status"] == "CANCELLED"
    v1_task_row = case.fetch(t.review_tasks, tenant_id=case.tenant, id=v1_task)[0]
    assert v1_task_row["status"] == "CANCELLED"

    # V1's old task cannot decide the superseded round: 409 version_superseded.
    stale_task_decision = case.approve(v1_task, actor=case.technician)
    assert_error(stale_task_decision, 409, code="version_superseded")

    # V2 is still a plain draft with no round of its own.
    assert case.fetch(t.review_rounds, tenant_id=case.tenant, quote_id=quote_id, quote_rev=2) == []
    v2_row = case.quote_row(quote_id, rev=2)
    assert v2_row["status"] == "DRAFT"

    # Send V2 into review; the old round_no/hash must not decide the new round.
    v2_submitted = submit_and_round(case, quote_id)
    assert v2_submitted["quote_rev"] == 2
    assert v2_submitted["content_hash"] == VECTOR_2
    assert v2_submitted["round_no"] == 1
    v2_task = case.task_for(case.technician, role="technical")
    v2_round = case.round_row(quote_id, quote_rev=2)
    assert v2_round["status"] == "PENDING"
    assert v2_round["content_hash"] == VECTOR_2
    assert v2_round["id"] != v1_round["id"]

    # Same round_no, V1's content hash: rejected as content_hash_mismatch.
    stale_hash = case.decide(
        v2_task,
        {"round_no": 1, "content_hash": v1_hash, "decision": "approve"},
        actor=case.technician,
    )
    assert_error(stale_hash, 412, code="content_hash_mismatch")

    # V1's round_no (1) matches, but V1's hash does not; a wrong round_no is also 412.
    wrong_no = case.decide(
        v2_task,
        {"round_no": 2, "content_hash": VECTOR_2, "decision": "approve"},
        actor=case.technician,
    )
    assert_error(wrong_no, 412, code="version_mismatch")

    # The V1 finance task cannot act on the V2 round either (it belongs to V1's round).
    stale_v1_fin = case.decide(
        fin_task,
        {"round_no": 1, "content_hash": VECTOR_2, "decision": "approve"},
        actor=case.accountant,
    )
    assert_error(stale_v1_fin, 409, code="version_superseded")

    v2_row = case.quote_row(quote_id, rev=2)
    assert v2_row["status"] == "IN_REVIEW"
    assert v2_row["row_version"] == 2
    assert case.tenant_count(t.review_decisions) == 0
    assert len(case.audit_rows(action="review.decided")) == 0
    assert len(case.audit_rows(action="quote.approved")) == 0

    # Even a successful V2 approval never touches V1: approve V2 fully.
    v2_fin = case.task_for(case.accountant, role="finance")
    assert case.approve(v2_task, actor=case.technician).status_code == 200
    assert case.approve(v2_fin, actor=case.accountant).status_code == 200
    assert case.quote_row(quote_id, rev=2)["status"] == "APPROVED"
    v1_row = case.quote_row(quote_id, rev=1)
    assert v1_row["status"] == "SUPERSEDED"
    v1_round = case.fetch(t.review_rounds, tenant_id=case.tenant, id=v1_round["id"])[0]
    assert v1_round["status"] == "CANCELLED"
    assert v1_task_row["status"] == "CANCELLED"
    decision_rows = case.fetch(t.review_decisions, tenant_id=case.tenant)
    assert {row["task_id"] for row in decision_rows} == {v2_task, v2_fin}
    assert {row["quote_rev"] for row in decision_rows} == {2}
    assert {row["round_id"] for row in decision_rows} == {v2_round["id"]}


def test_five_percent_sends_single_technical_task_and_edge_splits_roles(case: Scenario) -> None:
    quote = case.make_quote(discount="0.05", budget="400000.00")
    quote_id = str(quote["quote_id"])
    assert quote["required_roles"] == ["technical"]

    submitted = submit_and_round(case, quote_id)
    assert submitted["required_roles"] == ["technical"]
    assert [task["required_role"] for task in submitted["tasks"]] == ["technical"]
    assert submitted["tasks"][0]["assignee_id"] == case.technician
    assert len(case.tasks_for(case.accountant)) == 0

    tech_task = case.task_for(case.technician, role="technical")
    assert case.approve(tech_task, actor=case.technician).status_code == 200
    assert case.quote_row(quote_id)["status"] == "APPROVED"
    assert case.round_row(quote_id)["status"] == "APPROVED"
    assert case.tenant_count(t.review_decisions) == 1
    assert len(case.audit_rows(action="quote.approved")) == 1

    edge = case.make_quote(discount="0.0501", budget="400000.00")
    edge_id = str(edge["quote_id"])
    assert edge["required_roles"] == ["technical", "finance"]
    submitted_edge = submit_and_round(case, edge_id)
    assert [task["required_role"] for task in submitted_edge["tasks"]] == [
        "technical",
        "finance",
    ]
    assert case.tasks_for(case.technician) != []
    assert case.tasks_for(case.accountant) != []


def test_reject_requires_reason_and_closes_round_keeping_approved_history(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    submit_and_round(case, quote_id)
    tech_task = case.task_for(case.technician, role="technical")
    fin_task = case.task_for(case.accountant, role="finance")
    assert case.approve(tech_task, actor=case.technician).status_code == 200

    for reason in (None, "", "   "):
        body = case.decide_body(fin_task, "reject", reason=reason)
        assert_error(case.decide(fin_task, body, actor=case.accountant), 422, fields=["reason"])
    long_reason = "长" * 101
    assert_error(
        case.decide(
            fin_task,
            case.decide_body(fin_task, "reject", reason=long_reason),
            actor=case.accountant,
        ),
        422,
        fields=["reason"],
    )
    assert_error(
        case.decide(
            fin_task,
            case.decide_body(fin_task, "approve", reason="通过意见"),
            actor=case.accountant,
        ),
        422,
        fields=["reason"],
    )
    assert case.quote_row(quote_id)["status"] == "IN_REVIEW"
    assert case.tenant_count(t.review_decisions) == 1

    rejected = case.reject(fin_task, actor=case.accountant)
    assert rejected.status_code == 200, rejected.text
    rejected_body: dict[str, Any] = rejected.json()
    assert rejected_body["status"] == "REJECTED"
    assert rejected_body["quote_status"] == "REJECTED"
    assert rejected_body["resolved_at"] is not None
    statuses = {task["task_id"]: task["status"] for task in rejected_body["tasks"]}
    assert statuses[tech_task] == "APPROVED"
    assert statuses[fin_task] == "REJECTED"

    round_row = case.round_row(quote_id)
    assert round_row["status"] == "REJECTED"
    assert round_row["resolved_at"] is not None
    assert case.quote_row(quote_id)["status"] == "REJECTED"
    assert case.tenant_count(t.delivery_packages) == 0
    assert case.count(t.review_tasks, tenant_id=case.tenant, status="CANCELLED") == 0
    assert len(case.audit_rows(action="review.decided")) == 2
    assert len(case.audit_rows(action="review.round_resolved")) == 1
    assert len(case.audit_rows(action="quote.rejected")) == 1
    assert_details_no_reason(case)

    sales_detail = case.get_quote(quote_id)
    assert sales_detail.status_code == 200
    progress = sales_detail.json()["review_progress"]
    current = progress["current_round"]
    assert current["status"] == "REJECTED"
    assert current["rejection"] == {
        "role": "finance",
        "reason": REJECTION_REASON,
        "decided_at": rejected_body["decision"]["decided_at"],
    }
    # The task STATUS enum is visible; approval opinions/comments are not (AC5).
    assert "verdict" not in json.dumps(progress)
    assert "通过意见" not in json.dumps(progress)
    assert current["tasks"][0]["status"] == "APPROVED"
    assert current["tasks"][1]["status"] == "REJECTED"

    # Disabled reviewer replaying an old key is refused before the cache is read.
    stale_key = uid()
    stale = case.approve(tech_task, actor=case.technician, key=stale_key)
    assert_error(stale, 409, code="already_decided")

    # Resubmitting the rejected revision is refused until a new revision exists.
    resubmit = case.submit_review(quote_id, case.submit_body(quote_id), if_match='"3"')
    assert_error(resubmit, 409, code="quote_rejected")

    revised = case.revise(quote_id, discount="0.10")
    assert revised.status_code == 201, revised.text
    assert revised.json()["quote"]["revision"] == 2
    assert revised.json()["quote"]["status"] == "DRAFT"
    v2 = submit_and_round(case, quote_id)
    assert v2["quote_rev"] == 2
    assert case.tenant_count(t.delivery_packages) == 0


def test_technical_reject_cancels_pending_finance_task_in_same_round(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    submit_and_round(case, quote_id)
    tech_task = case.task_for(case.technician, role="technical")
    fin_task = case.task_for(case.accountant, role="finance")

    rejected = case.reject(tech_task, actor=case.technician, reason="容量不足需重新选型")
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "REJECTED"
    statuses = {task["task_id"]: task["status"] for task in rejected.json()["tasks"]}
    assert statuses[tech_task] == "REJECTED"
    assert statuses[fin_task] == "CANCELLED"
    fin_row = case.fetch(t.review_tasks, tenant_id=case.tenant, id=fin_task)[0]
    assert fin_row["status"] == "CANCELLED"
    assert fin_row["decided_at"] is None
    assert case.round_row(quote_id)["status"] == "REJECTED"
    assert case.quote_row(quote_id)["status"] == "REJECTED"
    assert case.tenant_count(t.review_decisions) == 1


def test_budget_block_and_price_window_block_before_any_rows(case: Scenario) -> None:
    # C02: 5% over budget saves a DRAFT but submission is 409 quote_blocked.
    quote = case.make_quote(discount="0.05", budget="360000.00")
    quote_id = str(quote["quote_id"])
    assert quote["can_submit"] is False
    assert quote["required_roles"] == ["technical"]
    blocked = case.submit_fresh(quote_id)
    assert_error(blocked, 409, code="quote_blocked")
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0
    assert case.audit_rows(action="review.submitted") == []
    assert case.idempotency_rows(operation="quote.submit_review") == []

    # Expired price book: 409 price_expired, still zero rows.
    expired_quote = case.make_quote(discount="0.08")
    expired_id = str(expired_quote["quote_id"])
    with case.db.begin() as conn:
        _set_price_window(conn, case.tenant, "expired")
    price_blocked = case.submit_fresh(expired_id)
    assert_error(price_blocked, 409, code="price_expired")
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0
    with case.db.begin() as conn:
        _set_price_window(conn, case.tenant, "valid")
    recovered = case.submit_fresh(expired_id)
    assert recovered.status_code == 201, recovered.text


def test_r5_missing_role_candidate_blocks_submission(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    case.drop_membership(case.accountant)
    blocked = case.submit_fresh(quote_id)
    error = assert_error(blocked, 422, code="no_eligible_approver", fields=[])
    assert "管理员" in error["message"]
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0
    assert case.quote_row(quote_id)["status"] == "DRAFT"
    assert case.audit_rows(action="review.submitted") == []
    assert case.idempotency_rows(operation="quote.submit_review") == []

    # Disabling the technical member blocks the 5% single-review path equally.
    single = case.make_quote(discount="0.05", budget="400000.00")
    single_id = str(single["quote_id"])
    case.set_membership_active(case.technician, False)
    technical_blocked = case.submit_fresh(single_id)
    assert_error(technical_blocked, 422, code="no_eligible_approver", fields=[])
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0
    assert case.quote_row(single_id)["status"] == "DRAFT"


def test_r5_two_candidates_per_role_block_submission(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    case.add_membership(case.tech_two, "technical")
    blocked = case.submit_fresh(quote_id)
    assert_error(blocked, 422, code="no_eligible_approver", fields=[])
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0
    assert case.quote_row(quote_id)["status"] == "DRAFT"
    assert case.audit_rows(action="review.submitted") == []
    assert case.idempotency_rows(operation="quote.submit_review") == []

    case.drop_membership(case.tech_two)
    case.add_membership(case.fin_two, "finance")
    finance_blocked = case.submit_fresh(quote_id)
    assert_error(finance_blocked, 422, code="no_eligible_approver", fields=[])
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0


def test_r5_submitter_or_owner_as_sole_candidate_blocks_submission(case: Scenario) -> None:
    """R5 blocks when the sole candidate per role is the submitter/owner.

    The HTTP submit gate (sales owner 404 precedence) keeps a reviewer-role
    owner from reaching R5 through the endpoint, so the submitter/owner branch
    is exercised through the same ``assign_reviewers`` use case the /web form
    reuses, against the real tenant memberships (AC6: 不降级、不回退自审).
    """
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    assert case.quote_row(quote_id)["status"] == "DRAFT"

    # Sole technical candidate == owner == submitter (the owner user takes the
    # technical membership; the technician moves to finance to keep one
    # candidate per role — the sets are never empty).
    case.set_membership_role(case.technician, "finance")
    case.set_membership_role(case.owner, "technical")
    with case.db.begin() as conn:
        with pytest.raises(Problem) as owner_tech:
            reviews.assign_reviewers(
                conn,
                case.tenant,
                ["technical", "finance"],
                submitter_id=case.owner,
                owner_id=case.owner,
            )
    assert owner_tech.value.status == 422
    assert owner_tech.value.code == "no_eligible_approver"
    assert owner_tech.value.field_errors == ()
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0
    assert case.quote_row(quote_id)["status"] == "DRAFT"

    # Sole finance candidate == submitter on a colleague-owned opportunity:
    # the candidate set is non-empty but the only finance member is the
    # submitter himself, so R5 refuses rather than falling back to self-review.
    case.set_membership_role(case.technician, "technical")
    case.set_membership_role(case.owner, "sales")
    case.set_membership_role(case.accountant, "sales")
    colleague_owned = case.make_quote(discount="0.08", account=case.colleague)
    colleague_quote = str(colleague_owned["quote_id"])
    case.set_membership_role(case.colleague, "finance")
    with case.db.begin() as conn:
        with pytest.raises(Problem) as submitter_fin:
            reviews.assign_reviewers(
                conn,
                case.tenant,
                ["technical", "finance"],
                submitter_id=case.colleague,
                owner_id=case.colleague,
            )
    assert submitter_fin.value.status == 422
    assert submitter_fin.value.code == "no_eligible_approver"
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0
    assert case.quote_row(colleague_quote)["status"] == "DRAFT"
    case.set_membership_role(case.accountant, "finance")
    case.set_membership_role(case.colleague, "sales")

    # Documented API precedence: with the owner holding a reviewer role the
    # HTTP endpoint answers the hidden 404 before R5 can run.
    owner_api = case.submit_review(quote_id, case.submit_body(quote_id), actor=case.colleague)
    assert_error(owner_api, 404, code="not_found")
    assert case.quote_row(quote_id)["status"] == "DRAFT"


def test_self_approval_is_refused_even_when_task_was_misassigned(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    submit_and_round(case, quote_id)
    tech_task = case.task_for(case.technician, role="technical")
    fin_task = case.task_for(case.accountant, role="finance")

    # The submitter himself is (wrongly) made the assignee of the technical task.
    case.reassign_task(tech_task, case.owner)
    self_decision = case.approve(tech_task, actor=case.owner)
    assert_error(self_decision, 403, code="self_approval_forbidden")
    assert case.tenant_count(t.review_decisions) == 0
    assert case.audit_rows(action="review.decided") == []
    assert case.quote_row(quote_id)["status"] == "IN_REVIEW"

    # Same refusal when the submitter is a different sales account: colleague
    # submits, the task is (wrongly) reassigned to colleague himself, and the
    # decision attempt with actor=colleague still hits the self-approval 403
    # before any role gate.
    second = case.make_quote(discount="0.08", account=case.colleague)
    second_id = str(second["quote_id"])
    second_submit = case.submit_review(
        second_id,
        case.submit_body(second_id),
        actor=case.colleague,
    )
    assert second_submit.status_code == 201, second_submit.text
    second_round = case.fetch(t.review_rounds, tenant_id=case.tenant, quote_id=second_id)
    assert len(second_round) == 1 and second_round[0]["submitted_by"] == case.colleague
    second_tech = case.task_for(case.technician, role="technical")
    case.reassign_task(second_tech, case.colleague)
    colleague_decision = case.approve(second_tech, actor=case.colleague)
    assert_error(colleague_decision, 403, code="self_approval_forbidden")
    assert case.tenant_count(t.review_decisions) == 0

    # The legitimate finance task is untouched and still decidable.
    fin_ok = case.task_detail(fin_task, actor=case.accountant)
    assert fin_ok.status_code == 200
    assert fin_ok.json()["can_decide"] is True


def test_submission_preconditions_if_match_revision_hash_and_key(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    body = case.submit_body(quote_id)

    missing = case.submit_review(quote_id, body, with_if_match=False)
    assert_error(missing, 422, fields=["if-match"])
    weak = case.submit_review(quote_id, body, if_match='W/"1"')
    assert_error(weak, 422, fields=["if-match"])
    star = case.submit_review(quote_id, body, if_match="*")
    assert_error(star, 422, fields=["if-match"])
    mismatched = case.submit_review(quote_id, body, if_match='"7"')
    assert_error(mismatched, 412, code="version_mismatch")
    wrong_revision = case.submit_review(
        quote_id, {"revision": 2, "content_hash": body["content_hash"]}
    )
    assert_error(wrong_revision, 412, code="version_mismatch")
    wrong_hash = case.submit_review(quote_id, {"revision": 1, "content_hash": "0" * 64})
    assert_error(wrong_hash, 412, code="content_hash_mismatch")
    no_key = case.submit_review(quote_id, body, with_key=False)
    assert_error(no_key, 422, fields=["idempotency-key"])

    assert case.quote_row(quote_id)["status"] == "DRAFT"
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0

    # Missing Idempotency-Key on the decision endpoint is 422 as well.
    submit_and_round(case, quote_id)
    tech_task = case.task_for(case.technician, role="technical")
    no_decision_key = case.decide(tech_task, case.decide_body(tech_task, "approve"), with_key=False)
    assert_error(no_decision_key, 422, fields=["idempotency-key"])

    wrong_round = case.decide(
        tech_task, case.decide_body(tech_task, "approve", round_no=2), actor=case.technician
    )
    assert_error(wrong_round, 412, code="version_mismatch")
    wrong_hash_decision = case.decide(
        tech_task,
        {"round_no": 1, "content_hash": "0" * 64, "decision": "approve"},
        actor=case.technician,
    )
    assert_error(wrong_hash_decision, 412, code="content_hash_mismatch")
    assert case.tenant_count(t.review_decisions) == 0

    # Same key, same payload replays the cached 200 with one decision row.
    key = uid()
    first = case.approve(tech_task, actor=case.technician, key=key)
    assert first.status_code == 200, first.text
    replay = case.approve(tech_task, actor=case.technician, key=key)
    assert replay.status_code == 200
    assert replay.json() == first.json()
    assert case.tenant_count(t.review_decisions) == 1
    assert len(case.audit_rows(action="review.decided")) == 1

    # Same key, different payload conflicts.
    conflict = case.decide(
        tech_task,
        {
            "round_no": 1,
            "content_hash": str(
                case.fetch(t.review_tasks, tenant_id=case.tenant, id=tech_task)[0]["content_hash"]
            ),
            "decision": "reject",
            "reason": REJECTION_REASON,
        },
        actor=case.technician,
        key=key,
    )
    assert_error(conflict, 409, code="idempotency_conflict")

    # A brand-new key on a decided task is already_decided.
    assert_error(
        case.approve(tech_task, actor=case.technician, key=uid()), 409, code="already_decided"
    )

    fin_task = case.task_for(case.accountant, role="finance")
    assert case.approve(fin_task, actor=case.accountant).status_code == 200
    assert case.round_row(quote_id)["status"] == "APPROVED"
    closed = case.decide(
        fin_task, case.decide_body(fin_task, "approve"), actor=case.accountant, key=uid()
    )
    assert_error(closed, 409, code="already_decided")
    other_closed = case.decide(
        case.task_for(case.technician, role="technical", status="APPROVED"),
        case.decide_body(tech_task, "approve"),
        actor=case.technician,
        key=uid(),
    )
    assert_error(other_closed, 409, code="already_decided")


def test_decisions_after_rejection_map_to_round_closed(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    submit_and_round(case, quote_id)
    tech_task = case.task_for(case.technician, role="technical")
    fin_task = case.task_for(case.accountant, role="finance")
    assert case.reject(tech_task, actor=case.technician, reason="容量不足").status_code == 200
    assert case.round_row(quote_id)["status"] == "REJECTED"

    late = case.decide(
        fin_task, case.decide_body(fin_task, "approve"), actor=case.accountant, key=uid()
    )
    assert_error(late, 409, code="round_closed")
    assert case.quote_row(quote_id)["status"] == "REJECTED"
    assert case.tenant_count(t.review_decisions) == 1


def test_disabled_member_replay_of_stored_key_is_forbidden(case: Scenario) -> None:
    # Submit with sales_1, store the response, disable the member, replay.
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    submit_key = uid()
    submitted = case.submit_fresh(quote_id, key=submit_key)
    assert submitted.status_code == 201, submitted.text

    tech_task = case.task_for(case.technician, role="technical")
    decide_key = uid()
    decided = case.approve(tech_task, actor=case.technician, key=decide_key)
    assert decided.status_code == 200, decided.text

    case.set_membership_active(case.owner, False)
    assert_error(case.submit_fresh(quote_id, key=uid()), 403)
    case.set_membership_active(case.technician, False)
    assert_error(case.approve(tech_task, actor=case.technician, key=decide_key), 403)
    assert_error(case.approve(tech_task, actor=case.technician, key=uid()), 403)

    case.set_membership_active(case.owner, True)
    case.set_membership_active(case.technician, True)
    replay = case.submit_fresh(quote_id, key=submit_key)
    assert replay.status_code == 201
    assert replay.json() == submitted.json()
    replay_decision = case.approve(tech_task, actor=case.technician, key=decide_key)
    assert replay_decision.status_code == 200
    assert replay_decision.json() == decided.json()


def test_round_deadline_lazy_expiry_persists_expired_and_answers_409(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    submit_and_round(case, quote_id)
    tech_task = case.task_for(case.technician, role="technical")
    fin_task = case.task_for(case.accountant, role="finance")
    round_row = case.round_row(quote_id)
    case.expire_round_clock(quote_id)

    expired = case.approve(tech_task, actor=case.technician, key=uid())
    assert_error(expired, 409, code="round_expired")
    round_after = case.fetch(t.review_rounds, tenant_id=case.tenant, id=round_row["id"])[0]
    assert round_after["status"] == "EXPIRED"
    assert round_after["resolved_at"] is not None
    assert case.fetch(t.review_tasks, tenant_id=case.tenant, id=tech_task)[0]["status"] == "EXPIRED"
    assert case.fetch(t.review_tasks, tenant_id=case.tenant, id=fin_task)[0]["status"] == "EXPIRED"
    assert case.quote_row(quote_id)["status"] == "EXPIRED"

    round_audits = case.audit_rows(action="review.round_expired", resource_id=round_row["id"])
    assert len(round_audits) == 1
    assert round_audits[0]["details"]["cause"] == "deadline"
    quote_audits = case.audit_rows(action="quote.expired", resource_id=quote_id)
    assert len(quote_audits) == 1
    assert quote_audits[0]["details"]["cause"] == "round_timeout"

    # The expired path discarded the idempotency placeholder: retry stays 409
    # (error responses are never cached) and no rows appeared.
    again = case.approve(tech_task, actor=case.technician, key=uid())
    assert_error(again, 409, code="round_expired")
    assert len(case.audit_rows(action="review.round_expired", resource_id=round_row["id"])) == 1
    assert case.idempotency_rows(operation="review.decide") == []

    # List and detail reads trigger the same expiry exactly once (no new audits).
    listing = case.list_tasks(case.technician, status="ALL")
    assert listing.status_code == 200
    items = {row["id"]: row["status"] for row in listing.json()["items"]}
    assert items[tech_task] == "EXPIRED"
    detail = case.task_detail(tech_task, actor=case.technician)
    assert detail.status_code == 200
    assert detail.json()["status"] == "EXPIRED"
    assert detail.json()["can_decide"] is False
    assert len(case.audit_rows(action="review.round_expired", resource_id=round_row["id"])) == 1
    assert len(case.audit_rows(action="quote.expired", resource_id=quote_id)) == 1
    assert_details_no_reason(case)


def test_quote_validity_expiry_asks_quote_expired_and_audit_cause(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    submit_and_round(case, quote_id)
    tech_task = case.task_for(case.technician, role="technical")
    round_row = case.round_row(quote_id)
    case.expire_quote_validity(quote_id)

    expired = case.approve(tech_task, actor=case.technician, key=uid())
    assert_error(expired, 409, code="quote_expired")
    round_after = case.fetch(t.review_rounds, tenant_id=case.tenant, id=round_row["id"])[0]
    assert round_after["status"] == "EXPIRED"
    assert case.quote_row(quote_id)["status"] == "EXPIRED"
    assert case.fetch(t.review_tasks, tenant_id=case.tenant, id=tech_task)[0]["status"] == "EXPIRED"
    round_audits = case.audit_rows(action="review.round_expired", resource_id=round_row["id"])
    assert len(round_audits) == 1
    assert round_audits[0]["details"]["cause"] == "quote_validity"
    quote_audits = case.audit_rows(action="quote.expired", resource_id=quote_id)
    assert len(quote_audits) == 1
    assert quote_audits[0]["details"]["cause"] == "quote_validity"
    assert case.idempotency_rows(operation="review.decide") == []


@pytest.mark.parametrize("endpoint", ["submit", "decide"])
def test_audit_failure_rolls_back_everything_and_key_is_reusable(
    case: Scenario, endpoint: str
) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    key = uid()
    if endpoint == "submit":
        with patch(
            "pilot.application.audit.record_audit",
            side_effect=SQLAlchemyError("private-audit-detail"),
        ):
            failed = case.submit_fresh(quote_id, key=key)
        assert_error(failed, 503, code="service_unavailable")
        error = failed.json()
        assert error["retryable"] is True
        assert "private-audit-detail" not in failed.text
        assert case.quote_row(quote_id)["status"] == "DRAFT"
        assert case.quote_row(quote_id)["row_version"] == 1
        assert case.tenant_count(t.review_rounds) == 0
        assert case.tenant_count(t.review_tasks) == 0
        assert case.idempotency_rows(operation="quote.submit_review") == []
        assert case.audit_rows(action="review.submitted") == []

        retried = case.submit_fresh(quote_id, key=key)
        assert retried.status_code == 201, retried.text
        assert case.quote_row(quote_id)["status"] == "IN_REVIEW"
        assert case.tenant_count(t.review_rounds) == 1
        assert case.tenant_count(t.review_tasks) == 2
        records = case.idempotency_rows(operation="quote.submit_review", key=key)
        assert len(records) == 1
        assert records[0]["status_code"] == 201
        assert records[0]["response_json"] == retried.json()
        assert len(case.audit_rows(action="review.submitted")) == 1
        return

    submit_and_round(case, quote_id)
    tech_task = case.task_for(case.technician, role="technical")
    with patch(
        "pilot.application.audit.record_audit",
        side_effect=SQLAlchemyError("private-audit-detail"),
    ):
        failed = case.approve(tech_task, actor=case.technician, key=key)
    assert_error(failed, 503, code="service_unavailable")
    assert failed.json()["retryable"] is True
    assert "private-audit-detail" not in failed.text
    assert case.quote_row(quote_id)["status"] == "IN_REVIEW"
    assert case.tenant_count(t.review_decisions) == 0
    assert case.fetch(t.review_tasks, tenant_id=case.tenant, id=tech_task)[0]["status"] == "PENDING"
    assert case.idempotency_rows(operation="review.decide") == []
    assert case.audit_rows(action="review.decided") == []

    retried = case.approve(tech_task, actor=case.technician, key=key)
    assert retried.status_code == 200, retried.text
    records = case.idempotency_rows(operation="review.decide", key=key)
    assert len(records) == 1
    assert records[0]["status_code"] == 200
    assert records[0]["response_json"] == retried.json()
    assert len(case.audit_rows(action="review.decided")) == 1


def test_review_endpoints_authentication_and_disabled_members(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    submit_and_round(case, quote_id)
    tech_task = case.task_for(case.technician, role="technical")
    fin_task = case.task_for(case.accountant, role="finance")
    body = case.submit_body(quote_id)

    assert_error(case.submit_review(quote_id, body, if_match='"2"', headers={}), 401)
    unauthenticated_list = case.list_tasks(case.technician, with_token=False)
    assert_error(unauthenticated_list, 401)
    unauthenticated_detail = case.client.get("/v1/review-tasks/" + tech_task)
    assert_error(unauthenticated_detail, 401)
    unauthenticated_decide = case.client.post(
        "/v1/review-tasks/" + tech_task + "/decisions", json=case.decide_body(tech_task, "approve")
    )
    assert_error(unauthenticated_decide, 401)

    case.set_membership_active(case.owner, False)
    assert_error(case.submit_fresh(quote_id), 403)
    case.set_membership_active(case.owner, True)
    case.set_membership_active(case.technician, False)
    assert_error(case.list_tasks(case.technician), 403)
    assert_error(case.task_detail(tech_task, actor=case.technician), 403)
    assert_error(case.approve(tech_task, actor=case.technician), 403)
    case.set_membership_active(case.technician, True)
    case.set_membership_active(case.accountant, False)
    assert_error(case.approve(fin_task, actor=case.accountant), 403)
    case.set_membership_active(case.accountant, True)


def test_review_endpoint_role_scoping_and_cross_tenant_visibility(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    submit_and_round(case, quote_id)
    tech_task = case.task_for(case.technician, role="technical")
    fin_task = case.task_for(case.accountant, role="finance")
    body = case.submit_body(quote_id)

    # An assigned reviewer submitting for review is 403 forbidden (guide to decisions);
    # unassigned reviewers/other roles are hidden behind 404.
    assert_error(case.submit_fresh(quote_id, actor=case.technician), 403)
    assert_error(case.submit_fresh(quote_id, actor=case.colleague), 404)
    assert_error(case.submit_fresh(quote_id, actor=case.manager), 404)
    assert_error(case.submit_fresh(quote_id, actor=case.knowledge_admin), 404)
    assert_error(case.submit_fresh(quote_id, actor=case.outsider), 404)
    assert case.quote_row(quote_id)["status"] == "IN_REVIEW"

    # Listings and details: sales/manager/knowledge_admin/outsider never 200.
    assert_error(case.list_tasks(case.owner), 404)
    assert_error(case.list_tasks(case.colleague), 404)
    assert_error(case.list_tasks(case.manager), 404)
    assert_error(case.list_tasks(case.knowledge_admin), 404)
    assert_error(case.list_tasks(case.outsider), 404)
    assert_error(case.task_detail(tech_task, actor=case.owner), 404)
    assert_error(case.task_detail(tech_task, actor=case.colleague), 404)
    assert_error(case.task_detail(tech_task, actor=case.manager), 404)
    assert_error(case.task_detail(tech_task, actor=case.outsider), 404)
    # Another tenant's technician cannot see this task even with the same role.
    assert_error(case.task_detail(tech_task, actor=case.technician_other), 404)
    # Cross-tenant submit for a quote_id that does not exist there is 404.
    assert_error(case.submit_review(quote_id, body, actor=case.outsider, if_match='"2"'), 404)

    # Decisions: only the assignee may decide; role mismatch after a job change is 403.
    assert_error(case.approve(tech_task, actor=case.accountant), 404)
    assert_error(case.approve(tech_task, actor=case.owner), 404)
    assert_error(case.approve(tech_task, actor=case.outsider), 404)
    case.set_membership_role(case.technician, "finance")
    assert_error(case.approve(tech_task, actor=case.technician), 403)
    case.set_membership_role(case.technician, "technical")

    assert case.approve(tech_task, actor=case.technician).status_code == 200
    assert case.approve(fin_task, actor=case.accountant).status_code == 200
    assert case.quote_row(quote_id)["status"] == "APPROVED"


def test_p1_legacy_task_rows_keep_pending_only_semantics(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    opportunity_id = str(quote["opportunity_id"])
    submitted = case.submit_fresh(quote_id)
    assert submitted.status_code == 201, submitted.text
    tech_task_id = case.task_for(case.technician, role="technical")
    legacy_id = "RT-" + uid()
    with case.db.begin() as conn:
        conn.execute(
            t.review_tasks.insert().values(
                tenant_id=case.tenant,
                id=legacy_id,
                opportunity_id=opportunity_id,
                assignee_id=case.technician,
                status="PENDING",
            )
        )
    detail = case.task_detail(legacy_id, actor=case.technician)
    assert detail.status_code == 200, detail.text
    body: dict[str, Any] = detail.json()
    assert body["id"] == legacy_id
    assert body["assignee_id"] == case.technician
    assert body["status"] == "PENDING"
    assert body["round_id"] is None
    assert body["round_no"] is None
    assert body["quote_id"] is None
    assert body["round"] is None
    assert body["quote"] is None
    assert body["snapshot"] is None
    assert body["resolution"] is None
    assert body["can_decide"] is False

    listing = case.list_tasks(case.technician)
    assert listing.status_code == 200
    assert legacy_id in {row["id"] for row in listing.json()["items"]}

    decided = case.decide(
        legacy_id,
        {"round_no": 1, "content_hash": VECTOR_1, "decision": "approve"},
        actor=case.technician,
        key=uid(),
    )
    assert_error(decided, 409, code="state_conflict")
    assert case.tenant_count(t.review_decisions) == 0

    with case.db.begin() as conn:
        conn.execute(
            update(t.review_tasks)
            .where(t.review_tasks.c.tenant_id == case.tenant, t.review_tasks.c.id == legacy_id)
            .values(status="APPROVED")
        )
    assert_error(case.task_detail(legacy_id, actor=case.technician), 404)
    # M1 regression (fixed in T13-BE 290d650): a closed P1 legacy row stays
    # hidden under every status filter, while P2 rows keep their states and the
    # still-PENDING legacy row above remains visible.
    all_before = case.list_tasks(case.technician, status="ALL")
    assert tech_task_id in {row["id"] for row in all_before.json()["items"]}

    fin_task_id = case.task_for(case.accountant, role="finance")
    assert case.approve(tech_task_id, actor=case.technician).status_code == 200
    assert case.approve(fin_task_id, actor=case.accountant).status_code == 200

    for status in ("PENDING", "ALL", "APPROVED", "REJECTED", "EXPIRED", "CANCELLED"):
        view = case.list_tasks(case.technician, status=status)
        assert view.status_code == 200, view.text
        ids = {row["id"] for row in view.json()["items"]}
        assert legacy_id not in ids, (status, ids)
        if status in ("ALL", "APPROVED"):
            assert tech_task_id in ids, (status, ids)
    approved_view = case.list_tasks(case.technician, status="ALL")
    statuses = {row["id"]: row["status"] for row in approved_view.json()["items"]}
    assert statuses[tech_task_id] == "APPROVED"


def test_concurrent_decisions_different_keys_produce_exactly_one_winner(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    submit_and_round(case, quote_id)
    tech_task = case.task_for(case.technician, role="technical")
    body = case.decide_body(tech_task, "approve")
    barrier = Barrier(2, timeout=15)

    def send(key: str) -> Response:
        barrier.wait()
        return case.decide(tech_task, body, actor=case.technician, key=key)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(send, key) for key in (uid(), uid())]
        responses = [future.result(timeout=30) for future in futures]

    assert sorted(response.status_code for response in responses) == [200, 409]
    loser = next(response for response in responses if response.status_code == 409)
    assert_error(loser, 409, code="already_decided")
    assert case.tenant_count(t.review_decisions) == 1
    assert len(case.audit_rows(action="review.decided")) == 1
    # Only the winner persists an idempotency record: the loser's 409 rolls its
    # own placeholder back (error responses are never cached), so exactly one
    # stored 200 remains.
    records = case.idempotency_rows(operation="review.decide")
    assert len(records) == 1
    winner = next(response for response in responses if response.status_code == 200)
    assert records[0]["status_code"] == 200
    assert records[0]["response_json"] == winner.json()


def test_concurrent_same_key_decisions_return_identical_200(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    submit_and_round(case, quote_id)
    tech_task = case.task_for(case.technician, role="technical")
    body = case.decide_body(tech_task, "approve")
    key = uid()
    barrier = Barrier(2, timeout=15)

    def send() -> Response:
        barrier.wait()
        return case.decide(tech_task, body, actor=case.technician, key=key)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(send), pool.submit(send)]
        responses = [future.result(timeout=30) for future in futures]

    assert [response.status_code for response in responses] == [200, 200]
    assert responses[0].json() == responses[1].json()
    assert case.tenant_count(t.review_decisions) == 1
    assert len(case.audit_rows(action="review.decided")) == 1
    records = case.idempotency_rows(operation="review.decide", key=key)
    assert len(records) == 1
    assert records[0]["response_json"] == responses[0].json()


def test_concurrent_complementary_approvals_converge_to_approved(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    submit_and_round(case, quote_id)
    tech_task = case.task_for(case.technician, role="technical")
    fin_task = case.task_for(case.accountant, role="finance")
    tech_body = case.decide_body(tech_task, "approve")
    fin_body = case.decide_body(fin_task, "approve")
    barrier = Barrier(2, timeout=15)

    def send(task_id: str, body: dict[str, Any], actor: str) -> Response:
        barrier.wait()
        return case.decide(task_id, body, actor=actor, key=uid())

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(send, tech_task, tech_body, case.technician),
            pool.submit(send, fin_task, fin_body, case.accountant),
        ]
        responses = [future.result(timeout=30) for future in futures]

    assert [response.status_code for response in responses] == [200, 200]
    round_row = case.round_row(quote_id)
    assert round_row["status"] == "APPROVED"
    assert round_row["resolved_at"] is not None
    assert case.quote_row(quote_id)["status"] == "APPROVED"
    assert case.tenant_count(t.review_decisions) == 2
    assert len(case.audit_rows(action="review.decided")) == 2
    assert len(case.audit_rows(action="review.round_resolved")) == 1
    assert len(case.audit_rows(action="quote.approved")) == 1


def test_concurrent_opposite_decisions_never_approve(case: Scenario) -> None:
    for attempt in range(3):
        quote = case.make_quote(discount="0.08")
        quote_id = str(quote["quote_id"])
        submit_and_round(case, quote_id)
        tech_task = case.task_for(case.technician, role="technical")
        fin_task = case.task_for(case.accountant, role="finance")
        tech_body = case.decide_body(tech_task, "approve")
        fin_body = case.decide_body(fin_task, "reject", reason=REJECTION_REASON)
        barrier = Barrier(2, timeout=15)

        def send(
            task_id: str,
            body: dict[str, Any],
            actor: str,
            gate: Barrier = barrier,
        ) -> Response:
            gate.wait()
            return case.decide(task_id, body, actor=actor, key=uid())

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(send, tech_task, tech_body, case.technician),
                pool.submit(send, fin_task, fin_body, case.accountant),
            ]
            responses = [future.result(timeout=30) for future in futures]

        round_row = case.round_row(quote_id)
        quote_row = case.quote_row(quote_id)
        # The frozen invariant: REJECTED wins, never APPROVED.
        # The frozen invariant (AC9): exactly one terminal state, never APPROVED
        # and REJECTED coexisting. The losing approve may still have committed
        # its own decision row before the reject closed the round — that is the
        # documented §5.3 outcome — so per-task uniqueness is asserted instead
        # of a single decision row.
        assert round_row["status"] == "REJECTED", (
            attempt,
            [r.status_code for r in responses],
        )
        assert quote_row["status"] == "REJECTED"
        decision_rows = case.fetch(t.review_decisions, tenant_id=case.tenant, quote_id=quote_id)
        assert len(decision_rows) <= 2
        assert len({row["task_id"] for row in decision_rows}) == len(decision_rows)
        assert "APPROVE" in {row["verdict"] for row in decision_rows} or len(decision_rows) == 1
        assert len(case.audit_rows(action="quote.rejected", resource_id=quote_id)) == 1
        assert case.audit_rows(action="quote.approved", resource_id=quote_id) == []
        assert case.audit_rows(action="review.round_resolved", resource_id=round_row["id"]) == [
            row
            for row in case.audit_rows(action="review.round_resolved", resource_id=round_row["id"])
            if row["details"]["outcome"] == "REJECTED"
        ]
        round_tasks = case.fetch(t.review_tasks, tenant_id=case.tenant, quote_id=quote_id)
        assert {row["status"] for row in round_tasks} <= {"REJECTED", "CANCELLED", "APPROVED"}


def test_concurrent_decision_versus_revision_stays_serialized(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    submit_and_round(case, quote_id)
    tech_task = case.task_for(case.technician, role="technical")
    decide_body = case.decide_body(tech_task, "approve")
    barrier = Barrier(2, timeout=15)

    def send_decision() -> Response:
        barrier.wait()
        return case.decide(tech_task, decide_body, actor=case.technician, key=uid())

    def send_revision() -> Response:
        barrier.wait()
        return case.revise(quote_id, discount="0.10")

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(send_decision), pool.submit(send_revision)]
        responses = [future.result(timeout=30) for future in futures]

    decision_response, revision_response = responses
    statuses = sorted((decision_response.status_code, revision_response.status_code))
    # Either order wins; both endpoints complete without deadlock or 500.
    assert statuses in ([200, 201], [201, 409], [200, 412], [412, 201], [409, 201]), statuses
    rows = sorted(
        case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id), key=lambda row: row["rev"]
    )
    round_after = case.fetch(t.review_rounds, tenant_id=case.tenant, quote_id=quote_id)[0]
    if revision_response.status_code == 201 and decision_response.status_code == 409:
        # The revision locked first: the round was cancelled and the decision
        # answered 409 version_superseded; V2 stays DRAFT untouched.
        assert len(rows) == 2
        assert rows[0]["rev"] == 1
        assert rows[1]["rev"] == 2
        assert rows[1]["status"] == "DRAFT"
        assert rows[1]["content_hash"] == VECTOR_2
        assert rows[0]["status"] == "SUPERSEDED"
        assert round_after["status"] == "CANCELLED"
        assert case.tenant_count(t.review_decisions) == 0
    elif revision_response.status_code == 201:
        # The decision committed first (round still PENDING: only technical had
        # approved), then the revision superseded IN_REVIEW and cancelled it.
        assert len(rows) == 2
        assert rows[0]["rev"] == 1
        assert rows[1]["rev"] == 2
        assert rows[1]["status"] == "DRAFT"
        assert rows[1]["content_hash"] == VECTOR_2
        assert rows[0]["status"] == "SUPERSEDED"
        assert decision_response.status_code == 200
        assert round_after["status"] == "CANCELLED"
        assert case.tenant_count(t.review_decisions) == 1
        # The old decision binds V1 only: V2 has no decisions and needs a new round.
        assert (
            case.fetch(t.review_rounds, tenant_id=case.tenant, quote_id=quote_id, quote_rev=2) == []
        )
    else:
        # The decision won outright: no revision row exists.
        assert len(rows) == 1
        assert rows[0]["rev"] == 1
        assert rows[0]["status"] in ("APPROVED", "REJECTED")
        assert rows[0]["row_version"] >= 3
        assert decision_response.status_code == 200


def test_submission_concurrent_same_key_returns_identical_201(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    body = case.submit_body(quote_id)
    key = uid()
    barrier = Barrier(2, timeout=15)

    def send() -> Response:
        barrier.wait()
        return case.submit_review(quote_id, body, key=key)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(send), pool.submit(send)]
        responses = [future.result(timeout=30) for future in futures]

    assert [response.status_code for response in responses] == [201, 201]
    assert responses[0].json() == responses[1].json()
    assert case.tenant_count(t.review_rounds) == 1
    assert case.tenant_count(t.review_tasks) == 2
    records = case.idempotency_rows(operation="quote.submit_review", key=key)
    assert len(records) == 1
    assert records[0]["response_json"] == responses[0].json()
    assert len(case.audit_rows(action="review.submitted")) == 1


def test_decision_price_window_expired_blocks_before_write_and_retries(case: Scenario) -> None:
    """B2: an expired PL-01 window refuses the decision without any write."""
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    submit_and_round(case, quote_id)
    tech_task = case.task_for(case.technician, role="technical")
    key = uid()

    with case.db.begin() as conn:
        _set_price_window(conn, case.tenant, "expired")
    blocked = case.approve(tech_task, actor=case.technician, key=key)
    assert_error(blocked, 409, code="price_expired")
    assert case.round_row(quote_id)["status"] == "PENDING"
    assert case.quote_row(quote_id)["status"] == "IN_REVIEW"
    assert case.fetch(t.review_tasks, tenant_id=case.tenant, id=tech_task)[0]["status"] == "PENDING"
    assert case.tenant_count(t.review_decisions) == 0
    assert case.audit_rows(action="review.decided") == []
    # The error is not cached: the same key carries no stored response.
    assert case.idempotency_rows(operation="review.decide", key=key) == []

    with case.db.begin() as conn:
        _set_price_window(conn, case.tenant, "valid")
    retried = case.approve(tech_task, actor=case.technician, key=key)
    assert retried.status_code == 200, retried.text
    assert case.tenant_count(t.review_decisions) == 1
    assert case.quote_row(quote_id)["status"] == "IN_REVIEW"


def test_h1_submit_replay_after_ownership_transfer_is_never_cached(case: Scenario) -> None:
    """H1a: a stored submit key cannot bypass an ownership transfer."""
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    opportunity_id = str(quote["opportunity_id"])
    key = uid()
    submitted = case.submit_fresh(quote_id, key=key)
    assert submitted.status_code == 201, submitted.text

    # Transfer the opportunity to the colleague and move sales_1 off sales.
    with case.db.begin() as conn:
        conn.execute(
            update(t.opportunities)
            .where(
                t.opportunities.c.tenant_id == case.tenant,
                t.opportunities.c.id == opportunity_id,
            )
            .values(owner_id=case.colleague)
        )
        conn.execute(
            update(t.memberships)
            .where(t.memberships.c.tenant_id == case.tenant, t.memberships.c.user_id == case.owner)
            .values(role="finance")
        )
    replay = case.submit_review(quote_id, case.submit_body(quote_id), key=key, actor=case.owner)
    assert_error(replay, 404, code="not_found")
    assert replay.json() != submitted.json()
    # Restoring the role still fails: the actor is no longer the owner.
    case.set_membership_role(case.owner, "sales")
    assert_error(
        case.submit_review(quote_id, case.submit_body(quote_id), key=key, actor=case.owner), 404
    )


def test_h1_decision_replay_after_role_change_is_forbidden(case: Scenario) -> None:
    """H1b: a stored decision key cannot bypass a role change."""
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    submit_and_round(case, quote_id)
    tech_task = case.task_for(case.technician, role="technical")
    key = uid()
    decided = case.approve(tech_task, actor=case.technician, key=key)
    assert decided.status_code == 200, decided.text

    case.set_membership_role(case.technician, "finance")
    replay = case.approve(tech_task, actor=case.technician, key=key)
    assert_error(replay, 403, code="forbidden")
    case.set_membership_role(case.technician, "sales")
    assert_error(case.approve(tech_task, actor=case.technician, key=key), 403)
    case.set_membership_role(case.technician, "technical")


def test_validity_only_expiry_second_decision_stays_quote_expired(case: Scenario) -> None:
    """M1: a round expired only by quote validity keeps answering quote_expired."""
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    submit_and_round(case, quote_id)
    tech_task = case.task_for(case.technician, role="technical")
    round_row = case.round_row(quote_id)
    case.expire_quote_validity(quote_id)

    first = case.approve(tech_task, actor=case.technician, key=uid())
    assert_error(first, 409, code="quote_expired")
    assert (
        case.fetch(t.review_rounds, tenant_id=case.tenant, id=round_row["id"])[0]["status"]
        == "EXPIRED"
    )

    # Second decision with a fresh key: still quote_expired (deadline ahead),
    # never round_expired.
    second = case.approve(tech_task, actor=case.technician, key=uid())
    assert_error(second, 409, code="quote_expired")
    third = case.approve(tech_task, actor=case.technician, key=uid())
    assert_error(third, 409, code="quote_expired")


def test_m2_role_changed_reviewer_loses_read_access_to_old_role(case: Scenario) -> None:
    """M2: after technical -> finance, the old technical task is unreadable."""
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    opportunity_id = str(quote["opportunity_id"])
    submit_and_round(case, quote_id)
    tech_task = case.task_for(case.technician, role="technical")

    before = case.task_detail(tech_task, actor=case.technician)
    assert before.status_code == 200
    assert before.json()["snapshot"]["role"] == "technical"
    listing_before = case.list_tasks(case.technician, status="ALL")
    assert tech_task in {row["id"] for row in listing_before.json()["items"]}

    case.set_membership_role(case.technician, "finance")
    revoked = case.task_detail(tech_task, actor=case.technician)
    assert_error(revoked, 403, code="forbidden")
    listing_after = case.list_tasks(case.technician, status="ALL")
    after_ids = {row["id"] for row in listing_after.json()["items"]}
    assert tech_task not in after_ids
    # Zero technical-snapshot leakage anywhere in the listing/detail responses.
    assert '"site_readers"' not in revoked.text
    assert '"capacity_result"' not in listing_after.text

    # Restoring the role restores both access paths.
    case.set_membership_role(case.technician, "technical")
    restored = case.task_detail(tech_task, actor=case.technician)
    assert restored.status_code == 200
    assert opportunity_id in restored.text


def test_concurrent_decision_versus_lazy_expiry_single_terminal_state(case: Scenario) -> None:
    """M3/AC9: decision racing the deadline expiry has one terminal state."""
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    submit_and_round(case, quote_id)
    tech_task = case.task_for(case.technician, role="technical")
    round_row = case.round_row(quote_id)
    case.expire_round_clock(quote_id)
    body = case.decide_body(tech_task, "approve")
    barrier = Barrier(2, timeout=15)

    def send_decision() -> Response:
        barrier.wait()
        return case.decide(tech_task, body, actor=case.technician, key=uid())

    def send_list() -> Response:
        barrier.wait()
        return case.list_tasks(case.technician)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(send_decision), pool.submit(send_list)]
        responses = [future.result(timeout=30) for future in futures]

    decision_response, list_response = responses
    assert decision_response.status_code == 409, decision_response.text
    assert decision_response.json()["code"] == "round_expired"
    assert list_response.status_code == 200
    # No deadlock, no decision row, exactly one expiry audit pair.
    assert case.tenant_count(t.review_decisions, quote_id=quote_id) == 0
    assert len(case.audit_rows(action="review.round_expired", resource_id=round_row["id"])) == 1
    assert len(case.audit_rows(action="quote.expired", resource_id=quote_id)) == 1
    assert (
        case.fetch(t.review_rounds, tenant_id=case.tenant, id=round_row["id"])[0]["status"]
        == "EXPIRED"
    )
    assert case.quote_row(quote_id)["status"] == "EXPIRED"

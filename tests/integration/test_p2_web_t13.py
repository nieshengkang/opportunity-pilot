"""T13 web integration checks: W04 submit entry, W08 list, W09/W10 detail and decisions."""

import html as html_lib
import os
import re
import secrets
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from pydantic import SecretStr
from sqlalchemy import Connection, Engine, Table, create_engine, func, select, text, update

from pilot.adapters import tables as t
from pilot.adapters.database import database_url
from pilot.api.main import create_app
from pilot.config import Settings

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(os.getenv("PILOT_TEST_POSTGRES") != "1", reason="PostgreSQL opt-in"),
]

SENSITIVE = "SENSITIVE-WEB-T13"
VECTOR_1 = "421cf87c889c5dd2d2159612d843ee430fb12ee16d76779cbe2eb532a80ea441"
REJECTION_REASON = "需调整折扣"
# Zero-leakage word lists for the technical view (contract §4.3 / FE report §3.3).
TECH_MONEY_SNIPPETS = (
    "353464.00",
    "364990.00",
    "312800.00",
    "40664.00",
    "360000.00",
    "176640.00",
    "192000.00",
    "22963.20",
    "0.080000",
    "0.130000",
    "800.00",
    "4600.00",
    "68000.00",
    "24800.00",
    "CNY",
)
TECH_FORBIDDEN_WORDS = ("预算", "折扣", "税", "单价", "净额", "含税", "金额")
FIN_FORBIDDEN_WORDS = (
    "园区",
    "依赖路径",
    "引用证据",
    "容量与匹配",
    "需求分布",
    "site_readers",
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
    manager: str = field(default_factory=uid)
    knowledge_admin: str = field(default_factory=uid)
    disabled: str = field(default_factory=uid)
    disabled_technician: str = field(default_factory=uid)
    outsider: str = field(default_factory=uid)

    def token(self, actor: str, *, expired: bool = False) -> str:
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
        return str(jwt.encode(claims, self.signing_key, algorithm="HS256"))

    def bearer(self, actor: str | None = None, *, expired: bool = False) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token(actor or self.owner, expired=expired)}"}

    def cookie(self, actor: str | None = None) -> dict[str, str]:
        return {"pilot_access_token": self.token(actor or self.owner)}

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

    def idempotency_rows(self, **where: Any) -> list[dict[str, Any]]:
        return self.fetch(t.idempotency_records, tenant_id=self.tenant, **where)

    def _api_post(self, path: str, actor: str, payload: dict[str, Any], **extra: Any) -> Response:
        headers = self.bearer(actor) | {"Idempotency-Key": uid()} | extra
        return self.client.post(path, headers=headers, json=payload)

    def make_quote(self, *, discount: str = "0.08", budget: str = "360000.00") -> dict[str, Any]:
        created = self._api_post(
            "/v1/opportunities",
            self.owner,
            {
                "account_id": "ACME",
                "title": "园区门禁·WebT13-" + uid()[:8],
                "budget_incl_tax": budget,
                "currency": "CNY",
            },
        )
        assert created.status_code == 201, created.text
        opportunity_id = str(created.json()["id"])
        confirmed = self.client.put(
            f"/v1/opportunities/{opportunity_id}/requirements",
            headers=self.bearer(self.owner) | {"Idempotency-Key": uid(), "If-Match": '"0"'},
            json={"fields": complete_fields(budget_incl_tax=budget), "confirm": True},
        )
        assert confirmed.status_code == 200, confirmed.text
        matched = self._api_post(
            f"/v1/opportunities/{opportunity_id}/matches", self.owner, {"requirement_rev": 1}
        )
        assert matched.status_code == 201, matched.text
        match_id = str(matched.json()["id"])
        proposed = self._api_post(
            f"/v1/opportunities/{opportunity_id}/proposals",
            self.owner,
            {"match_id": match_id, "requirement_rev": 1},
        )
        assert proposed.status_code == 201, proposed.text
        quoted = self._api_post(
            f"/v1/opportunities/{opportunity_id}/quotes",
            self.owner,
            {"proposal_rev": 1, "match_id": match_id, "discount_requested": discount},
        )
        assert quoted.status_code == 201, quoted.text
        body: dict[str, Any] = quoted.json()
        body["opportunity_id"] = opportunity_id
        return body

    def submit_review_api(self, quote_id: str, *, actor: str | None = None) -> Response:
        row = self.fetch(t.quotes, tenant_id=self.tenant, id=quote_id)[-1]
        headers = self.bearer(actor or self.owner) | {"Idempotency-Key": uid()}
        headers["If-Match"] = '"' + str(int(row["row_version"])) + '"'
        return self.client.post(
            f"/v1/quotes/{quote_id}/reviews",
            headers=headers,
            json={"revision": int(row["rev"]), "content_hash": str(row["content_hash"])},
        )

    def round_row(self, quote_id: str) -> dict[str, Any]:
        rows = self.fetch(t.review_rounds, tenant_id=self.tenant, quote_id=quote_id)
        assert len(rows) == 1, rows
        return rows[0]

    def task_for(self, actor: str, *, role: str | None = None, status: str = "PENDING") -> str:
        rows = self.fetch(t.review_tasks, tenant_id=self.tenant, assignee_id=actor)
        rows = [row for row in rows if row["status"] == status]
        if role is not None:
            rows = [row for row in rows if row["required_role"] == role]
        assert len(rows) == 1, rows
        return str(rows[0]["id"])

    def quote_row(self, quote_id: str, rev: int = 1) -> dict[str, Any]:
        return self.fetch(t.quotes, tenant_id=self.tenant, id=quote_id, rev=rev)[0]

    def set_membership_active(self, user_id: str, active: bool) -> None:
        with self.db.begin() as conn:
            conn.execute(
                update(t.memberships)
                .where(t.memberships.c.tenant_id == self.tenant, t.memberships.c.user_id == user_id)
                .values(active=active)
            )

    def approve_api(self, task_id: str, *, actor: str | None = None) -> Response:
        task = self.fetch(t.review_tasks, tenant_id=self.tenant, id=task_id)[0]
        headers = self.bearer(actor or str(task["assignee_id"])) | {"Idempotency-Key": uid()}
        return self.client.post(
            f"/v1/review-tasks/{task_id}/decisions",
            headers=headers,
            json={
                "round_no": 1,
                "content_hash": str(task["content_hash"]),
                "decision": "approve",
            },
        )

    def expire_round_clock(self, quote_id: str) -> None:
        """Pull the pending round's deadline into the past (deadline_at > created_at)."""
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


@pytest.fixture
def case() -> Iterator[Scenario]:
    key = secrets.token_hex(32)
    settings = Settings(jwt_secret=SecretStr(key))
    url = database_url(settings)
    assert url is not None
    db = create_engine(url)
    try:
        with TestClient(create_app(settings), follow_redirects=False) as client:
            c = Scenario(db, client, key)
            tenants = [c.tenant, c.other]
            roles = {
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
            extra_users = [c.technician_other]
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


def hidden_value(body: str, name: str) -> str:
    pattern = re.compile(rf'<input[^>]*\bname="{re.escape(name)}"[^>]*\bvalue="([^"]*)"')
    match = pattern.search(body)
    assert match is not None, f"hidden input {name!r} not found"
    return str(html_lib.unescape(match.group(1)))


def csrf_cookie_value(response: Response) -> str:
    header = response.headers.get("set-cookie", "")
    match = re.search(r"pilot_csrf=([^;,\s]+)", header)
    assert match is not None, header
    return match.group(1)


def cookie_header(cookies: dict[str, str]) -> dict[str, str]:
    return {"Cookie": "; ".join(f"{name}={value}" for name, value in cookies.items())}


def assert_html_error(response: Response, status: int, code: str) -> str:
    assert response.status_code == status, response.text
    assert response.headers["content-type"].startswith("text/html")
    body = response.text
    assert body.lstrip().lower().startswith("<!doctype html>")
    assert "请求未完成" in body
    assert f'<code class="code">{code}</code>' in body
    assert response.headers["X-Trace-ID"]
    assert "Traceback" not in body
    assert "SELECT " not in body
    assert "Bearer " not in body
    assert SENSITIVE not in body
    return body


def assert_rerender(response: Response, status: int, code: str) -> str:
    """Inline error re-render of the original page (alert + code pill, no error page)."""
    assert response.status_code == status, response.text
    assert response.headers["content-type"].startswith("text/html")
    body = response.text
    assert body.lstrip().lower().startswith("<!doctype html>")
    assert f'<span class="code-pill">{code}</span>' in body
    assert "alert-error" in body
    assert response.headers["X-Trace-ID"]
    assert "Traceback" not in body
    assert "SELECT " not in body
    assert "Bearer " not in body
    assert SENSITIVE not in body
    return body


def form_post(
    case: Scenario,
    path: str,
    data: dict[str, Any],
    *,
    actor: str | None = None,
    bearer: bool = True,
    cookies: dict[str, str] | None = None,
) -> Response:
    headers: dict[str, str] = {}
    if bearer:
        headers |= case.bearer(actor)
    if cookies:
        # Starlette deprecates per-request cookies=; pass them via the header.
        headers |= cookie_header(cookies)
    return case.client.post(path, data=data, headers=headers)


def _w04_with_csrf(case: Scenario, opportunity_id: str, actor: str) -> tuple[Response, str]:
    cookies = case.cookie(actor)
    page = case.client.get(f"/web/opportunities/{opportunity_id}", headers=cookie_header(cookies))
    assert page.status_code == 200, page.text
    return page, csrf_cookie_value(page)


def test_web_w04_renders_submit_form_and_review_flow(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    opportunity_id = str(quote["opportunity_id"])
    assert quote["can_submit"] is True

    page, csrf = _w04_with_csrf(case, opportunity_id, case.owner)
    body = page.text
    assert quote_id in body
    assert "353464.00" in body
    assert "提交审批" in body
    action = f'href="/web/opportunities/{opportunity_id}/requirements"'
    assert action in body
    assert 'action="/web/quotes/' in body
    assert hidden_value(body, "revision") == "1"
    assert hidden_value(body, "content_hash") == VECTOR_1
    assert hidden_value(body, "if_match") == '"1"'
    assert re.fullmatch(r"[0-9a-f]{32}", hidden_value(body, "idempotency_key"))
    assert hidden_value(body, "csrf_token") == csrf

    base_form: dict[str, Any] = {
        "revision": "1",
        "content_hash": VECTOR_1,
        "if_match": '"1"',
        "idempotency_key": uid(),
    }
    # Missing CSRF under cookie auth: 403 HTML, zero rounds.
    denied = form_post(
        case,
        f"/web/quotes/{quote_id}/reviews",
        base_form,
        actor=case.owner,
        bearer=False,
        cookies=case.cookie(case.owner),
    )
    assert_html_error(denied, 403, "forbidden")
    assert case.tenant_count(t.review_rounds) == 0

    ok = form_post(
        case,
        f"/web/quotes/{quote_id}/reviews",
        base_form | {"csrf_token": csrf},
        actor=case.owner,
        bearer=False,
        cookies=case.cookie(case.owner) | {"pilot_csrf": csrf},
    )
    assert ok.status_code == 303, ok.text
    assert ok.headers["location"] == (f"/web/opportunities/{opportunity_id}?flash=review_submitted")
    assert case.tenant_count(t.review_rounds) == 1
    assert case.tenant_count(t.review_tasks) == 2
    assert case.quote_row(quote_id)["status"] == "IN_REVIEW"

    # Same-key replay: 303 again, still exactly one round.
    replay = form_post(
        case,
        f"/web/quotes/{quote_id}/reviews",
        base_form | {"csrf_token": csrf},
        actor=case.owner,
        bearer=False,
        cookies=case.cookie(case.owner) | {"pilot_csrf": csrf},
    )
    assert replay.status_code == 303
    assert replay.headers["location"] == ok.headers["location"]
    assert case.tenant_count(t.review_rounds) == 1

    # W04 now renders the IN_REVIEW progress table without approval opinions.
    progress, csrf2 = _w04_with_csrf(case, opportunity_id, case.owner)
    progress_body = progress.text
    assert "审批进度" in progress_body
    assert "technical" in progress_body
    assert "finance" in progress_body
    assert case.technician in progress_body
    assert "报价已被驳回" not in progress_body
    assert 'value="approve"' not in progress_body


def test_web_w04_submit_errors_rerender_detail_html(case: Scenario) -> None:
    # C02 over-budget: the W04 page shows blockers and no submit form.
    blocked_quote = case.make_quote(discount="0.05", budget="360000.00")
    blocked_id = str(blocked_quote["quote_id"])
    blocked_opp = str(blocked_quote["opportunity_id"])
    page, csrf = _w04_with_csrf(case, blocked_opp, case.owner)
    body = page.text
    assert "暂不可送审" in body
    assert "超出预算 4990.00 元，禁止送审。" in body
    assert "提交审批" not in body
    blocked_hash = str(blocked_quote["content_hash"])
    forced = form_post(
        case,
        f"/web/quotes/{blocked_id}/reviews",
        {
            "revision": "1",
            "content_hash": blocked_hash,
            "if_match": '"1"',
            "idempotency_key": uid(),
            "csrf_token": csrf,
        },
        actor=case.owner,
        cookies=case.cookie(case.owner) | {"pilot_csrf": csrf},
        bearer=False,
    )
    error_body = assert_rerender(forced, 409, "quote_blocked")
    assert "报价超出预算" in error_body
    assert case.tenant_count(t.review_rounds) == 0

    # version_mismatch: stale if_match re-renders W04 with the error code.
    fresh = case.make_quote(discount="0.08")
    fresh_id = str(fresh["quote_id"])
    fresh_opp = str(fresh["opportunity_id"])
    mismatch = form_post(
        case,
        f"/web/quotes/{fresh_id}/reviews",
        {
            "revision": "1",
            "content_hash": VECTOR_1,
            "if_match": '"999"',
            "idempotency_key": uid(),
            "csrf_token": csrf,
        },
        actor=case.owner,
        cookies=case.cookie(case.owner) | {"pilot_csrf": csrf},
        bearer=False,
    )
    mismatch_body = assert_rerender(mismatch, 412, "version_mismatch")
    assert fresh_opp in mismatch_body
    assert "提交审批" in mismatch_body

    # content_hash_mismatch likewise re-renders the detail page.
    hash_mismatch = form_post(
        case,
        f"/web/quotes/{fresh_id}/reviews",
        {
            "revision": "1",
            "content_hash": "0" * 64,
            "if_match": '"1"',
            "idempotency_key": uid(),
            "csrf_token": csrf,
        },
        actor=case.owner,
        cookies=case.cookie(case.owner) | {"pilot_csrf": csrf},
        bearer=False,
    )
    assert_rerender(hash_mismatch, 412, "content_hash_mismatch")

    # no_eligible_approver: disable finance, submit with correct preconditions.
    case.set_membership_active(case.accountant, False)
    no_approver = form_post(
        case,
        f"/web/quotes/{fresh_id}/reviews",
        {
            "revision": "1",
            "content_hash": VECTOR_1,
            "if_match": '"1"',
            "idempotency_key": uid(),
            "csrf_token": csrf,
        },
        actor=case.owner,
        cookies=case.cookie(case.owner) | {"pilot_csrf": csrf},
        bearer=False,
    )
    no_approver_body = assert_rerender(no_approver, 422, "no_eligible_approver")
    assert "需管理员配置审批成员" in no_approver_body
    case.set_membership_active(case.accountant, True)

    # price_expired: expire the price window, submit with correct preconditions.
    with case.db.begin() as conn:
        _set_price_window(conn, case.tenant, "expired")
    price = form_post(
        case,
        f"/web/quotes/{fresh_id}/reviews",
        {
            "revision": "1",
            "content_hash": VECTOR_1,
            "if_match": '"1"',
            "idempotency_key": uid(),
            "csrf_token": csrf,
        },
        actor=case.owner,
        cookies=case.cookie(case.owner) | {"pilot_csrf": csrf},
        bearer=False,
    )
    assert_rerender(price, 409, "price_expired")
    with case.db.begin() as conn:
        _set_price_window(conn, case.tenant, "valid")

    # quote_expired: force valid_until into the past; 409 re-render plus the
    # lazy-expiry commit persists the EXPIRED state in the database.
    case.expire_quote_validity(fresh_id)
    expired = form_post(
        case,
        f"/web/quotes/{fresh_id}/reviews",
        {
            "revision": "1",
            "content_hash": VECTOR_1,
            "if_match": '"1"',
            "idempotency_key": uid(),
            "csrf_token": csrf,
        },
        actor=case.owner,
        cookies=case.cookie(case.owner) | {"pilot_csrf": csrf},
        bearer=False,
    )
    expired_body = assert_rerender(expired, 409, "quote_expired")
    assert fresh_opp in expired_body
    assert case.quote_row(fresh_id)["status"] == "EXPIRED"
    assert case.tenant_count(t.review_rounds) == 0


def test_web_w04_submit_permissions(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    body_form = {
        "revision": "1",
        "content_hash": VECTOR_1,
        "if_match": '"1"',
        "idempotency_key": uid(),
    }
    # No token at all: 401 HTML.
    assert_html_error(
        case.client.post(f"/web/quotes/{quote_id}/reviews", data=body_form), 401, "unauthorized"
    )
    # Disabled member: 403.
    assert_html_error(
        form_post(case, f"/web/quotes/{quote_id}/reviews", body_form, actor=case.disabled),
        403,
        "forbidden",
    )
    # Unassigned reviewer: 404 (hidden existence).
    assert_html_error(
        form_post(case, f"/web/quotes/{quote_id}/reviews", body_form, actor=case.technician),
        404,
        "not_found",
    )
    # Sales colleague (not owner): 404.
    assert_html_error(
        form_post(case, f"/web/quotes/{quote_id}/reviews", body_form, actor=case.colleague),
        404,
        "not_found",
    )
    assert case.quote_row(quote_id)["status"] == "DRAFT"
    assert case.tenant_count(t.review_rounds) == 0


def test_web_w08_list_roles_filters_and_zero_leakage(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    case.submit_review_api(quote_id)
    tech_task = case.task_for(case.technician, role="technical")
    fin_task = case.task_for(case.accountant, role="finance")

    listing = case.client.get("/web/review-tasks", headers=case.bearer(case.technician))
    assert listing.status_code == 200, listing.text
    body = listing.text
    assert tech_task in body
    assert "待办详情" not in body or tech_task in body
    assert 'href="/web/review-tasks/' in body
    assert "暂无待处理任务" not in body
    for snippet in ("353464.00", "360000.00", "0.080000", REJECTION_REASON, "800.00"):
        assert snippet not in body, snippet
    # Status filter links render for every frozen choice.
    for choice in ("PENDING", "APPROVED", "REJECTED", "EXPIRED", "CANCELLED", "ALL"):
        assert f'href="/web/review-tasks?status={choice}"' in body

    # Finance sees only their own row.
    fin_listing = case.client.get("/web/review-tasks", headers=case.bearer(case.accountant))
    assert fin_listing.status_code == 200
    assert fin_task in fin_listing.text
    assert tech_task not in fin_listing.text

    # Approve technical; ALL view now shows both states, PENDING view only finance.
    assert case.approve_api(tech_task).status_code == 200
    all_view = case.client.get("/web/review-tasks?status=ALL", headers=case.bearer(case.technician))
    assert all_view.status_code == 200
    all_ids = {
        row_id for row_id in re.findall(r"/web/review-tasks/([0-9A-Za-z-]+)?", all_view.text)
    }
    assert tech_task in all_ids
    approved_view = case.client.get(
        "/web/review-tasks?status=APPROVED", headers=case.bearer(case.technician)
    )
    assert tech_task in approved_view.text
    pending_view = case.client.get(
        "/web/review-tasks?status=PENDING", headers=case.bearer(case.technician)
    )
    assert tech_task not in pending_view.text
    assert "暂无待处理任务" in pending_view.text

    # Expire the round: EXPIRED filter shows the finance row.
    case.expire_round_clock(quote_id)
    expired_decision = case.approve_api(fin_task)
    assert expired_decision.status_code == 409
    expired_view = case.client.get(
        "/web/review-tasks?status=EXPIRED", headers=case.bearer(case.accountant)
    )
    assert fin_task in expired_view.text
    cancelled_view = case.client.get(
        "/web/review-tasks?status=CANCELLED", headers=case.bearer(case.accountant)
    )
    assert "暂无" in cancelled_view.text

    # Illegal status: 422 HTML.
    bogus = case.client.get("/web/review-tasks?status=BOGUS", headers=case.bearer(case.technician))
    body = assert_html_error(bogus, 422, "invalid_request")
    assert "status" in body

    # Navigation role isolation.
    owner_list = case.client.get("/web/opportunities", headers=case.bearer(case.owner))
    assert "我的待办" not in owner_list.text
    tech_nav = case.client.get("/web/opportunities", headers=case.bearer(case.technician))
    assert 'href="/web/review-tasks"' in tech_nav.text
    fin_nav = case.client.get("/web/opportunities", headers=case.bearer(case.accountant))
    assert 'href="/web/review-tasks"' in fin_nav.text

    # Forbidden roles and tenants: 404 HTML; disabled member: 403; no token: 401.
    for actor in (case.owner, case.colleague, case.manager, case.knowledge_admin):
        assert_html_error(
            case.client.get("/web/review-tasks", headers=case.bearer(actor)), 404, "not_found"
        )
    assert_html_error(
        case.client.get("/web/review-tasks", headers=case.bearer(case.outsider)),
        404,
        "not_found",
    )
    assert_html_error(
        case.client.get("/web/review-tasks", headers=case.bearer(case.disabled)),
        403,
        "forbidden",
    )
    assert_html_error(case.client.get("/web/review-tasks"), 401, "unauthorized")


def _detail_with_csrf(case: Scenario, task_id: str, actor: str) -> tuple[Response, str]:
    cookies = case.cookie(actor)
    page = case.client.get(f"/web/review-tasks/{task_id}", headers=cookie_header(cookies))
    assert page.status_code == 200, page.text
    return page, csrf_cookie_value(page)


def test_web_w09_technical_view_is_cropped_and_decision_form_renders(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    opportunity_id = str(quote["opportunity_id"])
    case.submit_review_api(quote_id)
    tech_task = case.task_for(case.technician, role="technical")

    detail, csrf = _detail_with_csrf(case, tech_task, case.technician)
    body = detail.text
    assert "审批材料 · 技术视角" in body
    assert "需求分布" in body
    assert "容量与匹配" in body
    assert "方案配置" in body
    assert "引用证据" in body
    assert "D1@2" in body
    assert tech_task in body
    assert opportunity_id in body
    # Zero money leakage in the whole HTML: amounts, rates, currency symbol word.
    for snippet in TECH_MONEY_SNIPPETS:
        assert snippet not in body, snippet
    for word in TECH_FORBIDDEN_WORDS:
        assert word not in body, word
    # Decision form present with all hidden bindings.
    assert 'action="/web/review-tasks/' in body
    assert "/decisions" in body
    assert 'name="decision"' in body
    assert 'value="approve"' in body
    assert 'value="reject"' in body
    assert 'name="reason"' in body
    assert hidden_value(body, "round_no") == "1"
    assert hidden_value(body, "content_hash") == VECTOR_1
    assert hidden_value(body, "idempotency_key")
    assert hidden_value(body, "csrf_token") == csrf


def test_web_w09_finance_view_shows_money_without_technical_blocks(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    case.submit_review_api(quote_id)
    fin_task = case.task_for(case.accountant, role="finance")

    detail, _ = _detail_with_csrf(case, fin_task, case.accountant)
    body = detail.text
    assert "审批材料 · 财务视角" in body
    assert "353464.00" in body
    assert "360000.00" in body
    assert "0.080000" in body
    assert "800.00" in body
    assert "报价行明细" in body
    for word in FIN_FORBIDDEN_WORDS:
        assert word not in body, word
    assert "80 个" not in body


def test_web_w10_csrf_missing_then_approve_flow(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    case.submit_review_api(quote_id)
    tech_task = case.task_for(case.technician, role="technical")
    _, csrf = _detail_with_csrf(case, tech_task, case.technician)
    form_state = {
        "decision": "approve",
        "reason": "",
        "round_no": "1",
        "content_hash": VECTOR_1,
        "idempotency_key": uid(),
    }

    # Missing CSRF under cookie auth: 403 HTML, no decision recorded.
    denied = form_post(
        case,
        f"/web/review-tasks/{tech_task}/decisions",
        form_state,
        actor=case.technician,
        bearer=False,
        cookies=case.cookie(case.technician),
    )
    assert_html_error(denied, 403, "forbidden")
    assert case.tenant_count(t.review_decisions) == 0

    approved = form_post(
        case,
        f"/web/review-tasks/{tech_task}/decisions",
        form_state | {"csrf_token": csrf},
        actor=case.technician,
        bearer=False,
        cookies=case.cookie(case.technician) | {"pilot_csrf": csrf},
    )
    assert approved.status_code == 303, approved.text
    assert approved.headers["location"] == (
        "/web/review-tasks?status=PENDING&flash=decision_approved"
    )
    assert case.tenant_count(t.review_decisions) == 1
    assert case.quote_row(quote_id)["status"] == "IN_REVIEW"

    # The detail page is now a read-only terminal view: no decision form.
    readonly, _ = _detail_with_csrf(case, tech_task, case.technician)
    body = readonly.text
    assert "/decisions" not in body
    assert "只读" in body
    assert "已同意" in body


def test_web_w10_reject_validation_then_rejection_flow(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    case.submit_review_api(quote_id)
    tech_task = case.task_for(case.technician, role="technical")
    fin_task = case.task_for(case.accountant, role="finance")
    assert case.approve_api(tech_task).status_code == 200

    detail, csrf = _detail_with_csrf(case, fin_task, case.accountant)
    key_one = hidden_value(detail.text, "idempotency_key")
    form_state = {
        "decision": "reject",
        "reason": "",
        "round_no": "1",
        "content_hash": VECTOR_1,
        "idempotency_key": key_one,
    }
    cookies = case.cookie(case.accountant) | {"pilot_csrf": csrf}

    # Wrong round_no: 412 HTML re-render of the detail page (a valid reason is
    # required first: the form validator outranks the round binding).
    stale = form_post(
        case,
        f"/web/review-tasks/{fin_task}/decisions",
        form_state | {"round_no": "9", "reason": REJECTION_REASON, "csrf_token": csrf},
        actor=case.accountant,
        bearer=False,
        cookies=cookies,
    )
    stale_body = assert_rerender(stale, 412, "version_mismatch")
    assert "version_mismatch" in stale_body

    # Empty reject reason: 422 HTML re-render with echoed input and a NEW key.
    empty = form_post(
        case,
        f"/web/review-tasks/{fin_task}/decisions",
        form_state | {"csrf_token": csrf},
        actor=case.accountant,
        bearer=False,
        cookies=cookies,
    )
    empty_body = assert_rerender(empty, 422, "invalid_request")
    assert 'value="reject" checked' in empty_body
    assert 'aria-invalid="true"' in empty_body
    assert "reason" in empty_body
    key_two = hidden_value(empty_body, "idempotency_key")
    assert key_two != key_one
    # The re-render keeps the session CSRF cookie (no new Set-Cookie), and the
    # form token still matches it.
    assert "pilot_csrf=" not in empty.headers.get("set-cookie", "")
    csrf_two = hidden_value(empty_body, "csrf_token")
    assert csrf_two == csrf

    # Approve with a reason is also 422.
    approve_with_reason = form_post(
        case,
        f"/web/review-tasks/{fin_task}/decisions",
        {
            "decision": "approve",
            "reason": REJECTION_REASON,
            "round_no": "1",
            "content_hash": VECTOR_1,
            "idempotency_key": uid(),
            "csrf_token": csrf,
        },
        actor=case.accountant,
        bearer=False,
        cookies=cookies,
    )
    assert_rerender(approve_with_reason, 422, "invalid_request")

    # The valid rejection: 303 with decision_rejected flash.
    rejected = form_post(
        case,
        f"/web/review-tasks/{fin_task}/decisions",
        {
            "decision": "reject",
            "reason": REJECTION_REASON,
            "round_no": "1",
            "content_hash": VECTOR_1,
            "idempotency_key": key_two,
            "csrf_token": csrf_two,
        },
        actor=case.accountant,
        bearer=False,
        cookies=cookies,
    )
    assert rejected.status_code == 303, rejected.text
    assert rejected.headers["location"] == (
        "/web/review-tasks?status=PENDING&flash=decision_rejected"
    )
    assert case.tenant_count(t.review_decisions) == 2
    assert case.quote_row(quote_id)["status"] == "REJECTED"

    # Finance sees the read-only terminal view with the rejection reason.
    readonly, _ = _detail_with_csrf(case, fin_task, case.accountant)
    body = readonly.text
    assert "/decisions" not in body
    assert "只读" in body
    assert REJECTION_REASON in body
    assert "新建报价修订版本" in body
    assert "本轮已驳回" in body

    # The sales owner revisits W04: REJECTED state, reason and resubmit hint,
    # and no submit form.
    opportunity_id = str(quote["opportunity_id"])
    w04, _ = _w04_with_csrf(case, opportunity_id, case.owner)
    w04_body = w04.text
    assert "REJECTED" in w04_body
    assert REJECTION_REASON in w04_body
    assert "新建报价修订版本" in w04_body
    assert "提交审批" not in w04_body


def test_web_w09_w10_access_control(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    case.submit_review_api(quote_id)
    tech_task = case.task_for(case.technician, role="technical")
    form_state = {
        "decision": "approve",
        "reason": "",
        "round_no": "1",
        "content_hash": VECTOR_1,
        "idempotency_key": uid(),
    }

    # Not assigned: 404 HTML on detail and decision.
    for actor in (case.owner, case.colleague, case.accountant, case.manager, case.knowledge_admin):
        assert_html_error(
            case.client.get(f"/web/review-tasks/{tech_task}", headers=case.bearer(actor)),
            404,
            "not_found",
        )
        assert_html_error(
            form_post(
                case,
                f"/web/review-tasks/{tech_task}/decisions",
                form_state,
                actor=actor,
            ),
            404,
            "not_found",
        )
    # Cross-tenant technical with a valid other-tenant membership: 404.
    assert_html_error(
        case.client.get(
            f"/web/review-tasks/{tech_task}", headers=case.bearer(case.technician_other)
        ),
        404,
        "not_found",
    )
    # Disabled member: 403.
    assert_html_error(
        case.client.get(
            f"/web/review-tasks/{tech_task}", headers=case.bearer(case.disabled_technician)
        ),
        403,
        "forbidden",
    )
    case.set_membership_active(case.technician, False)
    assert_html_error(
        case.client.get(f"/web/review-tasks/{tech_task}", headers=case.bearer(case.technician)),
        403,
        "forbidden",
    )
    case.set_membership_active(case.technician, True)
    # No token: 401 HTML on both GET and POST.
    assert_html_error(case.client.get(f"/web/review-tasks/{tech_task}"), 401, "unauthorized")
    assert_html_error(
        case.client.post(f"/web/review-tasks/{tech_task}/decisions", data=form_state),
        401,
        "unauthorized",
    )
    assert case.tenant_count(t.review_decisions) == 0
    assert case.quote_row(quote_id)["status"] == "IN_REVIEW"

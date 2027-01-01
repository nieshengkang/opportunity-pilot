"""T10 web integration checks: static assets, JWT/CSRF, W01-W07 flows and HTML errors."""

import html as html_lib
import os
import re
import secrets
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from pydantic import SecretStr
from sqlalchemy import Engine, Table, create_engine, func, select

from pilot.adapters import tables as t
from pilot.adapters.database import database_url
from pilot.api.main import create_app
from pilot.config import Settings

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(os.getenv("PILOT_TEST_POSTGRES") != "1", reason="PostgreSQL opt-in"),
]

SENSITIVE = "SENSITIVE-WEB"
ROOT = Path(__file__).resolve().parents[2]
REQUIREMENT_FIELD_INPUTS = (
    "fields.site_readers",
    "fields.readers_total",
    "fields.budget_incl_tax",
    "fields.currency",
    "fields.needs_platform",
    "fields.needs_install",
    "fields.discount_requested",
)


def uid() -> str:
    return uuid4().hex


def requirement_form(overrides: dict[str, Any] | None = None, **named: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "fields.site_readers": "80, 80, 80",
        "fields.readers_total": "240",
        "fields.budget_incl_tax": "360000.00",
        "fields.currency": "CNY",
        "fields.needs_platform": "true",
        "fields.needs_install": "true",
        "fields.discount_requested": "0.08",
    }
    data.update(named)
    if overrides is not None:
        data.update(overrides)
    return data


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

    def token(self, actor: str, *, expired: bool = False) -> str:
        now = int(time.time())
        claims = {
            "sub": actor,
            "tenant_id": self.other if actor == self.outsider else self.tenant,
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

    def api_create(
        self,
        *,
        actor: str | None = None,
        title: str | None = None,
        account_id: str = "ACME",
        raw_request: str | None = None,
        message_id: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "account_id": account_id,
            "title": title or f"园区门禁·Web测试-{uid()[:8]}",
            "budget_incl_tax": "360000.00",
            "currency": "CNY",
        }
        if raw_request is not None:
            payload["raw_request"] = raw_request
        if message_id is not None:
            payload["message_id"] = message_id
        headers = self.bearer(actor or self.owner) | {"Idempotency-Key": uid()}
        response = self.client.post("/v1/opportunities", headers=headers, json=payload)
        assert response.status_code == 201, response.text
        created: dict[str, Any] = response.json()
        return created

    def add_review_task(self, opportunity_id: str, assignee: str, status: str = "PENDING") -> str:
        task_id = uid()
        with self.db.begin() as conn:
            conn.execute(
                t.review_tasks.insert().values(
                    tenant_id=self.tenant,
                    id=task_id,
                    opportunity_id=opportunity_id,
                    assignee_id=assignee,
                    status=status,
                )
            )
        return task_id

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
        with TestClient(create_app(settings), follow_redirects=False) as client:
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
    return case.client.post(path, data=data, headers=headers, cookies=cookies)


def test_web_static_assets_and_unknown_paths_return_html_404(case: Scenario) -> None:
    css = case.client.get("/web/static/app.css")
    assert css.status_code == 200
    assert css.headers["content-type"] == "text/css; charset=utf-8"
    assert css.headers["x-content-type-options"] == "nosniff"
    assert css.text == (ROOT / "src/pilot/web/static/app.css").read_text(encoding="utf-8")
    assert ":root" in css.text

    js = case.client.get("/web/static/app.js")
    assert js.status_code == 200
    assert js.headers["content-type"] == "application/javascript; charset=utf-8"
    assert js.headers["x-content-type-options"] == "nosniff"
    assert js.text == (ROOT / "src/pilot/web/static/app.js").read_text(encoding="utf-8")
    assert "addEventListener" in js.text

    for path in ("/web/nope", "/web/nope/deeper", "/web/static/other.css"):
        response = case.client.get(path)
        body = assert_html_error(response, 404, "not_found")
        assert "资源不存在或不可见" in body
        assert "application/json" not in response.headers.get("content-type", "")
        assert not body.lstrip().startswith("{")
    assert_html_error(case.client.post("/web/nope", data={"a": "b"}), 404, "not_found")


def test_web_auth_requires_valid_jwt_and_renders_safe_html_errors(case: Scenario) -> None:
    no_token = case.client.get("/web/opportunities")
    body = assert_html_error(no_token, 401, "unauthorized")
    assert no_token.headers["www-authenticate"] == "Bearer"
    assert "需要有效登录身份" in body
    assert len(no_token.headers["x-trace-id"]) == 32
    for needle in ("Traceback", "src\\pilot", "src/pilot", "SELECT ", "sqlalchemy", "本地目录"):
        assert needle not in body

    bad_bearer = case.client.get(
        "/web/opportunities", headers={"Authorization": "Bearer not-a-jwt"}
    )
    body = assert_html_error(bad_bearer, 401, "unauthorized")
    assert bad_bearer.headers["www-authenticate"] == "Bearer"
    assert "not-a-jwt" not in body

    case.client.cookies.clear()
    bad_cookie = case.client.get(
        "/web/opportunities",
        headers=cookie_header({"pilot_access_token": "bad-cookie-token"}),
    )
    body = assert_html_error(bad_cookie, 401, "unauthorized")
    assert "bad-cookie-token" not in body

    assert_html_error(
        case.client.get("/web/opportunities", headers=case.bearer(expired=True)),
        401,
        "unauthorized",
    )

    disabled_w01 = case.client.get("/web/opportunities", headers=case.bearer(case.disabled))
    body = assert_html_error(disabled_w01, 403, "forbidden")
    assert "当前身份无权访问" in body
    assert_html_error(
        case.client.get("/web/opportunities/new", headers=case.bearer(case.disabled)),
        403,
        "forbidden",
    )


def test_web_csrf_double_submit_under_cookie_auth(case: Scenario) -> None:
    owner_cookie = case.cookie(case.owner)

    def cookie_get(path: str, cookies: dict[str, str]) -> Response:
        case.client.cookies.clear()
        return case.client.get(path, headers=cookie_header(cookies))

    def cookie_post(path: str, data: dict[str, Any], cookies: dict[str, str]) -> Response:
        case.client.cookies.clear()
        return case.client.post(path, data=data, headers=cookie_header(cookies))

    new_page = cookie_get("/web/opportunities/new", owner_cookie)
    assert new_page.status_code == 200
    assert new_page.headers["content-type"].startswith("text/html")
    set_cookie = new_page.headers.get("set-cookie", "")
    assert "pilot_csrf=" in set_cookie
    assert "HttpOnly" in set_cookie
    assert "Path=/web" in set_cookie
    assert "samesite=lax" in set_cookie.lower()
    csrf = csrf_cookie_value(new_page)
    assert len(csrf) >= 32
    assert hidden_value(new_page.text, "csrf_token") == csrf
    assert re.fullmatch(r"[0-9a-f]{32}", hidden_value(new_page.text, "idempotency_key"))

    reused = cookie_get(
        "/web/opportunities/new",
        owner_cookie | {"pilot_csrf": "csrf-token-abc-123"},
    )
    assert reused.status_code == 200
    assert hidden_value(reused.text, "csrf_token") == "csrf-token-abc-123"
    assert "pilot_csrf=" not in reused.headers.get("set-cookie", "")

    base_form: dict[str, Any] = {
        "account_id": "ACME",
        "title": f"Cookie 提交-{uid()[:8]}",
        "budget_incl_tax": "360000.00",
        "currency": "CNY",
        "raw_request": f"{SENSITIVE}-cookie",
        "idempotency_key": uid(),
    }
    counts_before = (
        case.tenant_count(t.opportunities),
        case.tenant_count(t.opportunity_messages),
        case.tenant_count(t.audit_events),
        case.tenant_count(t.idempotency_records),
    )
    missing_csrf = cookie_post(
        "/web/opportunities",
        base_form,
        owner_cookie | {"pilot_csrf": csrf},
    )
    body = assert_html_error(missing_csrf, 403, "forbidden")
    assert "当前身份无权访问" in body
    mismatch = cookie_post(
        "/web/opportunities",
        base_form | {"csrf_token": "wrong-token"},
        owner_cookie | {"pilot_csrf": csrf},
    )
    assert_html_error(mismatch, 403, "forbidden")
    missing_cookie = cookie_post(
        "/web/opportunities",
        base_form | {"csrf_token": csrf},
        owner_cookie,
    )
    assert_html_error(missing_cookie, 403, "forbidden")
    counts_after_failures = (
        case.tenant_count(t.opportunities),
        case.tenant_count(t.opportunity_messages),
        case.tenant_count(t.audit_events),
        case.tenant_count(t.idempotency_records),
    )
    assert counts_after_failures == counts_before

    created = cookie_post(
        "/web/opportunities",
        base_form | {"csrf_token": csrf},
        owner_cookie | {"pilot_csrf": csrf},
    )
    assert created.status_code == 303, created.text
    location = created.headers["location"]
    assert re.fullmatch(r"/web/opportunities/[0-9a-f-]{36}", location)
    opportunity_id = location.rsplit("/", 1)[1]
    assert case.tenant_count(t.opportunities) == counts_before[0] + 1
    assert case.tenant_count(t.opportunity_messages) == counts_before[1] + 1
    assert case.tenant_count(t.audit_events) == counts_before[2] + 1
    assert case.tenant_count(t.idempotency_records) == counts_before[3] + 1
    assert case.tenant_count(t.opportunity_messages, opportunity_id=opportunity_id) == 1

    req_page = cookie_get(
        f"/web/opportunities/{opportunity_id}/requirements",
        owner_cookie | {"pilot_csrf": csrf},
    )
    assert req_page.status_code == 200
    assert hidden_value(req_page.text, "csrf_token") == csrf
    requirement_data = requirement_form(intent="save_draft", if_match='"0"', idempotency_key=uid())
    blocked = cookie_post(
        f"/web/opportunities/{opportunity_id}/requirements",
        requirement_data,
        owner_cookie | {"pilot_csrf": csrf},
    )
    assert_html_error(blocked, 403, "forbidden")
    assert case.requirement_rows(opportunity_id) == []
    ok = cookie_post(
        f"/web/opportunities/{opportunity_id}/requirements",
        requirement_data | {"csrf_token": csrf},
        owner_cookie | {"pilot_csrf": csrf},
    )
    assert ok.status_code == 303, ok.text
    assert ok.headers["location"] == (
        f"/web/opportunities/{opportunity_id}/requirements?flash=draft_saved"
    )
    rows = case.requirement_rows(opportunity_id)
    assert len(rows) == 1
    assert rows[0]["status"] == "DRAFT"


def test_web_w01_w02_w03_create_replay_conflict_and_validation(case: Scenario) -> None:
    owner_headers = case.bearer(case.owner)
    new_page = case.client.get("/web/opportunities/new", headers=owner_headers)
    assert new_page.status_code == 200, new_page.text
    body = new_page.text
    assert "新建商机" in body
    for field_name in (
        "account_id",
        "title",
        "budget_incl_tax",
        "currency",
        "raw_request",
        "message_id",
    ):
        assert f'name="{field_name}"' in body
    assert re.fullmatch(r"[0-9a-f]{32}", hidden_value(body, "idempotency_key"))
    assert hidden_value(body, "csrf_token")
    assert "本地销售闭环演示环境（合成目录与演示有效期，OD-02 待财务签认）" in body

    for actor in (case.technician, case.accountant, case.manager, case.disabled):
        assert_html_error(
            case.client.get("/web/opportunities/new", headers=case.bearer(actor)),
            403,
            "forbidden",
        )

    raw = f"{SENSITIVE}-{uid()}"
    message_id = f"m-{uid()[:12]}"
    title = f"三园区门禁-W03-{uid()[:8]}"
    form: dict[str, Any] = {
        "account_id": "ACME",
        "title": title,
        "budget_incl_tax": "360000.00",
        "currency": "CNY",
        "raw_request": raw,
        "message_id": message_id,
        "idempotency_key": uid(),
    }
    denied = form_post(case, "/web/opportunities", form, actor=case.technician)
    assert_html_error(denied, 403, "forbidden")
    assert case.tenant_count(t.opportunities) == 0

    created = form_post(case, "/web/opportunities", form)
    assert created.status_code == 303, created.text
    location = created.headers["location"]
    assert re.fullmatch(r"/web/opportunities/[0-9a-f-]{36}", location)
    opportunity_id = location.rsplit("/", 1)[1]
    opportunities = case.fetch(t.opportunities, tenant_id=case.tenant)
    assert len(opportunities) == 1
    row = opportunities[0]
    assert row["id"] == opportunity_id
    assert row["owner_id"] == case.owner
    assert row["title"] == title
    assert row["account_id"] == "ACME"
    assert row["currency"] == "CNY"
    assert row["budget_incl_tax"] == Decimal("360000.00")
    assert row["status"] == "NEW"
    messages = case.fetch(
        t.opportunity_messages, tenant_id=case.tenant, opportunity_id=opportunity_id
    )
    assert len(messages) == 1
    assert messages[0]["id"] == message_id
    assert messages[0]["body"] == raw
    audits = case.audit_rows(resource_id=opportunity_id)
    assert len(audits) == 1
    assert audits[0]["action"] == "opportunity.create"
    assert audits[0]["actor_id"] == case.owner
    assert audits[0]["details"] == {}
    idem = case.idempotency_rows(key=form["idempotency_key"])
    assert len(idem) == 1
    assert idem[0]["operation"] == "opportunity.create"
    assert idem[0]["route"] == "/v1/opportunities"
    assert idem[0]["resource_id"] == "-"
    assert idem[0]["status_code"] == 201

    replay = form_post(case, "/web/opportunities", form)
    assert replay.status_code == 303
    assert replay.headers["location"] == location
    assert case.tenant_count(t.opportunities) == 1
    assert case.tenant_count(t.opportunity_messages) == 1
    assert case.tenant_count(t.audit_events) == 1

    conflict = form_post(case, "/web/opportunities", form | {"title": f"改标题-{uid()[:8]}"})
    assert conflict.status_code == 409, conflict.text
    assert conflict.headers["content-type"].startswith("text/html")
    assert "idempotency_conflict" in conflict.text
    assert "新建商机" in conflict.text
    assert case.tenant_count(t.opportunities) == 1
    assert case.tenant_count(t.audit_events) == 1

    bad_data = form | {
        "idempotency_key": uid(),
        "title": f"预算非法-{uid()[:8]}",
        "budget_incl_tax": "12.345",
    }
    invalid = form_post(case, "/web/opportunities", bad_data)
    assert invalid.status_code == 422, invalid.text
    assert invalid.headers["content-type"].startswith("text/html")
    invalid_body = invalid.text
    assert "invalid_request" in invalid_body
    assert "budget_incl_tax" in invalid_body
    assert "is-invalid" in invalid_body
    assert 'aria-invalid="true"' in invalid_body
    assert bad_data["title"] in invalid_body
    assert 'value="12.345"' in invalid_body
    assert case.tenant_count(t.opportunities) == 1
    assert case.tenant_count(t.audit_events) == 1

    unknown_account = form_post(
        case,
        "/web/opportunities",
        form | {"idempotency_key": uid(), "title": "未知客户", "account_id": "NOPE"},
    )
    assert unknown_account.status_code == 404
    assert unknown_account.headers["content-type"].startswith("text/html")
    assert "not_found" in unknown_account.text
    assert case.tenant_count(t.opportunities) == 1

    simple_form = form | {
        "idempotency_key": uid(),
        "title": f"无原话-{uid()[:8]}",
        "raw_request": "",
        "message_id": "",
    }
    second = form_post(case, "/web/opportunities", simple_form)
    assert second.status_code == 303, second.text
    second_id = second.headers["location"].rsplit("/", 1)[1]
    assert case.tenant_count(t.opportunities) == 2
    assert case.tenant_count(t.opportunity_messages) == 1
    assert len(case.fetch(t.opportunities, tenant_id=case.tenant, id=second_id)) == 1

    listing = case.client.get("/web/opportunities", headers=owner_headers)
    assert listing.status_code == 200
    listing_body = listing.text
    assert "商机列表" in listing_body
    assert title in listing_body
    assert simple_form["title"] in listing_body
    assert opportunity_id in listing_body
    filtered = case.client.get("/web/opportunities?account_id=ACME", headers=owner_headers)
    assert filtered.status_code == 200
    assert opportunity_id in filtered.text
    empty_filter = case.client.get("/web/opportunities?account_id=NOPE", headers=owner_headers)
    assert empty_filter.status_code == 200
    assert "暂无可查看的商机" in empty_filter.text
    bad_limit = case.client.get("/web/opportunities?limit=0", headers=owner_headers)
    body = assert_html_error(bad_limit, 422, "invalid_request")
    assert "limit" in body

    colleague_list = case.client.get("/web/opportunities", headers=case.bearer(case.colleague))
    assert colleague_list.status_code == 200
    assert opportunity_id not in colleague_list.text
    assert title not in colleague_list.text
    assert "暂无可查看的商机" in colleague_list.text
    outsider_list = case.client.get("/web/opportunities", headers=case.bearer(case.outsider))
    assert outsider_list.status_code == 200
    assert opportunity_id not in outsider_list.text


def test_web_flash_whitelist_and_template_escaping(case: Scenario) -> None:
    owned = case.api_create()
    opportunity_id = owned["id"]
    owner_headers = case.bearer(case.owner)
    malicious = "<script>alert(1)</script>"
    response = case.client.get(
        "/web/opportunities", headers=owner_headers, params={"flash": malicious}
    )
    assert response.status_code == 200
    assert "alert(1)" not in response.text
    assert malicious not in response.text
    assert "flash-stack" not in response.text
    detail = case.client.get(
        f"/web/opportunities/{opportunity_id}", headers=owner_headers, params={"flash": malicious}
    )
    assert detail.status_code == 200
    assert "alert(1)" not in detail.text

    for token, message in (
        ("created", "商机已创建。"),
        ("draft_saved", "需求草稿已保存。"),
        ("confirmed", "需求已确认。"),
    ):
        page = case.client.get("/web/opportunities", headers=owner_headers, params={"flash": token})
        assert page.status_code == 200
        assert message in page.text
        assert "flash-stack" in page.text
    unknown = case.client.get(
        "/web/opportunities", headers=owner_headers, params={"flash": "unknown-token"}
    )
    assert unknown.status_code == 200
    assert "unknown-token" not in unknown.text
    assert "flash-stack" not in unknown.text

    xss_title = "<script>alert(9)</script>"
    xss = case.api_create(title=xss_title)
    listing = case.client.get("/web/opportunities", headers=owner_headers)
    assert "&lt;script&gt;alert(9)&lt;/script&gt;" in listing.text
    assert "<script>alert(9)</script>" not in listing.text
    detail_xss = case.client.get(f"/web/opportunities/{xss['id']}", headers=owner_headers)
    assert "&lt;script&gt;alert(9)&lt;/script&gt;" in detail_xss.text
    assert "<script>alert(9)</script>" not in detail_xss.text


def test_web_w05_account_history_scope_and_tenant_isolation(case: Scenario) -> None:
    owner_headers = case.bearer(case.owner)
    colleague_headers = case.bearer(case.colleague)
    own_title = f"我的ACME-{uid()[:8]}"
    colleague_title = f"同事ACME-{uid()[:8]}"
    own = case.api_create(title=own_title)
    colleague_opp = case.api_create(actor=case.colleague, title=colleague_title)
    beta_title = f"我的BETA-{uid()[:8]}"
    case.api_create(account_id="BETA", title=beta_title)

    history = case.client.get("/web/accounts/ACME/opportunities", headers=owner_headers)
    assert history.status_code == 200, history.text
    body = history.text
    assert "ACME · 商机历史" in body
    assert own_title in body
    assert own["id"] in body
    assert colleague_title not in body
    assert colleague_opp["id"] not in body

    colleague_history = case.client.get(
        "/web/accounts/ACME/opportunities", headers=colleague_headers
    )
    assert colleague_history.status_code == 200
    assert colleague_title in colleague_history.text
    assert own_title not in colleague_history.text
    assert own["id"] not in colleague_history.text

    secret_account = f"XA-{uid()[:10]}"
    secret_name = f"机密客户名称-{uid()[:8]}"
    secret_title = f"机密商机标题-{uid()[:8]}"
    with case.db.begin() as conn:
        conn.execute(
            t.accounts.insert().values(tenant_id=case.other, id=secret_account, name=secret_name)
        )
    case.api_create(actor=case.outsider, account_id=secret_account, title=secret_title)
    cross = case.client.get(f"/web/accounts/{secret_account}/opportunities", headers=owner_headers)
    assert cross.status_code == 200
    assert secret_name not in cross.text
    assert secret_title not in cross.text
    assert "该客户暂无可查看的商机" in cross.text
    assert "未找到该客户的可见资料" in cross.text

    missing_account = f"NOPE-{uid()[:8]}"
    missing = case.client.get(
        f"/web/accounts/{missing_account}/opportunities", headers=owner_headers
    )
    assert missing.status_code == 200
    assert "该客户暂无可查看的商机" in missing.text
    assert "客户历史" in missing.text

    beta_history = case.client.get("/web/accounts/BETA/opportunities", headers=owner_headers)
    assert beta_history.status_code == 200
    assert beta_title in beta_history.text
    assert own_title not in beta_history.text


def test_web_w04_detail_and_w06_w07_permissions_for_assigned_approvers(
    case: Scenario,
) -> None:
    raw = f"{SENSITIVE}-{uid()}"
    message_id = f"m-{uid()[:12]}"
    opp = case.api_create(raw_request=raw, message_id=message_id)
    opportunity_id = opp["id"]
    title = opp["title"]
    tech_task = case.add_review_task(opportunity_id, case.technician)
    case.add_review_task(opportunity_id, case.accountant)

    accountant_list = case.client.get("/web/opportunities", headers=case.bearer(case.accountant))
    assert accountant_list.status_code == 200
    assert title in accountant_list.text
    assert raw not in accountant_list.text

    for actor in (case.technician, case.accountant):
        detail = case.client.get(f"/web/opportunities/{opportunity_id}", headers=case.bearer(actor))
        assert detail.status_code == 200, detail.text
        body = detail.text
        assert title in body
        assert opportunity_id in body
        assert "当前以受派查看身份访问" in body
        assert "需求明细仅销售负责人可见" in body
        assert raw not in body
        assert message_id in body
        assert f'href="/web/opportunities/{opportunity_id}/requirements"' not in body
        assert "需求录入与确认" not in body
        req = case.client.get(
            f"/web/opportunities/{opportunity_id}/requirements", headers=case.bearer(actor)
        )
        req_body = assert_html_error(req, 404, "not_found")
        assert raw not in req_body
        assert 'name="if_match"' not in req_body
        post = form_post(
            case,
            f"/web/opportunities/{opportunity_id}/requirements",
            requirement_form(intent="confirm", if_match='"0"', idempotency_key=uid()),
            actor=actor,
        )
        post_body = assert_html_error(post, 404, "not_found")
        assert raw not in post_body
    assert case.requirement_rows(opportunity_id) == []
    assert case.audit_rows(action="requirement.draft_saved") == []
    assert case.audit_rows(action="requirement.confirmed") == []

    for actor in (case.colleague, case.manager, case.outsider):
        assert_html_error(
            case.client.get(
                f"/web/opportunities/{opportunity_id}/requirements", headers=case.bearer(actor)
            ),
            404,
            "not_found",
        )
        assert_html_error(
            form_post(
                case,
                f"/web/opportunities/{opportunity_id}/requirements",
                requirement_form(intent="save_draft", if_match='"0"', idempotency_key=uid()),
                actor=actor,
            ),
            404,
            "not_found",
        )
    assert case.requirement_rows(opportunity_id) == []
    assert_html_error(
        case.client.get(f"/web/opportunities/{opportunity_id}", headers=case.bearer(case.outsider)),
        404,
        "not_found",
    )
    assert_html_error(
        case.client.get(f"/web/opportunities/{opportunity_id}", headers=case.bearer(case.disabled)),
        403,
        "forbidden",
    )

    owner_detail = case.client.get(
        f"/web/opportunities/{opportunity_id}", headers=case.bearer(case.owner)
    )
    assert owner_detail.status_code == 200
    owner_body = owner_detail.text
    assert raw in owner_body
    assert message_id in owner_body
    assert f'href="/web/opportunities/{opportunity_id}/requirements"' in owner_body
    assert "需求录入与确认" in owner_body
    assert "进入交付中心" not in owner_body
    assert "暂无报价记录" in owner_body

    with case.db.begin() as conn:
        conn.execute(
            t.review_tasks.update()
            .where(t.review_tasks.c.tenant_id == case.tenant, t.review_tasks.c.id == tech_task)
            .values(status="APPROVED")
        )
    assert_html_error(
        case.client.get(
            f"/web/opportunities/{opportunity_id}", headers=case.bearer(case.technician)
        ),
        404,
        "not_found",
    )
    still = case.client.get(
        f"/web/opportunities/{opportunity_id}", headers=case.bearer(case.accountant)
    )
    assert still.status_code == 200
    assert raw not in still.text


def test_web_w07_save_draft_replay_and_conflict(case: Scenario) -> None:
    raw = f"{SENSITIVE}-{uid()}"
    message_id = f"m-{uid()[:12]}"
    opp = case.api_create(raw_request=raw, message_id=message_id)
    opportunity_id = opp["id"]
    owner_headers = case.bearer(case.owner)
    path = f"/web/opportunities/{opportunity_id}/requirements"

    edit = case.client.get(path, headers=owner_headers)
    assert edit.status_code == 200, edit.text
    edit_body = edit.text
    assert raw in edit_body
    assert message_id in edit_body
    assert "客户原话对照（只读）" in edit_body
    assert f'action="{path}"' in edit_body
    assert hidden_value(edit_body, "if_match") == '"0"'
    assert re.fullmatch(r"[0-9a-f]{32}", hidden_value(edit_body, "idempotency_key"))
    assert hidden_value(edit_body, "csrf_token")
    assert 'name="intent" value="save_draft"' in edit_body
    assert 'name="intent" value="confirm"' in edit_body
    for name in REQUIREMENT_FIELD_INPUTS:
        assert f'name="{name}"' in edit_body
    assert "尚未保存任何需求版本" in edit_body

    key = uid()
    form = requirement_form(
        overrides={
            "intent": "save_draft",
            "if_match": '"0"',
            "idempotency_key": key,
            "source_refs.0.message_id": message_id,
            "source_refs.0.field": "readers_total",
            "source_refs.0.span": "240 个读头",
        }
    )
    saved = form_post(case, path, form)
    assert saved.status_code == 303, saved.text
    expected_location = f"{path}?flash=draft_saved"
    assert saved.headers["location"] == expected_location
    rows = case.requirement_rows(opportunity_id)
    assert len(rows) == 1
    row = rows[0]
    assert row["rev"] == 1
    assert row["status"] == "DRAFT"
    assert row["fields"]["site_readers"] == [80, 80, 80]
    assert row["fields"]["readers_total"] == 240
    assert row["fields"]["budget_incl_tax"] == "360000.00"
    assert row["fields"]["discount_requested"] == "0.080000"
    assert row["fields"]["needs_platform"] is True
    assert row["fields"]["needs_install"] is True
    assert row["missing"] == []
    assert row["source_refs"] == [
        {"message_id": message_id, "field": "readers_total", "span": "240 个读头"}
    ]
    audits = case.audit_rows(action="requirement.draft_saved")
    assert len(audits) == 1
    assert audits[0]["details"] == {"opportunity_id": opportunity_id, "rev": 1}
    records = case.idempotency_rows(key=key)
    assert len(records) == 1
    assert records[0]["operation"] == "requirement.draft.create"
    assert records[0]["route"] == "/v1/opportunities/{opportunity_id}/requirements/drafts"
    assert records[0]["resource_id"] == opportunity_id
    assert records[0]["status_code"] == 201

    followed = case.client.get(expected_location, headers=owner_headers)
    assert followed.status_code == 200
    follow_body = followed.text
    assert "需求草稿已保存。" in follow_body
    assert "DRAFT" in follow_body
    assert "版本 v1" in follow_body
    assert hidden_value(follow_body, "if_match") == '"1"'

    replay = form_post(case, path, form)
    assert replay.status_code == 303
    assert replay.headers["location"] == expected_location
    assert len(case.requirement_rows(opportunity_id)) == 1
    assert len(case.audit_rows(action="requirement.draft_saved")) == 1
    assert len(case.idempotency_rows(key=key)) == 1

    conflict = form_post(case, path, form | {"fields.discount_requested": "0.07"})
    assert conflict.status_code == 409, conflict.text
    assert conflict.headers["content-type"].startswith("text/html")
    assert "idempotency_conflict" in conflict.text
    assert "需求录入与确认" in conflict.text
    assert len(case.requirement_rows(opportunity_id)) == 1
    assert len(case.audit_rows(action="requirement.draft_saved")) == 1


def test_web_w07_c03_missing_site_readers_200_draft_then_confirm(case: Scenario) -> None:
    raw = f"{SENSITIVE}-{uid()}"
    message_id = f"m-{uid()[:12]}"
    opp = case.api_create(raw_request=raw, message_id=message_id)
    opportunity_id = opp["id"]
    path = f"/web/opportunities/{opportunity_id}/requirements"
    key = uid()
    form = requirement_form(
        overrides={
            "intent": "confirm",
            "if_match": '"0"',
            "idempotency_key": key,
            "fields.site_readers": "",
            "fields.readers_total": "240",
            "source_refs.0.message_id": message_id,
            "source_refs.0.field": "readers_total",
            "source_refs.0.span": "240 个读头",
        }
    )
    first = form_post(case, path, form)
    assert first.status_code == 200, first.text
    assert first.headers["content-type"].startswith("text/html")
    body = first.text
    assert "需求仍有缺项" in body
    assert "各园区读头分布（site_readers）" in body
    assert "系统需要追问" in body
    assert "DRAFT" in body
    assert "版本 v1" in body
    assert "/web/quotes" not in body
    assert "进入交付中心" not in body
    assert "报价" not in body
    assert hidden_value(body, "if_match") == '"1"'
    new_key = hidden_value(body, "idempotency_key")
    assert re.fullmatch(r"[0-9a-f]{32}", new_key)
    assert new_key != key
    assert hidden_value(body, "csrf_token")

    rows = case.requirement_rows(opportunity_id)
    assert len(rows) == 1
    row = rows[0]
    assert row["rev"] == 1
    assert row["status"] == "DRAFT"
    assert row["fields"]["site_readers"] is None
    assert row["fields"]["readers_total"] == 240
    assert row["fields"]["budget_incl_tax"] == "360000.00"
    assert row["missing"] == ["site_readers"]
    assert case.tenant_count(t.requirements, opportunity_id=opportunity_id, status="CONFIRMED") == 0
    assert case.tenant_count(t.quotes, opportunity_id=opportunity_id) == 0
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0
    audits = case.audit_rows(action="requirement.draft_saved")
    assert len(audits) == 1
    assert audits[0]["details"] == {"opportunity_id": opportunity_id, "rev": 1}
    assert case.audit_rows(action="requirement.confirmed") == []
    stored = case.idempotency_rows(key=key)
    assert len(stored) == 1
    assert stored[0]["operation"] == "requirement.confirm"
    assert stored[0]["route"] == "/v1/opportunities/{opportunity_id}/requirements"
    assert stored[0]["resource_id"] == opportunity_id
    assert stored[0]["status_code"] == 200

    confirm_form = requirement_form(
        overrides={
            "intent": "confirm",
            "if_match": '"1"',
            "idempotency_key": new_key,
            "fields.site_readers": ["80", "80", "80"],
            "source_refs.0.message_id": message_id,
            "source_refs.0.field": "readers_total",
            "source_refs.0.span": "240 个读头",
        }
    )
    confirmed = form_post(case, path, confirm_form)
    assert confirmed.status_code == 303, confirmed.text
    expected_location = f"{path}?flash=confirmed"
    assert confirmed.headers["location"] == expected_location
    rows = case.requirement_rows(opportunity_id)
    assert [entry["rev"] for entry in rows] == [1, 2]
    latest = rows[-1]
    assert latest["status"] == "CONFIRMED"
    assert latest["fields"]["site_readers"] == [80, 80, 80]
    assert latest["missing"] == []
    assert latest["confirmed_by"] == case.owner
    assert latest["confirmed_at"] is not None
    confirmed_audits = case.audit_rows(action="requirement.confirmed")
    assert len(confirmed_audits) == 1
    assert confirmed_audits[0]["details"] == {"opportunity_id": opportunity_id, "rev": 2}
    assert case.tenant_count(t.quotes, opportunity_id=opportunity_id) == 0
    assert case.tenant_count(t.review_rounds) == 0
    assert case.tenant_count(t.review_tasks) == 0

    page = case.client.get(expected_location, headers=case.bearer(case.owner))
    assert page.status_code == 200
    page_body = page.text
    assert "需求已确认。" in page_body
    assert "CONFIRMED" in page_body
    assert "版本 v2" in page_body
    assert "必填项齐全" in page_body
    assert raw in page_body
    assert hidden_value(page_body, "if_match") == '"2"'


def test_web_w07_discount_and_if_match_errors_keep_edit_page(case: Scenario) -> None:
    raw = f"{SENSITIVE}-{uid()}"
    opp = case.api_create(raw_request=raw, message_id=f"m-{uid()[:12]}")
    opportunity_id = opp["id"]
    path = f"/web/opportunities/{opportunity_id}/requirements"

    rejected_confirm = form_post(
        case,
        path,
        requirement_form(
            overrides={
                "intent": "confirm",
                "if_match": '"0"',
                "idempotency_key": uid(),
                "fields.discount_requested": "0.1001",
            }
        ),
    )
    assert rejected_confirm.status_code == 422, rejected_confirm.text
    assert rejected_confirm.headers["content-type"].startswith("text/html")
    body = rejected_confirm.text
    assert "discount_out_of_range" in body
    assert "折扣超出允许范围" in body
    assert "discount_requested" in body
    assert "is-invalid" in body
    assert 'value="0.1001"' in body
    assert "需求录入与确认" in body
    assert case.requirement_rows(opportunity_id) == []
    assert case.audit_rows(action="requirement.draft_saved") == []
    assert case.audit_rows(action="requirement.confirmed") == []
    assert all(row["operation"] == "opportunity.create" for row in case.idempotency_rows())

    rejected_draft_key = uid()
    rejected_draft = form_post(
        case,
        path,
        requirement_form(
            overrides={
                "intent": "save_draft",
                "if_match": '"0"',
                "idempotency_key": rejected_draft_key,
                "fields.discount_requested": "0.1001",
            }
        ),
    )
    assert rejected_draft.status_code == 422
    assert "discount_out_of_range" in rejected_draft.text
    assert case.requirement_rows(opportunity_id) == []
    assert case.idempotency_rows(key=rejected_draft_key) == []

    draft = form_post(
        case,
        path,
        requirement_form(
            overrides={"intent": "save_draft", "if_match": '"0"', "idempotency_key": uid()}
        ),
    )
    assert draft.status_code == 303, draft.text
    assert draft.headers["location"] == f"{path}?flash=draft_saved"
    assert len(case.requirement_rows(opportunity_id)) == 1
    assert len(case.audit_rows(action="requirement.draft_saved")) == 1

    stale = form_post(
        case,
        path,
        requirement_form(
            overrides={"intent": "confirm", "if_match": '"0"', "idempotency_key": uid()}
        ),
    )
    assert stale.status_code == 412, stale.text
    assert stale.headers["content-type"].startswith("text/html")
    stale_body = stale.text
    assert "version_mismatch" in stale_body
    assert "数据版本已变化" in stale_body
    assert "需求录入与确认" in stale_body
    assert hidden_value(stale_body, "if_match") == '"1"'
    assert len(case.requirement_rows(opportunity_id)) == 1
    assert len(case.audit_rows(action="requirement.draft_saved")) == 1
    assert case.audit_rows(action="requirement.confirmed") == []

    rejected_after_draft = form_post(
        case,
        path,
        requirement_form(
            overrides={
                "intent": "confirm",
                "if_match": '"1"',
                "idempotency_key": uid(),
                "fields.discount_requested": "0.1001",
            }
        ),
    )
    assert rejected_after_draft.status_code == 422
    assert "discount_out_of_range" in rejected_after_draft.text
    assert len(case.requirement_rows(opportunity_id)) == 1
    assert case.audit_rows(action="requirement.confirmed") == []

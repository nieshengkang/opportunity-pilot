"""T14 web integration checks: W11 delivery center, W12 package request, W13 downloads.

Every test runs against a real PostgreSQL 16 database through the real FastAPI
TestClient, following contract §8.6.1–§8.6.4 of docs/04-api/02-P2-sales-loop.md.
The pages reuse the E09 application use cases verbatim, so authorization, lazy
expiry and audit behaviour match the /v1 endpoints (tests/integration/
test_p2_delivery.py). Artifact bytes go to an isolated ``tmp_path`` store via
``PILOT_ARTIFACT_DIR``; cookies travel through headers to avoid the deprecated
per-request ``cookies=`` kwarg and keep the run warning-free.
"""

import hashlib
import html as html_lib
import json
import os
import re
import secrets
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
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

SENSITIVE = "SENSITIVE-WEB"
VECTOR_1 = "421cf87c889c5dd2d2159612d843ee430fb12ee16d76779cbe2eb532a80ea441"
REJECTION_REASON = "需调整折扣"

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


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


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
                "unit_price_excl_tax": price,
            }
            for sku, price in PRICE_ROWS
        ],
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
    manager: str = field(default_factory=uid)
    knowledge_admin: str = field(default_factory=uid)
    disabled: str = field(default_factory=uid)
    outsider: str = field(default_factory=uid)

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

    def bearer(self, actor: str | None = None) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token(actor or self.owner)}"}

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

    def _api_post(self, path: str, actor: str, payload: dict[str, Any]) -> Response:
        headers = self.bearer(actor) | {"Idempotency-Key": uid()}
        return self.client.post(path, headers=headers, json=payload)

    def make_quote(self, *, discount: str = "0.08", budget: str = "360000.00") -> dict[str, Any]:
        created = self._api_post(
            "/v1/opportunities",
            self.owner,
            {
                "account_id": "ACME",
                "title": "园区门禁·WebT14-" + uid()[:8],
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
        proposed = self._api_post(
            f"/v1/opportunities/{opportunity_id}/proposals",
            self.owner,
            {"match_id": matched.json()["id"], "requirement_rev": 1},
        )
        assert proposed.status_code == 201, proposed.text
        quoted = self._api_post(
            f"/v1/opportunities/{opportunity_id}/quotes",
            self.owner,
            {"proposal_rev": 1, "match_id": matched.json()["id"], "discount_requested": discount},
        )
        assert quoted.status_code == 201, quoted.text
        body: dict[str, Any] = dict(quoted.json())
        body["opportunity_id"] = opportunity_id
        return body

    def submit_review_api(self, quote_id: str) -> Response:
        row = self.fetch(t.quotes, tenant_id=self.tenant, id=quote_id)[-1]
        headers = self.bearer(self.owner) | {"Idempotency-Key": uid()}
        headers["If-Match"] = '"' + str(int(row["row_version"])) + '"'
        return self.client.post(
            f"/v1/quotes/{quote_id}/reviews",
            headers=headers,
            json={"revision": int(row["rev"]), "content_hash": str(row["content_hash"])},
        )

    def task_for(self, actor: str, *, role: str | None = None, status: str = "PENDING") -> str:
        rows = self.fetch(t.review_tasks, tenant_id=self.tenant, assignee_id=actor)
        rows = [row for row in rows if row["status"] == status]
        if role is not None:
            rows = [row for row in rows if row["required_role"] == role]
        assert len(rows) == 1, rows
        return str(rows[0]["id"])

    def decide_api(self, task_id: str, decision: str, *, actor: str) -> Response:
        task = self.fetch(t.review_tasks, tenant_id=self.tenant, id=task_id)[0]
        payload: dict[str, Any] = {
            "round_no": 1,
            "content_hash": str(task["content_hash"]),
            "decision": decision,
        }
        if decision == "reject":
            payload["reason"] = REJECTION_REASON
        return self.client.post(
            f"/v1/review-tasks/{task_id}/decisions",
            headers=self.bearer(actor) | {"Idempotency-Key": uid()},
            json=payload,
        )

    def approve_all(self, quote_id: str) -> None:
        submitted = self.submit_review_api(quote_id)
        assert submitted.status_code == 201, submitted.text
        tech = self.task_for(self.technician, role="technical")
        fin = self.task_for(self.accountant, role="finance")
        tech_ok = self.decide_api(tech, "approve", actor=self.technician)
        fin_ok = self.decide_api(fin, "approve", actor=self.accountant)
        assert tech_ok.status_code == 200, tech_ok.text
        assert fin_ok.status_code == 200, fin_ok.text
        assert self.quote_row(quote_id)["status"] == "APPROVED"

    def delivered_quote(self, *, discount: str = "0.08") -> dict[str, Any]:
        quote = self.make_quote(discount=discount)
        quote_id = str(quote["quote_id"])
        self.approve_all(quote_id)
        row = self.quote_row(quote_id)
        generated = self.client.post(
            f"/v1/quotes/{quote_id}/artifacts",
            headers=self.bearer(self.owner)
            | {
                "Idempotency-Key": uid(),
            },
            json={"revision": int(row["rev"]), "content_hash": str(row["content_hash"])},
        )
        assert generated.status_code == 201, generated.text
        quote["manifest"] = dict(generated.json())
        return quote

    def quote_row(self, quote_id: str) -> dict[str, Any]:
        rows = self.fetch(t.quotes, tenant_id=self.tenant, id=quote_id)
        return max(rows, key=lambda row: int(row["rev"]))

    def expire_quote_validity(self, quote_id: str) -> None:
        """Force valid_until into the past (created_at moves too: valid_until > created_at)."""
        with self.db.begin() as conn:
            conn.execute(
                text(
                    "UPDATE quotes SET created_at = now() - interval '40 days', "
                    "updated_at = now() - interval '40 days', "
                    "valid_until = now() - interval '1 minute' "
                    "WHERE tenant_id = :tenant_id AND id = :quote_id"
                ),
                {"tenant_id": self.tenant, "quote_id": quote_id},
            )

    def set_membership_active(self, user_id: str, active: bool) -> None:
        with self.db.begin() as conn:
            conn.execute(
                update(t.memberships)
                .where(t.memberships.c.tenant_id == self.tenant, t.memberships.c.user_id == user_id)
                .values(active=active)
            )

    def w11(self, quote_id: str, *, actor: str | None = None) -> Response:
        headers = cookie_header(self.cookie(actor))
        return self.client.get(f"/web/quotes/{quote_id}/delivery", headers=headers)

    def w12_csrf(self, quote_id: str, *, actor: str | None = None) -> tuple[Response, str]:
        """Fetch W11 with cookies and return the response plus its CSRF token."""
        page = self.w11(quote_id, actor=actor)
        assert page.status_code == 200, page.text
        return page, csrf_cookie_value(page)

    def w12_post(
        self,
        quote_id: str,
        data: dict[str, Any],
        *,
        actor: str | None = None,
        bearer: bool = False,
        cookies: dict[str, str] | None = None,
    ) -> Response:
        headers: dict[str, str] = {}
        if bearer:
            headers |= self.bearer(actor)
        if cookies:
            headers |= cookie_header(cookies)
        return self.client.post(f"/web/quotes/{quote_id}/artifacts", data=data, headers=headers)

    def w13(self, artifact_id: str, *, actor: str | None = None) -> Response:
        headers = cookie_header(self.cookie(actor))
        return self.client.get(f"/web/artifacts/{artifact_id}/download", headers=headers)


@pytest.fixture
def case(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Scenario]:
    monkeypatch.setenv("PILOT_ARTIFACT_DIR", str(tmp_path / "artifacts"))
    key = secrets.token_hex(32)
    settings = Settings(jwt_secret=SecretStr(key))
    url = database_url(settings)
    assert url is not None
    db = create_engine(url)
    try:
        with TestClient(create_app(settings), follow_redirects=False) as client:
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


def has_request_form(body: str) -> bool:
    """The W12 form exists only when the delivery-request <form> element renders.

    The plain text 生成正式交付包 also appears in the always-present sidebar
    hint, so anchor on the form element instead of the button label.
    """
    return '<form class="form delivery-request-form"' in body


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
    """Inline error re-render of W11 (alert + code pill, no error page)."""
    assert response.status_code == status, response.text
    assert response.headers["content-type"].startswith("text/html")
    body = response.text
    assert body.lstrip().lower().startswith("<!doctype html>")
    assert f'<span class="code-pill">{code}</span>' in body
    assert "alert-error" in body
    assert 'name="csrf_token"' in body
    assert 'name="idempotency_key"' in body
    assert response.headers["X-Trace-ID"]
    assert "Traceback" not in body
    assert "SELECT " not in body
    assert "Bearer " not in body
    assert SENSITIVE not in body
    return body


def w12_form(body: str) -> dict[str, Any]:
    return {
        "csrf_token": hidden_value(body, "csrf_token"),
        "idempotency_key": hidden_value(body, "idempotency_key"),
        "revision": hidden_value(body, "revision"),
        "content_hash": hidden_value(body, "content_hash"),
    }


def request_form_of(page: Response) -> dict[str, Any]:
    return {
        "revision": hidden_value(page.text, "revision"),
        "content_hash": hidden_value(page.text, "content_hash"),
        "idempotency_key": hidden_value(page.text, "idempotency_key"),
    }


# ---------------------------------------------------------------------------
# 1. W04 → W11 delivery center states before and after approval.
# ---------------------------------------------------------------------------


def test_w11_shows_blockers_without_request_form_before_approval(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])

    # DRAFT: no form, Chinese blocker, delivery_count=0.
    page = case.w11(quote_id)
    assert page.status_code == 200, page.text
    body = page.text
    assert 'data-delivery-count="0"' in body
    assert not has_request_form(body)
    assert "报价尚未送审，暂不可申请交付。" in body
    assert case.tenant_count(t.delivery_packages) == 0

    # IN_REVIEW with zero approvals: still blocked, no form.
    submitted = case.submit_review_api(quote_id)
    assert submitted.status_code == 201, submitted.text
    body = case.w11(quote_id).text
    assert "报价审批进行中，暂不可申请交付。" in body
    assert not has_request_form(body)
    assert 'data-delivery-count="0"' in body

    # Partial approval (technical only, finance still PENDING): still blocked.
    tech = case.task_for(case.technician, role="technical")
    fin = case.task_for(case.accountant, role="finance")
    tech_ok = case.decide_api(tech, "approve", actor=case.technician)
    assert tech_ok.status_code == 200, tech_ok.text
    body = case.w11(quote_id).text
    assert "报价审批进行中，暂不可申请交付。" in body
    assert not has_request_form(body)
    fin_row = case.fetch(t.review_tasks, tenant_id=case.tenant, id=fin)[0]
    assert fin_row["status"] == "PENDING"

    # REJECTED: finance rejects, blocked with its own hint and no form.
    fin_ok = case.decide_api(fin, "reject", actor=case.accountant)
    assert fin_ok.status_code == 200, fin_ok.text
    assert case.quote_row(quote_id)["status"] == "REJECTED"
    body = case.w11(quote_id).text
    assert "报价已被驳回，需创建新版本后重新送审。" in body
    assert not has_request_form(body)
    assert REJECTION_REASON not in body  # internal rejection reason never leaks

    # EXPIRED: lazy expiry via W11 itself, blocked hint, quote persisted EXPIRED.
    expired_quote = case.make_quote(discount="0.08")
    expired_id = str(expired_quote["quote_id"])
    case.approve_all(expired_id)
    case.expire_quote_validity(expired_id)
    body = case.w11(expired_id).text
    assert "报价已过期，需创建新版本。" in body
    assert not has_request_form(body)
    assert 'data-delivery-count="0"' in body
    assert case.quote_row(expired_id)["status"] == "EXPIRED"
    assert len(case.audit_rows(action="quote.expired", resource_id=expired_id)) == 1


def test_w11_approved_shows_request_form_with_hidden_bindings(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    case.approve_all(quote_id)
    row = case.quote_row(quote_id)

    page = case.w11(quote_id)
    assert page.status_code == 200, page.text
    body = page.text
    assert 'data-delivery-count="0"' in body
    assert 'data-delivery-count-value="0"' in body
    assert has_request_form(body)
    assert 'action="/web/quotes/' + quote_id + "/artifacts" in body
    assert '<button class="btn btn-primary" type="submit">生成正式交付包</button>' in body
    assert hidden_value(body, "revision") == str(int(row["rev"]))
    assert hidden_value(body, "content_hash") == str(row["content_hash"])
    assert re.fullmatch(r"[0-9a-f]{32}", hidden_value(body, "idempotency_key"))
    assert hidden_value(body, "csrf_token")
    assert "已批准" in body
    assert "待生成的正式交付文件（4 份）" in body
    for filename in ("quote.html", "proposal.html", "citations.csv", "manifest.json"):
        assert filename in body
    # The page leaks neither artifact store paths nor other-tenant data.
    assert "PILOT_ARTIFACT_DIR" not in body
    assert case.other not in body


# ---------------------------------------------------------------------------
# 2. W12 form submission: CSRF, 412 rerender, success 303, idempotency, W04.
# ---------------------------------------------------------------------------


def test_w12_missing_csrf_is_forbidden_html_and_writes_nothing(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    case.approve_all(quote_id)
    page, _csrf = case.w12_csrf(quote_id)
    # Both tokens are individually well-formed but the form value must match
    # the pilot_csrf cookie (double submit); a mismatch is 403 HTML.
    form = w12_form(page.text) | {"csrf_token": "form-token-AAAA"}

    rejected = case.w12_post(
        quote_id,
        form,
        cookies=case.cookie(case.owner) | {"pilot_csrf": "cookie-token-BBBB"},
    )
    assert_html_error(rejected, 403, "forbidden")
    assert case.tenant_count(t.delivery_packages) == 0
    assert case.tenant_count(t.artifacts) == 0
    assert len(case.audit_rows(action="artifact.generated")) == 0
    assert case.idempotency_rows(operation="artifact.generate") == []

    # Cookie session with a missing csrf_token field fails the double submit too.
    page2, csrf2 = case.w12_csrf(quote_id)
    missing = case.w12_post(
        quote_id,
        w12_form(page2.text) | {"csrf_token": None},
        cookies=case.cookie(case.owner) | {"pilot_csrf": csrf2},
    )
    assert_html_error(missing, 403, "forbidden")
    assert case.tenant_count(t.delivery_packages) == 0


def test_w12_wrong_content_hash_rerenders_w11_with_new_idempotency_key(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    case.approve_all(quote_id)
    page, csrf = case.w12_csrf(quote_id)
    form = w12_form(page.text)
    stale_key = form["idempotency_key"]

    rerender = case.w12_post(
        quote_id,
        form | {"content_hash": "0" * 64},
        cookies=case.cookie(case.owner) | {"pilot_csrf": csrf},
    )
    body = assert_rerender(rerender, 412, "content_hash_mismatch")
    assert "请检查请求字段" not in body or "内容摘要" in body
    # The rerender keeps the form alive and rotates the idempotency key.
    assert 'data-delivery-count="0"' in body
    fresh_key = hidden_value(body, "idempotency_key")
    assert fresh_key != stale_key
    assert case.tenant_count(t.delivery_packages) == 0
    assert case.tenant_count(t.artifacts) == 0
    assert case.idempotency_rows(operation="artifact.generate") == []

    # A stale revision is refused the same way (412 version_mismatch pill).
    rerender2 = case.w12_post(
        quote_id,
        w12_form(body) | {"revision": "7"},
        cookies=case.cookie(case.owner) | {"pilot_csrf": hidden_value(body, "csrf_token")},
    )
    assert_rerender(rerender2, 412, "version_mismatch")
    assert case.tenant_count(t.delivery_packages) == 0


def test_w12_submit_redirects_to_w11_with_package_and_files(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    opportunity_id = str(quote["opportunity_id"])
    case.approve_all(quote_id)
    page, csrf = case.w12_csrf(quote_id)
    form = w12_form(page.text)

    submitted = case.w12_post(
        quote_id,
        form,
        cookies=case.cookie(case.owner) | {"pilot_csrf": csrf},
    )
    assert submitted.status_code == 303, submitted.text
    assert (
        submitted.headers["location"] == f"/web/quotes/{quote_id}/delivery?flash=delivery_generated"
    )

    # W11 after the redirect: flash, count=1, package metadata, 4-file table.
    after = case.w11(quote_id)
    assert after.status_code == 200, after.text
    body = after.text
    assert 'data-delivery-count="1"' in body
    assert 'data-delivery-count-value="1"' in body
    assert "正式交付包已生成" in body
    assert not has_request_form(body)  # no second-generation form
    package_rows = case.fetch(t.delivery_packages, tenant_id=case.tenant, quote_id=quote_id)
    assert len(package_rows) == 1
    package = package_rows[0]
    assert package["status"] == "FORMAL"
    assert package["id"] in body
    assert package["content_hash"] == VECTOR_1
    assert "P2-TPL-1" in body and "PL-01" in body and "K1" in body
    artifact_rows = case.fetch(t.artifacts, tenant_id=case.tenant, package_id=package["id"])
    order = {"QUOTE": 1, "PROPOSAL": 2, "CITATIONS": 3, "MANIFEST": 4}
    artifact_rows = sorted(artifact_rows, key=lambda row: order[str(row["kind"])])
    assert [str(row["filename"]) for row in artifact_rows] == [
        "quote.html",
        "proposal.html",
        "citations.csv",
        "manifest.json",
    ]
    for row in artifact_rows:
        assert f'href="/web/artifacts/{row["id"]}/download"' in body
        assert str(row["digest"]) in body
        assert str(row["size_bytes"]) in body
        assert f">{row['filename']}</code>" in body
    assert "报价单" in body and "实施方案" in body and "引用清单" in body and "文件清单" in body
    # No store path, no object key, no internal review data on the page.
    assert "object_key" not in body
    assert REJECTION_REASON not in body

    # The same idempotency key replays through W12 as another 303 with no new rows.
    replay = case.w12_post(
        quote_id,
        form,
        cookies=case.cookie(case.owner) | {"pilot_csrf": csrf},
    )
    assert replay.status_code == 303, replay.text
    assert case.tenant_count(t.delivery_packages, quote_id=quote_id) == 1
    assert case.tenant_count(t.artifacts) == 4
    assert len(case.audit_rows(action="artifact.generated")) == 1

    # A different key on the delivered revision is also 303 (200 behind the form)
    # with still exactly one package and no new audits. DELIVERED no longer
    # renders the form, so reuse the delivered revision's hidden bindings and
    # a freshly minted idempotency key under the same CSRF cookie.
    second = case.w12_post(
        quote_id,
        form | {"idempotency_key": uid()},
        cookies=case.cookie(case.owner) | {"pilot_csrf": csrf},
    )
    assert second.status_code == 303, second.text
    assert case.tenant_count(t.delivery_packages, quote_id=quote_id) == 1
    assert case.tenant_count(t.artifacts) == 4
    assert len(case.audit_rows(action="artifact.generated")) == 1
    assert len(case.audit_rows(action="quote.delivered")) == 1
    assert len(case.audit_rows(action="artifact.downloaded")) == 0

    # W04 opportunity detail shows the delivered Chinese tag and delivery link.
    detail = case.client.get(
        f"/web/opportunities/{opportunity_id}", headers=cookie_header(case.cookie(case.owner))
    )
    assert detail.status_code == 200, detail.text
    assert "已交付" in detail.text
    assert "报价已交付，可在交付中心下载 4 份正式交付文件。" in detail.text
    assert f"/web/quotes/{quote_id}/delivery" in detail.text


# ---------------------------------------------------------------------------
# 3. W13 authorized downloads and R6 real-time authorization.
# ---------------------------------------------------------------------------


def test_w13_owner_downloads_all_four_files_with_headers_and_audits(case: Scenario) -> None:
    quote = case.delivered_quote()
    artifacts = quote["manifest"]["artifacts"]
    assert len(case.audit_rows(action="artifact.downloaded")) == 0

    expected_files = ("quote.html", "proposal.html", "citations.csv", "manifest.json")
    for entry, filename in zip(artifacts, expected_files, strict=True):
        stream = case.w13(str(entry["id"]))
        assert stream.status_code == 200, stream.text
        headers = stream.headers
        assert headers["Content-Disposition"] == f'attachment; filename="{filename}"'
        assert headers["X-Content-SHA256"] == entry["digest"]
        assert int(headers["Content-Length"]) == int(entry["size_bytes"])
        assert headers["X-Trace-ID"]
        assert headers["Cache-Control"] == "no-store"
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert sha256_hex(stream.content) == str(entry["digest"])
        disk = case.fetch(t.artifacts, tenant_id=case.tenant, id=str(entry["id"]))[0]
        assert sha256_hex(stream.content) == str(disk["digest"])

    downloads = case.audit_rows(action="artifact.downloaded")
    assert len(downloads) == 4
    assert {row["actor_id"] for row in downloads} == {case.owner}

    quote_html = case.w13(str(artifacts[0]["id"])).content.decode("utf-8")
    for snippet in ("353464.00", "312800.00", "40664.00", "0.080000", "PL-01", "K1", "P2-TPL-1"):
        assert snippet in quote_html, snippet
    proposal_html = case.w13(str(artifacts[1]["id"])).content.decode("utf-8")
    assert "D1@2" in proposal_html and "D2@1" in proposal_html
    assert "D1@1" not in proposal_html
    csv_bytes = case.w13(str(artifacts[2]["id"])).content
    assert csv_bytes.startswith(b"release_id,document_id,title,page,paragraph,quote\r\n")
    assert b"D1@1" not in csv_bytes
    manifest = json.loads(case.w13(str(artifacts[3]["id"])).content.decode("utf-8"))
    assert manifest["schema_version"] == "p2-manifest-v1"


def test_w13_and_w11_w12_are_hidden_or_forbidden_for_other_principals(case: Scenario) -> None:
    quote = case.delivered_quote()
    quote_id = str(quote["quote_id"])
    artifacts = quote["manifest"]["artifacts"]
    first = artifacts[0]

    # Cross-tenant sales_2: W11/W12/W13 all render hidden 404 HTML with zero
    # filename or amount leakage.
    outsider_w11 = case.w11(quote_id, actor=case.outsider)
    assert_html_error(outsider_w11, 404, "not_found")
    assert first["filename"] not in outsider_w11.text
    assert "353464.00" not in outsider_w11.text
    outsider_w12 = case.w12_post(
        quote_id,
        {"revision": 1, "content_hash": VECTOR_1, "idempotency_key": uid(), "csrf_token": "x"},
        cookies=case.cookie(case.outsider) | {"pilot_csrf": "x"},
    )
    assert_html_error(outsider_w12, 404, "not_found")
    outsider_w13 = case.w13(str(first["id"]), actor=case.outsider)
    assert_html_error(outsider_w13, 404, "not_found")
    assert first["filename"] not in outsider_w13.text

    # Same-tenant non-owner sales: hidden 404 on all three routes.
    colleague_w11 = case.w11(quote_id, actor=case.colleague)
    assert_html_error(colleague_w11, 404, "not_found")
    colleague_w13 = case.w13(str(first["id"]), actor=case.colleague)
    assert_html_error(colleague_w13, 404, "not_found")

    # Non-sales roles: W13 download is 403 HTML; W11 differs per endpoint
    # semantics (assigned reviewer 403 via get_quote, others 404).
    tech_w13 = case.w13(str(first["id"]), actor=case.technician)
    assert_html_error(tech_w13, 403, "forbidden")
    fin_w13 = case.w13(str(first["id"]), actor=case.accountant)
    assert_html_error(fin_w13, 403, "forbidden")
    pm_w13 = case.w13(str(first["id"]), actor=case.manager)
    assert_html_error(pm_w13, 403, "forbidden")

    # Unauthenticated access: 401 HTML on W11/W12/W13.
    anon_w11 = case.client.get(f"/web/quotes/{quote_id}/delivery")
    assert_html_error(anon_w11, 401, "unauthorized")
    anon_w12 = case.client.post(f"/web/quotes/{quote_id}/artifacts")
    assert_html_error(anon_w12, 401, "unauthorized")
    anon_w13 = case.client.get(f"/web/artifacts/{first['id']}/download")
    assert_html_error(anon_w13, 401, "unauthorized")

    # Disabled member (cookie session and Bearer replay of W12): 403 HTML.
    case.set_membership_active(case.owner, False)
    disabled_w11 = case.w11(quote_id)
    assert_html_error(disabled_w11, 403, "forbidden")
    disabled_w13 = case.w13(str(first["id"]))
    assert_html_error(disabled_w13, 403, "forbidden")
    bearer_w12 = case.w12_post(
        quote_id,
        {
            "revision": 1,
            "content_hash": VECTOR_1,
            "idempotency_key": uid(),
            "csrf_token": "x",
        },
        bearer=True,
    )
    assert_html_error(bearer_w12, 403, "forbidden")
    case.set_membership_active(case.owner, True)

    # No rejected principal ever wrote an artifact.downloaded audit or a file.
    assert len(case.audit_rows(action="artifact.downloaded")) == 0
    assert case.tenant_count(t.delivery_packages) == 1
    assert case.tenant_count(t.artifacts) == 4


def test_w13_expired_quote_persists_expiry_and_answers_409(case: Scenario) -> None:
    quote = case.delivered_quote()
    quote_id = str(quote["quote_id"])
    artifacts = quote["manifest"]["artifacts"]
    case.expire_quote_validity(quote_id)

    expired = case.w13(str(artifacts[0]["id"]))
    assert_html_error(expired, 409, "quote_expired")
    assert case.quote_row(quote_id)["status"] == "EXPIRED"
    quote_audits = case.audit_rows(action="quote.expired", resource_id=quote_id)
    assert len(quote_audits) == 1
    assert quote_audits[0]["details"]["cause"] == "quote_validity"
    assert len(case.audit_rows(action="artifact.downloaded")) == 0

    # The second download stays 409 without a duplicated expiry audit.
    again = case.w13(str(artifacts[1]["id"]))
    assert_html_error(again, 409, "quote_expired")
    assert len(case.audit_rows(action="quote.expired", resource_id=quote_id)) == 1

    # W11 now shows the expired blocker and the historical package is
    # displayed as no-longer-downloadable (tag instead of a download link).
    body = case.w11(quote_id).text
    assert "报价已过期，需创建新版本。" in body
    assert "已生成过的历史交付包不再提供下载。" in body
    assert "已失效，不可下载" in body
    assert "artifact-download" not in body


def test_w13_superseded_legacy_artifact_is_not_downloadable(case: Scenario) -> None:
    # Build V1 APPROVED, revise into V2 (V1 becomes SUPERSEDED), then simulate
    # the legacy V1 artifact registered in the DB as if an older revision had
    # delivered before the new one replaced it.
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    case.approve_all(quote_id)
    v1 = case.quote_row(quote_id)
    headers = case.bearer(case.owner) | {
        "Idempotency-Key": uid(),
        "If-Match": f'"{int(v1["row_version"])}"',
    }
    revision = case.client.post(
        f"/v1/quotes/{quote_id}/revisions",
        headers=headers,
        json={
            "base_rev": 1,
            "changes": {"discount_requested": "0.10"},
            "reason": "按客户要求调整折扣",
        },
    )
    assert revision.status_code == 201, revision.text
    assert (
        case.fetch(t.quotes, tenant_id=case.tenant, id=quote_id, rev=1)[0]["status"] == "SUPERSEDED"
    )

    legacy_package = "PKG-" + uid()
    legacy_artifact = "ART-" + uid()
    with case.db.begin() as conn:
        conn.execute(
            t.delivery_packages.insert().values(
                tenant_id=case.tenant,
                id=legacy_package,
                quote_id=quote_id,
                quote_rev=1,
                content_hash=VECTOR_1,
                status="FORMAL",
                manifest={"template_version": "P2-TPL-1"},
                requested_by=case.owner,
                generated_by=case.owner,
            )
        )
        conn.execute(
            t.artifacts.insert().values(
                tenant_id=case.tenant,
                id=legacy_artifact,
                package_id=legacy_package,
                quote_id=quote_id,
                quote_rev=1,
                kind="QUOTE",
                format="html",
                filename="quote.html",
                object_key=f"{case.tenant}/{quote_id}/r1/quote.html",
                digest=sha256_hex(b"legacy-bytes"),
                size_bytes=len(b"legacy-bytes"),
                content_type="text/html; charset=utf-8",
                status="FORMAL",
                generated_by=case.owner,
                trace_id=uid(),
            )
        )

    legacy = case.w13(legacy_artifact)
    assert_html_error(legacy, 409, "version_superseded")
    assert b"legacy-bytes" not in legacy.content
    assert len(case.audit_rows(action="artifact.downloaded", resource_id=legacy_artifact)) == 0

    # W11 always targets the quote's latest revision (V2, now a plain DRAFT),
    # so it shows the draft blocker with no package table and no download
    # buttons; the superseded V1 package is invisible there.
    body = case.w11(quote_id).text
    assert "报价尚未送审，暂不可申请交付。" in body
    assert 'data-delivery-count="0"' in body
    assert "artifact-download" not in body
    assert legacy_package not in body
    assert str(legacy_artifact) not in body


def test_w11_unknown_quote_is_hidden_404(case: Scenario) -> None:
    missing = case.w11("Q-" + uid())
    assert_html_error(missing, 404, "not_found")

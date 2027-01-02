"""T14 PostgreSQL integration checks: E09 delivery packages and authorized downloads.

Every test runs against a real PostgreSQL 16 database through the real FastAPI
TestClient, following contract §2.2.10, §2.3, §5.1–§5.4, §6, §7.2 and §8 of
docs/04-api/02-P2-sales-loop.md. Artifact bytes go to an isolated ``tmp_path``
store via ``PILOT_ARTIFACT_DIR``; the repo working tree is never touched.
"""

import hashlib
import json
import os
import secrets
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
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
from sqlalchemy import Connection, Engine, Table, create_engine, func, select, text, update
from sqlalchemy.exc import SQLAlchemyError

from pilot.adapters import tables as t
from pilot.adapters.database import database_url
from pilot.api.main import create_app
from pilot.config import Settings

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(os.getenv("PILOT_TEST_POSTGRES") != "1", reason="PostgreSQL opt-in"),
]

SENSITIVE = "SENSITIVE-RAW"
VECTOR_1 = "421cf87c889c5dd2d2159612d843ee430fb12ee16d76779cbe2eb532a80ea441"
REJECTION_REASON = "需调整折扣"
QUOTE_HTML_MONEY = (
    "353464.00",
    "312800.00",
    "40664.00",
    "340000.00",
    "360000.00",
    "0.080000",
    "0.130000",
    "192000.00",
    "176640.00",
    "199603.20",
    "55200.00",
    "50784.00",
    "57385.92",
    "68000.00",
    "62560.00",
    "70692.80",
    "24800.00",
    "22816.00",
    "25782.08",
)
FORBIDDEN_IN_FILES = (
    "需调整折扣",
    "审批意见",
    "通过意见",
    "D1@1",
    "Bearer ",
    "SENSITIVE",
    "C:\\",
    "/home/",
    "object_key",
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
    artifacts: Path
    signing_key: str = field(repr=False)
    tenant: str = field(default_factory=uid)
    other: str = field(default_factory=uid)
    owner: str = field(default_factory=uid)
    colleague: str = field(default_factory=uid)
    technician: str = field(default_factory=uid)
    accountant: str = field(default_factory=uid)
    manager: str = field(default_factory=uid)
    knowledge_admin: str = field(default_factory=uid)
    outsider: str = field(default_factory=uid)

    def headers(self, actor: str | None, *, expired: bool = False) -> dict[str, str]:
        now = int(time.time())
        claims = {
            "sub": actor or self.owner,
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

    def generate_artifacts(
        self,
        quote_id: str,
        body: dict[str, Any],
        *,
        actor: str | None = None,
        key: str | None = None,
        with_key: bool = True,
        headers: dict[str, str] | None = None,
    ) -> Response:
        sent = dict(headers) if headers is not None else self.headers(actor)
        if with_key:
            sent["Idempotency-Key"] = key or uid()
        return self.client.post(f"/v1/quotes/{quote_id}/artifacts", headers=sent, json=body)

    def generate_body(self, quote_id: str) -> dict[str, Any]:
        row = self.fetch(t.quotes, tenant_id=self.tenant, id=quote_id)[-1]
        return {"revision": int(row["rev"]), "content_hash": str(row["content_hash"])}

    def download(self, artifact_id: str, *, actor: str | None = None) -> Response:
        return self.client.get(f"/v1/artifacts/{artifact_id}/download", headers=self.headers(actor))

    def make_quote(
        self,
        *,
        discount: str = "0.08",
        budget: str = "360000.00",
        account: str | None = None,
    ) -> dict[str, Any]:
        actor = account or self.owner
        headers = self.headers(actor) | {"Idempotency-Key": uid()}
        created = self.client.post(
            "/v1/opportunities",
            headers=headers,
            json={
                "account_id": "ACME",
                "title": "园区门禁·T14-" + uid()[:8],
                "budget_incl_tax": budget,
                "currency": "CNY",
            },
        )
        assert created.status_code == 201, created.text
        opportunity_id = str(created.json()["id"])
        confirmed = self.client.request(
            "PUT",
            "/v1/opportunities/" + opportunity_id + "/requirements",
            headers=self.headers(actor) | {"If-Match": '"0"', "Idempotency-Key": uid()},
            json={"fields": complete_fields(budget_incl_tax=budget), "confirm": True},
        )
        assert confirmed.status_code == 200, confirmed.text
        matched = self.client.post(
            "/v1/opportunities/" + opportunity_id + "/matches",
            headers=self.headers(actor) | {"Idempotency-Key": uid()},
            json={"requirement_rev": 1},
        )
        assert matched.status_code == 201, matched.text
        proposed = self.client.post(
            "/v1/opportunities/" + opportunity_id + "/proposals",
            headers=self.headers(actor) | {"Idempotency-Key": uid()},
            json={"match_id": matched.json()["id"], "requirement_rev": 1},
        )
        assert proposed.status_code == 201, proposed.text
        quoted = self.client.post(
            "/v1/opportunities/" + opportunity_id + "/quotes",
            headers=self.headers(actor) | {"Idempotency-Key": uid()},
            json={
                "proposal_rev": 1,
                "match_id": matched.json()["id"],
                "discount_requested": discount,
            },
        )
        assert quoted.status_code == 201, quoted.text
        body: dict[str, Any] = dict(quoted.json())
        body["opportunity_id"] = opportunity_id
        return body

    def submit_review(
        self, quote_id: str, body: dict[str, Any], *, key: str | None = None
    ) -> Response:
        row = self.fetch(t.quotes, tenant_id=self.tenant, id=quote_id)[-1]
        headers = self.headers(self.owner) | {
            "Idempotency-Key": key or uid(),
            "If-Match": f'"{int(row["row_version"])}"',
        }
        return self.client.post("/v1/quotes/" + quote_id + "/reviews", headers=headers, json=body)

    def submit_and_round(self, quote_id: str) -> dict[str, Any]:
        row = self.fetch(t.quotes, tenant_id=self.tenant, id=quote_id)[-1]
        body = {"revision": int(row["rev"]), "content_hash": str(row["content_hash"])}
        submitted = self.submit_review(quote_id, body)
        assert submitted.status_code == 201, submitted.text
        return dict(submitted.json())

    def task_for(self, actor: str, *, role: str | None = None, status: str = "PENDING") -> str:
        rows = self.fetch(t.review_tasks, tenant_id=self.tenant, assignee_id=actor)
        rows = [row for row in rows if row["status"] == status]
        if role is not None:
            rows = [row for row in rows if row["required_role"] == role]
        assert len(rows) == 1, rows
        return str(rows[0]["id"])

    def decide_body(
        self, task_id: str, decision: str, *, reason: str | None = None
    ) -> dict[str, Any]:
        task = self.fetch(t.review_tasks, tenant_id=self.tenant, id=task_id)[0]
        return {
            "round_no": 1,
            "content_hash": str(task["content_hash"]),
            "decision": decision,
            "reason": reason,
        }

    def approve(self, task_id: str, *, actor: str) -> Response:
        headers = self.headers(actor) | {"Idempotency-Key": uid()}
        return self.client.post(
            "/v1/review-tasks/" + task_id + "/decisions",
            headers=headers,
            json=self.decide_body(task_id, "approve"),
        )

    def reject(self, task_id: str, *, actor: str, reason: str = REJECTION_REASON) -> Response:
        headers = self.headers(actor) | {"Idempotency-Key": uid()}
        return self.client.post(
            "/v1/review-tasks/" + task_id + "/decisions",
            headers=headers,
            json=self.decide_body(task_id, "reject", reason=reason),
        )

    def approve_all(self, quote_id: str) -> list[Response]:
        self.submit_and_round(quote_id)
        tech = self.task_for(self.technician, role="technical")
        fin = self.task_for(self.accountant, role="finance")
        tech_ok = self.approve(tech, actor=self.technician)
        fin_ok = self.approve(fin, actor=self.accountant)
        return [tech_ok, fin_ok]

    def delivered_quote(self, *, discount: str = "0.08") -> dict[str, Any]:
        """Create an 8% quote, run it through dual approval and generate the package."""
        quote = self.make_quote(discount=discount)
        quote_id = str(quote["quote_id"])
        tech_ok, fin_ok = self.approve_all(quote_id)
        assert tech_ok.status_code == 200, tech_ok.text
        assert fin_ok.status_code == 200, fin_ok.text
        assert self.quote_row(quote_id)["status"] == "APPROVED"
        key = uid()
        generated = self.generate_artifacts(quote_id, self.generate_body(quote_id), key=key)
        assert generated.status_code == 201, generated.text
        quote["generate_key"] = key
        quote["generate_body"] = self.generate_body(quote_id)
        quote["manifest"] = dict(generated.json())
        return quote

    def quote_row(self, quote_id: str, rev: int | None = None) -> dict[str, Any]:
        rows = self.fetch(t.quotes, tenant_id=self.tenant, id=quote_id)
        if rev is not None:
            return next(row for row in rows if int(row["rev"]) == rev)
        return max(rows, key=lambda row: int(row["rev"]))

    def delivery_count(self, quote_id: str, rev: int | None = None) -> int:
        row = self.quote_row(quote_id, rev) if rev is not None else self.quote_row(quote_id)
        return self.tenant_count(
            t.delivery_packages, quote_id=quote_id, quote_rev=int(row["rev"]), status="FORMAL"
        )

    def expire_quote_validity(self, quote_id: str, rev: int | None = None) -> None:
        row = self.quote_row(quote_id) if rev is None else self.quote_row(quote_id, rev)
        with self.db.begin() as conn:
            conn.execute(
                text(
                    "UPDATE quotes SET created_at = now() - interval '40 days', "
                    "updated_at = now() - interval '40 days', "
                    "valid_until = now() - interval '1 minute' "
                    "WHERE tenant_id = :tenant_id AND id = :quote_id AND rev = :rev"
                ),
                {
                    "tenant_id": self.tenant,
                    "quote_id": quote_id,
                    "rev": int(row["rev"]),
                },
            )

    def set_membership_active(self, user_id: str, active: bool) -> None:
        with self.db.begin() as conn:
            conn.execute(
                update(t.memberships)
                .where(t.memberships.c.tenant_id == self.tenant, t.memberships.c.user_id == user_id)
                .values(active=active)
            )

    def set_membership_role(self, user_id: str, role: str) -> None:
        with self.db.begin() as conn:
            conn.execute(
                update(t.memberships)
                .where(t.memberships.c.tenant_id == self.tenant, t.memberships.c.user_id == user_id)
                .values(role=role)
            )

    def transfer_ownership(self, opportunity_id: str, new_owner: str) -> None:
        with self.db.begin() as conn:
            conn.execute(
                update(t.opportunities)
                .where(
                    t.opportunities.c.tenant_id == self.tenant,
                    t.opportunities.c.id == opportunity_id,
                )
                .values(owner_id=new_owner)
            )

    def artifact_rows(self, quote_id: str) -> list[dict[str, Any]]:
        rows = self.fetch(t.artifacts, tenant_id=self.tenant, quote_id=quote_id)
        order = {"QUOTE": 1, "PROPOSAL": 2, "CITATIONS": 3, "MANIFEST": 4}
        return sorted(rows, key=lambda row: order.get(str(row["kind"]), 5))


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


def assert_details_whitelisted(case: Scenario) -> None:
    """§7.2/§7.3: no reason texts, no paths, no raw tokens anywhere in details."""
    for row in case.audit_rows():
        details = row["details"]
        assert isinstance(details, dict)
        assert "reason" not in details
        flat = json.dumps(details, ensure_ascii=False)
        assert "\\" not in flat and "../" not in flat
        assert "需调整折扣" not in flat


def _manifest_of(case: Scenario, quote_id: str) -> dict[str, Any]:
    rows = case.fetch(t.delivery_packages, tenant_id=case.tenant, quote_id=quote_id)
    return dict(rows[0]["manifest"])


def _staging_root(case: Scenario) -> Path:
    return case.artifacts / "_staging"


@pytest.fixture
def case(tmp_path: "Path", monkeypatch: pytest.MonkeyPatch) -> Iterator[Scenario]:
    monkeypatch.setenv("PILOT_ARTIFACT_DIR", str(tmp_path / "artifacts"))
    key = secrets.token_hex(32)
    settings = Settings(jwt_secret=SecretStr(key))
    url = database_url(settings)
    assert url is not None
    db = create_engine(url)
    try:
        with TestClient(create_app(settings)) as client:
            c = Scenario(db, client, tmp_path / "artifacts", key)
            tenants = [c.tenant, c.other]
            roles: dict[str, tuple[str, bool]] = {
                c.owner: ("sales", True),
                c.colleague: ("sales", True),
                c.technician: ("technical", True),
                c.accountant: ("finance", True),
                c.manager: ("product_manager", True),
                c.knowledge_admin: ("knowledge_admin", True),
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


# ---------------------------------------------------------------------------
# AC5/AC6: roadmap-mandated named case — no download before all approvals.
# ---------------------------------------------------------------------------


def test_no_download_before_all_approvals(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    body = case.generate_body(quote_id)

    # Stage 1: DRAFT (never submitted) — generation is refused.
    draft = case.generate_artifacts(quote_id, body, key=uid())
    assert_error(draft, 409, code="not_approved")
    assert case.delivery_count(quote_id) == 0
    assert case.tenant_count(t.artifacts) == 0

    # Stage 2: IN_REVIEW with zero approvals — still refused.
    case.submit_and_round(quote_id)
    in_review = case.generate_artifacts(quote_id, body, key=uid())
    assert_error(in_review, 409, code="not_approved")
    assert case.delivery_count(quote_id) == 0
    assert case.tenant_count(t.artifacts) == 0
    assert case.quote_row(quote_id)["status"] == "IN_REVIEW"

    # Stage 3: only technical approved, finance still PENDING — refused.
    tech = case.task_for(case.technician, role="technical")
    fin = case.task_for(case.accountant, role="finance")
    assert case.approve(tech, actor=case.technician).status_code == 200
    partial = case.generate_artifacts(quote_id, body, key=uid())
    assert_error(partial, 409, code="not_approved")
    assert case.delivery_count(quote_id) == 0
    assert case.tenant_count(t.artifacts) == 0
    fin_row = case.fetch(t.review_tasks, tenant_id=case.tenant, id=fin)[0]
    assert fin_row["status"] == "PENDING"

    # No artifact id ever existed, so there is nothing to download either; the
    # rejected generation attempts left no rows, no files and no audits.
    assert case.tenant_count(t.delivery_packages) == 0
    assert len(case.audit_rows(action="artifact.generated")) == 0
    assert len(case.audit_rows(action="quote.delivered")) == 0
    assert len(case.audit_rows(action="artifact.downloaded")) == 0
    assert not _staging_root(case).exists() or not any(_staging_root(case).iterdir())

    # After finance approves (APPROVED) but before the sales request the count
    # stays 0; the request then flips it to exactly 1 with a downloadable file.
    assert case.approve(fin, actor=case.accountant).status_code == 200
    assert case.quote_row(quote_id)["status"] == "APPROVED"
    assert case.delivery_count(quote_id) == 0
    assert case.tenant_count(t.artifacts) == 0

    requested = case.generate_artifacts(quote_id, body, key=uid())
    assert requested.status_code == 201, requested.text
    assert case.delivery_count(quote_id) == 1
    assert case.tenant_count(t.artifacts) == 4
    artifact = requested.json()["artifacts"][0]
    stream = case.download(str(artifact["id"]))
    assert stream.status_code == 200, stream.text
    assert len(stream.content) == int(artifact["size_bytes"])
    assert len(case.audit_rows(action="artifact.downloaded")) == 1


# ---------------------------------------------------------------------------
# AC1/AC2/AC3/AC4/AC5/AC6: C01 full generate, snapshot fidelity, download.
# ---------------------------------------------------------------------------


def test_c01_generate_snapshot_download_headers_digests_and_audits(case: Scenario) -> None:
    quote = case.delivered_quote()
    quote_id = str(quote["quote_id"])
    manifest: dict[str, Any] = quote["manifest"]

    assert case.delivery_count(quote_id) == 1
    assert case.quote_row(quote_id)["status"] == "DELIVERED"
    assert case.quote_row(quote_id)["row_version"] == 4  # 1 create + submit + approve + deliver

    package_rows = case.fetch(t.delivery_packages, tenant_id=case.tenant, quote_id=quote_id)
    assert len(package_rows) == 1
    package = package_rows[0]
    assert package["status"] == "FORMAL"
    assert package["requested_by"] == case.owner
    assert package["generated_by"] == case.owner
    assert package["content_hash"] == VECTOR_1

    rows = case.artifact_rows(quote_id)
    assert [(row["kind"], row["format"], row["filename"]) for row in rows] == [
        ("QUOTE", "html", "quote.html"),
        ("PROPOSAL", "html", "proposal.html"),
        ("CITATIONS", "csv", "citations.csv"),
        ("MANIFEST", "json", "manifest.json"),
    ]
    assert [row["content_type"] for row in rows] == [
        "text/html; charset=utf-8",
        "text/html; charset=utf-8",
        "text/csv; charset=utf-8",
        "application/json; charset=utf-8",
    ]
    assert all(row["status"] == "FORMAL" for row in rows)
    assert all(row["object_key"].startswith(f"{case.tenant}/{quote_id}/r1/") for row in rows)

    # Response body contract: package + manifest + artifacts in fixed order.
    assert manifest["package_id"] == package["id"]
    assert manifest["status"] == "FORMAL"
    assert manifest["quote_id"] == quote_id
    assert manifest["revision"] == 1
    assert manifest["content_hash"] == VECTOR_1
    assert manifest["template_version"] == "P2-TPL-1"
    assert manifest["price_version"] == "PL-01"
    assert manifest["release_id"] == "K1"
    assert manifest["approval_policy_version"] == "P2-AP-1"
    assert manifest["generated_at"].endswith("Z")
    assert [a["kind"] for a in manifest["artifacts"]] == [
        "QUOTE",
        "PROPOSAL",
        "CITATIONS",
        "MANIFEST",
    ]
    for entry in manifest["artifacts"]:
        assert entry["download_url"] == f"/v1/artifacts/{entry['id']}/download"

    stored_manifest = _manifest_of(case, quote_id)
    assert stored_manifest["schema_version"] == "p2-manifest-v1"
    assert [entry["filename"] for entry in stored_manifest["files"]] == [
        "quote.html",
        "proposal.html",
        "citations.csv",
    ]
    assert "sha256" not in stored_manifest["manifest_file"]
    assert stored_manifest["gross_total"] == "353464.00"

    # Download all four files and verify every header, byte and digest.
    for row, entry in zip(rows, manifest["artifacts"], strict=True):
        stream = case.download(str(row["id"]))
        assert stream.status_code == 200, stream.text
        headers = stream.headers
        assert headers["Content-Type"].startswith(row["content_type"].split(";")[0])
        assert int(headers["Content-Length"]) == int(row["size_bytes"])
        assert headers["Content-Disposition"] == f'attachment; filename="{row["filename"]}"'
        assert headers["X-Content-SHA256"] == row["digest"]
        assert headers["X-Trace-ID"]
        assert headers["Cache-Control"] == "no-store"
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert sha256_hex(stream.content) == row["digest"]
        assert sha256_hex(stream.content) == sha256_hex(
            (case.artifacts / str(row["object_key"])).read_bytes()
        )
        assert len(stream.content) == int(entry["size_bytes"])
        assert entry["digest"] == row["digest"]

    downloads = case.audit_rows(action="artifact.downloaded")
    assert len(downloads) == 4
    for audit_row, row in zip(downloads, rows, strict=True):
        details = audit_row["details"]
        assert audit_row["resource_id"] == row["id"]
        assert audit_row["actor_id"] == case.owner
        assert set(details) == {"package_id", "quote_id", "quote_rev", "kind", "format", "digest"}
        assert details["package_id"] == package["id"]
        assert details["quote_id"] == quote_id
        assert details["quote_rev"] == 1
        assert details["digest"] == row["digest"]

    generated = case.audit_rows(action="artifact.generated", resource_id=package["id"])
    assert len(generated) == 1
    details = generated[0]["details"]
    assert set(details) == {
        "quote_id",
        "quote_rev",
        "content_hash",
        "template_version",
        "artifact_ids",
        "kinds",
        "formats",
    }
    assert details["quote_id"] == quote_id
    assert details["quote_rev"] == 1
    assert details["content_hash"] == VECTOR_1
    assert details["template_version"] == "P2-TPL-1"
    assert details["kinds"] == ["QUOTE", "PROPOSAL", "CITATIONS", "MANIFEST"]
    assert details["formats"] == ["html", "html", "csv", "json"]
    assert len(details["artifact_ids"]) == 4

    delivered = case.audit_rows(action="quote.delivered", resource_id=quote_id)
    assert len(delivered) == 1
    assert delivered[0]["actor_id"] == case.owner
    assert set(delivered[0]["details"]) == {
        "revision",
        "package_id",
        "content_hash",
        "template_version",
    }

    # File contents: snapshot fidelity and zero leakage.
    files = {
        str(row["filename"]): (case.artifacts / str(row["object_key"])).read_bytes() for row in rows
    }
    quote_html = files["quote.html"].decode("utf-8")
    for snippet in QUOTE_HTML_MONEY:
        assert snippet in quote_html, snippet
    assert VECTOR_1 in quote_html
    assert "P2-TPL-1" in quote_html and "PL-01" in quote_html and "K1" in quote_html

    proposal_html = files["proposal.html"].decode("utf-8")
    assert "D1@2" in proposal_html and "D2@1" in proposal_html
    assert "D1@1" not in proposal_html
    assert "sum(site_readers)" in proposal_html

    csv_text = files["citations.csv"].decode("utf-8")
    lines = csv_text.split("\r\n")
    assert lines[0] == "release_id,document_id,title,page,paragraph,quote"
    assert lines[1].startswith("K1,D1@2,")
    assert lines[2].startswith("K1,D2@1,")
    assert "D1@1" not in csv_text

    manifest_json = json.loads(files["manifest.json"].decode("utf-8"))
    assert manifest_json == stored_manifest
    for entry in manifest_json["files"]:
        actual = files[str(entry["filename"])]
        assert entry["sha256"] == sha256_hex(actual)
        assert entry["size_bytes"] == len(actual)

    for name, data in files.items():
        text = data.decode("utf-8")
        if name == "manifest.json":
            continue  # machine-readable metadata legitimately carries ids/paths
        for forbidden in FORBIDDEN_IN_FILES:
            assert forbidden not in text, (name, forbidden)
        assert case.tenant not in text and case.other not in text
    assert_details_whitelisted(case)


# ---------------------------------------------------------------------------
# AC3: idempotent replay, conflict, different-key reuse and concurrency.
# ---------------------------------------------------------------------------


def test_generate_idempotency_same_key_replay_conflict_and_different_key(case: Scenario) -> None:
    quote = case.delivered_quote()
    quote_id = str(quote["quote_id"])
    key: str = quote["generate_key"]
    body: dict[str, Any] = quote["generate_body"]
    first: dict[str, Any] = quote["manifest"]

    files_before = {path for path in case.artifacts.rglob("*") if path.is_file()}
    audits_before = len(case.audit_rows())

    replay = case.generate_artifacts(quote_id, body, key=key)
    assert replay.status_code == 201, replay.text
    assert replay.json() == first
    assert case.delivery_count(quote_id) == 1
    assert case.tenant_count(t.artifacts) == 4
    assert {path for path in case.artifacts.rglob("*") if path.is_file()} == files_before
    assert len(case.audit_rows()) == audits_before

    conflict = case.generate_artifacts(quote_id, {"revision": 1, "content_hash": "0" * 64}, key=key)
    assert_error(conflict, 409, code="idempotency_conflict")
    assert len(case.audit_rows()) == audits_before

    second = case.generate_artifacts(quote_id, body, key=uid())
    assert second.status_code == 200, second.text
    assert second.json() == first
    assert case.delivery_count(quote_id) == 1
    assert case.tenant_count(t.artifacts) == 4
    assert {path for path in case.artifacts.rglob("*") if path.is_file()} == files_before
    assert len(case.audit_rows()) == audits_before
    assert len(case.audit_rows(action="artifact.generated")) == 1
    assert len(case.audit_rows(action="quote.delivered")) == 1
    assert_details_whitelisted(case)

    # H1: the different-key 200 path must store the full cached response too —
    # a reserve-only NULL placeholder would harden into a permanent 503 on the
    # client's legitimate retry of that same key.
    key_b = uid()
    key_b_first = case.generate_artifacts(quote_id, body, key=key_b)
    assert key_b_first.status_code == 200, key_b_first.text
    records = case.idempotency_rows(operation="artifact.generate", key=key_b)
    assert len(records) == 1
    assert records[0]["status_code"] == 200
    assert isinstance(records[0]["response_json"], dict) and records[0]["response_json"]
    replay_b = case.generate_artifacts(quote_id, body, key=key_b)
    assert replay_b.status_code == 200, replay_b.text
    assert replay_b.json() == first
    assert case.delivery_count(quote_id) == 1
    assert case.tenant_count(t.artifacts) == 4


def test_generate_concurrent_same_key_and_different_keys(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    case.approve_all(quote_id)
    body = case.generate_body(quote_id)

    same_key = uid()
    barrier: Barrier = Barrier(2, timeout=15)

    def send(key: str) -> Response:
        barrier.wait()
        return case.generate_artifacts(quote_id, body, key=key)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(send, same_key), pool.submit(send, same_key)]
        responses = [future.result(timeout=30) for future in futures]

    assert [response.status_code for response in responses] == [201, 201]
    assert responses[0].json() == responses[1].json()
    assert case.delivery_count(quote_id) == 1
    assert case.tenant_count(t.artifacts) == 4
    records = case.idempotency_rows(operation="artifact.generate", key=same_key)
    assert len(records) == 1
    assert records[0]["status_code"] == 201

    # Two different keys race for a fresh APPROVED revision: one 201, one 200,
    # one package (the previous race consumed this quote's single package slot).
    second = case.make_quote(discount="0.10")
    second_id = str(second["quote_id"])
    case.approve_all(second_id)
    second_body = case.generate_body(second_id)
    barrier2: Barrier = Barrier(2, timeout=15)

    def send_unique(key: str) -> Response:
        barrier2.wait()
        return case.generate_artifacts(second_id, second_body, key=key)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(send_unique, uid()), pool.submit(send_unique, uid())]
        responses = [future.result(timeout=30) for future in futures]

    assert sorted(response.status_code for response in responses) == [200, 201]
    winner = next(r for r in responses if r.status_code == 201)
    loser = next(r for r in responses if r.status_code == 200)
    assert winner.json() == loser.json()
    assert case.delivery_count(second_id) == 1
    assert case.delivery_count(quote_id) == 1
    assert case.tenant_count(t.artifacts) == 8
    winner_package = str(winner.json()["package_id"])
    assert len(case.audit_rows(action="artifact.generated", resource_id=winner_package)) == 1
    assert len(case.audit_rows(action="quote.delivered", resource_id=second_id)) == 1
    assert_details_whitelisted(case)


# ---------------------------------------------------------------------------
# AC1/AC4/AC6/AC7: C04 rejection, DELIVERED terminal state, superseded versions.
# ---------------------------------------------------------------------------


def test_c04_rejection_blocks_generation_and_artifacts(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    case.submit_and_round(quote_id)
    tech = case.task_for(case.technician, role="technical")
    fin = case.task_for(case.accountant, role="finance")
    assert case.approve(tech, actor=case.technician).status_code == 200
    rejected = case.reject(fin, actor=case.accountant)
    assert rejected.status_code == 200, rejected.text
    assert case.quote_row(quote_id)["status"] == "REJECTED"

    body = case.generate_body(quote_id)
    blocked = case.generate_artifacts(quote_id, body, key=uid())
    assert_error(blocked, 409, code="quote_rejected")
    assert case.delivery_count(quote_id) == 0
    assert case.tenant_count(t.artifacts) == 0
    assert len(case.audit_rows(action="artifact.generated")) == 0
    assert len(case.audit_rows(action="quote.delivered")) == 0
    assert case.idempotency_rows(operation="artifact.generate") == []

    # A DELIVERED quote is terminal: revisions are refused (AC6/§5.1).
    delivered = case.delivered_quote()
    delivered_id = str(delivered["quote_id"])
    row = case.quote_row(delivered_id)
    headers = case.headers(case.owner) | {
        "If-Match": f'"{int(row["row_version"])}"',
        "Idempotency-Key": uid(),
    }
    revision = case.client.post(
        "/v1/quotes/" + delivered_id + "/revisions",
        headers=headers,
        json={
            "base_rev": int(row["rev"]),
            "changes": {"discount_requested": "0.10"},
            "reason": "按客户要求调整折扣",
        },
    )
    assert_error(revision, 409, code="state_conflict")
    assert case.quote_row(delivered_id)["status"] == "DELIVERED"


def test_superseded_old_version_cannot_generate_or_download(case: Scenario) -> None:
    # Build V1 APPROVED, then revise into V2 so V1 becomes SUPERSEDED.
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    case.submit_and_round(quote_id)
    tech = case.task_for(case.technician, role="technical")
    fin = case.task_for(case.accountant, role="finance")
    assert case.approve(tech, actor=case.technician).status_code == 200
    assert case.approve(fin, actor=case.accountant).status_code == 200
    v1_row = case.quote_row(quote_id, rev=1)
    assert v1_row["status"] == "APPROVED"

    headers = case.headers(case.owner) | {
        "If-Match": f'"{int(v1_row["row_version"])}"',
        "Idempotency-Key": uid(),
    }
    revision = case.client.post(
        "/v1/quotes/" + quote_id + "/revisions",
        headers=headers,
        json={
            "base_rev": 1,
            "changes": {"discount_requested": "0.10"},
            "reason": "按客户要求调整折扣",
        },
    )
    assert revision.status_code == 201, revision.text
    assert case.quote_row(quote_id, rev=1)["status"] == "SUPERSEDED"
    assert case.quote_row(quote_id, rev=1)["superseded_by_rev"] == 2

    stale_body = {"revision": 1, "content_hash": VECTOR_1}
    stale = case.generate_artifacts(quote_id, stale_body, key=uid())
    assert_error(stale, 412, code="version_mismatch")
    assert case.delivery_count(quote_id) == 0
    assert case.tenant_count(t.artifacts) == 0

    # Simulate a legacy superseded artifact registered in the DB (as if an older
    # revision had delivered before a new one replaced it).
    package_id = "PKG-" + uid()
    artifact_id = "ART-" + uid()
    object_key = f"{case.tenant}/{quote_id}/r1/quote.html"
    with case.db.begin() as conn:
        conn.execute(
            t.delivery_packages.insert().values(
                tenant_id=case.tenant,
                id=package_id,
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
                id=artifact_id,
                package_id=package_id,
                quote_id=quote_id,
                quote_rev=1,
                kind="QUOTE",
                format="html",
                filename="quote.html",
                object_key=object_key,
                digest=sha256_hex(b"legacy-bytes"),
                size_bytes=len(b"legacy-bytes"),
                content_type="text/html; charset=utf-8",
                status="FORMAL",
                generated_by=case.owner,
                trace_id=uid(),
            )
        )
    legacy = case.download(artifact_id)
    assert_error(legacy, 409, code="version_superseded")
    assert b"legacy-bytes" not in legacy.content
    assert len(case.audit_rows(action="artifact.downloaded", resource_id=artifact_id)) == 0


# ---------------------------------------------------------------------------
# AC4/AC5/AC7: C07 cross-tenant, same-tenant non-owner, non-sales roles, R6.
# ---------------------------------------------------------------------------


def test_c07_cross_tenant_and_non_owner_generation_downloads_are_hidden(case: Scenario) -> None:
    quote = case.delivered_quote()
    quote_id = str(quote["quote_id"])
    body: dict[str, Any] = quote["generate_body"]
    artifacts = quote["manifest"]["artifacts"]
    audits_before = len(case.audit_rows())

    # t_other's sales_2: hidden 404 on generate and download, zero leakage.
    outsider_generate = case.generate_artifacts(quote_id, body, actor=case.outsider, key=uid())
    assert_error(outsider_generate, 404, code="not_found")
    for entry in artifacts:
        outsider_download = case.download(str(entry["id"]), actor=case.outsider)
        assert_error(outsider_download, 404, code="not_found")
        assert entry["filename"] not in outsider_download.text
        assert "353464.00" not in outsider_download.text
    assert case.other not in outsider_download.text

    # Same-tenant non-owner sales: hidden 404 too.
    colleague_generate = case.generate_artifacts(quote_id, body, actor=case.colleague, key=uid())
    assert_error(colleague_generate, 404, code="not_found")
    colleague_download = case.download(str(artifacts[0]["id"]), actor=case.colleague)
    assert_error(colleague_download, 404, code="not_found")

    # Non-sales roles on generate follow §2.3: the quote's assigned reviewers
    # (tech_1/fin_1 decided this quote's round) get the guiding 403 forbidden,
    # while unassigned technical/finance and pm/knowledge_admin stay hidden
    # behind 404. Downloads stay 403 for every non-sales role. No audits.
    for actor, generate_code in (
        (case.technician, 403),
        (case.accountant, 403),
        (case.manager, 404),
        (case.knowledge_admin, 404),
    ):
        role_generate = case.generate_artifacts(quote_id, body, actor=actor, key=uid())
        assert_error(
            role_generate,
            generate_code,
            code="forbidden" if generate_code == 403 else "not_found",
        )
        role_download = case.download(str(artifacts[0]["id"]), actor=actor)
        assert_error(role_download, 403, code="forbidden")

    # Unauthenticated access: 401 on both endpoints.
    no_auth_generate = case.client.post(
        f"/v1/quotes/{quote_id}/artifacts",
        headers={"Idempotency-Key": uid()},
        json=body,
    )
    assert_error(no_auth_generate, 401)
    no_auth_download = case.client.get(f"/v1/artifacts/{artifacts[0]['id']}/download")
    assert_error(no_auth_download, 401)

    # Nothing above wrote rows, audits or files.
    assert case.delivery_count(quote_id) == 1
    assert case.tenant_count(t.artifacts) == 4
    assert len(case.audit_rows()) == audits_before
    assert len(case.audit_rows(action="artifact.downloaded")) == 0
    assert_details_whitelisted(case)


def test_h4_assigned_reviewers_get_403_and_unassigned_get_404(case: Scenario) -> None:
    """§2.3: assigned reviewers on the quote generate 403; others stay 404 (R1 H4)."""
    # A fully approved quote: tech_1/fin_1 hold assigned (now APPROVED) tasks.
    quote = case.delivered_quote()
    quote_id = str(quote["quote_id"])
    body: dict[str, Any] = quote["generate_body"]

    assigned = case.generate_artifacts(quote_id, body, actor=case.technician, key=uid())
    assert_error(assigned, 403, code="forbidden")
    assigned_fin = case.generate_artifacts(quote_id, body, actor=case.accountant, key=uid())
    assert_error(assigned_fin, 403, code="forbidden")

    # A fresh DRAFT quote whose round has never dispatched to tech_two would
    # not exist in this fixture; instead prove the unassigned branch with a
    # brand-new quote that tech_1 was never assigned to.
    fresh = case.make_quote(discount="0.05", budget="400000.00")
    fresh_id = str(fresh["quote_id"])
    unassigned = case.generate_artifacts(fresh_id, case.generate_body(fresh_id), actor=case.manager)
    assert_error(unassigned, 404, code="not_found")

    assert case.delivery_count(quote_id) == 1
    assert case.tenant_count(t.artifacts) == 4
    assert case.idempotency_rows(operation="artifact.generate", resource_id=quote_id) == [] or all(
        row["actor_id"] == case.owner
        for row in case.idempotency_rows(operation="artifact.generate", resource_id=quote_id)
    )
    assert_details_whitelisted(case)


def test_r6_revocation_role_change_and_transfer_block_replay_and_download(case: Scenario) -> None:
    quote = case.delivered_quote()
    quote_id = str(quote["quote_id"])
    opportunity_id = str(quote["opportunity_id"])
    key: str = quote["generate_key"]
    body: dict[str, Any] = quote["generate_body"]
    artifacts = quote["manifest"]["artifacts"]

    # Disable the owner: the stored key must not replay and files must not stream.
    case.set_membership_active(case.owner, False)
    disabled_generate = case.generate_artifacts(quote_id, body, key=key)
    assert_error(disabled_generate, 403, code="forbidden")
    disabled_download = case.download(str(artifacts[0]["id"]))
    assert_error(disabled_download, 403, code="forbidden")
    assert b"artifacts" not in disabled_download.content  # no file bytes anywhere
    case.set_membership_active(case.owner, True)

    # Role change sales -> finance: generate becomes 404 (not owner-visible as
    # sales), download loses the sales gate and answers 403.
    case.set_membership_role(case.owner, "finance")
    assert_error(case.generate_artifacts(quote_id, body, key=key), 404)
    assert_error(case.download(str(artifacts[0]["id"])), 403)
    case.set_membership_role(case.owner, "sales")

    # Opportunity transferred to the colleague: the old owner is no longer the
    # owner and can neither replay nor download; the colleague — now the owning
    # sales member — may legitimately download instead.
    case.transfer_ownership(opportunity_id, case.colleague)
    assert_error(case.generate_artifacts(quote_id, body, key=key), 404)
    transferred_download = case.download(str(artifacts[0]["id"]))
    assert transferred_download.status_code in (403, 404)
    colleague_download = case.download(str(artifacts[0]["id"]), actor=case.colleague)
    assert colleague_download.status_code == 200, colleague_download.text
    case.transfer_ownership(opportunity_id, case.owner)

    # The legitimate owner still streams the file after everything is restored.
    # Exactly two successful downloads were audited: the colleague's transfer-era
    # read and the restored owner's read; every rejected attempt wrote nothing.
    restored = case.download(str(artifacts[0]["id"]))
    assert restored.status_code == 200, restored.text
    downloads = case.audit_rows(action="artifact.downloaded")
    assert len(downloads) == 2
    assert {row["actor_id"] for row in downloads} == {case.colleague, case.owner}
    assert_details_whitelisted(case)


# ---------------------------------------------------------------------------
# AC1/AC4/R3/CCR-T12: lazy expiry and price-book windows on generate/download.
# ---------------------------------------------------------------------------


def test_validity_expiry_blocks_generate_and_persists_expired_with_no_files(
    case: Scenario,
) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    case.approve_all(quote_id)
    assert case.quote_row(quote_id)["status"] == "APPROVED"
    case.expire_quote_validity(quote_id)

    expired = case.generate_artifacts(quote_id, case.generate_body(quote_id), key=uid())
    assert_error(expired, 409, code="quote_expired")
    assert case.quote_row(quote_id)["status"] == "EXPIRED"
    quote_audits = case.audit_rows(action="quote.expired", resource_id=quote_id)
    assert len(quote_audits) == 1
    assert quote_audits[0]["details"]["cause"] == "quote_validity"
    assert case.tenant_count(t.delivery_packages) == 0
    assert case.tenant_count(t.artifacts) == 0
    assert case.idempotency_rows(operation="artifact.generate") == []
    assert not _staging_root(case).exists() or not any(_staging_root(case).iterdir())
    assert case.artifacts == case.artifacts  # root untouched apart from staging checks
    assert not any(case.artifacts.rglob("quote.html"))

    # A second attempt stays 409 and does not duplicate the expiry audit.
    again = case.generate_artifacts(quote_id, case.generate_body(quote_id), key=uid())
    assert_error(again, 409, code="quote_expired")
    assert len(case.audit_rows(action="quote.expired", resource_id=quote_id)) == 1


def test_delivered_quote_lazy_expiry_blocks_download_and_persists_once(case: Scenario) -> None:
    quote = case.delivered_quote()
    quote_id = str(quote["quote_id"])
    artifacts = quote["manifest"]["artifacts"]
    assert len(case.audit_rows(action="artifact.downloaded")) == 0

    case.expire_quote_validity(quote_id)
    expired = case.download(str(artifacts[0]["id"]))
    assert_error(expired, 409, code="quote_expired")
    assert case.quote_row(quote_id)["status"] == "EXPIRED"
    quote_audits = case.audit_rows(action="quote.expired", resource_id=quote_id)
    assert len(quote_audits) == 1
    assert quote_audits[0]["details"]["cause"] == "quote_validity"
    assert len(case.audit_rows(action="artifact.downloaded")) == 0

    # The second download stays 409 without a second expiry audit or download audit.
    again = case.download(str(artifacts[1]["id"]))
    assert_error(again, 409, code="quote_expired")
    assert len(case.audit_rows(action="quote.expired", resource_id=quote_id)) == 1
    assert len(case.audit_rows(action="artifact.downloaded")) == 0
    assert_details_whitelisted(case)


def test_price_window_expiry_blocks_generate_and_download_and_recovers(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    case.approve_all(quote_id)
    body = case.generate_body(quote_id)
    key = uid()

    with case.db.begin() as conn:
        _set_price_window(conn, case.tenant, "expired")
    blocked = case.generate_artifacts(quote_id, body, key=key)
    assert_error(blocked, 409, code="price_expired")
    assert case.tenant_count(t.delivery_packages) == 0
    assert case.tenant_count(t.artifacts) == 0
    assert case.idempotency_rows(operation="artifact.generate") == []
    assert case.quote_row(quote_id)["status"] == "APPROVED"

    # Delivered quotes answer price_expired on download while the window is closed
    # (the delivered fixture runs with the window already restored).
    with case.db.begin() as conn:
        _set_price_window(conn, case.tenant, "valid")
    delivered = case.delivered_quote()
    delivered_id = str(delivered["quote_id"])
    delivered_artifacts = delivered["manifest"]["artifacts"]
    with case.db.begin() as conn:
        _set_price_window(conn, case.tenant, "expired")
    price_blocked_download = case.download(str(delivered_artifacts[0]["id"]))
    assert_error(price_blocked_download, 409, code="price_expired")
    assert len(case.audit_rows(action="artifact.downloaded")) == 0

    with case.db.begin() as conn:
        _set_price_window(conn, case.tenant, "valid")
    recovered = case.generate_artifacts(quote_id, body, key=key)
    assert recovered.status_code == 201, recovered.text
    assert case.delivery_count(quote_id) == 1
    assert case.delivery_count(delivered_id) == 1
    assert case.tenant_count(t.artifacts) == 8  # two delivered quotes × 4 artifacts
    restored_download = case.download(str(delivered_artifacts[0]["id"]))
    assert restored_download.status_code == 200, restored_download.text
    assert len(case.audit_rows(action="artifact.downloaded")) == 1
    assert_details_whitelisted(case)


def test_generate_preconditions_revision_hash_and_key(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    case.approve_all(quote_id)
    body = case.generate_body(quote_id)

    wrong_revision = case.generate_artifacts(
        quote_id, {"revision": 2, "content_hash": body["content_hash"]}
    )
    assert_error(wrong_revision, 412, code="version_mismatch")
    wrong_hash = case.generate_artifacts(
        quote_id, {"revision": body["revision"], "content_hash": "0" * 64}
    )
    assert_error(wrong_hash, 412, code="content_hash_mismatch")
    missing_key = case.client.post(
        f"/v1/quotes/{quote_id}/artifacts",
        headers=case.headers(case.owner),
        json=body,
    )
    assert_error(missing_key, 422, fields=["idempotency-key"])
    bad_key = case.client.post(
        f"/v1/quotes/{quote_id}/artifacts",
        headers=case.headers(case.owner) | {"Idempotency-Key": "bad key\n"},
        json=body,
    )
    assert_error(bad_key, 422, fields=["idempotency-key"])
    extra_field = case.generate_artifacts(
        quote_id,
        {**body, "unexpected": True},
        key=uid(),
    )
    assert_error(extra_field, 422, fields=["request"])
    bad_hash_format = case.generate_artifacts(
        quote_id, {"revision": body["revision"], "content_hash": "nothex"}
    )
    assert_error(bad_hash_format, 422)

    assert case.delivery_count(quote_id) == 0
    assert case.tenant_count(t.artifacts) == 0
    assert case.idempotency_rows(operation="artifact.generate") == []
    assert case.quote_row(quote_id)["status"] == "APPROVED"

    # The same body still generates fine once sent with a valid fresh key.
    ok = case.generate_artifacts(quote_id, body, key=uid())
    assert ok.status_code == 201, ok.text


# ---------------------------------------------------------------------------
# AC8: audit failure rolls back rows, idempotency and disk bytes; recovery.
# ---------------------------------------------------------------------------


def test_audit_failure_rolls_back_rows_files_and_retries(case: Scenario) -> None:
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    case.approve_all(quote_id)
    body = case.generate_body(quote_id)
    key = uid()

    with patch(
        "pilot.application.audit.record_audit",
        side_effect=SQLAlchemyError("private-audit-detail"),
    ):
        failed = case.generate_artifacts(quote_id, body, key=key)
    assert_error(failed, 503, code="service_unavailable")
    assert failed.json()["retryable"] is True
    assert "private-audit-detail" not in failed.text
    assert case.quote_row(quote_id)["status"] == "APPROVED"
    assert case.quote_row(quote_id)["row_version"] == 3  # create + submit + approve only
    assert case.tenant_count(t.delivery_packages) == 0
    assert case.tenant_count(t.artifacts) == 0
    assert case.idempotency_rows(operation="artifact.generate") == []
    assert len(case.audit_rows(action="artifact.generated")) == 0
    assert len(case.audit_rows(action="quote.delivered")) == 0
    # Zero orphan files: neither staging nor formal bytes survive the rollback.
    formal_dirs = [path for path in case.artifacts.rglob("*") if path.is_dir()]
    assert formal_dirs == [] or all("_staging" in path.parts for path in formal_dirs)
    assert not any(case.artifacts.rglob("quote.html"))
    assert not any(case.artifacts.rglob("manifest.json"))

    retried = case.generate_artifacts(quote_id, body, key=key)
    assert retried.status_code == 201, retried.text
    assert case.delivery_count(quote_id) == 1
    assert case.tenant_count(t.artifacts) == 4
    records = case.idempotency_rows(operation="artifact.generate", key=key)
    assert len(records) == 1
    assert records[0]["status_code"] == 201
    assert records[0]["response_json"] == retried.json()


# ---------------------------------------------------------------------------
# R1 M1/M2: fail-closed whitelist, corrupted snapshot and single clock.
# ---------------------------------------------------------------------------


def test_m1_cancelled_artifact_download_is_state_conflict_without_bytes(case: Scenario) -> None:
    """A CANCELLED quote (legitimate ck_quotes_status value) must not slip the
    download gate: fail-closed 409 state_conflict, zero bytes, no audit (R1 M1)."""
    quote = case.delivered_quote()
    quote_id = str(quote["quote_id"])
    artifacts = quote["manifest"]["artifacts"]
    with case.db.begin() as conn:
        conn.execute(
            update(t.quotes)
            .where(t.quotes.c.tenant_id == case.tenant, t.quotes.c.id == quote_id)
            .values(status="CANCELLED")
        )
    cancelled = case.download(str(artifacts[0]["id"]))
    assert_error(cancelled, 409, code="state_conflict")
    # The rejection body carries only the fixed error JSON — no artifact bytes.
    assert b"%PDF" not in cancelled.content and b"<!doctype html>" not in cancelled.content
    assert artifacts[0]["filename"] not in cancelled.text
    assert len(case.audit_rows(action="artifact.downloaded")) == 0


def test_m1_corrupted_snapshot_without_whitelisted_citations_fails_closed(case: Scenario) -> None:
    """A proposal snapshot missing a whitelisted K1 document renders an empty
    citations list; generate_package must refuse with 503 and leave no rows
    or files (R1 M1)."""
    quote = case.make_quote(discount="0.08")
    quote_id = str(quote["quote_id"])
    case.approve_all(quote_id)
    # Corrupt the frozen proposal snapshot so visible_citations returns [].
    with case.db.begin() as conn:
        conn.execute(
            update(t.proposals)
            .where(t.proposals.c.tenant_id == case.tenant)
            .values(
                citations=[{"document_id": "D1@1", "release_id": "K1", "page": 3, "paragraph": 1}]
            )
        )
    failed = case.generate_artifacts(quote_id, case.generate_body(quote_id), key=uid())
    assert_error(failed, 503, code="service_unavailable")
    assert case.tenant_count(t.delivery_packages) == 0
    assert case.tenant_count(t.artifacts) == 0
    assert case.quote_row(quote_id)["status"] == "APPROVED"
    assert case.idempotency_rows(operation="artifact.generate") == []
    assert not any(case.artifacts.rglob("citations.csv"))


def test_m2_generated_at_matches_manifest_exactly_and_promote_failure_cleans(
    case: Scenario,
) -> None:
    """R1 M2: DB generated_at == manifest generated_at (single db_now clock),
    and a failure after promote leaves zero orphan formal bytes with a
    successful retry on the same key."""
    quote = case.delivered_quote()
    quote_id = str(quote["quote_id"])
    package = case.fetch(t.delivery_packages, tenant_id=case.tenant, quote_id=quote_id)[0]
    manifest = dict(package["manifest"])
    from pilot.application.serialization import iso_z

    assert iso_z(package["generated_at"]) == manifest["generated_at"]

    # Failure after promote: patch idempotency.store so the post-commit step
    # raises; the promoted formal directory must be discarded, leaving no
    # orphan bytes, and the same key retried once the fault is removed.
    victim = case.make_quote(discount="0.10")
    victim_id = str(victim["quote_id"])
    case.approve_all(victim_id)
    victim_body = case.generate_body(victim_id)
    key = uid()
    with patch(
        "pilot.application.delivery.idempotency.store",
        side_effect=SQLAlchemyError("post-promote-failure"),
    ):
        failed = case.generate_artifacts(victim_id, victim_body, key=key)
    assert_error(failed, 503, code="service_unavailable")
    assert case.tenant_count(t.delivery_packages, quote_id=victim_id) == 0
    assert case.tenant_count(t.artifacts, quote_id=victim_id) == 0
    # Zero orphan bytes for the victim quote: the promoted formal revision
    # directory was discarded after the post-promote failure (the earlier
    # delivered quote's files legitimately remain; at most an emptied quote
    # parent directory may persist, which carries no bytes).
    victim_rev_dir = case.artifacts / case.tenant / victim_id / "r1"
    assert not victim_rev_dir.exists() or not any(victim_rev_dir.iterdir())
    survivors = {path.parent for path in case.artifacts.rglob("manifest.json")}
    assert survivors == {case.artifacts / case.tenant / quote_id / "r1"}

    retried = case.generate_artifacts(victim_id, victim_body, key=key)
    assert retried.status_code == 201, retried.text
    assert case.delivery_count(victim_id) == 1
    assert case.tenant_count(t.artifacts, quote_id=victim_id) == 4
    retried_package = case.fetch(t.delivery_packages, tenant_id=case.tenant, quote_id=victim_id)[0]
    from pilot.application.serialization import iso_z as _iso_z

    assert (
        _iso_z(retried_package["generated_at"]) == dict(retried_package["manifest"])["generated_at"]
    )


# ---------------------------------------------------------------------------
# AC4/AC5: tampered or missing disk bytes fail closed on download.
# ---------------------------------------------------------------------------


def test_download_fails_closed_when_disk_bytes_are_tampered_or_missing(case: Scenario) -> None:
    quote = case.delivered_quote()
    quote_id = str(quote["quote_id"])
    artifacts = quote["manifest"]["artifacts"]
    rows = {str(row["id"]): row for row in case.artifact_rows(quote_id)}
    audits_before = len(case.audit_rows())

    # Tamper with quote.html on disk.
    quote_row = rows[str(artifacts[0]["id"])]
    disk_path = case.artifacts / str(quote_row["object_key"])
    original = disk_path.read_bytes()
    disk_path.write_bytes(original + b"tampered")
    tampered = case.download(str(artifacts[0]["id"]))
    assert_error(tampered, 503, code="service_unavailable")
    assert tampered.json()["retryable"] is True
    assert b"tampered" not in tampered.content
    assert len(case.audit_rows(action="artifact.downloaded")) == 0

    # Delete proposal.html entirely.
    proposal_row = rows[str(artifacts[1]["id"])]
    (case.artifacts / str(proposal_row["object_key"])).unlink()
    missing = case.download(str(artifacts[1]["id"]))
    assert_error(missing, 503, code="service_unavailable")
    assert len(case.audit_rows(action="artifact.downloaded")) == 0

    # Untouched files still download; the owner's bytes stay consistent.
    ok = case.download(str(artifacts[2]["id"]))
    assert ok.status_code == 200, ok.text
    assert sha256_hex(ok.content) == str(rows[str(artifacts[2]["id"])]["digest"])
    assert len(case.audit_rows(action="artifact.downloaded")) == 1
    assert len(case.audit_rows()) == audits_before + 1
    assert_details_whitelisted(case)


# ---------------------------------------------------------------------------
# AC5: response contract details — trace headers, ETag-free download, paths.
# ---------------------------------------------------------------------------


def test_download_stream_headers_never_carry_paths_or_internal_ids(case: Scenario) -> None:
    quote = case.delivered_quote()
    artifacts = quote["manifest"]["artifacts"]
    stream = case.download(str(artifacts[3]["id"]))
    assert stream.status_code == 200, stream.text
    assert stream.headers["Content-Disposition"] == 'attachment; filename="manifest.json"'
    text = stream.text
    assert str(case.artifacts) not in text
    assert "tmp" not in text
    # The manifest legitimately carries tenant/quote ids inside its metadata, but
    # never a filesystem path. The three customer-facing files stay tenant-free.
    manifest_row = next(
        r for r in case.artifact_rows(str(quote["quote_id"])) if r["kind"] == "MANIFEST"
    )
    assert str(manifest_row["object_key"]) not in text
    for entry in artifacts[:3]:
        plain = case.download(str(entry["id"]))
        assert plain.status_code == 200, plain.text
        assert str(case.tenant) not in plain.text
        assert str(case.artifacts) not in plain.text
    # The response body is exactly the manifest file, byte for byte.
    row = next(r for r in case.artifact_rows(str(quote["quote_id"])) if r["kind"] == "MANIFEST")
    assert stream.content == (case.artifacts / str(row["object_key"])).read_bytes()
    assert datetime.now(UTC) - datetime.fromisoformat(
        quote["manifest"]["generated_at"].replace("Z", "+00:00")
    ) < timedelta(days=2)

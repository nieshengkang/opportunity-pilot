"""T07–T09: authenticated API and transaction checks against a migrated test database."""

import os
import secrets
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from pydantic import SecretStr
from sqlalchemy import Engine, create_engine, func, select
from sqlalchemy.exc import SQLAlchemyError

from pilot.adapters.database import database_url
from pilot.api.main import create_app
from pilot.config import Settings

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(os.getenv("PILOT_TEST_POSTGRES") != "1", reason="PostgreSQL opt-in"),
]

URL = "/v1/opportunities"
BODY = {
    "account_id": "ACME",
    "title": "园区门禁·独立测试",
    "budget_incl_tax": "360000.00",
    "currency": "CNY",
}


def uid() -> str:
    return uuid4().hex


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
    outsider: str = field(default_factory=uid)

    def headers(self, actor: str, *, expired: bool = False) -> dict[str, str]:
        import jwt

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

    def create(self, key: str, actor: str | None = None, **changes: str) -> Response:
        headers = self.headers(actor or self.owner)
        headers["Idempotency-Key"] = key
        return self.client.post(URL, headers=headers, json=BODY | changes)

    def counts(self) -> tuple[int, ...]:
        from pilot.adapters import tables as t

        with self.db.connect() as conn:
            return tuple(
                conn.execute(
                    select(func.count()).select_from(table).where(table.c.tenant_id == self.tenant)
                ).scalar_one()
                for table in (t.opportunities, t.idempotency_records, t.audit_events)
            )


@pytest.fixture
def case() -> Iterator[Scenario]:
    """Each test owns two fresh tenants. Only clean up after the initial commit succeeded."""
    from pilot.adapters import tables as t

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
                c.owner: "sales",
                c.colleague: "sales",
                c.technician: "technical",
                c.accountant: "finance",
                c.outsider: "sales",
            }
            with db.begin() as conn:
                conn.execute(t.tenants.insert(), [{"id": i, "name": i} for i in tenants])
                conn.execute(t.users.insert(), [{"id": i} for i in roles])
                conn.execute(
                    t.memberships.insert(),
                    [
                        {
                            "tenant_id": c.other if u == c.outsider else c.tenant,
                            "user_id": u,
                            "role": role,
                            "active": True,
                        }
                        for u, role in roles.items()
                    ],
                )
                conn.execute(t.accounts.insert().values(tenant_id=c.tenant, id="ACME", name="ACME"))
            try:
                yield c
            finally:
                with db.begin() as conn:
                    for table in (
                        t.audit_events,
                        t.idempotency_records,
                        t.review_tasks,
                        t.opportunities,
                        t.accounts,
                        t.memberships,
                    ):
                        conn.execute(table.delete().where(table.c.tenant_id.in_(tenants)))
                    conn.execute(t.users.delete().where(t.users.c.id.in_(list(roles))))
                    conn.execute(t.tenants.delete().where(t.tenants.c.id.in_(tenants)))
    finally:
        db.dispose()


def assert_error(response: Response, status: int) -> None:
    assert response.status_code == status
    body = response.json()
    assert {"code", "message", "trace_id", "retryable", "field_errors"} <= body.keys()
    assert body["trace_id"] and body["trace_id"] == response.headers["X-Trace-ID"]
    assert BODY["title"] not in response.text
    assert "Bearer " not in response.text


def test_authenticated_read_and_c07_tenant_isolation(case: Scenario) -> None:
    result = case.create(uid())
    assert result.status_code == 201
    record = result.json()
    assert record["owner_id"] == case.owner and record["title"] == BODY["title"]
    path = f"{URL}/{record['id']}"
    assert case.client.get(path, headers=case.headers(case.owner)).json()["id"] == record["id"]
    listing = case.client.get(URL, headers=case.headers(case.owner)).json()
    assert [item["id"] for item in listing["items"]] == [record["id"]]
    assert_error(case.client.get(path), 401)
    assert_error(case.client.get(path, headers=case.headers(case.owner, expired=True)), 401)
    for actor in (case.colleague, case.technician, case.outsider):
        assert_error(case.client.get(path, headers=case.headers(actor)), 404)
        hidden = case.client.get(URL, headers=case.headers(actor))
        assert hidden.status_code == 200 and hidden.json()["items"] == []
    assert_error(case.create(uid(), case.outsider), 404)
    assert_error(case.create(uid(), case.technician), 403)


def test_review_approvers_are_scoped_to_their_own_task(case: Scenario) -> None:
    from pilot.adapters.tables import review_tasks

    resource = case.create(uid()).json()["id"]
    tasks = {case.technician: uid(), case.accountant: uid()}
    with case.db.begin() as conn:
        for actor, task_id in tasks.items():
            conn.execute(
                review_tasks.insert().values(
                    tenant_id=case.tenant,
                    id=task_id,
                    opportunity_id=resource,
                    assignee_id=actor,
                    status="PENDING",
                )
            )
    for actor, task_id in tasks.items():
        headers = case.headers(actor)
        assert case.client.get(f"{URL}/{resource}", headers=headers).status_code == 200
        path = f"/v1/review-tasks/{task_id}"
        assert case.client.get(path, headers=headers).status_code == 200
        for other in (case.owner, case.outsider, *tasks):
            if other != actor:
                assert_error(case.client.get(path, headers=case.headers(other)), 404)

    with case.db.begin() as conn:
        conn.execute(
            review_tasks.update()
            .where(
                review_tasks.c.tenant_id == case.tenant,
                review_tasks.c.id == tasks[case.technician],
            )
            .values(status="APPROVED")
        )
    assert_error(case.client.get(f"{URL}/{resource}", headers=case.headers(case.technician)), 404)
    closed = f"/v1/review-tasks/{tasks[case.technician]}"
    assert_error(case.client.get(closed, headers=case.headers(case.technician)), 404)
    assert (
        case.client.get(f"{URL}/{resource}", headers=case.headers(case.accountant)).status_code
        == 200
    )


def test_invalid_input_never_echoes_the_original_text(case: Scenario) -> None:
    missing_key = case.client.post(URL, headers=case.headers(case.owner), json=BODY)
    assert_error(missing_key, 422)
    private_value = "invalid-budget-with-sensitive-details"
    response = case.create(uid(), budget_incl_tax=private_value)
    assert_error(response, 422)
    assert private_value not in response.text
    assert case.counts() == (0, 0, 0)


def test_idempotent_replay_conflict_and_audit(case: Scenario) -> None:
    from pilot.adapters.tables import audit_events

    key = uid()
    first = case.create(key)
    replay = case.create(key)
    assert first.status_code == replay.status_code == 201
    assert first.json() == replay.json()
    conflict = case.create(key, title="变更后的标题")
    assert_error(conflict, 409)
    assert case.counts() == (1, 1, 1)
    with case.db.connect() as conn:
        row = conn.execute(
            select(audit_events).where(audit_events.c.tenant_id == case.tenant)
        ).one()
        assert row.actor_id == case.owner
        assert row.resource_id == first.json()["id"]
        assert row.trace_id == first.headers["X-Trace-ID"]
    independent = case.create(key, case.colleague)
    assert independent.status_code == 201
    assert independent.json()["owner_id"] == case.colleague
    assert independent.json()["id"] != first.json()["id"]
    assert case.counts() == (2, 2, 2)


def test_disabled_member_cannot_replay_a_stored_response(case: Scenario) -> None:
    from pilot.adapters.tables import memberships

    key = uid()
    first = case.create(key)
    assert first.status_code == 201
    with case.db.begin() as conn:
        conn.execute(
            memberships.update()
            .where(memberships.c.tenant_id == case.tenant, memberships.c.user_id == case.owner)
            .values(active=False)
        )
    assert_error(case.create(key), 403)
    assert case.counts() == (1, 1, 1)


def test_concurrent_create_commits_one_opportunity_and_one_audit(case: Scenario) -> None:
    key = uid()
    barrier = Barrier(2, timeout=10)

    def request() -> Response:
        barrier.wait()
        return case.create(key)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(request) for _ in range(2)]
        a, b = (future.result(timeout=20) for future in futures)
    assert a.status_code == b.status_code == 201
    assert a.json() == b.json()
    assert case.counts() == (1, 1, 1)


def test_audit_failure_rolls_back_resource_and_key(case: Scenario) -> None:
    key = uid()
    with patch(
        "pilot.application.opportunities.record_audit",
        side_effect=SQLAlchemyError("private-audit-detail"),
    ):
        response = case.create(key)
    assert_error(response, 503)
    assert "private-audit-detail" not in response.text
    assert case.counts() == (0, 0, 0)
    assert case.create(key).status_code == 201
    assert case.counts() == (1, 1, 1)


def test_role_change_removes_owner_visibility(case: Scenario) -> None:
    from pilot.adapters.tables import memberships

    key = uid()
    response = case.create(key)
    resource = response.json()["id"]
    with case.db.begin() as conn:
        conn.execute(
            memberships.update()
            .where(memberships.c.tenant_id == case.tenant, memberships.c.user_id == case.owner)
            .values(role="product_manager")
        )
    assert_error(case.client.get(f"{URL}/{resource}", headers=case.headers(case.owner)), 404)
    assert_error(case.create(key), 403)


def test_unexpected_error_is_safe_and_traceable(case: Scenario) -> None:
    with patch(
        "pilot.application.opportunities.record_audit",
        side_effect=RuntimeError("private-stage-detail"),
    ):
        response = case.create(uid())
    assert_error(response, 500)
    assert "private-stage-detail" not in response.text
    assert case.counts() == (0, 0, 0)

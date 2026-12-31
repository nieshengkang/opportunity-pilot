"""Exercise seed replays and composite foreign keys inside an uncommitted transaction."""

import json
import os
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from pilot.adapters import tables
from pilot.adapters.database import database_url
from pilot.adapters.seed import seed_fixture
from pilot.config import Settings

PARK = Path(__file__).resolve().parents[2] / "fixtures" / "park.json"


@pytest.fixture
def connection() -> Iterator[sa.Connection]:
    if os.getenv("PILOT_TEST_POSTGRES") != "1":
        pytest.skip("PILOT_TEST_POSTGRES=1 required")
    url = database_url(Settings())
    assert url is not None
    engine = sa.create_engine(url, hide_parameters=True)
    try:
        with engine.connect() as conn:
            transaction = conn.begin()
            try:
                yield conn
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def _isolated_park(tmp_path: Path, prefix: str) -> Path:
    fixture = json.loads(PARK.read_text(encoding="utf-8"))
    for actor in fixture["actors"]:
        actor["tenant_id"] = prefix + actor["tenant_id"]
        actor["id"] = prefix + actor["id"]
    for key in ("tenant_id", "owner_id"):
        fixture["opportunity"][key] = prefix + fixture["opportunity"][key]
    path = tmp_path / "park.json"
    path.write_text(json.dumps(fixture), encoding="utf-8")
    return path


@pytest.mark.postgres
def test_seed_replay_preserves_edits(connection: sa.Connection, tmp_path: Path) -> None:
    prefix = uuid4().hex
    path = _isolated_park(tmp_path, prefix)
    assert seed_fixture(connection, path) == 16
    tenant = prefix + "t_demo"
    leads = tables.opportunities
    where = (leads.c.tenant_id == tenant) & (leads.c.id == "OP-001")
    lead = connection.execute(sa.select(leads).where(where)).mappings().one()
    assert lead["owner_id"] == prefix + "sales_1"
    assert lead["budget_incl_tax"] == Decimal("360000.00")
    assert lead["account_id"] == "ACME"
    assert lead["row_version"] == 1
    assert lead["status"] == "NEW"
    connection.execute(leads.update().where(where).values(title="已编辑", row_version=2))
    members = tables.memberships
    owner = (members.c.tenant_id == tenant) & (members.c.user_id == lead["owner_id"])
    connection.execute(members.update().where(owner).values(active=False))
    assert seed_fixture(connection, path) == 0
    assert connection.execute(sa.select(leads.c.title, leads.c.row_version).where(where)).one() == (
        "已编辑",
        2,
    )
    assert connection.scalar(sa.select(members.c.active).where(owner)) is False
    tasks = tables.review_tasks
    assert (
        connection.scalar(
            sa.select(sa.func.count()).select_from(tasks).where(tasks.c.tenant_id == tenant)
        )
        == 0
    )


@pytest.mark.postgres
def test_cross_tenant_references_are_rejected(connection: sa.Connection, tmp_path: Path) -> None:
    prefix = uuid4().hex
    path = _isolated_park(tmp_path, prefix)
    seed_fixture(connection, path)
    tenant = prefix + "t_demo"
    foreign_user = prefix + "sales_2"
    leads = tables.opportunities
    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.execute(
            leads.update().where(leads.c.tenant_id == tenant).values(owner_id=foreign_user)
        )
    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.execute(
            tables.review_tasks.insert().values(
                tenant_id=tenant,
                id="review-1",
                opportunity_id="OP-001",
                assignee_id=foreign_user,
            )
        )
    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.execute(
            tables.audit_events.insert().values(
                tenant_id=tenant,
                actor_id=foreign_user,
                action="audit",
                trace_id="trace-01",
                resource_id="OP-001",
            )
        )

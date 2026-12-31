"""Import only the synthetic identities, customer and opportunity from a local fixture."""

import argparse
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal

import sqlalchemy as sa
from pydantic import BaseModel, Field
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from pilot.adapters import tables
from pilot.adapters.database import database_url
from pilot.config import Settings

Identifier = Annotated[str, Field(min_length=1, max_length=128)]


class Actor(BaseModel):
    tenant_id: Identifier
    id: Identifier
    role: Literal["sales", "technical", "finance", "product_manager", "knowledge_admin"]


class Opportunity(BaseModel):
    tenant_id: Identifier
    opportunity_id: Identifier
    customer_id: Identifier
    owner_id: Identifier
    title: str = Field(min_length=1)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    budget_incl_tax: Decimal = Field(ge=0, decimal_places=2, max_digits=18)


class Fixture(BaseModel):
    schema_version: Literal["1.0"]
    actors: list[Actor] = Field(min_length=1)
    opportunity: Opportunity


def _insert(conn: sa.Connection, table: sa.Table, rows: list[dict[str, object]]) -> int:
    statement = insert(table).values(rows).on_conflict_do_nothing().returning(sa.literal(1))
    return len(conn.execute(statement).all())


def seed_fixture(conn: sa.Connection, path: Path) -> int:
    """Add missing rows without replacing existing data. The caller owns the transaction."""
    data = Fixture.model_validate_json(path.read_bytes())
    lead = data.opportunity
    roles = {(a.tenant_id, a.id): a.role for a in data.actors}
    if len(roles) != len(data.actors):
        raise ValueError("duplicate membership in fixture")
    if roles.get((lead.tenant_id, lead.owner_id)) != "sales":
        raise ValueError("opportunity owner must be a sales member in that tenant")

    tenant_ids = sorted({a.tenant_id for a in data.actors})
    user_ids = sorted({a.id for a in data.actors})
    count = _insert(conn, tables.tenants, [{"id": t, "name": t} for t in tenant_ids])
    count += _insert(conn, tables.users, [{"id": uid} for uid in user_ids])
    count += _insert(
        conn,
        tables.memberships,
        [
            {"tenant_id": tenant, "user_id": user, "role": role}
            for (tenant, user), role in sorted(roles.items())
        ],
    )
    count += _insert(
        conn,
        tables.accounts,
        [{"tenant_id": lead.tenant_id, "id": lead.customer_id, "name": lead.customer_id}],
    )
    count += _insert(
        conn,
        tables.opportunities,
        [
            {
                "tenant_id": lead.tenant_id,
                "id": lead.opportunity_id,
                "account_id": lead.customer_id,
                "owner_id": lead.owner_id,
                "title": lead.title,
                "currency": lead.currency,
                "budget_incl_tax": lead.budget_incl_tax,
            }
        ],
    )
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, required=True)
    import_local(parser.parse_args().fixture)


def import_local(path: Path) -> None:
    settings = Settings()
    if settings.db_host not in {"127.0.0.1", "::1", "localhost"}:
        raise SystemExit("合成数据仅支持本机开发库。")
    url = database_url(settings)
    if url is None:
        raise SystemExit("请先配置本机数据库。")
    engine = sa.create_engine(url, hide_parameters=True)
    try:
        with engine.begin() as conn:
            count = seed_fixture(conn, path)
    except (OSError, ValueError, SQLAlchemyError):
        raise SystemExit("导入失败，请检查样例格式、数据库和迁移版本。") from None
    finally:
        engine.dispose()
    print(f"新增 {count} 行，已有记录保持不变。")


if __name__ == "__main__":
    main()

"""Import only the synthetic identities, customer, opportunity and P2 catalog/price book."""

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
Stage = Literal["p1", "p2"]

PRODUCTS = (
    ("READER", "门禁读头", "个", None),
    ("CTRL", "控制器", "台", 20),
    ("PLATFORM", "统一管理平台", "套", None),
    ("INSTALL", "安装调试", "项", None),
)
PRICE_BOOK_ID = "PL-01"
PRICE_ITEMS = (
    ("READER", Decimal("800.00")),
    ("CTRL", Decimal("4600.00")),
    ("PLATFORM", Decimal("68000.00")),
    ("INSTALL", Decimal("24800.00")),
)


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


def seed_p2_fixture(conn: sa.Connection, path: Path, settings: Settings) -> int:
    """Add the fixed catalog and frozen PL-01 price rows for the fixture's lead tenant."""
    data = Fixture.model_validate_json(path.read_bytes())
    tenant_id = data.opportunity.tenant_id
    count = _insert(
        conn,
        tables.products,
        [
            {
                "tenant_id": tenant_id,
                "sku": sku,
                "name": name,
                "unit": unit,
                "capacity_per_controller": capacity,
            }
            for sku, name, unit, capacity in PRODUCTS
        ],
    )
    count += _insert(
        conn,
        tables.price_books,
        [
            {
                "tenant_id": tenant_id,
                "id": PRICE_BOOK_ID,
                "currency": "CNY",
                "tax_rate": Decimal("0.130000"),
                "rounding": "ROUND_HALF_UP",
                "quantum": Decimal("0.010000"),
                "effective_from": settings.demo_price_effective_from,
                "effective_to": settings.demo_price_effective_to,
            }
        ],
    )
    count += _insert(
        conn,
        tables.price_items,
        [
            {
                "tenant_id": tenant_id,
                "price_book_id": PRICE_BOOK_ID,
                "sku": sku,
                "unit_price_excl_tax": price,
            }
            for sku, price in PRICE_ITEMS
        ],
    )
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, required=True)
    parser.add_argument("--stage", choices=["p1", "p2"], default="p1")
    args = parser.parse_args()
    import_local(args.fixture, stage=args.stage)


def import_local(path: Path, stage: Stage = "p1") -> None:
    settings = Settings()
    if settings.db_host not in {"127.0.0.1", "::1", "localhost"}:
        raise SystemExit("合成数据仅支持本机开发库。")
    url = database_url(settings)
    if url is None:
        raise SystemExit("请先配置本机数据库。")
    engine = sa.create_engine(url, hide_parameters=True)
    try:
        with engine.begin() as conn:
            if stage == "p2":
                count = seed_p2_fixture(conn, path, settings)
            else:
                count = seed_fixture(conn, path)
    except (OSError, ValueError, SQLAlchemyError):
        raise SystemExit("导入失败，请检查样例格式、数据库和迁移版本。") from None
    finally:
        engine.dispose()
    print(f"新增 {count} 行，已有记录保持不变。")


if __name__ == "__main__":
    main()

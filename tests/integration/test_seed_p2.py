"""Exercise the two-stage P1/P2 seed, edit preservation and cross-tenant keys on PostgreSQL."""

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
from pilot.adapters.seed import seed_fixture, seed_p2_fixture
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


def _isolated_park(tmp_path: Path, prefix: str, name: str = "park.json") -> Path:
    fixture = json.loads(PARK.read_text(encoding="utf-8"))
    for actor in fixture["actors"]:
        actor["tenant_id"] = prefix + actor["tenant_id"]
        actor["id"] = prefix + actor["id"]
    for key in ("tenant_id", "owner_id"):
        fixture["opportunity"][key] = prefix + fixture["opportunity"][key]
    path = tmp_path / name
    path.write_text(json.dumps(fixture), encoding="utf-8")
    return path


@pytest.mark.postgres
def test_two_stage_seed_counts_and_exact_rows(connection: sa.Connection, tmp_path: Path) -> None:
    prefix = uuid4().hex
    path = _isolated_park(tmp_path, prefix)
    tenant = prefix + "t_demo"
    settings = Settings()

    # Default stage p1 stays at 16 rows and is replay-safe.
    assert seed_fixture(connection, path) == 16
    assert seed_fixture(connection, path) == 0

    # P2 stage adds exactly 4 products + 1 price book + 4 price items.
    assert seed_p2_fixture(connection, path, settings) == 9
    assert seed_p2_fixture(connection, path, settings) == 0
    assert seed_fixture(connection, path) == 0

    products = {
        row["sku"]: (
            row["name"],
            row["unit"],
            row["capacity_per_controller"],
            row["active"],
        )
        for row in connection.execute(
            sa.select(tables.products).where(tables.products.c.tenant_id == tenant)
        ).mappings()
    }
    assert products == {
        "READER": ("门禁读头", "个", None, True),
        "CTRL": ("控制器", "台", 20, True),
        "PLATFORM": ("统一管理平台", "套", None, True),
        "INSTALL": ("安装调试", "项", None, True),
    }

    books = (
        connection.execute(
            sa.select(tables.price_books).where(tables.price_books.c.tenant_id == tenant)
        )
        .mappings()
        .all()
    )
    assert len(books) == 1
    book = books[0]
    assert book["id"] == "PL-01"
    assert book["currency"] == "CNY"
    assert book["tax_rate"] == Decimal("0.130000")
    assert book["rounding"] == "ROUND_HALF_UP"
    assert book["quantum"] == Decimal("0.010000")
    assert book["effective_from"] == settings.demo_price_effective_from
    assert book["effective_to"] == settings.demo_price_effective_to

    items = {
        row["sku"]: (row["price_book_id"], row["unit_price_excl_tax"])
        for row in connection.execute(
            sa.select(tables.price_items).where(tables.price_items.c.tenant_id == tenant)
        ).mappings()
    }
    assert items == {
        "READER": ("PL-01", Decimal("800.00")),
        "CTRL": ("PL-01", Decimal("4600.00")),
        "PLATFORM": ("PL-01", Decimal("68000.00")),
        "INSTALL": ("PL-01", Decimal("24800.00")),
    }


@pytest.mark.postgres
def test_p2_seed_replay_preserves_edits(connection: sa.Connection, tmp_path: Path) -> None:
    prefix = uuid4().hex
    path = _isolated_park(tmp_path, prefix)
    tenant = prefix + "t_demo"
    settings = Settings()
    assert seed_fixture(connection, path) == 16
    assert seed_p2_fixture(connection, path, settings) == 9

    products = tables.products
    product_where = (products.c.tenant_id == tenant) & (products.c.sku == "CTRL")
    connection.execute(
        products.update()
        .where(product_where)
        .values(name="已编辑控制器", capacity_per_controller=25)
    )
    prices = tables.price_items
    item_where = (prices.c.tenant_id == tenant) & (prices.c.sku == "READER")
    connection.execute(
        prices.update().where(item_where).values(unit_price_excl_tax=Decimal("900.00"))
    )
    books = tables.price_books
    book_where = (books.c.tenant_id == tenant) & (books.c.id == "PL-01")
    connection.execute(books.update().where(book_where).values(tax_rate=Decimal("0.060000")))

    assert seed_p2_fixture(connection, path, settings) == 0
    assert connection.execute(
        sa.select(products.c.name, products.c.capacity_per_controller).where(product_where)
    ).one() == ("已编辑控制器", 25)
    assert connection.scalar(sa.select(prices.c.unit_price_excl_tax).where(item_where)) == Decimal(
        "900.00"
    )
    assert connection.scalar(sa.select(books.c.tax_rate).where(book_where)) == Decimal("0.060000")


@pytest.mark.postgres
def test_cross_tenant_price_references_are_rejected(
    connection: sa.Connection, tmp_path: Path
) -> None:
    prefix_a = uuid4().hex
    prefix_b = uuid4().hex
    path_a = _isolated_park(tmp_path, prefix_a, "park-a.json")
    path_b = _isolated_park(tmp_path, prefix_b, "park-b.json")
    tenant_a = prefix_a + "t_demo"
    tenant_b = prefix_b + "t_demo"
    settings = Settings()
    for path in (path_a, path_b):
        assert seed_fixture(connection, path) == 16
        assert seed_p2_fixture(connection, path, settings) == 9

    # A price book id that only exists in tenant B.
    connection.execute(
        tables.price_books.insert().values(
            tenant_id=tenant_b,
            id="PL-B",
            currency="CNY",
            tax_rate=Decimal("0.130000"),
            rounding="ROUND_HALF_UP",
            quantum=Decimal("0.010000"),
            effective_from=settings.demo_price_effective_from,
            effective_to=settings.demo_price_effective_to,
        )
    )
    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.execute(
            tables.price_items.insert().values(
                tenant_id=tenant_a,
                price_book_id="PL-B",
                sku="READER",
                unit_price_excl_tax=Decimal("1.00"),
            )
        )

    # A SKU that only exists in tenant B.
    connection.execute(
        tables.products.insert().values(tenant_id=tenant_b, sku="ONLY-B", name="仅B", unit="个")
    )
    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.execute(
            tables.price_items.insert().values(
                tenant_id=tenant_a,
                price_book_id="PL-01",
                sku="ONLY-B",
                unit_price_excl_tax=Decimal("1.00"),
            )
        )

    # The same references inside one tenant are accepted.
    connection.execute(
        tables.price_books.insert().values(
            tenant_id=tenant_a,
            id="PL-02",
            currency="CNY",
            tax_rate=Decimal("0.130000"),
            rounding="ROUND_HALF_UP",
            quantum=Decimal("0.010000"),
            effective_from=settings.demo_price_effective_from,
            effective_to=settings.demo_price_effective_to,
        )
    )
    connection.execute(
        tables.price_items.insert().values(
            tenant_id=tenant_a,
            price_book_id="PL-02",
            sku="READER",
            unit_price_excl_tax=Decimal("1.00"),
        )
    )
    assert (
        connection.scalar(
            sa.select(sa.func.count())
            .select_from(tables.price_items)
            .where(tables.price_items.c.tenant_id == tenant_a)
            .where(tables.price_items.c.price_book_id == "PL-02")
        )
        == 1
    )

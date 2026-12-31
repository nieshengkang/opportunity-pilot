"""Replay the migration and integration suite in a disposable local PostgreSQL database."""

import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql

from pilot.config import Settings

ROOT = Path(__file__).resolve().parents[1]


def verify() -> None:
    cfg = Settings()
    if cfg.db_host not in ("127.0.0.1", "::1", "localhost") or not cfg.db_password:
        raise SystemExit("仅允许在已配置的本机数据库引擎创建临时验证库。")
    name = "pilot_check_" + uuid4().hex
    db = sql.Identifier(name)
    env = dict(os.environ, PILOT_DB_NAME=name, PILOT_TEST_POSTGRES="1", PYTHONUTF8="1")

    def run(*args: str) -> None:
        subprocess.run([sys.executable, "-m", *args], env=env, cwd=ROOT, check=True)

    with psycopg.connect(
        dbname="postgres",
        host=cfg.db_host,
        port=cfg.db_port,
        user=cfg.db_user,
        password=cfg.db_password.get_secret_value(),
        connect_timeout=5,
        autocommit=True,
    ) as admin:
        # Only a successful CREATE of our freshly generated name reaches the cleanup.
        admin.execute(sql.SQL("CREATE DATABASE {}").format(db))
        try:
            run("alembic", "upgrade", "head")
            run("alembic", "downgrade", "0001_enable_vector")
            run("alembic", "upgrade", "head")
            run("alembic", "upgrade", "head")
            run("alembic", "check")
            for _ in range(2):
                run("pilot.adapters.seed", "--fixture", "fixtures/park.json")
            run("pytest", "-q", "-m", "postgres", "--tb=short")
        finally:
            admin.execute(sql.SQL("DROP DATABASE {}").format(db))
    print("隔离验证完成，临时数据库已清理。")


if __name__ == "__main__":
    verify()

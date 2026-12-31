"""Start the localhost development API and its Compose database from a clean checkout."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    steps = [
        [sys.executable, "-I", "-B", "-X", "utf8", "scripts/init_local.py"],
        ["uv", "sync", "--frozen", "--group", "dev"],
        ["docker", "compose", "up", "-d", "--wait", "--wait-timeout", "90", "db"],
        ["uv", "run", "--frozen", "alembic", "upgrade", "head"],
    ]
    for command in steps:
        subprocess.run(command, cwd=ROOT, check=True)
    print(
        "API: http://127.0.0.1:8000/docs   Stop API: Ctrl+C   Stop DB: docker compose stop db",
        flush=True,
    )
    subprocess.run(
        [
            "uv",
            "run",
            "--frozen",
            "uvicorn",
            "pilot.api.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8000",
        ],
        cwd=ROOT,
        check=True,
    )


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Startup failed: {exc}") from exc

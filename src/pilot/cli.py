"""Local project commands: demo seed and lease-guarded workflow worker."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy import Engine, create_engine

from pilot.adapters.database import database_url
from pilot.adapters.seed import import_local
from pilot.application import jobs
from pilot.application.jobs import ReplayJobNotFoundError, ReplayJobRejectedError
from pilot.config import Settings
from pilot.worker import WorkerRunner


def _require_local_engine(settings: Settings) -> Engine:
    if settings.db_host not in {"127.0.0.1", "::1", "localhost"}:
        raise RuntimeError("worker cli only connects to localhost PostgreSQL")
    url = database_url(settings)
    if url is None:
        raise RuntimeError("database password is not configured")
    return create_engine(url, pool_pre_ping=True, hide_parameters=True)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pilot")
    commands = parser.add_subparsers(dest="command", required=True)

    seed = commands.add_parser("seed", help="导入本机合成样例，保留已有记录")
    seed.add_argument("--fixture", type=Path, required=True)
    seed.add_argument("--stage", choices=["p1", "p2"], default="p1")

    worker = commands.add_parser("worker", help="运行或回放 P3 租约工作流任务")
    worker.add_argument("--once", action="store_true", help="单轮排空当前可执行任务后退出")
    reconcile_group = worker.add_mutually_exclusive_group()
    reconcile_group.add_argument(
        "--reconcile",
        dest="reconcile",
        action="store_true",
        default=True,
        help="执行租约过期对账（默认开启）",
    )
    reconcile_group.add_argument(
        "--no-reconcile",
        dest="reconcile",
        action="store_false",
        help="跳过对账直接领取任务",
    )
    worker.add_argument("--poll-interval", type=float, default=1.0)
    worker.add_argument("--worker-id", type=str, default=None)
    worker.add_argument("--max-jobs", type=int, default=None)

    worker_sub = worker.add_subparsers(dest="worker_command", required=False)
    replay = worker_sub.add_parser("replay-dlq", help="将 DEAD_LETTER 任务重置为 QUEUED")
    replay.add_argument("--tenant", required=True)
    replay.add_argument("--job-id", required=True)
    replay.add_argument("--actor", default=None)
    return parser


def _run_worker(args: argparse.Namespace) -> int:
    settings = Settings()
    try:
        engine = _require_local_engine(settings)
    except RuntimeError as exc:
        print(f"配置错误：{exc}", file=sys.stderr)
        return 1

    try:
        if getattr(args, "worker_command", None) == "replay-dlq":
            with engine.begin() as conn:
                result = jobs.replay_dead_letter_job(
                    conn,
                    tenant_id=str(args.tenant),
                    job_id=str(args.job_id),
                    actor_id=str(args.actor) if args.actor is not None else None,
                )
            print(f"replayed job={result.job.id} status={result.job.status}")
            return 0

        runner = WorkerRunner(engine, settings=settings, worker_id=args.worker_id)
        if args.once:
            stats = runner.run_once(reconcile=bool(args.reconcile), max_jobs=args.max_jobs)
        else:
            stats = runner.run_forever(
                reconcile=bool(args.reconcile),
                poll_interval=float(args.poll_interval),
                max_jobs=args.max_jobs,
            )
        print(
            f"worker done processed={stats.processed} succeeded={stats.succeeded} "
            f"retried={stats.retried} dead_lettered={stats.dead_lettered} "
            f"reconciled={stats.reconciled_dead_letters}"
        )
        return 0
    except ReplayJobNotFoundError:
        print("回放失败：任务不存在。", file=sys.stderr)
        return 2
    except ReplayJobRejectedError as exc:
        print(f"回放拒绝：{exc}", file=sys.stderr)
        return 3
    finally:
        engine.dispose()


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.command == "seed":
        import_local(args.fixture, stage=args.stage)
        return 0
    if args.command == "worker":
        return _run_worker(args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

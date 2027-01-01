"""Local project commands."""

import argparse
from pathlib import Path

from pilot.adapters.seed import import_local


def main() -> None:
    parser = argparse.ArgumentParser(prog="pilot")
    commands = parser.add_subparsers(dest="command", required=True)
    seed = commands.add_parser("seed", help="导入本机合成样例，保留已有记录")
    seed.add_argument("--fixture", type=Path, required=True)
    seed.add_argument("--stage", choices=["p1", "p2"], default="p1")
    args = parser.parse_args()
    if args.command == "seed":
        import_local(args.fixture, stage=args.stage)

"""Create local-only credentials and add missing W1 settings to a W0 environment."""

import re
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def initialize(root: Path) -> None:
    target = root / ".env"
    if target.is_symlink():
        raise SystemExit("请在项目目录中使用独立的 .env 文件。")
    if target.exists():
        content = target.read_text(encoding="utf-8-sig")
        if re.search(r"(?m)^\s*(?:export\s+)?PILOT_JWT_SECRET\s*=", content):
            print("已保留本机 .env。")
            return
        with target.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write("\nPILOT_JWT_SECRET=" + secrets.token_hex(32) + "\n")
        print("已补齐本机签名配置，保留原有设置。")
        return

    config = (root / ".env.example").read_text(encoding="utf-8-sig")
    for key in ("PILOT_DB_PASSWORD", "PILOT_JWT_SECRET"):
        if config.splitlines().count(key + "=") != 1:
            raise SystemExit(f"请核对 .env.example 的 {key} 字段。")
        config = config.replace(key + "=", key + "=" + secrets.token_hex(32))
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(config)
    print("已创建本机 .env，请勿提交。")


if __name__ == "__main__":
    initialize(ROOT)

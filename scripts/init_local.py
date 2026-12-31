"""Generate the local database configuration once. Never print or replace credentials."""

import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    target = ROOT / ".env"
    template = (ROOT / ".env.example").read_text(encoding="utf-8-sig")
    if template.splitlines().count("PILOT_DB_PASSWORD=") != 1:
        raise SystemExit("请核对 .env.example 的数据库密码字段。")
    config = template.replace("PILOT_DB_PASSWORD=", "PILOT_DB_PASSWORD=" + secrets.token_hex(32))
    try:
        with target.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(config)
    except FileExistsError:
        print("已存在 .env，保留原配置。")
        return
    print("已创建本机 .env，凭据只保存在此文件中。")


if __name__ == "__main__":
    main()

"""核对开发计划、任务台账、设计路线，按需检查本地研发全景快照。"""

import argparse
import csv
import json
import re
import sys
from graphlib import CycleError, TopologicalSorter
from pathlib import Path, PureWindowsPath

ROOT = Path(__file__).resolve().parents[1]
PLANNING = ROOT / "planning"
FIELDS = (
    "issue_id title dependencies phase estimate_days acceptance status owner_role "
    "wave feature_id notes source"
)
PHASES = [f"P{i}" for i in range(12)]
BASE_IDS = {f"T{i:02d}" for i in range(1, 61)}
Row = dict[str, str]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def read_table(name: str, key: str, required: str) -> dict[str, Row]:
    rows: dict[str, Row] = {}
    with (PLANNING / name).open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, strict=True)
        header = reader.fieldnames or []
        missing = set(required.split()).difference(header)
        require(not missing, f"{name} 缺少列 {sorted(missing)}")
        require(len(set(header)) == len(header), f"{name} 存在重复列")
        for raw in reader:
            label = f"{name}:{reader.line_num}"
            require(None not in raw and None not in raw.values(), f"{label} 列数错误")
            row = {k: v.strip() for k, v in raw.items()}
            uid = row[key]
            require(bool(uid) and uid not in rows, f"{label} 编号空白或重复 {uid}")
            rows[uid] = row
    require(bool(rows), f"{name} 无数据行")
    return rows


def roadmap() -> dict[str, Row]:
    """从阶段总表和各阶段任务表分别计算日程，避免只核对总工时。"""
    lines = (ROOT / "docs/02-roadmap.md").read_text(encoding="utf-8-sig").splitlines()
    phases: dict[str, tuple[str, str, str]] = {}
    tasks: dict[str, Row] = {}
    headings: list[str] = []
    schedules: dict[str, tuple[str, str]] = {}
    phase = ""
    for n, line in enumerate(lines, 1):
        label = f"02-roadmap.md:{n}"
        if match := re.fullmatch(r"## (P\d+)\s+(.+)", line):
            phase, name = match.groups()
            require(phase in phases and phases[phase][1] == name, f"{label} 阶段标题不符")
            headings.append(phase)
        elif match := re.match(r"\*\*(D\d+–D\d+) · (\d+) 人日\*\*", line):
            require(phase not in schedules, f"{label} 重复日程 {phase}")
            schedules[phase] = (match[1], match[2])
        elif re.match(r"\|\s*[PT]\d+\s*\|", line):
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            require(len(cells) == 5, f"{label} 表格列数有误")
            uid, title, deps, days, acceptance = cells
            if uid.startswith("P"):
                require(uid not in phases, f"{label} 阶段重复 {uid}")
                phases[uid] = (title, deps, days)
            else:
                require(uid not in tasks, f"{label} 任务重复 {uid}")
                require(bool(phase), f"{label} 未指定阶段")
                tasks[uid] = {
                    "title": title,
                    "dependencies": "" if deps == "—" else deps,
                    "estimate_days": days,
                    "phase": phase,
                    "acceptance": acceptance,
                }
    require(list(phases) == headings == PHASES, "阶段总表和标题必须按 P0–P11 排列")
    require(tasks.keys() == BASE_IDS, f"基础任务编号不符 {sorted(BASE_IDS ^ tasks.keys())}")
    elapsed = 0
    for phase, (span, _, days) in phases.items():
        total = sum(int(t["estimate_days"]) for t in tasks.values() if t["phase"] == phase)
        expected = (f"D{elapsed + 1}–D{elapsed + total}", str(total))
        require((span, days) == schedules.get(phase) == expected, f"{phase} 日程应为 {expected}")
        elapsed += total
    require(elapsed == 90, f"基础工期应为 90 人日，实际 {elapsed}")
    return tasks


def check_file(base: Path, value: str, label: str) -> None:
    relative = value.partition("#")[0]
    path = (base / relative).resolve()
    valid = not PureWindowsPath(relative).anchor and path.is_relative_to(base) and path.is_file()
    require(valid, f"{label} 文件缺失或越界 {value}")


def check_catalog(tasks: dict[str, Row]) -> None:
    for uid, original in roadmap().items():
        require(uid in tasks, f"主台账缺少 {uid}")
        for key, value in original.items():
            require(tasks[uid][key] == value, f"{uid} 的 {key} 与开发计划不符，应为 {value!r}")

    graph: dict[str, list[str]] = {}
    for uid, row in tasks.items():
        for field in FIELDS.split():
            if field != "dependencies":
                require(bool(row[field]), f"{uid} 缺少 {field}")
        require(bool(re.fullmatch("[1-9][0-9]*", row["estimate_days"])), f"{uid} 人日须为正整数")
        check_file(ROOT, row["source"], f"{uid} 来源")
        check_file(PLANNING, row["notes"], f"{uid} 任务卡")
        require(row["notes"].split("#")[0].endswith(".md"), f"{uid} 任务卡应为 Markdown")
        deps = [d.strip() for d in row["dependencies"].split(",")] if row["dependencies"] else []
        require(len(deps) == len(set(deps)), f"{uid} 依赖重复")
        for dep in deps:
            require(dep in tasks, f"{uid} 依赖未知任务 {dep!r}")
        graph[uid] = deps
    try:
        TopologicalSorter(graph).prepare()
    except CycleError as exc:
        raise ValueError("循环依赖 " + " → ".join(exc.args[1])) from exc


def check_canvas(tasks: dict[str, Row]) -> None:
    page = (ROOT / "docs/diagram/研发全景.html").read_text(encoding="utf-8-sig")
    payload = page.partition('<script id="data" type="application/json">')[2]
    require(bool(payload), "未找到研发全景数据，请检查驾驶舱模板")
    local = json.loads(payload.partition("</script>")[0])["views"]["local"]["tasks"]
    require(len(local) == len(tasks), f"全景 {len(local)} 项，主台账 {len(tasks)} 项")
    statuses = {t["id"]: t["status"] for t in local}
    for uid, row in tasks.items():
        require(statuses.get(uid) == row["status"].upper(), f"全景缺少 {uid} 或状态过期")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--canvas", action="store_true", help="同时检查已生成的研发全景")
    args = parser.parse_args()
    try:
        tasks = read_table("ISSUE_CATALOG.csv", "issue_id", FIELDS)
        check_catalog(tasks)
        routes = read_table("UI_ROUTES.csv", "id", "id task entry code evidence")
        for uid, row in routes.items():
            require(row["task"] in tasks, f"设计路线 {uid} 未关联有效任务")
            for field in ("entry", "code", "evidence"):
                if row[field]:
                    check_file(ROOT, row[field], f"{uid} {field}")
        if args.canvas:
            check_canvas(tasks)
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as exc:
        print(f"项目校验失败：{exc}", file=sys.stderr)
        return 1
    print(f"校验通过：12 阶段 / 90 人日 / 台账 {len(tasks)} 项 / 设计路线 {len(routes)} 项")
    if args.canvas:
        print("研发全景本地任务编号和状态一致")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

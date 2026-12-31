"""Optional desktop projections derived only from Starter's existing local observations."""
import csv
import hashlib
import io
import json
import os
import re
from collections import Counter
from datetime import datetime
from functools import lru_cache

import data
import vcs


def _clock(timestamp):
    if timestamp is None or timestamp == "":
        return ""
    try:
        return datetime.fromtimestamp(float(timestamp), vcs.ZONE).strftime("%Y-%m-%d %H:%M:%S")
    except (OverflowError, ValueError, OSError):
        return ""


@lru_cache(maxsize=64)
def _detached_time(root, sha):
    try:
        return vcs.git(root, "show", "-s", "--format=%ct", sha).strip()
    except RuntimeError:
        return ""


def branches(root, base):
    """Count shared dirty paths, not merge conflicts. Keep all raw paths out of the bundle."""
    rows = vcs.branches(root, base, details=True)
    hints, normalized, shared = [], [], Counter()
    for row in rows:
        paths = row.pop("_paths")
        modified, commit = row.pop("_mtime", None), row.pop("_commit")
        if not commit and row["head"] and row["branch"] == "HEAD":
            commit = _detached_time(root, row["head"])
        seen = {os.path.normcase(p) for p in paths} if row["dirty"] is not None else set()
        shared.update(seen)
        normalized.append(seen)
        hints.append([p for p in paths if data.allowed(p)] if seen else [])
        row.update(changedAt=_clock(modified) if seen else "", commitTime=_clock(commit))
    for row, paths in zip(rows, normalized):
        row["conflicts"] = sum(shared[p] > 1 for p in paths) if row["dirty"] is not None else None
    return rows, hints


def _rows(body):
    # Independent of data.rows/tasks. Reuse the same bounded text snapshot and masking policy.
    reader = csv.reader(io.StringIO(body, newline=""), strict=True)
    fields = next(reader, [])
    for values in reader:
        if values:
            yield dict(zip(fields, map(data.clean, values), strict=True))


TASK = {"id": "issue_id", "title": "title", "status": "status", "owner": "owner_role",
        "wave": "wave", "deps": "dependencies", "feature": "feature_id",
        "source": "source", "evidence": "pr_or_evidence"}


def _catalog(body, candidate=False):
    for row in _rows(body):
        task = {k: row.get(field, "") for k, field in TASK.items()}
        task["status"] = "CANDIDATE" if candidate else task["status"].upper()
        yield task


def _hash(body):
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def _fingerprint(value):
    return _hash(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")))


def audit(files, texts, view):
    """Cross-check complete keyed rows, not just totals. Never read files a second time."""
    checks, expected, actual = {}, {}, {}

    def compare(key, label, source, shown):
        expected[key], actual[key] = source, shown
        checks[key] = dict(label=label, ok=source == shown, source=len(source), view=len(shown))

    def populated(rows, field):
        return [(row["id"], row[field]) for row in rows if row[field]]

    formal = list(_catalog(texts[data.CATALOG])) if data.CATALOG in texts else []
    registered = {row["id"] for row in formal}
    if data.CATALOG in texts or view["tasks"]:
        shown = [{k: row[k] for k in TASK} for row in view["tasks"]]
        compare("tasks", "正式任务", formal, shown)
        for field, label in (("status", "任务状态"), ("owner", "负责人"), ("deps", "依赖"),
                             ("wave", "波次"), ("feature", "功能编号"), ("evidence", "验收引用")):
            compare(field, label, populated(formal, field), populated(shown, field))

    drafts = [p for p in texts if p.startswith("planning/progress/") and p.endswith("/ISSUE_CATALOG.csv")]
    candidates = {}
    for path in drafts:
        for row in _catalog(texts[path], candidate=True):
            if row["id"] not in registered:
                candidates.setdefault(row["id"], row)
    if drafts or data.CATALOG in texts or view["candidates"]:
        compare("candidates", "候选任务", list(candidates.values()),
                [{k: row[k] for k in TASK} for row in view["candidates"]])

    if data.ROUTES in texts or view["ui"]:
        routes = [{k: row[k] for k in data.UI} for row in _rows(texts.get(data.ROUTES, ""))]
        compare("ui", "UI 路线", routes, view["ui"])

    paths = [p for p in files if p.startswith("planning/progress/") and data.wanted(p)
             and not p.endswith(("/ISSUE_CATALOG.csv", "/README.md"))]
    hashes = {p: _hash(texts[p].replace("\r\n", "\n").replace("\r", "\n")) if p in texts else ""
              for p in paths}
    for row in view["evidence"]:
        row["sha256"] = hashes.get(row["path"], "")
    if paths or view["evidence"]:
        compare("proofs", "证据索引", list(hashes.items()),
                [(row["path"], row["sha256"]) for row in view["evidence"]])

    fingerprint = ""
    if checks:
        source, fingerprint = _fingerprint(expected), _fingerprint(actual)
        checks["fingerprint"] = dict(label="数据指纹", ok=source == fingerprint,
                                     source=source[:12], view=fingerprint[:12])
    passed = sum(check["ok"] for check in checks.values())
    return dict(checks=checks, passed=passed, total=len(checks), fingerprint=fingerprint,
                ok=passed == len(checks) if checks else None)


def _task_hints(bundle, hints):
    # Longest ID wins on ambiguous prefixes. Match only explicit, catalogued IDs.
    ids = {t["id"] for v in bundle["views"].values() if v
           for t in v["tasks"] + v["candidates"] if t["id"] and t["id"] != "（敏感内容已隐藏）"}
    keys = {}
    for key in sorted(ids):
        keys.setdefault(key.casefold(), []).append(key)
    match = None
    if keys:
        patterns = sorted(keys, key=len, reverse=True)
        match = re.compile(r"(?<![a-z0-9])(?:" + "|".join(map(re.escape, patterns)) + r")(?![a-z0-9])")
    for branch, paths in zip(bundle["branches"], hints, strict=True):
        text = "\n".join([branch["branch"], *paths]).casefold()
        found = match.findall(text) if match else []
        branch["tasks"] = sorted({keys[token][0] for token in found if len(keys[token]) == 1})


def enrich(bundle, cfg, audits, hints, fetch, github):
    # Keep the public LAN projection and the full, private project config separate.
    platforms = [data.clean(p) for p in cfg.get("platforms", []) if isinstance(p, str)]
    design = {}
    for platform in platforms:
        flow = cfg.get("design", {}).get(platform)
        if isinstance(flow, dict):
            design[platform] = dict(skill=data.clean(flow.get("skill")),
                                    steps=[data.clean(v) for v in flow.get("steps", [])])
    passed = sum(v["passed"] for v in audits.values() if v)
    total = sum(v["total"] for v in audits.values() if v)
    audit = dict(views=audits, passed=passed, total=total, ok=passed == total if total else None)
    bundle.update(platforms=platforms, design=design, audit=audit,
                  localIntervalSeconds=cfg["canvas"]["localIntervalSeconds"],
                  remoteIntervalSeconds=cfg["canvas"]["remoteIntervalSeconds"],
                  fetchRemote=fetch, githubMetadata=github)
    _task_hints(bundle, hints)

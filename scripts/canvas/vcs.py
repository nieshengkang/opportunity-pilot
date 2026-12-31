"""Local Git observations and explicitly requested, isolated origin snapshots."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlencode, urlsplit

ZONE = timezone(timedelta(hours=8))
CATALOG = "planning/ISSUE_CATALOG.csv"
EXCLUDED = re.compile(
    r"^docs/diagram/|(?:^|/)(?:\.env[^/]*|\.ssh|\.aws|\.venv|node_modules|dist|out|build|"
    r"coverage|target|tmp|temp|__pycache__|\.pytest_cache|_private|[^/]*(?:secrets?|password|"
    r"credentials?|private[_-]?key|id_rsa|id_ed25519)[^/]*|[^/]*\.(?:pem|key|p12|pfx|jks|"
    r"kdbx|keystore|sqlite|db|log|pyc))(?:/|$)", re.I)
SENSITIVE = re.compile(
    r"(?:password|secret|token|api[_-]?key|authorization|密码|密钥|令牌)\s*[:=：]|://[^/\s]+@"
    r"|gh[pousr]_|github_pat_|sk-[a-z0-9_-]{18}|AKIA[A-Z0-9]{16}|BEGIN .*PRIVATE KEY", re.I)
CODE = set(".py .go .rs .ts .tsx .js .jsx .cjs .mjs .css .scss .html .vue .sql .ps1 .sh .bat "
           ".cmd .java .kt .swift .c .h .cpp .hpp .cs .rb .dart .php .scala .svelte".split())
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _label(text):
    return "（内容已隐藏）" if SENSITIVE.search(text) else text


def _run(root, *args, data=b""):
    # A caller may have been launched from an unrelated worktree or a Git hook.
    env = {k: v for k, v in os.environ.items() if k not in (
        "GIT_DIR", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE", "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "GIT_PREFIX", "GIT_QUARANTINE_PATH")}
    env.update(GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never",
               GIT_ALLOW_PROTOCOL="file:https:ssh", GIT_SSH_COMMAND="ssh -o BatchMode=yes")
    try:
        return subprocess.run(
            ["git", "--no-optional-locks", "--no-replace-objects", "-c", "core.fsmonitor=false",
             "-c", "core.hooksPath=" + os.devnull, "-c", "color.ui=false", *args],
            cwd=root, env=env, check=True, timeout=90 if args[0] == "fetch" else 35,
            input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=FLAGS,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        raise RuntimeError(f"Git {args[0]} 未成功") from None


def git(root: Path, *args: str) -> str:
    return _run(root, *args).decode("utf-8", errors="replace")


def _changes(path, details=None):
    diff = git(path, "status", "--porcelain=v1", "--no-renames", "-z",
               "--untracked-files=all", "--ignore-submodules=all")
    count, stamp = 0, hashlib.sha256()
    for row in diff.split("\0"):
        if not row or EXCLUDED.search(row[3:]):
            continue
        count += 1
        stamp.update(row.encode())
        if details is not None:
            details["_paths"].append(row[3:])
        try:
            stat = (path / row[3:]).lstat()
        except FileNotFoundError:
            continue
        stamp.update(f"{stat.st_size}:{stat.st_mtime_ns}".encode())
        if details is not None:
            details["_mtime"] = max(details.get("_mtime", stat.st_mtime), stat.st_mtime)
    return count, stamp.hexdigest()[:20]


@lru_cache(maxsize=2048)
def _ahead(root, base_sha, sha):
    return int(git(root, "rev-list", "--count", base_sha + ".." + sha))


def _rev(root, ref):
    try:
        return git(root, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}").strip()
    except RuntimeError:
        return ""


def branches(root: Path, base: str, *, details=False) -> list[dict]:
    """Inspect all refs, including undisturbed new branches and detached checkouts.

    merged applies to the commit only. A new branch at the base has no unique
    commits and its contents are reachable, regardless of PR or task status.
    """
    root = root.resolve()
    base_sha = _rev(root, base)
    fmt = "--format=%(refname:lstrip=2)%00%(objectname)"
    if details:
        fmt += "%00%(committerdate:unix)"
    names, dates = {}, {}
    for line in git(root, "for-each-ref", fmt, "refs/heads").split("\n"):
        if not line:
            continue
        branch, sha, *date = line.split("\0")
        names[branch] = sha
        if date:
            dates[sha] = date[0]
    rows = []
    for item in git(root, "worktree", "list", "--porcelain", "-z").split("\0\0"):
        fields = dict(s.split(" ", 1) for s in item.split("\0") if " " in s)
        if not fields.get("HEAD") or "prunable" in fields:
            continue
        path = Path(fields["worktree"])
        branch = fields.get("branch", "").removeprefix("refs/heads/")
        if not path.is_dir():
            continue
        names.pop(branch, None)
        sha = fields["HEAD"] if fields["HEAD"].strip("0") else ""
        rows.append((branch or "HEAD", sha, path))
    rows.extend((branch, sha, None) for branch, sha in names.items())

    def observe(item):
        branch, sha, path = item
        count, stamp, ahead = None, "", None
        # Private inputs for the optional cockpit adapter. Never publish raw worktree paths.
        extra = {"_paths": [], "_commit": dates.get(sha, "")} if details else {}
        if path:
            try:
                count, stamp = _changes(path, extra) if details else _changes(path)
            except (OSError, RuntimeError):
                pass  # Unavailable is distinct from a clean worktree.
        if sha and base_sha:
            ahead = _ahead(root, base_sha, sha)
        return dict(branch=_label(branch), head=sha, checked=bool(path),
                    current=bool(path and path.resolve() == root), dirty=count,
                    ahead=ahead, merged=None if ahead is None else ahead == 0, stamp=stamp, **extra)

    with ThreadPoolExecutor(max_workers=4) as pool:
        return sorted(pool.map(observe, rows), key=lambda r: (not r["current"], not r["checked"], r["branch"]))


def _day(timestamp):
    return datetime.fromtimestamp(int(timestamp), ZONE).date().isoformat()


def _done(raw):
    try:
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
        if not {"issue_id", "title", "status"} <= set(reader.fieldnames or []):
            return None
        seen, count = set(), 0
        for row in reader:
            if None in row or None in row.values():
                return None
            key = row["issue_id"].strip()
            if not key or not row["status"].strip() or key in seen:
                return None
            seen.add(key)
            count += row["status"].strip().upper() == "DONE"
        return count
    except (csv.Error, UnicodeError):
        return None


def _ledger_history(root, sha, days):
    log = git(root, "log", "--first-parent", "--format=%ct %H", sha, "--", CATALOG)
    versions = {}
    for row in log.splitlines():
        ts, commit = row.split()
        day = _day(ts)
        versions.setdefault(day, commit)
        if day < min(days):
            break
    if not versions:
        return
    queries = "".join(f"{commit}:{CATALOG}\n" for commit in versions.values()).encode()
    stream = io.BytesIO(_run(root, "cat-file", "--batch", data=queries))
    counts = {}
    for day in versions:
        header = stream.readline().split()
        counts[day] = None
        if len(header) == 3:
            data = stream.read(int(header[2]))
            stream.read(1)
            if header[1] == b"blob":
                counts[day] = _done(data)
    for day in days:
        # A missing or malformed ledger interrupts the series until the next valid one.
        days[day]["done"] = counts.get(max((date for date in counts if date <= day), default=""))


def history(root: Path, ref: str) -> dict:
    """Beijing calendar days, including merges for activity but not line/file counts."""
    today = datetime.now(ZONE).date()
    dates = [(today - timedelta(days=n)).isoformat() for n in range(29, -1, -1)]
    days = {d: dict(date=d, commits=0, files=0, added=0, deleted=0, done=None) for d in dates}
    result = dict(days=list(days.values()), recent=[], tags=[])
    sha = _rev(root, ref)
    if not sha:
        return result
    result["tags"] = [_label(t) for t in git(root, "tag", "--merged", sha, "--sort=-creatordate").splitlines()]
    since = int(datetime.combine(today - timedelta(days=29), datetime.min.time(), ZONE).timestamp())
    window = [f"--since-as-filter=@{since}", sha, "--"]
    meta = git(root, "log", "--format=%ct%x09%H%x09%s", "-z", *window)
    for row in meta.split("\0"):
        if not row:
            continue
        stamp, head, title = row.split("\t", 2)
        date = _day(stamp)
        if date in days:
            days[date]["commits"] += 1
            result["recent"].append(dict(date=date, head=head, title=_label(title)[:160]))
    diff = git(root, "log", "--no-merges", "--no-renames", "--no-ext-diff", "--no-textconv",
               "--format=%ct", "--numstat", "-z", *window)
    paths = {d: set() for d in dates}
    date = None
    for part in diff.split("\0"):
        if not part:
            continue
        if "\t" not in part:
            date = _day(part)
        elif date in days:
            plus, minus, path = part.split("\t", 2)
            paths[date].add(path)
            if plus.strip() != "-" and Path(path).suffix.lower() in CODE:
                days[date]["added"] += int(plus)
                days[date]["deleted"] += int(minus)
    for date, names in paths.items():
        days[date]["files"] = len(names)
    _ledger_history(root, sha, days)
    return result


def _origin(root):
    url = git(root, "remote", "get-url", "origin").strip()
    if not url or url.startswith("-") or any(c in url for c in "\n\r?#"):
        raise ValueError("请使用不含凭据的 origin")
    if re.fullmatch(r"git@[\w.-]+:[\w./-]+", url):
        return url
    if "://" not in url and (Path(url).is_absolute() or (root / url).is_dir()):
        return str((root / url).resolve())
    parsed = urlsplit(url)
    if parsed.scheme == "file" and not parsed.netloc:
        return url
    if parsed.hostname and parsed.password is None and (
            parsed.scheme == "https" and parsed.username is None or
            parsed.scheme == "ssh" and parsed.username in (None, "git")):
        return url
    raise ValueError("origin 仅支持无凭据 HTTPS、SSH 或本地 Git 仓库")


def fetch(root: Path, mirror: Path, names: list[str]) -> dict[str, str]:
    """Only writes to a private bare cache, never to the developer's repository."""
    url = _origin(root)
    if not names or len(names) != len(set(names)):
        raise ValueError("请指定不同的分支")
    for name in names:
        git(root, "check-ref-format", "refs/heads/" + name)
    owner = hashlib.sha256(f"{root.resolve()}\0{url}".encode()).hexdigest()
    marker = mirror / ".canvas-owner"
    mirror.mkdir(parents=True, exist_ok=True)
    if not any(mirror.iterdir()):
        git(mirror, "init", "--bare", "--template=", "--quiet")
        marker.write_text(owner, encoding="ascii")
    if (not marker.is_file() or marker.read_text("ascii") != owner or
            git(mirror, "rev-parse", "--is-bare-repository").strip() != "true"):
        raise ValueError("此目录不属于当前仓库的专用镜像")
    specs = [f"+refs/heads/{name}:refs/heads/{name}" for name in names]
    git(mirror, "fetch", "--no-write-fetch-head", "--no-recurse-submodules", "--atomic",
        "--no-tags", "--no-auto-maintenance", "--prune", "--", url, *specs, "+refs/tags/*:refs/tags/*")
    return {name: git(mirror, "rev-parse", "--verify", "refs/heads/" + name).strip() for name in names}


def _api(repo, path):
    try:
        data = subprocess.check_output(
            ["gh", "api", "--hostname", "github.com", "repos/" + repo + "/" + path],
            stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, timeout=15, creationflags=FLAGS,
            env=dict(os.environ, GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1"))
        return json.loads(data)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def github(root: Path, heads: dict[str, str]) -> dict:
    """Optional GitHub observations. Failure leaves unknown values, never synthetic successes."""
    result = dict(prs=None, ci={name: "unknown" for name in heads}, releases=None)
    match = re.fullmatch(r"(?:https://github\.com/|ssh://git@github\.com/|git@github\.com:)"
                         r"([\w.-]+/[\w.-]+)", _origin(root).rstrip("/").removesuffix(".git"), re.I)
    if not match or not heads:
        return result
    repo = match[1]
    pulls = _api(repo, "pulls?" + urlencode(dict(base=next(iter(heads)), state="open", per_page=100)))
    if isinstance(pulls, list) and all(
            isinstance(p, dict) and isinstance(p.get("head"), dict) and
            isinstance(p["head"].get("ref"), str) and isinstance(p.get("title"), str)
            and isinstance(p.get("number"), int) for p in pulls):
        result["prs"] = [dict(branch=_label(p["head"]["ref"]), title=_label(p["title"])[:160],
                              number=p["number"]) for p in pulls]
    for name, sha in heads.items():
        query = urlencode(dict(branch=name, head_sha=sha, event="push", per_page=100))
        payload = _api(repo, "actions/runs?" + query)
        if not isinstance(payload, dict) or not isinstance(payload.get("workflow_runs"), list):
            continue
        runs = [r for r in payload["workflow_runs"]
                if isinstance(r, dict) and isinstance(r.get("id"), int) and r.get("name") == "CI"
                and r.get("event") == "push" and r.get("head_sha") == sha and r.get("head_branch") == name]
        if runs:
            run = max(runs, key=lambda r: r["id"])
            status = run.get("conclusion") or run.get("status")
            if isinstance(status, str) and re.fullmatch("[a-z_]{1,30}", status):
                result["ci"][name] = status
    releases = _api(repo, "releases?per_page=100")
    if isinstance(releases, list) and all(isinstance(r, dict) and isinstance(r.get("tag_name"), str)
                                          for r in releases):
        result["releases"] = [_label(r["tag_name"]) for r in releases if r.get("published_at") and not r.get("draft")]
    return result

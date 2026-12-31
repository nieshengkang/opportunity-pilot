"""Read-only project projections. A Git snapshot is never checked out or executed."""
import csv
import hashlib
import io
import json
import posixpath
import re
from collections import Counter
from urllib.parse import unquote

import vcs

STATE = "WORK_STATE.md"
CATALOG = "planning/ISSUE_CATALOG.csv"
ROUTES = "planning/UI_ROUTES.csv"
UI = "id platform flow feature task stage entry code evidence".split()
HIDDEN = re.compile(
    r"(^|/)(\.|tmp/|temp/|out/|target/|coverage/|dist/|build/|node_modules/|vendor/|"
    r"__pycache__/|docs/diagram/|[^/]*(credentials?|secrets?|password|private[_-]?key|id_rsa|id_ed25519)|"
    r"[^/]*\.(pem|key|p12|pfx|jks|keystore|kdbx|sqlite3?|db|log|zip|exe|dll)$)", re.I)
SENSITIVE = re.compile(r"(?i)(password|passwd|secret|api[_-]?key|token|authorization|密码|密钥|口令)\s*[=:：]"
                       r"|BEGIN .*PRIVATE KEY|://[^/\s]+@|gh[pousr]_|github_pat_|sk-[A-Za-z0-9_-]{18}|AKIA[A-Z0-9]{16}")
LIMIT = 2_000_000


def clean(value):
    value = str(value or "").strip()
    return "（敏感内容已隐藏）" if SENSITIVE.search(value) else value[:500]


def allowed(path):
    return bool(path and not any(c in path for c in "\\:\r\n\0")
                and all(p not in ("", ".", "..") for p in path.split("/"))
                and not HIDDEN.search(path) and not SENSITIVE.search(path))


def config(root):
    path = root / ".ai/project-config.json"
    if not path.is_file() or not path.resolve().is_relative_to(root):
        raise ValueError("缺少 .ai/project-config.json，请使用初始化后的独立项目")
    cfg = json.loads(path.read_text("utf-8-sig"))
    if cfg.get("mode") not in ("LITE", "FULL") or not clean(cfg.get("name")):
        raise ValueError("项目名称或模式无效")
    opt = cfg["canvas"]
    if opt.get("enabled") is not True:
        raise ValueError("全景未启用")
    for key, default, minimum in (("localIntervalSeconds", 5, 2), ("remoteIntervalSeconds", 120, 30)):
        n = opt.setdefault(key, default)
        if type(n) is not int or not minimum <= n <= 86400:
            raise ValueError(key + " 超出范围")
    names = [cfg["development"][key] for key in ("integrationBranch", "releaseBranch")]
    if len(set(names)) != 2:
        raise ValueError("集成与发布分支不能相同")
    for name in names:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", name):
            raise ValueError("请使用常规 Git 分支名")
        vcs.git(root, "check-ref-format", "refs/heads/" + name)
    return cfg, names


def wanted(p):
    return p.lower().endswith((".md", ".csv"))


def workspace(root):
    paths = vcs.git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    files, meta = [], []
    for p in sorted(set(paths.split("\0"))):
        if not allowed(p):
            continue
        f = root / p
        if not f.is_file() or f.is_symlink() or not f.resolve().is_relative_to(root):
            continue
        st = f.stat()
        files.append(p)
        meta.append((p, st.st_size, st.st_mtime_ns))
    return files, meta


def load_texts(root, files):
    texts = {}
    for p in files:
        if not wanted(p):
            continue
        f = root / p
        if f.stat().st_size <= LIMIT and f.resolve().is_relative_to(root) and not f.is_symlink():
            texts[p] = f.read_text("utf-8-sig", errors="replace")
        elif p in (STATE, CATALOG, ROUTES):
            raise ValueError("进度资料过大或不可读取")
    return texts


def snapshot(repo, sha):
    files, ids = [], {}
    for line in vcs.git(repo, "ls-tree", "-rlz", sha).split("\0"):
        if not line:
            continue
        meta, p = line.split("\t", 1)
        mode, kind, oid, size = meta.split()
        if kind != "blob" or mode == "120000" or not allowed(p):
            continue
        files.append(p)
        if wanted(p) and int(size) <= LIMIT:
            ids[p] = oid
        elif p in (STATE, CATALOG, ROUTES):
            raise ValueError("进度快照过大")
    # Resolve objects by their immutable IDs only, never by a user-controlled path.
    pack = vcs._run(repo, "cat-file", "--batch", data="".join(i + "\n" for i in ids.values()).encode())
    stream, texts = io.BytesIO(pack), {}
    for p in ids:
        oid, kind, size = stream.readline().split()
        if oid.decode() != ids[p] or kind != b"blob":
            raise ValueError("快照读取不完整")
        texts[p] = stream.read(int(size)).decode("utf-8-sig", errors="replace")
        if stream.read(1) != b"\n":
            raise ValueError("快照读取不完整")
    return sorted(files), texts


def rows(text, required, key):
    reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
    fields = reader.fieldnames or []
    if not set(required).issubset(fields) or len(set(fields)) != len(fields):
        raise ValueError("CSV 表头错误")
    seen = set()
    for raw in reader:
        if None in raw or None in raw.values():
            raise ValueError("CSV 列数错误")
        r = {k: clean(v) for k, v in raw.items()}
        if not r[key] or r[key] in seen or (key == "issue_id" and not r["status"]):
            raise ValueError("CSV 标识或状态为空，或标识重复")
        seen.add(r[key])
        yield r


def tasks(text):
    for r in rows(text, ("issue_id", "title", "status"), "issue_id"):
        note = r.get("notes", "").split("#")[0]
        card = note if note.startswith("planning/") else "planning/" + note
        if not card.endswith(".md") or not allowed(card):
            card = ""
        yield dict(id=r["issue_id"], title=r["title"], status=r["status"].upper(), card=card,
                   wave=r.get("wave", ""), owner=r.get("owner_role", ""),
                   feature=r.get("feature_id", ""), deps=r.get("dependencies", ""),
                   source=r.get("source", ""), evidence=r.get("pr_or_evidence", ""))


def table(text):
    for line in text.splitlines():
        if line.startswith("|"):
            cells = [clean(c.strip().strip(chr(96))) for c in line.strip("| ").split("|")]
            if cells and cells[0] and cells[0] != "ID" and not any(w in cells[0] for w in ("---", "暂无", "任务 /")):
                yield cells


def evaluate(files, texts, mode):
    issues, links = [], set()
    paths = set(files)
    state = {}
    for line in texts.get(STATE, "").splitlines():
        match = re.match(r"^[\s*-]*([A-Z_]+)\**\s*[:：·]\s*(.*)", line)
        if match:
            state[match[1]] = clean(match[2].replace(chr(96), ""))
    if not state.get("CURRENT_PHASE"):
        issues.append("未读取到当前阶段")
    if state.get("CURRENT_PHASE", "").startswith("W0"):
        for p, body in texts.items():
            if p == "AGENTS.md" or (p.startswith(("docs/00-ssot/", "docs/02-architecture/")) and p.endswith(".md")):
                gaps = len(re.findall(r"\{\{[^{}\n]+\}\}", body))
                if gaps:
                    issues.append(f"W0 · {p} 有 {gaps} 处占位符待核对")
        issues.append("W0 · 请按 FIRST-PROMPT.md 核对审核人、所有权、业务检查命令与首批切片。")
    if mode == "FULL" and CATALOG not in texts:
        issues.append("未找到主任务台账")
    registered = list(tasks(texts[CATALOG])) if CATALOG in texts else []
    ids = {r["id"] for r in registered}
    candidates = {}
    for path, body in texts.items():
        if path.startswith("planning/progress/") and path.endswith("/ISSUE_CATALOG.csv"):
            for row in tasks(body):
                if row["id"] not in ids:
                    candidates.setdefault(row["id"], dict(row, status="CANDIDATE"))
        if path.endswith(".md"):
            for url in re.findall(r"\]\(([^)\s]+)\)", body):
                ref = unquote(url.split("#")[0])
                if not ref or ":" in ref:
                    continue
                target = posixpath.normpath(posixpath.join(posixpath.dirname(path), ref))
                if target in paths:
                    links.add((path, target))
    for item in registered:
        for key in ("card", "source", "evidence"):
            value = item[key].split("#")[0]
            if value in paths:
                links.add((CATALOG, value))
            elif value and key in ("card", "evidence") and allowed(value) and value.endswith(".md"):
                issues.append(item["id"] + " 缺少引用文件 " + value)
        for dep in re.split(r"[,;、，\s]+", item["deps"]):
            if dep not in ("", "-", "无", "None") and dep not in ids:
                issues.append(item["id"] + " 外部依赖待核对 " + dep)
    ui = []
    if ROUTES in texts:
        for row in rows(texts[ROUTES], UI, "id"):
            item = {k: row[k] for k in UI}
            ui.append(item)
            if item["task"] and item["task"] not in ids:
                issues.append(item["id"] + " 未关联到正式任务 " + item["task"])
            for k in ("entry", "code", "evidence"):
                if item[k] in paths:
                    links.add((ROUTES, item[k]))
                elif item[k]:
                    issues.append(item["id"] + " 的 " + k + " 路径待复核")
    decisions = [dict(id=r[0], title=r[2], status=r[5]) for r in
                 table(texts.get("planning/OPEN_DECISIONS.md", "")) if len(r) >= 6]
    blocks = [" · ".join(r[:3]) for r in table(texts.get("planning/BLOCKED_QUEUE.md", ""))]
    evidence = []
    for p in files:
        if p.startswith("planning/progress/") and wanted(p) and not p.endswith(("/ISSUE_CATALOG.csv", "/README.md")):
            kinds = [kind for regex, kind in ((r"mock|fixture|模拟", "模拟"), (r"e2e|集成", "联调"),
                     (r"真机|实机", "设备"), (r"review|复核", "复核"), (r"未执行|未验证", "含未验证项"))
                     if re.search(regex, p + "\n" + texts.get(p, ""), re.I)]
            evidence.append(dict(path=p, kind=" / ".join(kinds) or "待核对"))
    return dict(phase=state.get("CURRENT_PHASE", ""), status=state.get("CURRENT_STATUS", ""),
                next=state.get("NEXT_PHASE", ""), tasks=registered, candidates=list(candidates.values()),
                issues=issues, decisions=decisions, blocks=blocks, files=files, links=sorted(links),
                evidence=evidence, ui=ui)


def digest(value):
    body = json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    return hashlib.sha256(body).hexdigest()[:24]


def counts(view):
    return Counter(t["status"] for t in view["tasks"])

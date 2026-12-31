"""Portable W0 dashboard. One local writer per working tree, optional isolated mirror."""
import argparse
import concurrent.futures
import contextlib
import html
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

import data
import vcs

HERE = Path(__file__).resolve().parent
NAME = "研发全景"
ERROR = "未更新，检查工作树、进度表与输出权限。"
REMOTE_ERROR = "远端读取失败，保留上次镜像。未取得快照的视角显示未知。"


def clock():
    return datetime.now(vcs.ZONE).strftime("%Y-%m-%d %H:%M:%S")


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")


def atomic(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".canvas-", delete=False) as f:
        temp = Path(f.name)
        f.write(payload)
    try:
        for delay in (0.05, 0.15, 0.3):
            try:
                temp.replace(path)
                return
            except PermissionError:
                time.sleep(delay)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


@contextlib.contextmanager
def writer(home):
    with (home / "lock").open("a+b") as f:
        try:
            if os.name == "nt":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RuntimeError("此工作区已运行全景，请用 status 查看地址") from None
        yield


def read(path):
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def index(bundle):
    def safe(s):
        return re.sub(r"[\\\x60*_\[\]()>#|]", r"\\\g<0>", html.escape(str(s))).replace("\n", " ")

    lines = ["<!-- generated:starter-canvas -->", "# " + safe(bundle["name"]) + " · 研发全景",
             "", "[打开本地全景](./研发全景.html) · 北京时间 " + bundle["time"], ""]
    for view in bundle["views"].values():
        if not view:
            continue
        lines.extend(["## " + safe(view["branch"]) + " · " + view["origin"], "",
                      safe(view["phase"]) + " · " + safe(view["status"]), "",
                      f'台账登记 {len(view["tasks"])} 项，DONE {data.counts(view)["DONE"]} 项，'
                      f'另有候选 {len(view["candidates"])} 项。', ""])
        lines.extend("- " + safe(f'{t["id"]} {t["title"]} · {t["status"]}') for t in view["tasks"])
        lines.append("")
    lines.extend(["## 工作区与本地分支", "", "分支活动仅供跟踪，不改变任务状态。", ""])
    for row in bundle["branches"]:
        state = "已检出" if row["checked"] else "仅分支"
        lines.append("- " + safe(row["branch"]) + " · " + state + " · " + row["head"][:8])
    return "\n".join(lines) + "\n"


def home_of(root):
    return Path(vcs.git(root, "rev-parse", "--absolute-git-dir").strip()) / "starter-canvas"


class Engine:
    def __init__(self, root):
        self.root = root.resolve()
        if not (self.root / ".git").exists():
            raise ValueError("请在已初始化的独立 Git 项目使用")
        self.cfg, self.names = data.config(self.root)
        self.opt = self.cfg["canvas"]
        layout = self.opt.get("template", "classic")
        if layout not in ("classic", "cockpit"):
            raise ValueError("canvas.template 只能是 classic 或 cockpit")
        self.cockpit = None
        if layout == "cockpit":
            import cockpit
            self.cockpit = cockpit
        self.dir = self.root / "docs/diagram"
        self.home = home_of(self.root)
        self.home.mkdir(parents=True, exist_ok=True)
        self.status = dict(rev="", error="", remoteError="", watching=False, pid=os.getpid(),
                           interval=self.opt["localIntervalSeconds"])
        self.allowed_files = set()
        self.views = {}
        self.last = None
        self.mirror = self.home / "mirror.git"
        self.metadata = {}
        self.fetch_enabled = self.opt.get("fetchRemote") is True
        self.github_enabled = self.fetch_enabled and self.opt.get("githubMetadata") is True
        self.cache = self.home / "remote.json"
        if self.fetch_enabled:
            # Reuse only the last known good snapshot of this exact origin and branch pair.
            try:
                self.key = data.digest([str(self.root), vcs.git(self.root, "remote", "get-url", "origin"), self.names])
                self.mirror = self.home / self.key / "mirror.git"
                cached = read(self.cache)
                if cached.get("key") == self.key and (self.mirror / "HEAD").is_file():
                    self.metadata = cached
                    self.status["remoteSuccess"] = cached["time"]
            except RuntimeError:
                self.key = None

    def remote(self):
        try:
            if not self.key or data.digest([str(self.root), vcs.git(self.root, "remote", "get-url", "origin"), self.names]) != self.key:
                raise ValueError("origin 已变化")
            heads = vcs.fetch(self.root, self.mirror, self.names)
            for sha in heads.values():
                data.evaluate(*data.snapshot(self.mirror, sha), self.cfg["mode"])
            info = vcs.github(self.root, heads) if self.github_enabled else {}
            current = dict(key=self.key, heads=heads, time=clock(), info=info)
            atomic(self.cache, encode(current).encode())
            self.metadata = current
            self.status.update(remoteError="", remoteSuccess=current["time"])
        except Exception:
            self.status["remoteError"] = REMOTE_ERROR
        self.status["remoteChecked"] = clock()

    def publish(self, bundle, template):
        if not self.dir.resolve().is_relative_to(self.root):
            raise ValueError("输出目录不在项目中")
        md, page = (self.dir / (NAME + ext) for ext in (".md", ".html"))
        for path, marker in ((md, b"<!-- generated:starter-canvas -->"), (page, b"<!-- generated:starter-canvas -->")):
            if path.is_symlink():
                raise ValueError("拒绝写入链接")
            if path.is_file() and not path.read_bytes().startswith(marker):
                raise ValueError("已有同名人工内容，停止发布")
        if template.count("@@DATA@@") != 1:
            raise ValueError("全景模板错误")
        markup = "<!-- generated:starter-canvas -->\n" + template.replace("@@DATA@@", encode(bundle))
        previous = md.read_bytes() if md.exists() else None
        atomic(md, index(bundle).encode())
        try:
            atomic(page, markup.encode())
        except Exception:
            if previous is not None:
                atomic(md, previous)
            else:
                md.unlink(missing_ok=True)
            raise
        # The optional Node process reads this allowlist only. No names, paths or free text.
        totals = {key: {s: data.counts(v)[s] for s in ("DONE", "REVIEW", "READY", "IN_PROGRESS", "BLOCKED")}
                  if v else None for key, v in bundle["views"].items()}
        atomic(self.home / "public.json", encode(dict(time=bundle["time"], views=totals)).encode())

    def update(self):
        local = ["refs/heads/" + n for n in self.names]
        if self.cockpit:
            branches, hints = self.cockpit.branches(self.root, local[0])
        else:
            branches = vcs.branches(self.root, local[0])
        current = next((b for b in branches if b["current"]), None)
        if not current:
            raise ValueError("未识别当前工作树")
        files, meta = data.workspace(self.root)
        remote = self.metadata
        refs = remote.get("heads", {}) if self.fetch_enabled else {
            b["branch"]: b["head"] for b in branches if b["branch"] in self.names and b["head"]}
        info = remote.get("info", {}) if self.github_enabled else {}
        origin = "远端快照" if self.fetch_enabled else "本地分支"
        repo = self.mirror if self.fetch_enabled else self.root
        tags = vcs.git(
            self.root, "for-each-ref", "--format=%(refname) %(objectname)", "refs/tags")
        if self.fetch_enabled and refs:
            tags += vcs.git(repo, "for-each-ref", "--format=%(refname) %(objectname)", "refs/tags")
        today = clock()[:10]
        template = (HERE / ("cockpit.html" if self.cockpit else "dashboard.html")).read_text("utf-8")
        rev = data.digest([self.cfg, today, meta, branches, refs, info, tags, template])
        if self.last == rev and all((self.dir / (NAME + ext)).exists() for ext in (".md", ".html")):
            return
        mode = self.cfg["mode"]
        texts = data.load_texts(self.root, files)
        view = data.evaluate(files, texts, mode)
        view.update(vcs.history(self.root, current["head"] or "HEAD"))
        if data.CATALOG in files:
            view["days"][-1]["done"] = data.counts(view)["DONE"]
        view.update(branch=current["branch"], head=current["head"], origin="工作区", ci=None)
        views = dict(local=view, develop=None, main=None)
        if self.cockpit:
            audits = dict(local=self.cockpit.audit(files, texts, view), develop=None, main=None)
        for key, name in zip(("develop", "main"), self.names):
            sha = refs.get(name)
            if not sha:
                continue
            signature = (sha, today, tags)
            if self.views.get(name, (None,))[0] != signature:
                paths, sources = data.snapshot(repo, sha)
                item = data.evaluate(paths, sources, mode)
                item.update(vcs.history(repo, sha))
                audit = self.cockpit.audit(paths, sources, item) if self.cockpit else None
                self.views[name] = (signature, item, audit)
            if self.cockpit:
                audits[key] = self.views[name][2]
            views[key] = dict(self.views[name][1], branch=name, head=sha, origin=origin,
                              ci=info.get("ci", {}).get(name))
        bundle = dict(name=data.clean(self.cfg["name"]), mode=mode, rev=rev, time=clock(),
                      branches=[{k: v for k, v in row.items() if k != "stamp"} for row in branches],
                      base=self.names[0], release=self.names[1], prs=info.get("prs"),
                      releases=info.get("releases"), views=views)
        if self.cockpit:
            self.cockpit.enrich(bundle, self.cfg, audits, hints, self.fetch_enabled, self.github_enabled)
        self.publish(bundle, template)
        self.allowed_files = set(files)
        self.last = rev
        self.status.update(rev=rev, generated=bundle["time"], branch=current["branch"],
                           branches=len(branches), tasks=len(view["tasks"]), issues=len(view["issues"]))

    def record(self):
        self.status["checked"] = clock()
        atomic(self.home / "status.json", encode(self.status).encode())

    def probe(self, strict=False):
        try:
            self.update()
            self.status["error"] = ""
        except Exception:
            self.status["error"] = ERROR
            if strict:
                raise
        finally:
            self.record()


def listener(engine, port):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                return self.send_error(403)
            path = unquote(urlsplit(self.path).path)
            policy = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src data:; frame-ancestors 'none'; base-uri 'none'"
            try:
                if path in ("/", "/index.html"):
                    if engine.cockpit:
                        policy = policy.replace("img-src data:", "img-src 'self' data:")
                    body = (engine.dir / (NAME + ".html")).read_bytes()
                    content = "text/html; charset=utf-8"
                elif path == "/revision.json":
                    body = encode(engine.status).encode()
                    content = "application/json"
                elif path.startswith("/file/"):
                    p = path[6:]
                    f = engine.root / p
                    if (p not in engine.allowed_files or not data.allowed(p) or not f.is_file()
                            or f.is_symlink() or not f.resolve().is_relative_to(engine.root)):
                        return self.send_error(404)
                    ext = f.suffix.lower()
                    if ext in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".woff2", ".mp4"):
                        content = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
                    elif ext in (".html", ".css", ".js"):
                        content = {".html": "text/html", ".css": "text/css", ".js": "text/javascript"}[ext]
                    elif ext in (".py", ".ts", ".tsx", ".md", ".csv", ".txt", ".json", ".vue", ".yml", ".yaml", ".go", ".rs", ".java", ".dart", ".kt", ".swift", ".sql"):
                        content = "text/plain"
                    else:
                        return self.send_error(404)
                    policy = ("sandbox allow-scripts; default-src 'none'; style-src 'self' 'unsafe-inline'; "
                              "script-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; "
                              "media-src 'self'; frame-ancestors 'none'; base-uri 'none'")
                    body = f.read_bytes()
                    if content.startswith("text/"):
                        content += "; charset=utf-8"
                else:
                    return self.send_error(404)
            except (OSError, ValueError):
                return self.send_error(404)
            self.send_response(200)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", policy)
            self.send_header("Content-Type", content)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def watch(engine, args):
    stop = engine.home / "stop"
    stop.unlink(missing_ok=True)
    with listener(engine, args.port) as server, concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        url = f"http://127.0.0.1:{server.server_port}/"
        engine.status.update(url=url, watching=True)
        next_remote = next_local = 0
        pending = sharing = None
        try:
            engine.probe(strict=True)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            print("本机研发全景 " + url, flush=True)
            if args.lan:
                if engine.opt.get("lanSharing") is True and shutil.which("node"):
                    sharing = subprocess.Popen(["node", str(HERE / "share.cjs"), args.lan,
                                                str(server.server_port), str(engine.home / "public.json")])
                else:
                    print("分享未启动。请核对 lanSharing 和 Node.js。", flush=True)
            if not args.no_open:
                webbrowser.open(url)
            config_path = engine.root / ".ai/project-config.json"
            initial = config_path.read_bytes()
            while not stop.exists():
                if not config_path.is_file() or config_path.read_bytes() != initial:
                    engine.status["error"] = "全景配置已变化，请核对新配置后重新启动。"
                    break
                now = time.monotonic()
                if pending and pending.done():
                    pending.result()
                    pending = None
                    next_remote = now + engine.opt["remoteIntervalSeconds"]
                    next_local = 0
                if engine.fetch_enabled and pending is None and now >= next_remote:
                    pending = pool.submit(engine.remote)
                if now >= next_local:
                    engine.probe()
                    next_local = time.monotonic() + engine.opt["localIntervalSeconds"]
                if sharing and sharing.poll() is not None:
                    print("分享进程已退出，本机全景继续运行。", flush=True)
                    sharing = None
                time.sleep(0.4)
        finally:
            if sharing and sharing.poll() is None:
                sharing.terminate()
                sharing.wait(timeout=5)
            engine.status["watching"] = False
            engine.record()
            if server.socket.fileno() != -1 and engine.last:
                server.shutdown()


def main(root):
    parser = argparse.ArgumentParser(description="本机研发全景 · 默认前台监听")
    parser.add_argument("action", nargs="?", default="watch", choices=["watch", "build", "status", "stop"])
    parser.add_argument("--no-open", action="store_true")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--lan", metavar="PRIVATE_IPV4", help="需项目配置显式启用，仅读取汇总计数")
    args = parser.parse_args()
    try:
        if args.action == "status":
            path = home_of(root) / "status.json"
            state = read(path)
            state["active"] = bool(state.get("watching") and time.time() - path.stat().st_mtime <
                                   max(45, 3 * state.get("interval", 5)))
            print(encode(state))
        elif args.action == "stop":
            home = home_of(root)
            if home.is_dir():
                (home / "stop").touch()
        else:
            engine = Engine(root)
            with writer(engine.home):
                if args.action == "build":
                    if engine.fetch_enabled:
                        engine.remote()
                    engine.probe(strict=True)
                    print(encode(engine.status))
                else:
                    watch(engine, args)
    except KeyboardInterrupt:
        return 0
    except Exception as exc:
        print(str(exc) if isinstance(exc, (RuntimeError, ValueError)) else ERROR, file=sys.stderr)
        return 1
    return 0

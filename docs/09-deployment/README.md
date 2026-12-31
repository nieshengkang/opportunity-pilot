# 本机启动与停止

准备 Python、uv、Git、Docker Desktop 和 Linux 容器引擎。使用 PowerShell，工作目录为 `F:\study\opportunity-pilot`。API、数据库和研发全景分别运行。以下是本地开发环境，不面向公网。

## 启动 API

```powershell
python scripts/start_local.py
```

脚本按顺序执行下列命令，首次生成随机数据库口令，已有 .env 会保留，旧版缺少签名配置时只补写缺少的字段。首次下载 Python 包和容器镜像需要网络。

```powershell
python -I -B -X utf8 scripts/init_local.py
uv sync --frozen --group dev
docker compose up -d --wait --wait-timeout 90 db
uv run --frozen alembic upgrade head
uv run --frozen uvicorn pilot.api.main:app --host 127.0.0.1 --port 8000
```

打开 [Swagger](http://127.0.0.1:8000/docs)，另一个终端可执行下列命令。

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health/live
Invoke-RestMethod http://127.0.0.1:8000/health/ready
docker compose ps
uv run --frozen alembic current
```

用 Ctrl+C 结束前台 API，再执行 `docker compose stop db` 停止数据库，数据卷保留。恢复时再次运行启动脚本。数据库只绑定本机 55432 端口，若冲突则在首次启动前调整 .env 的 PILOT_DB_PORT。已有卷时不要随意重建 .env，修改配置不会重设 PostgreSQL 中的口令。若 ready 返回 503，核查容器健康状态、端口和本机配置，禁止输出真实口令。

## 从 W0 升级到 P1

首先确认 Docker Desktop 已就绪。以下命令只在项目自己的开发库执行。首次登录签发和对外共享不属于本批。

```powershell
python -I -B -X utf8 scripts/init_local.py
uv sync --frozen --group dev
docker compose up -d --wait --wait-timeout 90 db
uv run --frozen alembic upgrade head
uv run --frozen alembic current
uv run --frozen alembic check
uv run --frozen pilot seed --fixture fixtures/park.json
uv run --frozen pilot seed --fixture fixtures/park.json
uv run --frozen python -X utf8 scripts/verify_postgres.py
```

预期版本为 0002_tenant_foundation。空库导入依次新增 16 和 0 行，已有完整样例时两次都为 0。先前已配置但留空的 JWT 项须由环境管理员初始化，脚本不会覆盖已有设置。严禁把口令或签名配置提交到 Git。

**隔离演练**　verify_postgres.py 只连接回环地址，使用本机 Compose 的数据库管理员创建随机命名的校验库。验证 0001 → 0002 → 0001 → 0002、重复升级、元数据差异、重复导入和 PostgreSQL 测试。退出时只清理本次成功创建的临时库。不得指向共享生产环境。

**断库检查**　仅在没有其他人使用的本机开发环境中运行。启动 API 后另开 PowerShell，暂停本项目 db 再恢复。预期依次为 200、503、200。准备好数据库后再运行带身份的集成检查。

```powershell
try {
    docker compose stop db
    (Invoke-WebRequest http://127.0.0.1:8000/health/live -UseBasicParsing).StatusCode
    try {
        Invoke-WebRequest http://127.0.0.1:8000/health/ready -UseBasicParsing
    } catch {
        [int] $_.Exception.Response.StatusCode
    }
} finally {
    docker compose up -d --wait --wait-timeout 90 db
}
(Invoke-WebRequest http://127.0.0.1:8000/health/ready -UseBasicParsing).StatusCode
```

## 研发全景

- 双击 [启动研发全景控制台](../../scripts/启动研发全景控制台.bat)，或用 `python scripts/canvas_panel.py watch`。默认回环地址及动态端口，接口与数据库均可独立关闭。约 5 秒检查一次本地变更。
- `python scripts/canvas_panel.py status` 查询本机地址。`python scripts/canvas_panel.py stop` 停止本工作树的监听。关闭浏览器标签不会停止后台服务。
- 未监听时运行 `python scripts/canvas_panel.py build` 生成一次离线快照。已有监听时由它刷新，避免多进程写同一个文件。
- 全景仅读取本仓库，禁止上传快照。未配置远端同步、局域网分享和登录自启。项目本地快照位于 docs/diagram/，已加入忽略名单。

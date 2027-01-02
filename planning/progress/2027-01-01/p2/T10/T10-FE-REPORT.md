# T10-FE 执行报告（Wave 03 / P2 T10 前端切片）

- **任务**：T10-FE（W01–W07 Jinja2 页面与表单路由 + W14 全局外壳/错误页 + 原生静态资源 + Cookie/Bearer JWT、CSRF 双提交、表单幂等）
- **分支**：`feat/p2-t10-fe`（已推送 `origin/feat/p2-t10-fe`）
- **基线**：`origin/feat/p2-t10-be` @ `b984aecd68fa303c3485f00b5b4c0ce8482d5d91`（T10-BE）
- **提交**：`47692bd65fda1c8db33f9ae5c5981edf9279f794` — `feat(T10-FE): add W01-W07 Jinja2 pages with JWT, CSRF and idempotent forms`
- **工作树**：`C:\Users\Lenovo\orca\workspaces\opportunity-pilot\t10-fe`
- **未创建 PR**（按要求，待与并行 `QA-T10` 汇合后统一提交 T10 PR）

## 1. 提交文件清单（14 个，100% 位于 `src/pilot/web/**` 白名单）

新增：
- `src/pilot/web/__init__.py`
- `src/pilot/web/security.py`（JWT Bearer/Cookie 提取与校验、事务 + 实时成员解析、CSRF 双提交、幂等键校验）
- `src/pilot/web/forms.py`（无 `python-multipart` 的 `application/x-www-form-urlencoded` 解析与表单字段转换）
- `src/pilot/web/rendering.py`（Jinja2 `autoescape` 环境、通用 Context、Flash 白名单、HTML 错误页渲染）
- `src/pilot/web/routes.py`（导出 `router: APIRouter`，由 `src/pilot/api/main.py` 动态自动挂载，未改动 `main.py`）
- `src/pilot/web/templates/base.html`
- `src/pilot/web/templates/errors/error.html`
- `src/pilot/web/templates/opportunities/list.html`
- `src/pilot/web/templates/opportunities/new.html`
- `src/pilot/web/templates/opportunities/detail.html`
- `src/pilot/web/templates/opportunities/history.html`
- `src/pilot/web/templates/requirements/edit.html`
- `src/pilot/web/static/app.css`
- `src/pilot/web/static/app.js`

未触碰禁止路径：`src/pilot/api/**`、`src/pilot/application/**`、`src/pilot/adapters/**`、`src/pilot/config.py`、`src/pilot/cli.py`、`migrations/**`、`tests/**`、`pyproject.toml`、`uv.lock`、`docs/**`、`AGENTS.md`、`.ai/**`、`.github/**`、`WORK_STATE.md`、`planning/**`、`design-system/**`、`fixtures/**`、`scripts/**`、`compose.yaml`、`.env.example`。

> 工作树说明：开工时工作树已存在 16 个非本切片文件（`docs/01-design.md`、`docs/02-roadmap.md`、`docs/figures/*.json`、`planning/issues/P3–P11.md`、`scripts/Manage-CanvasSync.ps1` 与 2 个 `.bat`）的**行尾差异**（`git diff --ignore-cr-at-eol --stat` 为空，无语义变更）。本任务未暂存、未提交、未修改这些文件；`git diff --cached --name-only` 始终仅包含 `src/pilot/web/**`。所有新增文件均为 UTF-8 无 BOM + LF 行尾（已逐文件校验 index blob）。

## 2. 实现摘要

### 2.1 挂载与静态资源
- `routes.py` 导出 `router = APIRouter(prefix="/web", tags=["页面"])`；`pilot.api.main._web_router()` 自动 `include_router`，启动 OpenAPI 生成无警告。
- 静态资源以固定白名单路由提供（不暴露目录/路径参数）：
  - `GET /web/static/app.css` → `text/css; charset=utf-8`
  - `GET /web/static/app.js` → `application/javascript; charset=utf-8`
  - 目录固定为 `Path(__file__).resolve().parent / "static"`；带 `X-Content-Type-Options: nosniff`，无需认证。
- `/web/**` 末尾注册 `/{rest:path}`（`include_in_schema=False`，多方法）兜底返回 HTML 404 错误页，避免未知 `/web/**` 落到全局 JSON 错误处理器。

### 2.2 认证、CSRF 与表单幂等（§8.6.1）
- **JWT**：优先 `Authorization: Bearer <token>`，否则 cookie `pilot_access_token`；调用 `pilot.api.identity.verify_identity(token, settings)`，事务内 `pilot.application.opportunities.member(conn, tenant_id, user_id)` 实时解析角色。无/无效令牌返回 HTTP 401 + `WWW-Authenticate: Bearer` + `X-Trace-ID`（中间件注入）并渲染 `errors/error.html`（`code="unauthorized"`）；成员停用/角色无权 403 HTML；对象不可见/跨租户/非 owner 404 HTML。
- **CSRF 双提交**：GET 页面未带合法 `pilot_csrf` cookie 时用 `secrets.token_urlsafe(32)` 生成并设置（`HttpOnly=True`、`SameSite=Lax`、`Path=/web`），Context 注入同值 `csrf_token` 到隐藏字段。所有 `/web/**` POST：Bearer 头认证豁免；Cookie 认证必须用 `hmac.compare_digest` 校验表单 `csrf_token` 与 cookie `pilot_csrf` 非空一致，缺失/不匹配返回 403 `forbidden` HTML 错误页。
- **表单幂等**：GET 表单页生成 `uuid4().hex` 注入 `idempotency_key`；POST 校验 `^[!-~]{1,128}$`（缺失/非法 422），作为 `Idempotency-Key` 传入 `create_opportunity` / `save_draft` / `confirm_requirement`。失败重渲染时生成新 key；特别地 C03 缺项 200 已将原 key 缓存为 200 DRAFT，重渲染必换新 key，避免修正后提交被误判 409。
- **Flash 白名单**：`?flash=created|draft_saved|confirmed` 映射固定中文成功提示（`商机已创建。`/`需求草稿已保存。`/`需求已确认。`）；未知/恶意 query 一律忽略且不回显。模板输出全部经 Jinja2 `select_autoescape(["html", "xml"])` 转义。
- **无 `python-multipart`**：POST 路由签名不使用 `Form(...)`；`forms.read_form` 校验 `Content-Type` 媒体类型为 `application/x-www-form-urlencoded` 后 `(await request.body()).decode("utf-8")` + `urllib.parse.parse_qs(..., keep_blank_values=True, max_num_fields=1000)`；非该类型/解码失败/字段超限 → 422 `invalid_request` HTML 错误页。
- **所有 `/web/**` 异常均在路由内捕获**：`Problem` → HTML 错误页或原表单页；`SQLAlchemyError` → 503 HTML 错误页；其他异常仅记录异常类型 → 500 HTML 错误页，绝不落到全局 JSON 处理器，不输出 traceback/SQL/环境变量/JWT/服务器绝对路径/非法原值。

### 2.3 路由、模板与表单字段（§8.6.2–8.6.4）

| # | 方法与路径 | 模板 | 成功/失败行为 |
|---:|---|---|---|
| W01 | `GET /web/opportunities` | `opportunities/list.html` | `list_visible(conn, actor, limit, offset, account_id)`；Context：`opportunities, filters, pagination, is_history=False`；`?account_id=&limit=&offset=` 手动校验（非法 422 HTML） |
| W02 | `GET /web/opportunities/new` | `opportunities/new.html` | 仅 `sales`；非销售/停用 403 HTML 错误页；Context：`form, idempotency_key, errors, flash` |
| W03 | `POST /web/opportunities` | 成功 303；失败按状态码渲染 `opportunities/new.html` 或错误页 | 仅 `sales`；调用 `create_opportunity`；空 `raw_request`/`message_id` 转 `None`；成功 **303** `Location: /web/opportunities/{id}`；422/404/409 渲染 `new.html` 对应状态码并保留表单值/高亮 `field_errors`；403/401/503 等渲染错误页 |
| W04 | `GET /web/opportunities/{opportunity_id}` | `opportunities/detail.html` | `fetch_one`；仅 `role=="sales" and owner_id==user_id` 时调用 `find_latest_requirement`、`latest_quote_summary`；拼装 `links`（无报价时 `links.delivery=None`）；非销售受派 PENDING 只读摘要，不输出原话/需求 |
| W05 | `GET /web/accounts/{account_id}/opportunities` | `opportunities/history.html` | `list_for_account` + `account_if_visible`；不可见/不存在客户 `account={"id": account_id, "name": ""}`，HTTP 200 空列表页，不泄露跨租户名称 |
| W06 | `GET /web/opportunities/{opportunity_id}/requirements` | `requirements/edit.html` | 严格 `sales owner`（技术/财务即使有 PENDING 任务也 404 错误页）；`require_owned_opportunity` + `latest_message` + `find_latest_requirement`；`etag` 无版本 `'"0"'`，有版本 `f'"{revision}"'`；Context：`opportunity, message, requirement, form, etag, idempotency_key, errors, flash` |
| W07 | `POST /web/opportunities/{opportunity_id}/requirements` | 303 / 200 `requirements/edit.html` / 422、412 `requirements/edit.html` / 错误页 | 严格 `sales owner`；`intent=save_draft`→`save_draft`（201→303 `?flash=draft_saved`），`intent=confirm`→`confirm_requirement`（CONFIRMED→303 `?flash=confirmed`；缺项 200 DRAFT→HTTP 200 渲染 `edit.html` 展示 `missing`/`ask_for` 且无报价入口）；409/412/422 重新渲染 `edit.html`（对应状态码、保留字段、展示 `errors.code` 与 `errors.message`）；403/404/401/503 错误页 |
| W14 | 共用 | `base.html`、`errors/error.html` | 侧栏导航/当前身份（`user_id`/`role`/`tenant_id`）/Flash/页脚固定文案“本地销售闭环演示环境（合成目录与演示有效期，OD-02 待财务签认）”；错误页仅展示 `status/code/message/field_errors/back_url` |

**表单字段名**：
- W03：`account_id, title, budget_incl_tax, currency, raw_request, message_id, idempotency_key, csrf_token`
- W07：`intent=save_draft|confirm, if_match, idempotency_key, csrf_token`，7 个 `fields.*`（`fields.site_readers`, `fields.readers_total`, `fields.budget_incl_tax`, `fields.currency`, `fields.needs_platform`, `fields.needs_install`, `fields.discount_requested`），可选 `source_refs.<i>.message_id|field|span`（兼容扁平 `source_refs.message_id|field|span`）。

**W07 转换细节**：
- `fields.site_readers` 支持多行同名输入（`fields.site_readers=80&fields.site_readers=80&fields.site_readers=80`）、逗号/中文逗号分隔（`80, 80, 80`）及无 `fields.` 前缀的 `site_readers` 别名；留空 → `None`（复现 C03）；非数字 → 原样传递触发应用 422 并在表单保留原值。未硬编码园区数量或 240。
- `readers_total`：空→`None`，整数→`int`，非法保留字符串触发应用 422。
- `needs_platform` / `needs_install` 三态：`""→None`、`"true"→True`、`"false"→False`，其他保留字符串触发应用 422。
- `budget_incl_tax`/`currency`/`discount_requested`：空→`None`，其余原样传递应用校验（折扣 `>0.10` 由应用抛 422 `discount_out_of_range`）。
- 前端原生 JS（`app.js`）提供动态增删园区读头行与 `source_refs` 行、防重复点击提交，无框架/无第三方依赖；不引入三园区/240 常量。

## 3. 必测命令实测结果（全部退出码 0）

> PostgreSQL 相关命令前从 `F:\study\opportunity-pilot\.env` 仅向当前进程加载 `PILOT_*` 变量（未复制入仓、未打印凭据）。

| 命令 | 结果 |
|---|---|
| `python -I -B -X utf8 scripts/check_project.py` | `校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项` |
| `uv lock --check` | `Resolved 42 packages in 1ms` |
| `uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `All checks passed!` |
| `uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `42 files already formatted` |
| `uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `Success: no issues found in 42 source files` |
| `uv run --frozen pytest -q -m "not postgres"` | `20 passed, 13 deselected` |
| `PILOT_TEST_POSTGRES=1 uv run --frozen pytest -q`（进程内加载 `.env`） | `33 passed` |
| `git diff --cached --name-only` / `git diff --cached --stat` | 仅 14 个 `src/pilot/web/**` 文件，2790 insertions |
| 文件编码/行尾校验 | 全部 UTF-8 无 BOM、LF、末尾换行；index blob 无 CR/BOM |

## 4. 真实 PostgreSQL 隔离临时库 Web 端到端冒烟（不落盘脚本，全部通过）

方法：PowerShell 将脚本经 here-string 管道送入 `uv run --frozen python -X utf8 -`（未创建任何脚本文件），在 `postgres` 库上 `CREATE DATABASE pilot_web_smoke_*`，执行 `alembic upgrade head` + `pilot.adapters.seed --fixture fixtures/park.json`（A 另跑 `--stage p2`），通过 `TestClient(create_app(settings), follow_redirects=False)` 验证，结束后 `DROP DATABASE ... WITH (FORCE)` 清理。两段脚本输出 `SMOKE A OK`、`SMOKE B OK`，临时库均清理成功。

### 4.1 冒烟 A（W01–W06 + 静态 + 认证/CSRF 基础）覆盖
- `/web/static/app.css`、`/web/static/app.js` 200 且 `Content-Type` 精确匹配，无需认证；未知 `/web/static/other.css`、`/web/nope/deeper` 返回 HTML 404（非 JSON）。
- 无令牌/坏 Bearer/坏 cookie → 401 HTML、`WWW-Authenticate: Bearer`、`X-Trace-ID` 存在、`code=unauthorized`；停用成员 → 403 HTML；所有错误响应均 `text/html`、无 traceback/SQL/绝对路径。
- W01：sales_1 可见 OP-001；sales_2 列表为空且无 OP-001；技术无 PENDING 时为空、有 PENDING 任务后可见 OP-001 但不泄露其他商机；`?account_id=ACME` 命中、`NOPE` 空页、`limit=0` 422 HTML；`?flash=created/confirmed` 固定文案、`?flash=<script>...` 不回显；GET 未带 CSRF cookie 时 `Set-Cookie: pilot_csrf=...; HttpOnly; Path=/web; SameSite=lax`。
- W05：本人客户历史含商机；跨租户 `sales_2` 访问 `ACME2` 返回 200 空页，不含 `机密客户名称`/`机密商机标题`；不存在客户 200 空页。
- W02：sales_1 200 且含全部表单字段与 32 位 hex `idempotency_key`；technical/finance/停用成员 403。
- W03：Bearer 创建带原话 → 303 `Location: /web/opportunities/{id}`（UUID 正则），详情可见且写入 1 条消息；同键同参重放同 Location 且机会/消息/审计计数不变；同键异参 409 HTML `idempotency_conflict`；非法预算 422 HTML 保留标题与输入值并高亮 `budget_incl_tax`；未知客户 404 HTML `not_found`；缺/非法 `idempotency_key` 422；技术创建 403 错误页；JSON Content-Type 422 错误页（`请求未完成`）；Cookie 认证缺 CSRF/错 CSRF/缺 cookie 均 403；Cookie+正确 CSRF 创建成功 303。
- W04：sales_1 详情含原话与需求入口链接；technical/finance 有 PENDING 任务时详情 200 但不含原话且不渲染需求入口；sales_2 与未知 id 404 HTML。
- W06：technical/finance（均有 PENDING 任务）与 sales_2 均 404 HTML 且不泄露原话；sales_1 200，展示只读原话、`if_match` 隐藏值反义转义后为 `"0"`；带 `pilot_csrf=csrf-token-abc` 的 Cookie GET 复用同一 token 到隐藏字段。

### 4.2 冒烟 B（W06–W07 需求草稿/缺项/确认/错误码/CSRF/幂等）覆盖
- W06 初始：sales_1 200，`if_match` 为 `"0"`、原话只读展示、7 个 `fields.*` 与 `intent` 字段齐全、32 位 hex 幂等键。
- save_draft（Bearer）：`intent=save_draft, if_match="0", site_readers 留空, readers_total=240, budget=360000.00, currency=CNY, needs_platform=true, needs_install=true, discount=0.08, source_refs.0.*` → 303 `?flash=draft_saved`；库中 rev=1 DRAFT、`site_readers=None`、预算 `360000.00`、折扣 `0.080000`、`missing=["site_readers"]`、`source_refs` 精确、审计 `requirement.draft_saved {opportunity_id, rev:1}`、幂等记录 route 为 T10-BE 契约模板 `/v1/opportunities/{opportunity_id}/requirements/drafts`（resource_id=OP-001, key 匹配）。
- 重放同键同参 → 303 同 Location、需求版本数不变；同键异参 → 409 `edit.html` 展示 `idempotency_conflict`、不新增版本。
- C03（OP-C03 仅有 `readers_total=240`、`site_readers` 留空，intent=confirm）→ **HTTP 200** 渲染 `edit.html`：醒目展示 `需求仍有缺项`、`各园区读头分布（site_readers）`、`DRAFT`，`if_match` 为 `"1"`，隐藏 `idempotency_key` 已更换为新 32 位 hex，页面无 `/web/quotes` 或“进入报价”入口；库中仅 rev=1 DRAFT、无 CONFIRMED 行、`quotes`/`review_rounds`/`review_tasks` 均为 0。
- 使用页面回填的新 key + 多行 `fields.site_readers=80&80&80` 修正确认 → 303 `?flash=confirmed`；库中 rev=2 CONFIRMED、`site_readers=[80,80,80]`、`missing=[]`、`confirmed_by=sales_1`、审计 `requirement.confirmed {opportunity_id, rev:2}`、`quotes` 0 行；GET `?flash=confirmed` 显示“需求已确认。”与 `CONFIRMED`。
- 折扣 `0.1001`：confirm 与 save_draft 均 422 `edit.html`，展示 `discount_out_of_range` 与“折扣超出允许范围”并高亮 `discount_requested`，无新版本/无幂等残留。
- `site_readers=80,80` + `readers_total=240` → 422 `site_total_mismatch`（`readers_total`、`site_readers`）；失配 `if_match="0"` → 412 `version_mismatch`，重渲染回填最新 `if_match="1"`；缺失 `if_match` → 422 `invalid_request` 且字段含 `if-match`。
- 非法 `site_readers=abc` → 422 `invalid_request` 且表单保留 `value="abc"`；非法幂等键、非法 `intent=delete`、不存在 `source_refs` message_id → 均 422 `edit.html` 对应 `invalid_request`/`source_refs`，不新增版本。
- 非 urlencoded 提交（JSON）→ 422 HTML 错误页（`请求未完成`，非 `edit.html`、非 JSON）。
- technical/finance/sales_2 提交合法 W07 表单 → 均 404 HTML 错误页 `not_found`、不渲染需求表单、不新增版本。
- Cookie+CSRF：缺/错 `csrf_token`、缺 `pilot_csrf` cookie → 403 `forbidden` 错误页；正确 CSRF 下 save_draft（`fields.site_readers="100, 140"` 逗号分隔）→ 303 `?flash=draft_saved`，库中 rev=2 DRAFT `site_readers=[100,140]`；再 confirm（多行 80/80/80）→ 303 `?flash=confirmed`，库中 rev=3 CONFIRMED；W06 回填 `if_match="3"`；W04 详情显示 `v3` 与 `CONFIRMED`。

## 5. 已知边界 / 待接入

- 未创建 PR（按要求待 `QA-T10` 汇合后统一提交 T10 PR）。
- W08–W13（T13 审批待办、T14 交付中心/下载）不在 T10-FE 范围，当前由 `/web/{rest:path}` 兜底返回 HTML 404；`base.html` 与 `routes.py` 预留扩展位置。
- 报价/匹配/方案/交付能力属 T11/T12/T14；W04 当前 `quote_summary` 为 `None`、`links.delivery=None`，W06/W07 不展示报价入口。
- 真实 uvicorn 浏览器走查与截图归档（AC9 证据至 `planning/progress/<日期>/p2/T10/`）由 QA-T10/主控完成，本切片未触碰 `planning/**`。
- 登录/发令牌端点与真实身份供应商仍待接入（沿用 P2 契约：本地测试签发临时令牌注入 cookie）。
- `OD-02` 仍 OPEN；页面演示数据/演示有效期为 fixture 合成样例。

**一行声明（实接 / 替身 / 待接入）**：W01–W07 Jinja2 页面、原生静态资源、JWT（Bearer/Cookie）、CSRF 双提交、表单幂等、HTML 错误页与真实 PostgreSQL 下 E01–E03 应用用例复用均为**实接**并已通过隔离临时库 TestClient 全链冒烟；客户/商机/演示目录与演示有效期等数据为 fixture **合成替身/演示数据**（OD-02 OPEN）；W08–W13（T13/T14）、报价/交付能力（T11/T12/T14）、真实登录/身份供应商及 PR 提交流程为**待接入**。

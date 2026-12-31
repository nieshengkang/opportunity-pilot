# T10 真实运行验收记录 · 2027-01-01（Wave 03 / P2）

[任务卡](../../../../planning/issues/T10.md) · [P2 API 与页面契约](../../../../docs/04-api/02-P2-sales-loop.md) · [P2 数据库契约](../../../../docs/03-database/02-P2-schema.md) · [Web 集成测试](../../../../../tests/integration/test_p2_web_t10.py) · [API/Schema/Seed 集成测试](../../../../../tests/integration/test_p2_requirements.py)

**范围**　T10 汇合分支 `feat/p2-t10`（`T10-BE` `b984aec` + `T10-FE` `47692bd` + `QA-T10`）在真实 PostgreSQL 16.16、真实 `uvicorn` 与真实无头 Microsoft Edge 159.0.4402.78 上完成 W01–W07 / E01–E03 / C03 页面走查，并用真实产品页面截图归档。所有页面均为 `src/pilot/web/**` 产品实现，**未使用** `design-system/admin-web/D03.html` 原型截图。

## 1. 运行环境与真实服务

| 项 | 值 |
|---|---|
| 操作系统 | Windows 11 Home 10.0.26300 |
| Python / 虚拟环境 | Python 3.12.14（`C:\Users\Lenovo\orca\workspaces\opportunity-pilot\qa-t10\.venv`） |
| 数据库 | 本机 Docker PostgreSQL 16.16（`127.0.0.1:55432`，用户 `pilot`），走查使用独立临时库 `pilot_ui_fae9e85a7c944bae93fe6644338cc63f` |
| Web 服务 | 真实 `uvicorn` 子进程加载 `pilot.api.main:app`（含自动挂载的 `pilot.web.routes:router`） |
| 浏览器 | Microsoft Edge 159.0.4402.78 `--headless=new` 无头渲染，窗口 1440×1200 |
| 测试身份 | 临时签发的 HS256 JWT（`iss=opportunity-pilot`、`aud=pilot-api`、`tenant_id=t_demo`、`sub=sales_1`），与 P1 既有本地身份校验一致 |

**精确执行步骤（脚本不落仓，位于仓库外 scratch 目录）：**

1. 进程环境仅加载 `F:\study\opportunity-pilot\.env` 的 `PILOT_*` 变量（未复制入仓、未打印凭据）。
2. 通过本机 PostgreSQL 管理连接执行 `CREATE DATABASE pilot_ui_fae9e85a7c944bae93fe6644338cc63f`；子进程环境变量覆盖 `PILOT_DB_NAME=pilot_ui_fae9e85a7c944bae93fe6644338cc63f`、`PILOT_JWT_SECRET=<当次随机 64 hex>`、`PYTHONUTF8=1`。
3. 在仓库根依次执行：
   - `python -m alembic upgrade head`（空库升级至 `0003_p2_sales_loop`）
   - `python -m pilot.adapters.seed --fixture fixtures/park.json`（p1 新增 16 行）
   - `python -m pilot.adapters.seed --fixture fixtures/park.json --stage p2`（p2 新增 9 行）
4. 启动真实服务（实际命令）：
   ```text
   C:\Users\Lenovo\orca\workspaces\opportunity-pilot\qa-t10\.venv\Scripts\python.exe -m uvicorn pilot.api.main:app --host 127.0.0.1 --port 55688
   ```
   `GET http://127.0.0.1:55688/health/ready` 返回 200 后开始走查。
5. 使用 `httpx2.Client(follow_redirects=False)` 携带 `Authorization: Bearer <JWT>` 对真实 `uvicorn` 端口逐页驱动（E01 → W04 → W05 → W07 C03 → W07 E03），每一步同时核对 HTTP 状态码、响应 HTML/重定向与 PostgreSQL 行数据（见第 2、3 节）。
6. 截图阶段在本机回环另起临时反向代理（`127.0.0.1:49803` → `127.0.0.1:55688`），仅向转发请求注入上述测试 JWT 的 `Authorization: Bearer` 头，使无头浏览器可完整加载真实页面及 `/web/static/app.css`、`/web/static/app.js`（`uvicorn` 访问日志确认静态资源 200）。代理与产品代码均未入库、未修改 `src/**`。
7. 无头 Edge 截图命令模板（每个截图使用独立临时 `--user-data-dir`）：
   ```text
   msedge.exe --headless=new --disable-gpu --hide-scrollbars --no-first-run --no-default-browser-check --disable-extensions --user-data-dir=<临时 profile> --window-size=1440,1200 --virtual-time-budget=3000 --screenshot=<png 路径> http://127.0.0.1:49803/<page>
   ```
8. 取证结束：关闭反向代理与 `uvicorn` 子进程（端口 55688 / 49803 已确认关闭，无残留 `uvicorn` 进程）；`DROP DATABASE IF EXISTS pilot_ui_fae9e85a7c944bae93fe6644338cc63f WITH (FORCE)`，复查 `pg_database` 无 `pilot_ui_*` 临时库残留。

## 2. HTTP 走查结果（真实 `uvicorn`）

| 步骤 | 方法 / 路径 | 实测 | 核验要点 |
|---|---|---|---|
| W01 商机列表（初始） | `GET /web/opportunities` | 200 `text/html; charset=utf-8` | 展示种子商机 `OP-001`；销售仅见本人商机 |
| W02 新建商机表单 | `GET /web/opportunities/new` | 200 `text/html; charset=utf-8` | 表单含全部字段、隐藏 `idempotency_key` 与 `csrf_token` |
| W03 创建商机（含原话） | `POST /web/opportunities` | **303** `Location: /web/opportunities/21f1d85d-94d0-4ae7-ab13-fed87b62fbfb` | 表单含 `raw_request` 与 `message_id=m-ui-001`；落库 1 商机 + 1 消息 + 审计 `opportunity.create`（`details={}`） |
| W04 商机详情（待录入需求） | `GET /web/opportunities/21f1d85d-...fbfb` | 200 | 展示标题、预算 `360000.00 CNY`、原话编号 `m-ui-001` 与客户原话；状态 `NEW`，尚无需求版本 |
| W01 商机列表（含新建） | `GET /web/opportunities` | 200 | 新商机与 `OP-001` 共 2 条；新商机 `原话编号 m-ui-001` |
| W05 客户历史页 | `GET /web/accounts/ACME/opportunities` | 200 | 标题 `ACME · 商机历史`，仅本人可见 2 条 ACME 商机 |
| W06 需求录入页（初始） | `GET /web/opportunities/21f1d85d-...fbfb/requirements` | 200 | 只读原话对照；`if_match` 为 `"0"`；7 个 `fields.*` 表单字段齐全 |
| W07 C03 缺项确认 | `POST /web/opportunities/21f1d85d-...fbfb/requirements`（`intent=confirm`、`if_match="0"`、仅 `readers_total=240`、`site_readers` 留空） | **200** `text/html; charset=utf-8` | 页面出现“需求仍有缺项，暂不能确认。”与“各园区读头分布（site_readers）”；状态 `DRAFT` 版本 v1；无报价入口（`/web/quotes` 不存在）；隐藏 `idempotency_key` 已轮换为新键，`if_match` 变为 `"1"` |
| W04 商机详情（C03 后） | `GET /web/opportunities/21f1d85d-...fbfb` | 200 | 需求状态 `DRAFT` v1、缺失项 `site_readers`；报价摘要显示“暂无报价记录（报价能力将在后续切片接入）。” |
| W07 E03 补齐三园区确认 | `POST /web/opportunities/21f1d85d-...fbfb/requirements`（`intent=confirm`、`if_match="1"`、新幂等键、`fields.site_readers=80/80/80`） | **303** `Location: /web/opportunities/21f1d85d-...fbfb/requirements?flash=confirmed` | 新版本写入 `CONFIRMED`；审计 `requirement.confirmed` |
| W06 需求确认成功页 | `GET .../requirements?flash=confirmed` | 200 | 显示固定 flash“需求已确认。”、`CONFIRMED`、版本 v2、`必填项齐全`、`if_match="2"` |
| W04 商机详情（确认后） | `GET /web/opportunities/21f1d85d-...fbfb` | 200 | 需求状态 `CONFIRMED` v2 |

## 3. PostgreSQL 核验结果（临时库 `pilot_ui_fae9...`）

**W03 后：**

- `opportunities`：`id=21f1d85d-94d0-4ae7-ab13-fed87b62fbfb`、`title=三园区门禁项目（真实 uvicorn 走查）`、`owner_id=sales_1`、`account_id=ACME`、`status=NEW`。
- `opportunity_messages`：1 行，`id=m-ui-001`、`created_by=sales_1`、`body` 为完整客户原话（“三个园区共安装 240 个读头，每个园区 80 个。预算 36 万元含税。全部需要统一管理平台和安装调试，申请 8% 折扣。”）。

**C03 缺项确认后：**

- `requirements`：`DRAFT` 1 行（`rev=1`），`fields.site_readers=null`、`readers_total=240`、`budget_incl_tax=360000.00`、`currency=CNY`、`needs_platform=true`、`needs_install=true`、`discount_requested=0.080000`，`missing=["site_readers"]`。
- `requirements(status='CONFIRMED')` = **0**；`quotes` = **0**；`review_rounds` = **0**；`review_tasks` = **0**。
- `audit_events`：`opportunity.create`（`details={}`）、`requirement.draft_saved`（`details={"opportunity_id":"21f1d85d-...fbfb","rev":1}`）；无 `requirement.confirmed`。

**E03 确认后：**

- `requirements`：2 行只追加版本——`rev=1 status=DRAFT`（`site_readers=null`、`missing=["site_readers"]`、`confirmed_by=null`、`confirmed_at IS NULL`）；`rev=2 status=CONFIRMED`（`site_readers=[80,80,80]`、`readers_total=240`、`missing=[]`、`confirmed_by=sales_1`、`confirmed_at IS NOT NULL`）。
- `quotes` = **0**；`review_rounds` = **0**；`review_tasks` = **0**（T10 不创建报价/审批）。
- `audit_events` 新增 `requirement.confirmed`（`details={"opportunity_id":"21f1d85d-...fbfb","rev":2}`）；全部审计 `details` 仅白名单键，不含客户原话。

## 4. 真实页面截图（本目录 `.png`，均为 `uvicorn` 真实渲染）

| 文件 | 大小 | 页面与内容 |
|---|---:|---|
| `01-opportunities-list.png` | 54,887 B | W01 商机列表：顶部身份 `sales_1 / sales / 租户 t_demo`，2 条商机（新建商机含 `m-ui-001` 与种子 `OP-001`） |
| `02-account-history.png` | 58,537 B | W05 客户历史页：`ACME · 商机历史`，仅本人可见 2 条 ACME 商机 |
| `03-opportunity-detail.png` | 77,825 B | W04 商机详情（C03 后）：原话展示、需求状态 `DRAFT` v1、缺失项 `site_readers`、报价摘要为空提示 |
| `04-c03-missing-site-readers.png` | 117,103 B | W07 C03 缺项拦截页（HTTP 200）：黄色提示“需求仍有缺项，暂不能确认。”+“各园区读头分布（site_readers）”，`DRAFT` v1，无报价入口，读头分布输入为空、总数 240 保留 |
| `05-requirement-confirmed.png` | 115,827 B | W07/E03 确认成功页（`?flash=confirmed`）：固定 flash“需求已确认。”、`CONFIRMED` v2、三园区 80/80/80、确认人 `sales_1`、必填项齐全 |
| `06-new-opportunity-form.png` | 65,838 B | W02 新建商机表单：客户编号、标题、预算、币种、客户原话、原话编号与提交按钮 |

截图均为 1440×1200 PNG，已逐张人工目检确认渲染完整（CSS/JS 经真实 `/web/static/*` 200 加载），非错误页、非空白页、非 D03 原型。

## 5. 自动化测试与命令证据

`tests/integration/test_p2_web_t10.py`（标记 `@pytest.mark.postgres`，真实 PostgreSQL + 真实 FastAPI 应用）共 10 项全部通过，覆盖：静态资源与未知 `/web/**` HTML 404、JWT（Bearer/Cookie/过期/停用）、CSRF 双提交（缺字段/缺 cookie/不匹配 403 且 0 写入、正确提交成功）、W01/W02/W03（303/重放/409/422 表单保留高亮/404/无原话）、Flash 白名单与模板转义、W05 客户历史范围与跨租户零泄露、W04/W06/W07 审批人权限（PENDING 任务可见摘要但无原话、无需求入口，W06/W07 一律 404）、W07 `save_draft` 303/重放/409、C03 200 DRAFT（含缺项提示、新幂等键、DB 0 CONFIRMED/quotes/review_*）与补齐后 303 CONFIRMED、折扣 `0.1001` 422 与 `if_match` 失配 412。

本分支提交前在 `feat/p2-t10` 上执行的全部必测命令（进程内加载 `F:\study\opportunity-pilot\.env` 后退出码均为 0）：

```text
python -I -B -X utf8 scripts/check_project.py
  → 校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项
uv lock --check
  → Resolved 42 packages in 1ms
uv sync --frozen --group dev
  → Checked 41 packages
uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  → All checks passed!
uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  → 46 files already formatted
uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  → Success: no issues found in 46 source files
uv run --frozen pytest -q -m "not postgres"
  → 97 passed, 45 deselected
PILOT_TEST_POSTGRES=1 uv run --frozen pytest -q
  → 142 passed
uv run --frozen alembic check
  → No new upgrade operations detected.
uv run --frozen python -X utf8 scripts/verify_postgres.py
  → 45 passed, 97 deselected；隔离验证完成，临时数据库已清理。
```

> 以上为 `feat/p2-t10` 提交前最终一次执行的精确输出（10 条命令退出码均为 0）。

## 6. 未验证项与边界

- W08–W13（T13 审批待办、T14 交付中心/下载）尚未实现，当前 `/web/**` 兜底返回 HTML 404；报价/匹配/方案/交付属 T11/T12/T14，W04 当前无真实报价摘要。
- 浏览器走查仅覆盖本机 Microsoft Edge 159 无头 1440×1200 桌面渲染；未验证其他浏览器内核、移动端响应式、屏幕阅读器/无障碍工具联动与客户端 JS 交互细节（`app.js` 动态增删行仅通过静态加载与自动化 HTML 断言覆盖，未做浏览器点击自动化）。
- 浏览器截图通过测试期本机回环临时反向代理注入 `Authorization: Bearer <测试 JWT>` 头实现，以规避无头 CLI 无法预设 Cookie 的限制；Cookie + CSRF 双提交路径由 `tests/integration/test_p2_web_t10.py` 的 TestClient 集成测试覆盖，产品代码未为此改动。
- 真实登录/身份供应商仍待接入（沿用 P2 契约，本地仅可临时签发测试 JWT）；客户、商机、目录、价表与演示有效期均为 `fixtures/park.json` / `PL-01` 合成演示数据（OD-02 仍 OPEN，非真实财务政策）。

**实接 / 替身 / 待接入声明**：W01–W07 页面、静态资源、JWT（Bearer/Cookie）、CSRF 双提交、表单幂等、HTML 错误页、真实 `uvicorn` + 真实 PostgreSQL 12 步走查与 6 张无头 Edge 截图均为**实接**；客户/商机/价表/演示有效期为 fixture **合成替身/演示配置**（OD-02 OPEN）；W08–W13（T13/T14）、真实报价/审批/交付（T11/T12/T14）、真实登录/身份供应商、其他浏览器与移动端走查为**待接入**。

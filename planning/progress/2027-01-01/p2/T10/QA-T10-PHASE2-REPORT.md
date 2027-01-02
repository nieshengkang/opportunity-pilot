# QA-T10 第二阶段完整报告（三切片汇合 + `/web/**` 集成 + 真实 uvicorn/浏览器截图 + T10 PR）

- **任务**：QA-T10 第二阶段（分支汇合、`/web/**` 自动化集成测试、AC9 真实运行走查截图归档、推送与 T10 PR）
- **分支**：`feat/p2-t10`（已推送 `origin/feat/p2-t10`）
- **基线**：`origin/feat/w1-p0-p1` @ `461bee95db5fa0c25905e701cd2ad23cad9e7461`（PR #1 合入）
- **合入切片**：
  - `T10-BE` @ `b984aecd68fa303c3485f00b5b4c0ce8482d5d91`（19 文件）
  - `T10-FE` @ `47692bd65fda1c8db33f9ae5c5981edf9279f794`（14 文件，全部 `src/pilot/web/**`）
  - `QA-T10` 第一阶段 @ `e1c55e6e3f21dc7edc6f978bda62b4a1e4d5ab7a`（3 个 `tests/**` 文件）
- **本阶段提交**：`4b8e437`（`Merge branch 'feat/p2-t10-fe' into feat/p2-t10`，零冲突）+ `7ea2107`（`test(T10-QA): add /web integration suite and real uvicorn browser walkthrough evidence`，8 文件新增）
- **T10 PR**：https://github.com/nieshengkang/opportunity-pilot/pull/2（base `feat/w1-p0-p1`，head `feat/p2-t10`；未合并、未轮询远端 CI）

## 1. 分支汇合与所有权核验

```text
$ git checkout -B feat/p2-t10 feat/p2-t10-qa
$ git merge --no-ff origin/feat/p2-t10-fe -m "Merge branch 'feat/p2-t10-fe' into feat/p2-t10"
  → 4b8e437，14 个 src/pilot/web/** 新文件，零冲突（与 tests/** 零重叠）
$ git rev-parse HEAD  → 7ea2107 后为 feat/p2-t10 最新提交
```

**整分支相对 `origin/feat/w1-p0-p1`（`461bee9`）文件清单共 44 个，全部在 T10 三切片白名单内（无行尾噪音文件、未改 P1 原测试、未触碰主控台账）**：
- `T10-BE` 19 个：`migrations/versions/0003_p2_sales_loop.py`、`pyproject.toml`、`uv.lock`、`src/pilot/adapters/{seed,tables}.py`、`src/pilot/api/{main,opportunities,requirements,responses}.py`、`src/pilot/application/{audit,context,errors,idempotency,opportunities,requirements,serialization,validation}.py`、`src/pilot/cli.py`、`src/pilot/config.py`
- `T10-FE` 14 个：`src/pilot/web/{__init__,forms,rendering,routes,security}.py` + `static/{app.css,app.js}` + 7 个 templates
- `QA-T10` 11 个：`tests/unit/test_p2_t10_unit.py`、`tests/integration/test_seed_p2.py`、`tests/integration/test_p2_requirements.py`、`tests/integration/test_p2_web_t10.py`（本阶段新增）；`planning/progress/2027-01-01/p2/T10/VERIFICATION.md` + 6 张真实运行 PNG（本阶段新增）

**本阶段实际暂存/提交仅 8 个文件**（`git diff --cached --name-only` 核验通过）：
- `tests/integration/test_p2_web_t10.py`
- `planning/progress/2027-01-01/p2/T10/01-opportunities-list.png`
- `planning/progress/2027-01-01/p2/T10/02-account-history.png`
- `planning/progress/2027-01-01/p2/T10/03-opportunity-detail.png`
- `planning/progress/2027-01-01/p2/T10/04-c03-missing-site-readers.png`
- `planning/progress/2027-01-01/p2/T10/05-requirement-confirmed.png`
- `planning/progress/2027-01-01/p2/T10/06-new-opportunity-form.png`
- `planning/progress/2027-01-01/p2/T10/VERIFICATION.md`

未修改 `src/**`、`migrations/**`、`pyproject.toml`、`uv.lock`、`WORK_STATE.md`、`planning/ISSUE_CATALOG.csv`、`docs/**` 等；工作树原有 16 个行尾噪音文件保持未暂存、未提交。新文件均 UTF-8 无 BOM + LF（PNG 为二进制）。

## 2. 新增 `/web/**` 集成测试（`tests/integration/test_p2_web_t10.py`，`@pytest.mark.postgres`）

10 个测试函数 / 10 个 pytest 用例，全部基于真实 PostgreSQL（随机租户隔离 + 真实 `TestClient(create_app(settings), follow_redirects=False)`），覆盖任务第 2 节全部要求：

| 测试函数 | 覆盖要点 |
|---|---|
| `test_web_static_assets_and_unknown_paths_return_html_404` | `/web/static/app.css`、`app.js` 200 且 `Content-Type` 精确（`text/css; charset=utf-8` / `application/javascript; charset=utf-8`）、`X-Content-Type-Options: nosniff`、内容与源文件一致；未知 `/web/**`（`/web/nope`、`/web/nope/deeper`、`/web/static/other.css`、POST `/web/nope`）返回 404 HTML 错误页（`<!doctype html>`、`not_found`、非 JSON） |
| `test_web_auth_requires_valid_jwt_and_renders_safe_html_errors` | 无令牌/非法 Bearer/非法 Cookie/过期 JWT → 401 HTML + `WWW-Authenticate: Bearer` + `X-Trace-ID`（32 hex），无 `Traceback`/路径/`SELECT`/令牌原值回显；停用成员 W01/W02 → 403 HTML `forbidden` |
| `test_web_csrf_double_submit_under_cookie_auth` | `pilot_access_token` Cookie GET 自动下发 `pilot_csrf`（`HttpOnly`、`Path=/web`、`SameSite=lax`）并注入隐藏 `csrf_token`（与 cookie 一致）；已有合法 cookie 不轮换；W03 缺 `csrf_token`/错 token/缺 `pilot_csrf` cookie 均 403 HTML 且 opportunities/messages/audit/idempotency 计数 0 增长；Cookie+正确 CSRF W03 303 成功；W07 缺 CSRF 403 且 0 需求行，Cookie+正确 CSRF `save_draft` 303 `?flash=draft_saved` 且落 1 行 DRAFT |
| `test_web_w01_w02_w03_create_replay_conflict_and_validation` | W02 非 `sales`（technical/finance/product_manager/停用）403 HTML；`sales` W02 200 含全部表单字段、32 hex `idempotency_key`、`csrf_token`；W03 非销售 POST 403 且 0 行；W03 含 `raw_request` → **303** `Location: /web/opportunities/{uuid}`，DB 商机（owner/title/ACME/`360000.00`/NEW）+ 1 条 `opportunity_messages` + `opportunity.create` 审计 + 幂等记录（`route='/v1/opportunities'`, `resource_id='-'`）；同 `idempotency_key` 同参重放同 303 且商机/消息/审计不增；异参 409 HTML `idempotency_conflict` 不增行；非法预算 `12.345` → 422 HTML 保留表单、高亮 `budget_incl_tax`（`is-invalid`/`aria-invalid="true"`、`value="12.345"`）、无新行；未知客户 404 HTML `not_found`；无原话表单创建 303 且 `opportunity_messages` 不增；W01 列表仅本人可见（同事/跨租户看不到）、`?account_id=ACME` 命中、`?account_id=NOPE` 200 空页、`?limit=0` 422 HTML `invalid_request` `limit` |
| `test_web_flash_whitelist_and_template_escaping` | `?flash=<script>alert(1)</script>` 在 W01 与 W04 均不被反射（`alert(1)`/原串不在 HTML、无 flash-stack）；`created`/`draft_saved`/`confirmed` 映射固定文案；未知 flash 忽略；商机标题 `<script>alert(9)</script>` 经 Jinja autoescape 转义为 `&lt;script&gt;...`（列表与详情均不出现裸脚本） |
| `test_web_w05_account_history_scope_and_tenant_isolation` | W05 `ACME` 历史页销售本人仅见本人商机（同租户同事 ACME 商机标题/ID 不出现）；同事页仅见自己；`BETA` 过滤正确；跨租户客户（其他租户机密客户名称 + 机密商机标题）访问返回 **200 空列表 HTML 页**且不泄露客户名称/商机标题；不存在客户 200 空页 |
| `test_web_w04_detail_and_w06_w07_permissions_for_assigned_approvers` | technical/finance 在 PENDING `review_tasks` 下：W04 200 含标题/摘要/`当前以受派查看身份访问`，但 `raw_request` 原话不出现、无 `/web/opportunities/{id}/requirements` 链接与“需求录入与确认”；W06 GET 与 W07 POST 一律 404 HTML 且 0 需求/审计；同租户非 owner 销售/product_manager/跨租户销售 GET/POST W06/W07 均 404；outsider W04 404；停用成员 W04 403；owner W04 200 含原话+需求入口+`暂无报价记录` 且无交付入口；技术任务置 `APPROVED` 后 W04 404（P1 `visible()` 零回归）、财务 PENDING 仍 200 且无原话；财务 W01 列表含可见商机摘要但不含原话 |
| `test_web_w07_save_draft_replay_and_conflict` | W06 初始页 200：只读原话/`message_id`、`if_match` 解码后 `"0"`、32 hex 幂等键、`csrf_token`、7 个 `fields.*` 输入与 `intent=save_draft|confirm`；W07 `intent=save_draft` → **303** `?flash=draft_saved`，DB `requirements` `rev=1 DRAFT`（`site_readers=[80,80,80]`、预算 `360000.00`、折扣 `0.080000`、`missing=[]`、`source_refs` 精确），审计 `requirement.draft_saved {opportunity_id, rev:1}`，幂等记录 `requirement.draft.create`/契约 route/`resource_id=opportunity_id`/`status_code=201`；跟随重定向页含“需求草稿已保存。”、`DRAFT`、`版本 v1`、`if_match="1"`；同键同参重放同 303 不增版本/审计/幂等行；同键异参 409 HTML `edit.html` + `idempotency_conflict` 不增版本 |
| `test_web_w07_c03_missing_site_readers_200_draft_then_confirm` | **C03 专项**：`readers_total=240`、`site_readers` 留空提交 `intent=confirm` → **HTTP 200** 渲染 `edit.html`：含“需求仍有缺项”、`各园区读头分布（site_readers）`、`系统需要追问`、`DRAFT`、`版本 v1`，无 `/web/quotes`/交付入口/“报价”；`if_match="1"`；隐藏 `idempotency_key` 已轮换为新 32 hex 且不同于提交键；DB 仅 1 行 `DRAFT`（`site_readers=null`、`missing=["site_readers"]`），`CONFIRMED`/`quotes`/`review_rounds`/`review_tasks` 均 **0**，审计仅 `requirement.draft_saved`（无 `confirmed`），幂等记录 `requirement.confirm` route 契约/`status_code=200`；用页面回填新键 + 多行 `fields.site_readers=80/80/80` + `if_match="1"` 再确认 → **303** `?flash=confirmed`，DB `rev=2 CONFIRMED`（`site_readers=[80,80,80]`、`missing=[]`、`confirmed_by=owner`、`confirmed_at` 非空），审计 `requirement.confirmed {opportunity_id, rev:2}`，`quotes`/`review_rounds`/`review_tasks` 仍 0；确认成功页含“需求已确认。”、`CONFIRMED`、`版本 v2`、`必填项齐全`、`if_match="2"` |
| `test_web_w07_discount_and_if_match_errors_keep_edit_page` | `discount_requested=0.1001`（confirm 与 save_draft、首次与已有草稿后）→ **HTTP 422** 渲染 `edit.html`，含 `discount_out_of_range`、“折扣超出允许范围”、高亮 `discount_requested`（`is-invalid`、保留 `value="0.1001"`），0 新增版本/审计/幂等记录；`if_match` 失配 `"0"`（最新为 1）→ **HTTP 412** 渲染 `edit.html`，含 `version_mismatch`、“数据版本已变化”，回填最新 `if_match="1"`，0 新增版本/审计 |

**结果**：`tests/integration/test_p2_web_t10.py` **10 passed**；合并后全量 **142 passed**（基线 33 + 第一阶段 99 + 本阶段 10）。未发现 `T10-FE` 或 `T10-BE` 契约偏差/缺陷（首次运行 2 个失败均为测试脚本自身问题：UUID 带短横线正则过严、TestClient cookie jar 跨请求残留，修复后全绿，不涉及产品代码）。

## 3. AC9 真实 `uvicorn` + 真实 PostgreSQL 页面走查与截图归档

完整记录见 `planning/progress/2027-01-01/p2/T10/VERIFICATION.md`；关键事实：

- **真实服务**：独立临时库 `pilot_ui_fae9e85a7c944bae93fe6644338cc63f`（`alembic upgrade head` 至 `0003_p2_sales_loop` + seed p1 16 行 + seed p2 9 行）＋真实子进程 `python.exe -m uvicorn pilot.api.main:app --host 127.0.0.1 --port 55688`（`/health/ready` 200）；PostgreSQL 16.16、Python 3.12.14。
- **浏览器**：本机 Microsoft Edge 159.0.4402.78 `--headless=new`（1440×1200、独立临时 profile、`--virtual-time-budget=3000`），通过测试期本机回环临时代理（`127.0.0.1:49803` → `55688`）注入临时签发的 `Authorization: Bearer <sales_1/t_demo JWT>` 加载真实 `/web/**` 与 `/web/static/app.css|app.js`（`uvicorn` 日志确认静态资源 200）；未改动产品代码，代理不落仓。
- **走查链路（12 步）**：W01 列表 → W02 表单 → W03 创建含原话（303 `Location: /web/opportunities/21f1d85d-94d0-4ae7-ab13-fed87b62fbfb`）→ W04 详情 → W01/W05 列表/客户历史 → W06 初始 → W07 C03 `readers_total=240` 缺园区（**200 DRAFT**）→ W04 状态 → W07 E03 补齐 `80/80/80`（**303 `?flash=confirmed`**）→ W06 确认成功页 → W04 确认后。
- **数据库核验**：C03 后 `requirements` 仅 1 行 DRAFT v1（`site_readers=null`、`missing=["site_readers"]`），CONFIRMED/quotes/review_rounds/review_tasks 均 0，审计 `opportunity.create {}` + `requirement.draft_saved {opportunity_id, rev:1}`；E03 后 `requirements` 两行只追加（rev1 DRAFT、rev2 CONFIRMED `site_readers=[80,80,80]`、`confirmed_by=sales_1`、`confirmed_at` 已写、`missing=[]`），quotes/review_rounds/review_tasks 仍 0，审计新增 `requirement.confirmed {opportunity_id, rev:2}`；商机 `21f1d85d-...fbfb` 的消息 `m-ui-001` 原话落库。
- **真实截图 6 张**（均逐张人工目检渲染完整，非 D03 原型、非错误页/空白页）：
  - `01-opportunities-list.png`（54,887 B）：W01 列表（新建商机 `m-ui-001` + 种子 `OP-001`）
  - `02-account-history.png`（58,537 B）：W05 `ACME · 商机历史`
  - `03-opportunity-detail.png`（77,825 B）：W04 详情（原话 + DRAFT v1 缺失 `site_readers`）
  - `04-c03-missing-site-readers.png`（117,103 B）：W07 C03 缺项拦截页（200 DRAFT、黄色缺项提示、无报价入口）
  - `05-requirement-confirmed.png`（115,827 B）：W07 确认成功页（flash“需求已确认。”、CONFIRMED v2、80/80/80）
  - `06-new-opportunity-form.png`（65,838 B）：W02 新建商机表单
- **清理验证**：代理与 `uvicorn` 进程已终止（端口 55688 / 49803 连接拒绝，无残留 `uvicorn` 进程）；临时库 `pilot_ui_fae9...` 已 `DROP ... WITH (FORCE)`，复查 `pg_database` 无 `pilot_ui_*` 残留；未影响开发库 `pilot`（仍为 `0003_p2_sales_loop`）。

## 4. 全套 10 条必测命令精确输出（在 `feat/p2-t10` 提交前执行，全部退出码 0）

> PostgreSQL 相关命令在进程内加载 `F:\study\opportunity-pilot\.env` 后运行（未复制入仓、未打印凭据）。

```text
$ python -I -B -X utf8 scripts/check_project.py
校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项                         [exit 0]

$ uv lock --check
Resolved 42 packages in 1ms                                                       [exit 0]

$ uv sync --frozen --group dev
Checked 41 packages                                                               [exit 0]

$ uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
All checks passed!                                                                [exit 0]

$ uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
46 files already formatted                                                        [exit 0]

$ uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
Success: no issues found in 46 source files                                       [exit 0]

$ uv run --frozen pytest -q -m "not postgres"
97 passed, 45 deselected in 1.37s                                                 [exit 0]

$ set -a; . /f/study/opportunity-pilot/.env; set +a; PILOT_TEST_POSTGRES=1 uv run --frozen pytest -q
142 passed in 27.40s                                                              [exit 0]

$ uv run --frozen alembic check           # 已加载 .env
No new upgrade operations detected.                                               [exit 0]

$ uv run --frozen python -X utf8 scripts/verify_postgres.py   # 已加载 .env
No new upgrade operations detected.
新增 16 行，已有记录保持不变。
新增 0 行，已有记录保持不变。
.............................................                                    [100%]
45 passed, 97 deselected in 28.97s
隔离验证完成，临时数据库已清理。                                                   [exit 0]
```

## 5. PR 与推送

- 分支推送：`git push -u origin feat/p2-t10`（仅推送 `feat/p2-t10`，未 push `main`/`develop`/`feat/w1-p0-p1`）。
- PR：#2 https://github.com/nieshengkang/opportunity-pilot/pull/2（`base: feat/w1-p0-p1`，`head: feat/p2-t10`，标题 `feat(p2): complete T10 opportunity & requirements loop and 0003 platform foundation`）；PR 描述（`--body-file`，仓库外 scratch `pr-body.md`）包含三切片范围、`0003` Schema/配置/Jinja2 锁文件披露、10 条必测命令精确结果、真实截图证据路径、`0003` 回滚方案、遗留边界与实接/替身/待接入声明。未合并 PR、未轮询远端 CI。

## 6. 遗留边界 / 未验证项

- T11–T14 的 `matches`/`proposals`/`quotes`/`revisions`/`reviews`/`decisions`/`artifacts`/`download` 与 W08–W13 页面尚未实现（`/web/**` 兜底 HTML 404；W04 当前无真实报价摘要/交付入口）。
- 不接 A1/A2 模型与口语抽取、不接文档/图谱检索、不实现 48h 超时/撤销（P3）。
- 无登录/发令牌端点与真实身份供应商；本地仅临时签发 JWT（截图走查通过临时回环代理注入 Bearer 头，Cookie+CSRF 由自动化集成测试覆盖）。
- 浏览器走查仅 Microsoft Edge 159 无头 1440×1200 桌面渲染；其他浏览器内核、移动端、屏幕阅读器与 `app.js` 动态增删行浏览器点击自动化未覆盖。
- `OD-02` 仍 OPEN：`fixtures/park.json`、`PL-01` 价表与演示有效期为合成演示数据/配置。

**一行声明（实接 / 替身 / 待接入）**：T10 三切片（`0003` 迁移、两阶段 Seed、5 项配置、E01–E03 `/v1`、W01–W07 页面/静态资源/JWT/CSRF/幂等/HTML 错误页、真实 `uvicorn` + 真实 PostgreSQL 走查与 6 张无头 Edge 截图）均为**实接**；客户/商机/目录/价表/演示有效期为 fixture **合成替身/演示配置**（OD-02 OPEN），测试 JWT 为本地临时签发；T11–T14 成交闭环与 W08–W13、真实登录/身份供应商、真实客户与生产部署为**待接入**。

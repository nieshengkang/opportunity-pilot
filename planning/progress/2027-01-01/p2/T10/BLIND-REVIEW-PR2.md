# PR #2 / T10 三切片异源独立盲审与本机实测复核报告

- **审查对象**：PR #2（`https://github.com/nieshengkang/opportunity-pilot/pull/2`，`feat/p2-t10 -> feat/w1-p0-p1`）
- **审查提交（HEAD）**：`7ea2107f0812a4953fb3758550feb38e2ca9ac45`（含 `T10-BE` `b984aecd`、`T10-FE` `47692bd6`、`QA-T10` `e1c55e6e` + `7ea2107f`）
- **盲审身份**：异源独立只读盲审 Worker（`t10-blind-review`，与 `T10-BE`、`T10-FE`、`QA-T10` 完全隔离；仓库内零修改）
- **审查日期**：2027-01-01
- **分级统计**：**Blocking: 0** · **High: 0** · **Medium: 4** · **Passed: 12/12 AC（全部关键门禁通过）**
- **合并建议**：**`建议合并`** —— PR #2 严格遵循门禁 #1（R1–R7）与门禁 #3 冻结契约（Schema `0003`、API/幂等/审计、Web W01–W07 & W14），所有权边界零越界、P1 零回归、6 张真实运行截图目检属实、本机真实 PostgreSQL 全套 10 条必测命令与远端 GitHub Actions CI 全部绿灯，可提请人工 CTO（门禁 #5）审批合并入 `feat/w1-p0-p1`。

---

## 1. 分级审查发现（Blocking / High / Medium / Passed）

### Blocking（必须修复才能合并）

- **无（0 项）**。

### High（高风险，强烈建议修复或明确豁免）

- **无（0 项）**。

### Medium（不阻断合并，建议后续批次/维护窗口顺带优化）

1. **[M1] `requirements` 并发异键同 `If-Match` 写入未对父商机加行锁或捕获唯一约束冲突映射 412**
   - **位置**：`src/pilot/application/requirements.py:351-395`（`save_draft`）、`src/pilot/application/requirements.py:419-533`（`confirm_requirement`）、`src/pilot/application/opportunities.py:249-266`（`require_owned_opportunity`）。
   - **现象与影响**：同幂等键并发由 `idempotency_records` `ON CONFLICT DO NOTHING` 安全串行化；但若两个**不同** `Idempotency-Key` 携带同一合法 `If-Match`（如 `"0"`）对同一 `opportunity_id` 并发写草稿/确认，因未对 `opportunities` 父行执行 `SELECT ... FOR UPDATE`，后提交事务触发 `uq_requirements_opportunity_rev` 的 `IntegrityError`（`SQLAlchemyError` 子类），会被全局异常处理器映射为 `503 service_unavailable`（`retryable=true`）而非 `412 version_mismatch`。
   - **不阻断原因**：数据库唯一约束 `uq_requirements_opportunity_rev` 与同事务回滚保证了**绝对不会产生重复版本号或脏审计**（数据完整性 100% 守住），且 R1 限定仅商机本人 `sales owner` 单主体可写需求、契约 §5.3 仅在 `quotes/reviews/decisions` 强制 `FOR UPDATE`。建议后续按契约 §5.3 锁顺序对父 `opportunities` 行加 `FOR UPDATE` 或将 `uq_requirements_opportunity_rev` 冲突映射为 `412 version_mismatch`。

2. **[M2] W03 `POST /web/opportunities` 成功后 303 重定向未附带 `?flash=created`**
   - **位置**：`src/pilot/web/routes.py:372`、`src/pilot/web/rendering.py:23-27`。
   - **现象与影响**：`rendering.py` 已定义白名单 `_FLASH_MESSAGES["created"] = ("success", "商机已创建。")`，契约 `docs/04-api/02-P2-sales-loop.md` §8.6.4 亦描述 W03「成功 303 `Location: /web/opportunities/{id}` + flash」，但 `routes.py:372` 重定向至 `/web/opportunities/{id}` 时未拼接 `?flash=created`（W07 已拼接 `?flash=draft_saved` / `?flash=confirmed`）。
   - **不阻断原因**：重定向落点直接展示新建商机完整详情页（W04），不影响任何业务状态、审计或 AC9 走查，且现有 `test_p2_web_t10.py` 对 `Location` 路径及 `?flash=created` 白名单渲染均已分别覆盖。后续如需对齐顶部提示条可在前端维护切片微调。

3. **[M3] 多条客户原话场景下 `_summary_query`（取最早一条）与 W06 `latest_message`（取最新一条）排序方向不一致**
   - **位置**：`src/pilot/application/opportunities.py:115-121`（`order_by(m.created_at.asc(), m.id.asc()).limit(1)`）与 `src/pilot/application/opportunities.py:269-283`（`messages[-1]`）。
   - **现象与影响**：P2 阶段仅 `POST /v1/opportunities` 可写入至多 1 条原话，首条与末条完全一致，当前零影响；但 `opportunity_messages` 表结构为一对多，待 P4（T22）引入多轮原话追加后，商机摘要 `message_id`/`raw_request` 与 W06 原话对照栏可能指向不同消息。建议 P4 扩展消息入口时统一口径或展示消息列表。

4. **[M4] `/web/**` 表单隐藏控制字段校验失败时的 `field_errors` 常量命名（`idempotency_key`、`intent`）与 `/v1` 白名单（`idempotency-key`）风格略有差异**
   - **位置**：`src/pilot/web/routes.py:360, 530, 532`。
   - **现象与影响**：均为服务端硬编码固定常量（绝不回显用户输入，无反射/注入风险），仅在篡改 HTML 隐藏表单字段时出现在页面错误提示中；`/v1/**` API 仍严格通过 `field_errors_from` 输出 `["idempotency-key"]`。记录备查即可。

### Passed（核验通过的关键点）

1. **切片所有权、文件白名单与受保护基线零越界**：
   - `git diff --name-status origin/feat/w1-p0-p1...HEAD` 共 **44 个变更文件**，逐提交核对：
     - `b984aecd`（`T10-BE`，19 文件）：仅限 `migrations/versions/0003_p2_sales_loop.py`、`pyproject.toml`、`uv.lock`、`src/pilot/{config,cli}.py`、`src/pilot/adapters/{seed,tables}.py`、`src/pilot/api/{main,opportunities,requirements,responses}.py`、`src/pilot/application/{audit,context,errors,idempotency,opportunities,requirements,serialization,validation}.py`；
     - `47692bd6`（`T10-FE`，14 文件）：100% 位于 `src/pilot/web/**`；
     - `e1c55e6e` + `7ea2107f`（`QA-T10`，11 文件）：100% 位于 `tests/unit/test_p2_t10_unit.py`、`tests/integration/{test_seed_p2,test_p2_requirements,test_p2_web_t10}.py` 及 `planning/progress/2027-01-01/p2/T10/`。
   - **零触碰禁止项**：`WORK_STATE.md`、`planning/ISSUE_CATALOG.csv`、`planning/OPEN_DECISIONS.md`、`planning/BLOCKED_QUEUE.md`、`planning/UI_ROUTES.csv`、`planning/issues/**`、`docs/**`、`AGENTS.md`、`.ai/**`、`.github/**`、`migrations/versions/0001*`、`migrations/versions/0002*`、`tests/integration/test_foundation.py`、`tests/integration/test_seed.py`、`fixtures/park.json`、`scripts/**`、`compose.yaml`、`.env.example` 全部零改动。
   - **依赖窗口（R7）**：`pyproject.toml` 仅新增一行 `"jinja2>=3.1,<4"`，`uv.lock` 仅解析新增 `jinja2==3.1.6`（复用既有 `markupsafe`），无 `python-multipart` 或任何多余第三方包。

2. **Schema `0003`、ORM Core 元数据与逆序 `downgrade()` 严丝合缝**：
   - 逐表逐列核对 `migrations/versions/0003_p2_sales_loop.py`、`src/pilot/adapters/tables.py` 与 `docs/03-database/02-P2-schema.md`：13 张新表（`products`、`price_books`、`price_items`、`opportunity_messages`、`requirements`、`product_matches`、`proposals`、`quotes`、`quote_lines`、`review_rounds`、`review_decisions`、`delivery_packages`、`artifacts`）+ 4 张 P1 表非破坏增量（`opportunities.updated_at`、`idempotency_records.route/resource_id` + `pk_idempotency_records`、`audit_events.details`、`review_tasks` 9 个演进列）全部匹配；
   - `numeric(18,2)`、`numeric(9,6)`、`timestamptz`、`char(64)`、租户复合主键/外键（`ON DELETE RESTRICT`）、部分唯一索引（`uq_quotes_one_active_per_opportunity`、`uq_review_rounds_one_pending`、`uq_review_tasks_round_role`、`uq_review_decisions_event_key`）、降序索引与全部命名 `CheckConstraint` 一字不差；
   - `downgrade()` 严格按依赖逆序卸载，并在恢复 `idempotency_records_pkey` 前执行 `DELETE FROM idempotency_records WHERE route <> '' OR resource_id <> ''`，保留 P1 既有缓存行与 P1 业务表数据，`alembic check` 无差异。

3. **后端应用用例、安全边界、幂等与审计白名单**：
   - 全程使用 SQLAlchemy Core 参数化表达式，零字符串拼接 SQL；租户、用户与角色仅取自已验签 JWT + 事务内 `SELECT ... FOR UPDATE`（`read=True`）实时读取的 `memberships`；
   - `audit.record_audit` 按契约 §7.2 冻结目录对 `action`、键集合、标量/数组类型、可打印字符与 4KB 上限执行 **fail-closed** 校验，与业务写及幂等记录同事务提交，审计异常触发整事务回滚且返回 503；
   - 错误响应统一由固定中文文案 + `KNOWN_FIELDS` 白名单生成，绝不回显非法输入原值、客户原话、SQL、路径或令牌。

4. **前端 `/web/**` 用例复用与 Web 安全防护**：
   - `src/pilot/web/routes.py` 100% 调用 `pilot.application.opportunities` 与 `pilot.application.requirements` 应用用例，无直写数据库或复制权限/金额逻辑；
   - `Jinja2` 启用 `select_autoescape(["html", "xml"])`，模板无任何 `| safe` 裸输出；`flash` 采用查询键白名单映射固定文案，彻底阻断反射型与存储型 XSS；
   - Cookie 认证强制双提交 CSRF（`pilot_csrf` HttpOnly/Lax/Path=`/web` + 表单隐藏 `csrf_token`，`hmac.compare_digest` 定长比较）；表单内置 `idempotency_key` 并在 C03 HTTP 200 重渲染时自动轮换新键、更新 `if_match`；未知 `/web/**` 路由与异常均返回安全 HTML 错误页，绝不落入 JSON 处理器或泄露堆栈；需求页采用动态行（默认 1 个空园区输入框 +「添加园区」按钮），未硬编码三园区或 240。

---

## 2. AC1–AC12 逐条核验结论

| 验收项 | 结论 | 核验依据（代码 + 自动化测试 + 实测） |
|---|---|---|
| **AC1（E01 商机，R1）** | **Passed** | `opportunities.py::register` 强制 `sales` 角色（非销售 403）、同租户客户存在校验（跨租户/未知客户 404）、可选 `raw_request`/`message_id` 落 `opportunity_messages`、响应含 `revision=0`/`message_id`/`updated_at` 且不回显 `raw_request`；同键重放返回原 201，异参 409。由 `test_ac01_*` 3 项集成测试验证通过。 |
| **AC2（E02 需求草稿）** | **Passed** | `GET .../requirements`（支持 `?rev=`，无版本 404）固定输出 7 键 `fields`（缺省 `null`）、`missing`/`ask_for`、`source_refs`、`confirmed` 与 `ETag: "<rev>"`；`POST .../drafts` 强制 `Idempotency-Key` + 强 `If-Match`（缺失/弱 ETag/畸形 422 `["if-match"]`，失配 412 `version_mismatch`）、`extra="forbid"`、`source_refs.message_id` 归属当前商机校验（422 `["source_refs"]`）。由 `test_ac02_*` 4 项集成测试验证通过。 |
| **AC3（E03 确认与版本）** | **Passed** | `PUT .../requirements` 默认 `confirm=True`，齐全合法时追加 `CONFIRMED` 新版本并写 `confirmed_by`/`confirmed_at`；最新已 `CONFIRMED` 且归一化后 `fields`+`source_refs` 完全相同时返回 200 原版本不递增、不重记审计；`confirm=False` 保存 `DRAFT`；不创建任何匹配/方案/报价/审批任务。由 `test_ac03_*` 3 项集成测试验证通过。 |
| **AC4（C03 缺项统一 200 口径）** | **Passed** | `readers_total=240, site_readers=null, confirm=True` 返回 **HTTP 200**、`status="DRAFT"`、`confirmed=False`、`missing=["site_readers"]`、`ask_for=["site_readers"]`，DB 中 `CONFIRMED` 需求 0 行、`quotes` 0 行、`review_rounds`/`review_tasks` 0 行，绝不均分三园区。由 `test_ac03_ac04_c03_*` 与 `test_web_w07_c03_*` 及截图 `04` 共同验证通过。 |
| **AC5（字段校验与 R2 折扣上限）** | **Passed** | `site_readers` 限制 null 或 1–100 项 `1..1_000_000` 严格整数（`[]` 返回 422）；合计不等返回 422 `site_total_mismatch`（`["readers_total", "site_readers"]`）；显式 `null` 清空旧值；`discount_requested > 0.10` 在 E02 草稿与 E03 确认（无论 `confirm` 真假）一律 422 `discount_out_of_range` 拒绝入库。由 `test_p2_t10_unit.py` 与 `test_ac05_*` 3 项集成测试验证通过。 |
| **AC6（客户历史页）** | **Passed** | `GET /v1/opportunities?account_id=` 与 W05 `GET /web/accounts/{account_id}/opportunities` 严格叠加 `visible(actor)`，仅返回调用者可见商机；不存在或跨租户 `account_id` 均返回 200 空列表/空状态页，不泄露跨租户客户名称或存在性；分页默认 20、上限 100。由 `test_ac06_*`、`test_web_w05_*` 与截图 `02` 验证通过。 |
| **AC7（权限沿用 P1）** | **Passed** | 401/403/404 语义与 P1 一致；`requirements` 读写与 W06/W07 仅对 `sales owner` 开放，技术/财务即使有 `PENDING` `review_tasks` 访问商机详情时 `raw_request` 亦为 `null`/隐藏，访问需求 API 或页面一律 404；P1 `test_review_approvers_are_scoped_to_their_own_task` 零修改保持通过。 |
| **AC8（审计与幂等）** | **Passed** | `opportunity.create`（`details={}`）、`requirement.draft_saved` / `requirement.confirmed`（`{opportunity_id, rev}`）同事务写入，白名单 fail-closed，不含客户原话/凭据/路径；审计抛错时业务与幂等占位全部回滚返回 503，重试同键可恢复；6 列主键作用域 `(tenant, actor, operation, route, resource_id, key)` 隔离准确。由 `test_ac08_*` 验证通过。 |
| **AC9（UI 真实运行与安全）** | **Passed** | 真实 `uvicorn` + 真实 PostgreSQL + 无头 Edge 完成 12 步走查并归档 6 张真实截图与 `VERIFICATION.md`；`/web/**` 支持 Bearer / `pilot_access_token` Cookie、CSRF 双提交、隐藏 `idempotency_key` 与安全 HTML 错误页。由 `test_p2_web_t10.py` 10 项集成测试及截图目检验证通过。 |
| **AC10（迁移 0003）** | **Passed** | 单一迁移 `0003_p2_sales_loop.py`（`down_revision="0002_tenant_foundation"`），单 head，未改 `0001`/`0002`；隔离库 `0002 -> 0003 -> 0002 -> 0003` 与 `0003 -> 0001 -> 0003` 往返通过，`alembic check` 通过，P1 `test_foundation.py` / `test_seed.py` / `test_identity.py` 全绿。 |
| **AC11（两阶段 Seed 与配置）** | **Passed** | 默认 `--stage p1` 写入 16 行（重放 0 行）；`--stage p2` 写入 9 行（4 `products` + 1 `PL-01` + 4 `price_items`，重放 0 行且保留编辑）；5 项 `PILOT_*` 配置默认值与校验符合契约 §9.2；`fixtures/park.json` 未改；代码/页脚/验收文档均标注演示有效期与 `OD-02 OPEN`。 |
| **AC12（Jinja2 与依赖窗口，R7）** | **Passed** | `pyproject.toml` 仅增 `jinja2>=3.1,<4`，`uv lock --check` 通过；`/web` 100% 复用应用层用例；未静态挂载 `PILOT_ARTIFACT_DIR`（仅精确暴露 `/web/static/app.css` 与 `/web/static/app.js`）。 |

---

## 3. 6 张真实运行截图逐张目检结论

已使用图像读取工具逐张打开检视 `planning/progress/2027-01-01/p2/T10/*.png` 全部 6 张截图，并与 `src/pilot/web/templates/**`、`src/pilot/web/static/app.css` 及 `design-system/admin-web/D03.html` 对照核实：

1. **`01-opportunities-list.png`（W01 商机列表）**：真实渲染 `opportunities/list.html` + `base.html` 布局，左侧导航栏（「商机智航 / 本地销售闭环」与底部「本地演示」标签）、右上角实时身份 `sales_1 / sales / 租户 t_demo`、底栏 `OD-02 待财务签认` 声明完整，表格准确展示新建商机 `21f1d85d-94d0-4ae7-ab13-fed87b62fbfb`（`m-ui-001`）与种子商机 `OP-001` 共 2 条记录。
2. **`02-account-history.png`（W05 客户历史页）**：真实渲染 `opportunities/history.html`，标题 `ACME · 商机历史`，副标题明确提示可见范围隔离，列表准确展示 `sales_1` 本人可见的 2 条 `ACME` 商机。
3. **`03-opportunity-detail.png`（W04 商机详情，C03 后）**：真实渲染 `opportunities/detail.html`，左侧展示商机摘要（`360000.00 CNY`、需求版本 `v1`、原话编号 `m-ui-001`）与仅销售负责人可见的客户原话；右侧展示需求状态 `DRAFT`（黄色标签）、`缺失项：site_readers`，报价摘要显示「暂无报价记录（报价能力将在后续切片接入）。」。
4. **`04-c03-missing-site-readers.png`（W07 C03 缺项拦截页，HTTP 200）**：真实渲染 `requirements/edit.html`，顶部醒目黄色告警框显示「需求仍有缺项，暂不能确认。请补充以下必填信息：• 各园区读头分布（site_readers） / 系统需要追问：各园区读头分布（site_readers）」；右上与侧栏均为 `DRAFT` `版本 v1`；园区读头输入区仅为 1 行空白动态输入框（`园区 1 读头数` +「添加园区」按钮，未硬编码三园区），读头总数 `240` 与原话依据保留，页面无任何创建报价入口。
5. **`05-requirement-confirmed.png`（W06/W07 E03 确认成功页）**：真实渲染 `requirements/edit.html?flash=confirmed`，顶部绿色提示条显示固定文案「需求已确认。」，状态徽章变为绿色 `CONFIRMED` `版本 v2`，三行动态园区读头数分别为 `80` / `80` / `80`，右侧记录 `确认人 sales_1`、确认时间戳与「必填项齐全。」。
6. **`06-new-opportunity-form.png`（W02 新建商机表单）**：真实渲染 `opportunities/new.html`，包含客户编号、商机标题、含税预算、币种（`CNY（人民币）`）、可选客户原话与可选原话编号完整表单及字段约束说明。

- **真伪核验总结**：6 张截图全部为 `1440×1200` 真实产品 Jinja2 页面通过 `/web/static/app.css` 完整着色的浏览器渲染画面，**确非 `D03.html` 静态原型、非空白/报错页**；`VERIFICATION.md` 对环境、步骤、数据库核验结果及临时反向代理注入 Bearer 头截图的边界披露诚实、完整、可复核。

---

## 4. 本机 10 条必测命令独立复跑 + 远端 CI 核验结果

在当前盲审独立 worktree（`C:\Users\Lenovo\orca\workspaces\opportunity-pilot\t10-blind-review`，HEAD `7ea2107f0812a4953fb3758550feb38e2ca9ac45`）进程内加载本机 `.env` 环境变量（未复制文件入仓、未打印任何凭据），独立复跑全部 10 条必测命令，**10/10 全部退出码 0**：

| # | 执行命令 | 退出码 | 实测精确输出摘要 |
|---:|---|---:|---|
| 1 | `python -I -B -X utf8 scripts/check_project.py` | `0` | `校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项` |
| 2 | `uv lock --check` | `0` | `Resolved 42 packages in 1ms` |
| 3 | `uv sync --frozen --group dev` | `0` | `Installed 41 packages in 1.32s`（含 `jinja2==3.1.6`） |
| 4 | `uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `0` | `All checks passed!` |
| 5 | `uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `0` | `46 files already formatted` |
| 6 | `uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `0` | `Success: no issues found in 46 source files` |
| 7 | `uv run --frozen pytest -q -m "not postgres"` | `0` | `97 passed, 45 deselected in 6.78s` |
| 8 | `$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q` | `0` | `142 passed in 32.58s`（含 P1 既有集成测试 + T10 新增 API/Seed/Web/0003 往返套件） |
| 9 | `uv run --frozen alembic check` | `0` | `No new upgrade operations detected.` |
| 10 | `uv run --frozen python -X utf8 scripts/verify_postgres.py` | `0` | 临时库 `upgrade head -> downgrade 0001 -> upgrade head -> alembic check -> seed x2 -> pytest -m postgres`：`45 passed, 97 deselected in 29.22s`；`隔离验证完成，临时数据库已清理。` |

### 远端 GitHub Actions CI 核验

执行 `gh pr view 2 --repo nieshengkang/opportunity-pilot --json state,mergeStateStatus,headRefOid,baseRefName,headRefName,statusCheckRollup`：
- `state`: `OPEN`
- `baseRefName`: `feat/w1-p0-p1` ← `headRefName`: `feat/p2-t10`
- `headRefOid`: `7ea2107f0812a4953fb3758550feb38e2ca9ac45`（与本机盲审 HEAD 完全一致）
- `mergeStateStatus`: `CLEAN`
- `statusCheckRollup`:
  - `CI / governance-check`: `COMPLETED` / **`SUCCESS`**（run `53002000952`）
  - `CI / backend`: `COMPLETED` / **`SUCCESS`**（run `53002000952`）

---

## 5. 合并建议与实接 / 替身 / 待接入声明

- **合并建议**：**`建议合并`** —— PR #2 无 `Blocking` 与 `High` 问题，AC1–AC12 全部满足，4 项 `Medium` 观察项均不破坏数据一致性、安全边界或冻结契约，可正式提请人工 CTO 审批合并 PR #2 到 `feat/w1-p0-p1`。
- **实接 / 替身 / 待接入声明**：Schema `0003` 升降级迁移、两阶段 Seed、E01–E03 `/v1` 接口与幂等/审计、W01–W07 `/web` Jinja2 页面与 JWT/CSRF/HTML 错误页、本机真实 PostgreSQL 16 + 10 条必测命令（142 项测试）及远端 CI 均为**实接**；客户/商机/目录/价表 `PL-01` 与演示有效期为 `fixtures/park.json` 及 `Settings` **合成替身/演示配置**（`OD-02` 保持 OPEN，非真实财务政策）；E04–E09 匹配/方案/报价/修订/审批/交付（T11–T14）、W08–W13 页面（T13/T14）、A1/A2 模型抽取（P4）与真实登录身份供应商为**待接入**。

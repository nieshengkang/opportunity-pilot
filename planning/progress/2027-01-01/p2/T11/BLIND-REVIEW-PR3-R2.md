# PR #3 / T11 返工提交 `b9746d0` 第二轮独立盲审复核报告（只读）

- **审查对象**：PR #3（`https://github.com/nieshengkang/opportunity-pilot/pull/3`，`feat/p2-t11 -> feat/w1-p0-p1`）
- **审查提交**：
  - 最新 HEAD：`b9746d0e0df73a30a3c7e1c80770ff70fe4eb95d`（`test(T11-QA): close blind-review H1/M1/M5 gaps on E06 permissions and audit rollback`，仅改动 2 文件）
  - 第一轮盲审 HEAD：`80bdc5d7a8918a9197cd5ac513528b2a3f4738f1`（`test(T11-QA): add domain unit and PostgreSQL E04-E06 acceptance suites`）
  - 后端切片提交：`9ccba506f34ee23230ae9fd6b109af1c491d4ae3`（`feat(T11-BE): add pure domain pricing, K1 catalog/proposals and E04-E06 quote APIs`）
  - 对比基线：`origin/feat/w1-p0-p1`（`939b52083736cec89ea0aea6eb9d9f98343e7751`）
- **审查角色**：全新独立只读盲审 Worker（`t11-blind-review-r2`，未修改仓库内任何文件，未 commit/push/approve/merge）
- **对照基准**：第一轮盲审报告 `F:\study\opportunity-pilot\planning\progress\2027-01-01\p2\T11\BLIND-REVIEW-PR3-R1.md`、`AGENTS.md`、`planning/issues/T11.md`、`docs/01-prd/10-P2范围与规则人工裁决补充-v1.0.md`、`docs/03-database/02-P2-schema.md`、`docs/04-api/02-P2-sales-loop.md`

---

## 一、最新分级统计与合并建议

| 级别 | R1 数量 | R2 最新数量 | 变化与摘要 |
|---|---:|---:|---|
| **Blocking** | 0 | **0** | 零阻断级缺陷 |
| **High** | 1 | **0** | `H1` **已彻底清零**（E06 写接口直接权限/缺幂等键/同键异参集成断言及 DB 0 写入/不增行核验全部补齐，`VERIFICATION.md` AC10 表述已同步实事求是） |
| **Medium** | 5 | **2（均为 R1 既有跨任务非阻断留痕；本轮新引入 0 项）** | `M1`、`M2`、`M5` **全部闭环清零**；仅保留 R1 既有的后端非阻断留痕 `M3`（`pricing.py` 负极小值格式化，T11 无负值，留给 T12 差额复用前调整）与 `M4`（`controllers_by_site([])` 领域空数组收口与 `GET /v1/quotes/{id}` 留给 T13 的 `review_progress`/懒过期衔接点），返工提交 `b9746d0` 严格零触碰 `src/**` |
| **Passed** | 全核验项通过（除 H1） | **全核验项通过** | 返工白名单严格 2 文件、整条 PR 保持 20 白名单文件、零越权修改、零新引入缺陷、`H1/M1/M2/M5` 逐项验证到位、10 条必测命令本机独立复跑全绿、远端 GitHub Actions CI 对 `b9746d0` 全绿、开发库洁净零残留 |

**明确合并建议**：**`建议批准合并（Ready to Merge）`** — PR #3 当前 `Blocking = 0`、`High = 0`，第一轮盲审指出的 `H1/M1/M2/M5` 全部真实闭环、10 条本机实测与远端 CI 全绿，满足 `AGENTS.md` §5 Definition of Done，建议提请人工 CTO 批准并合并至 `feat/w1-p0-p1`（`M3`/`M4` 与 §2.2.2 契约文档同步记入后续窗口处理，不阻断本次合并）。

---

## 二、逐项复核核验结论

### 1. 返工白名单与零越界核验：**Passed**

- `git rev-parse HEAD` = `b9746d0e0df73a30a3c7e1c80770ff70fe4eb95d`（与远端 `origin/feat/p2-t11` 及 PR #3 `headRefOid` 完全一致）。
- `git diff --name-status 80bdc5d..HEAD` 精确仅改动 **2 个 QA 白名单文件**（`+160 / -18` 行）：
  - `M planning/progress/2027-01-01/p2/T11/VERIFICATION.md`
  - `M tests/integration/test_p2_quoting.py`
- `git diff --name-status origin/feat/w1-p0-p1...HEAD` 仍为精确 **20 个白名单文件**（14 个 `T11-BE` `src/pilot/**` + 6 个 `QA-T11` `tests/**` 与 `VERIFICATION.md`）。
- 确认 `80bdc5d..HEAD` 零触碰 `src/**`、`migrations/**`、`pyproject.toml`、`uv.lock`、既有 P1/T10 测试、受保护文档/台账；整条 PR 零触碰 `src/pilot/web/**`、`migrations/**`、`pyproject.toml`、`uv.lock`、既有测试与受保护文件。

### 2. `H1` 清零核验（High → **Closed / Passed**）

核验对象：`tests/integration/test_p2_quoting.py` 新增用例 `test_e06_quotes_create_permissions_missing_key_and_idempotency_conflict`（直接请求 `POST /v1/opportunities/{opportunity_id}/quotes`）：

| 核验子项 | 实际代码断言核验 | 结论 |
|---|---|---|
| 未认证 `401 unauthorized` + `WWW-Authenticate: Bearer` | 直接 `case.client.post(f"{BASE}/{opp}/quotes", headers={"Idempotency-Key": uid()}, json=payload)`，`assert_error(unauth, 401, code="unauthorized")` 且 `assert unauth.headers["WWW-Authenticate"] == "Bearer"` | **通过** |
| 非销售与停用角色 `403 forbidden`（DB 0 写入） | 遍历 `case.technician`, `case.accountant`, `case.manager`, `case.disabled` 全部断言 `403 forbidden` | **通过** |
| 同租户非 owner 与跨租户 `404 not_found`（DB 0 写入） | 遍历 `case.colleague` 与跨租户 `case.outsider`（C07）全部断言 `404 not_found` | **通过** |
| 缺 `Idempotency-Key` `422 invalid_request` `["idempotency-key"]` | `case.post_quote(opp, payload, actor=case.owner, with_key=False)` 断言 `422 invalid_request` 且 `fields=["idempotency-key"]`；紧随断言 `tenant_count(t.quotes, opportunity_id=opp) == 0`、`tenant_count(t.quote_lines) == 0`、`audits_for("quote.created", opp) == []`、`quote.create` 幂等记录 `== []` | **通过** |
| 同键异参 `409 idempotency_conflict` 且 DB 不增行 | 首次创建 `201` 后记录 `quote_count_before`/`line_count_before`/`audit_count_before`/`idempotency_count_before`，以同一 `key` 提交修改折扣（`discount="0.10"`）断言 `409 idempotency_conflict`，并断言 `quotes`、`quote_lines`、`audit_events`、`idempotency_records` 行数全部不变、`rev == 1`、`quote.created` 审计仍为 1；随后验证同键同参仍可重放 `201` 且响应体一致、行数不变 | **通过** |

### 3. `M1`、`M2`、`M5` 清零核验（Medium → **Closed / Passed**）

- **`M1`（已闭环）**：
  - 独立 Python 脚本扫描 `planning/progress/2027-01-01/p2/T11/VERIFICATION.md` 全部 9 处相对 Markdown 链接（含顶部修复为 5 级 `../../../../../` 的 4 处文档链接与 5 处测试文件链接），**全部存在、`Broken links: 0`**。
  - `pytest --collect-only` 独立核对 5 个新增测试文件用例数：`test_p2_pricing.py` (32) + `test_p2_content_hash.py` (8) + `test_p2_reference_data.py` (6) + `test_p2_states.py` (5) + `test_p2_quoting.py` (16) = **67（51 单测 + 16 集成）**，与 `VERIFICATION.md` 表格、命令计数（`148 passed, 61 deselected` / `209 passed` / `61 passed, 148 deselected`）100% 实事求是一致。
  - `VERIFICATION.md` §2 AC10 已改为逐端点精准列明 E04、E05、E06 与 `GET /v1/quotes/{id}` 实测用例及审计故障回滚用例，无过度宣称。
- **`M2`（已闭环；§2.2.2 契约文档补录作为后续窗口例行事项）**：
  - 通过 `gh pr view 3 --repo nieshengkang/opportunity-pilot --json body` 核对：PR #3 线上描述已在 `## 契约与接口披露` 首位显式披露 `GET /v1/opportunities/{opportunity_id}` 向后兼容追加 `latest_quote_summary`（含对象字段 `{quote_id, revision, status, gross_total, discount_rate, can_submit, valid_until}`、无报价为 `null`、仅 `sales owner` 可见、非 owner/受派审批人返回 `null`）。
  - PR 描述同步更新了返工提交 SHA `b9746d0e0df73a30a3c7e1c80770ff70fe4eb95d`、盲审返工说明（H1/M1/M5）及最新测试计数（16 集成 / 67 新增 / 148 / 209 / 61）。
- **`M5`（已闭环）**：
  - 核对 `tests/integration/test_p2_quoting.py` 第 576–585 行：重复的 `assert records[0]["actor_id"] == case.owner` 已清除，仅保留一处有效断言。
  - 核对新增用例 `test_e04_and_e05_audit_failure_rolls_back_rows_and_idempotency`（第 1793–1859 行）及 `src/pilot/application/catalog.py` 调用方式（`from pilot.application import audit, idempotency` + `audit.record_audit(...)`）：
    - `patch("pilot.application.audit.record_audit", side_effect=SQLAlchemyError("private-audit-detail"))` 真实拦截 E04 (`match.created`) 与 E05 (`proposal.created`) 的事务内审计写入；
    - 均断言 `503 service_unavailable`、`retryable is True`、响应文本不泄露 `"private-audit-detail"`、`product_matches`/`proposals` 0 行、审计 0 行、对应 `operation` 幂等记录 0 行；
    - 撤除注入后同一 `Idempotency-Key` 重试均返回 `201` 且精确落库 1 业务行 + 1 审计 + 1 幂等记录。

### 4. R1 既有非阻断留痕状态（`M3`、`M4`）

- **`M3`（非阻断，沿用留痕）**：`src/pilot/domain/pricing.py` 中 `format_money`/`format_rate` 先判 `amount == 0` 再舍入，对负极小值会输出 `"-0.00"`；T11 全部金额/税率/折扣均为非负值不会触发，留给 T12 `Comparison` 有符号差额复用前调整。
- **`M4`（非阻断，沿用留痕）**：领域层 `controllers_by_site([])` 未拒绝空序列（API 层已拦截）；`GET /v1/quotes/{id}` 当前固定返回 `review_progress: None` 且未执行 `valid_until` 同步懒过期（符合 T11 范围边界，衔接 T13 实现）。

---

## 三、本机全套 10 条必测命令独立复跑结果 + 远端 CI 核验

在独立只读盲审工作树 `C:\Users\Lenovo\orca\workspaces\opportunity-pilot\t11-blind-review-r2`（`HEAD = b9746d0e0df73a30a3c7e1c80770ff70fe4eb95d`）进程内加载 `F:\study\opportunity-pilot\.env`（未复制文件、未打印凭据）后，独立连续执行全部 10 条必测命令，**10/10 退出码均为 0**：

| # | 命令 | 退出码 | 独立复跑精确结果 |
|---:|---|---:|---|
| 1 | `python -I -B -X utf8 scripts/check_project.py` | 0 | `校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项` |
| 2 | `uv lock --check` | 0 | `Resolved 42 packages in 2ms` |
| 3 | `uv sync --frozen --group dev` | 0 | `Installed 41 packages in 1.64s`（新建隔离 `.venv`） |
| 4 | `uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | 0 | `All checks passed!` |
| 5 | `uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | 0 | `61 files already formatted` |
| 6 | `uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | 0 | `Success: no issues found in 61 source files` |
| 7 | `uv run --frozen pytest -q -m "not postgres"` | 0 | `148 passed, 61 deselected in 7.48s` |
| 8 | `$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q` | 0 | `209 passed in 48.93s` |
| 9 | `uv run --frozen alembic check` | 0 | `No new upgrade operations detected.` |
| 10 | `uv run --frozen python -X utf8 scripts/verify_postgres.py` | 0 | `No new upgrade operations detected.`；seed `16 / 0`；`61 passed, 148 deselected in 41.66s`；`隔离验证完成，临时数据库已清理。` |

**复跑后环境洁净度核验**：
- 仓库工作树：`git diff --ignore-cr-at-eol --stat` 与 `git ls-files --others --exclude-standard` 均为空（仅 Windows `core.autocrlf=true` 带来的只读行尾提示，零文件修改、零未跟踪文件）。
- 本机 PostgreSQL 16 开发库：`tenants=2, users=6, opportunities=1, quotes=0, quote_lines=0, product_matches=0, proposals=0, audit_events=0, idempotency_records=0`，`pg_database` 中 `pilot_%` 临时库数量 `0`。

**远端 GitHub Actions CI 核验**（`gh pr view 3 --repo nieshengkang/opportunity-pilot --json headRefOid,state,mergeStateStatus,statusCheckRollup`）：
- PR 状态：`OPEN`，`mergeStateStatus`：`CLEAN`
- 远端 `headRefOid`：`b9746d0e0df73a30a3c7e1c80770ff70fe4eb95d`（与本地复跑 HEAD 完全一致）
- `CI / governance-check`：`COMPLETED` / `SUCCESS`（Run `53075322550`）
- `CI / backend`：`COMPLETED` / `SUCCESS`（Run `53075322550`）

---

## 四、实接 / 替身 / 待接入声明

- **实接**：本机真实 PostgreSQL 16（`0003_p2_sales_loop`）全量建表/约束/读写/行锁并发/数据库 UTC `now()` 价表与 30 天报价有效期判定/6 列幂等与 E04/E05/E06 审计失败 503 事务全回滚、FastAPI 真实 ASGI 路由与 JWT 实时成员鉴权、纯 Python 领域层 Decimal 定价与 `content_hash` 3 向量、以及 GitHub Actions 远端 CI 对 `b9746d0` 的实测；**替身**：`K1` 固定白名单引用（`D1@2`/`D2@1`）、依赖路径、容量 20、`PL-01` 合成目录/价表与演示有效期（OD-02 OPEN）及测试临时 JWT，集成测试通过进程内 `TestClient` 驱动；**待接入**：T12 报价修订与逐行比较、T13 审批轮次/待办/决定/同步懒过期与 `review_progress`、T14 交付包与下载、P3 异步/SSE、P5/P6 真实知识发布检索与图谱、D04/D05 页面及真实身份认证与财务政策签认。

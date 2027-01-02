# T12（Wave 03 / P2）QA 执行报告与 PR 描述

- **分支**：`feat/p2-t12`（起点 `origin/feat/p2-t12-be` = `c311176ed0d4f45d6b93cd8263362d7c3139ef25`，父基线 `origin/feat/w1-p0-p1` = `155a6a075c126b8793a3d207d9045abd81ce7f3b`）
- **提交**：`6b0392f test(T12-QA): add revision/compare/lazy-expiry acceptance suites and evidence`
- **PR 目标**：`feat/w1-p0-p1` ← `feat/p2-t12`
- **PR 链接**：https://github.com/nieshengkang/opportunity-pilot/pull/4
- **验收证据**：[planning/progress/2027-01-01/p2/T12/VERIFICATION.md](https://github.com/nieshengkang/opportunity-pilot/blob/feat/p2-t12/planning/progress/2027-01-01/p2/T12/VERIFICATION.md)
- **QA 新增文件（3 个，UTF-8 无 BOM + LF）**：
  - `tests/unit/test_p2_comparison.py`（35 条纯 Python 单测）
  - `tests/integration/test_p2_revisions.py`（18 条 `@pytest.mark.postgres` 真实 PostgreSQL 集成测试）
  - `planning/progress/2027-01-01/p2/T12/VERIFICATION.md`

## 1. PR 范围与文件清单（共 12 个文件，零越界）

相对 `origin/feat/w1-p0-p1` 仅包含 `T12-BE` 9 个文件 + `QA-T12` 3 个文件：

**T12-BE（来自 `c311176`，本 PR 不修改）**
- `src/pilot/domain/pricing.py`（M3：`format_money`/`format_rate` 先舍入再判零，杜绝 `"-0.00"`/`"-0.000000"`）
- `src/pilot/domain/approval.py`（`submission_block_code` 共享送审阻断）
- `src/pilot/domain/states.py`（可修订/可过期状态集合、`approval_invalidated_status`、`quote_revision_error`、`quote_submission_error`）
- `src/pilot/domain/comparison.py`（新增：`build_comparison` / `crop_comparison` 纯函数）
- `src/pilot/application/errors.py`（`quote_expired`/`quote_blocked`/`version_superseded`/`quote_rejected`/`round_expired`/`content_hash_mismatch`/`for_code`）
- `src/pilot/application/expiry.py`（新增：§5.4 同步懒过期）
- `src/pilot/application/lifecycle.py`（新增：共享送审守卫 `assert_quote_submittable`/`validate_quote_for_submission`）
- `src/pilot/application/quoting.py`（E07 修订、比较、懒过期接入、共享快照/定价/摘要）
- `src/pilot/api/quotes.py`（`POST /v1/quotes/{quote_id}/revisions`、`GET /v1/quotes/{quote_id}/compare`、`GET /v1/quotes/{quote_id}` 传 `trace_id`）

**QA-T12（本次提交）**
- `tests/unit/test_p2_comparison.py`
- `tests/integration/test_p2_revisions.py`
- `planning/progress/2027-01-01/p2/T12/VERIFICATION.md`

**未改动（零触碰）**：`src/**` 中 T12-BE 之外文件、`migrations/**`、`src/pilot/web/**`、`pyproject.toml`、`uv.lock`、`docs/**`、`AGENTS.md`、`.ai/**`、`.github/**`、`WORK_STATE.md`、`planning/ISSUE_CATALOG.csv`、`planning/issues/**`、`planning/UI_ROUTES.csv`、`design-system/**`、`fixtures/**`、`scripts/**`、`compose.yaml`、`.env.example`；既有 P1/T10/T11 测试（`test_foundation.py`、`test_seed.py`、`test_p2_requirements.py`、`test_p2_web_t10.py`、`test_p2_quoting.py` 等）全部零改动通过。

## 2. 影响面与契约对齐（E07 修订 / 比较 / 阻断 / 懒过期）

- **E07 修订** `POST /v1/quotes/{quote_id}/revisions`：仅 `sales owner`；`Idempotency-Key` 必填；`If-Match` 强 ETag + `base_rev` 双重前提；`changes` 仅允许 `discount_requested`/`requirement_rev`/`proposal_rev`/`match_id`；`reason` trim 后 1–200 字符；`>10%` 直接 `422 discount_out_of_range` 不落库；`PL-01` 价表过期 `409 price_expired` 且先校验后改源状态、事务原子；成功 `201` 返回 `{quote, comparison, approval_invalidated}` 且 `ETag: "1"`。
- **旧版与状态机**：源 `DRAFT`/`IN_REVIEW`/`APPROVED` → `SUPERSEDED` + `superseded_by_rev` + `row_version+=1`（`IN_REVIEW` 取消 PENDING 轮次/PENDING 任务，保留已 `APPROVED` 任务与旧决定，写 `review.round_cancelled`）；`REJECTED`/`EXPIRED` 保持终态并写 `superseded_by_rev`；`DELIVERED`/`CANCELLED` → `409 state_conflict`；旧版只读 `GET ?revision=` 且共享守卫拒绝提交（`409 version_superseded`）。
- **预算阻断 C02**：5% 修订 `gross_total="364990.00"`、`over_budget_by="4990.00"`、`can_submit=false`、`blockers` 精确文案、`required_roles=["technical"]`、向量 3；共享守卫 `assert_quote_submittable` 抛 `Problem(409, "quote_blocked")`，`review_rounds`/`review_tasks` 均 0 行。
- **比较与三视角裁剪**：`GET /v1/quotes/{quote_id}/compare` 默认 `max-1 → max`，返回契约 3.4 结构（逐分 `Decimal` 差值、固定小数位、M3 无负零）；`sales` 全量、受派 `finance`（含历史任务）保留金额/折扣/合计、受派 `technical` 将所有折扣/合计金额/行金额/增删行金额置 `null` 且保留数量/行号/SKU/版本/`approval_invalidated`；其余主体按契约 `404`/`403`/`401`。
- **同步懒过期（§5.4）**：`GET /v1/quotes/{id}` 对过期 `DRAFT` 落库 `EXPIRED` + `quote.expired(cause="quote_validity")` 仅一次；共享守卫对过期 `DRAFT` 在独立事务落库 `EXPIRED` 后抛 `409 quote_expired`（调用方回滚不丢失）；`IN_REVIEW` 轮次截止到期经 `GET` 同步置轮次/任务/报价 `EXPIRED` 并写 `review.round_expired(cause="deadline")` + `quote.expired(cause="round_timeout")`，重复读取不重复写审计。
- **共享送审守卫交接**：`pilot.application.lifecycle.assert_quote_submittable`/`validate_quote_for_submission` 已由 `pilot.application.quoting` 重导出，供 T13 `POST /v1/quotes/{id}/reviews` 直接复用；本任务不实现 T13 端点、不创建轮次任务、不写 `review.submitted` 审计、不校验 `no_eligible_approver`。
- **M3 修复**：`format_money(Decimal("-0.001"))=="0.00"`、`format_money(Decimal("-0.005"))=="-0.01"`、`format_rate(Decimal("-0.0000004"))=="0.000000"`、`format_rate(Decimal("-0.0000005"))=="-0.000001"`，比较差值与响应金额均无负零。
- **契约 / Schema / Event / 配置开关**：无新增/修改迁移、无 Schema 变更、无新配置开关；审计事件使用冻结目录中的 `quote.revised`、`review.round_cancelled`、`quote.expired`、`review.round_expired`，细节键集合精确匹配模块 7；`quote.revise` 幂等作用域 `(tenant, actor, operation, route, resource_id, key)` 按契约落库。

## 3. 验收条件 AC1–AC11 核对（全部通过）

完整逐条断言、用例名与边界见 `planning/progress/2027-01-01/p2/T12/VERIFICATION.md`；摘要：

| AC | 结果 | 核心证据 |
|---|---|---|
| AC1 修订版本与前提 | 通过 | 8%→10% 修订响应/DB 全字段、`ETag: "1"`、`If-Match`/`base_rev`/`reason` 校验矩阵 |
| AC2 旧版状态与 C06 前置 | 通过 | `IN_REVIEW`/`APPROVED`/`REJECTED`/`EXPIRED`/`DELIVERED`/`CANCELLED` 全状态修订、轮次取消与旧决定保留、旧版只读与守卫 409 |
| AC3 可变更集与 R2/R3 | 通过 | 额外键/显式 null/缺 changes 422、`changes={}` 继承全 unchanged、引用版本校验、`price_expired` 原子回滚与同键恢复 |
| AC4 预算阻断 C02 | 通过 | 5% 精确金额/阻断文案/向量 3、`test_budget_blocks_submission_before_tasks`、守卫 409 且 0 任务、10.01% 422 |
| AC5 快照摘要 | 通过 | 唯一 `content_hash` 复用、10% 向量 2 与 5% 向量 3 DB=API=审计、客户端不可覆写、旧版不变 |
| AC6 逐行比较 E07 | 通过 | 默认/显式参数、单版本 409、非法参数 422、缺版本 404、逐行逐分差与 M3 负零格式化 |
| AC7 三视角裁剪 | 通过 | 销售全量、受派财务保留金额、受派技术全金额 `null` 且 JSON 无小数数字、权限矩阵 401/403/404 |
| AC8 不可提交与不可变 | 通过 | 守卫状态全枚举、`expected_*` 412、旧版只读、`DELIVERED`/`CANCELLED` 修订 409 |
| AC9 C06（仅 P2） | 通过 | V2 `revision=2`/`DRAFT`/`345780.00`/`can_submit=true`/双审、未送审 0 轮次任务、0 交付包；不宣称 C06 完整验收（P3 T19） |
| AC10 权限/租户/审计/幂等/并发 | 通过 | 写端点权限/停用/跨租户矩阵、缺幂等键 422、同键重放/异参冲突、审计故障 503 全回滚、双线程并发 `[201,412]`、审计精确键集 |
| AC11 迁移与回归 | 通过 | 无迁移/无锁文件/无既有测试改动、`alembic check` 无差异、P1/T10/T11 全绿、分支仅 12 文件 |

> **口径澄清（防盲审误判）**：任务说明第 4 节把 `product_manager` 与 `technical`/`finance`/`disabled` 同列为 `403`；冻结契约 `docs/04-api/02-P2-sales-loop.md` §2.3 权限矩阵与 §2.2.8 规定 `POST /quotes/{id}/revisions` 对 `product_manager`/`knowledge_admin` 隐藏为 `404`（仅受派 `technical`/`finance` 为 `403`、未受派为 `404`）。T12-BE 实测与冻结契约一致，QA 按冻结契约断言全部矩阵并在此如实披露，未修改 `src/**`。

## 4. 全套 10 条必测命令精确结果（全部退出码 0）

> 执行前在进程内加载 `F:\study\opportunity-pilot\.env` 的 `PILOT_*` 变量（未复制入仓/未输出凭据）；第 8 条设置 `PILOT_TEST_POSTGRES=1`。

```text
python -I -B -X utf8 scripts/check_project.py
  exit=0
  校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项

uv lock --check
  exit=0
  Resolved 42 packages in 1ms

uv sync --frozen --group dev
  exit=0
  Checked 41 packages in 8ms

uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  exit=0
  All checks passed!

uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  exit=0
  66 files already formatted

uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  exit=0
  Success: no issues found in 66 source files

uv run --frozen pytest -q -m "not postgres"
  exit=0
  183 passed, 79 deselected in 2.63s

$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q
  exit=0
  262 passed in 58.51s

uv run --frozen alembic check
  exit=0
  No new upgrade operations detected.

uv run --frozen python -X utf8 scripts/verify_postgres.py
  exit=0
  No new upgrade operations detected.
  新增 16 行，已有记录保持不变。
  新增 0 行，已有记录保持不变。
  ........................................................................ [ 91%]
  .......                                                                  [100%]
  79 passed, 183 deselected in 53.44s
  隔离验证完成，临时数据库已清理。
```

**计数变化**：非 PostgreSQL 套件 148 → **183 passed**（+35 新增纯 Python 单测，79 deselected）；全量 209 → **262 passed**（+53）；隔离临时库 61 → **79 passed**（+18 postgres 集成，183 deselected），0 failed。证据文档内全部相对 Markdown 链接已用 Python 脚本核验 **0 断链**。

## 5. 回滚方案

本分支相对 `feat/w1-p0-p1` 只包含 T12-BE 与 QA-T12 代码/测试/证据，不新增迁移、不改历史迁移、不改锁文件或受保护基线；回滚直接 `git revert` 本 PR 合并提交（或撤回 `feat/p2-t12`）即可，无需数据库迁移回滚。若需保留测试但撤回某个后端行为，仅 revert 对应 `T12-BE` 实现提交即可，不涉及存量业务数据迁移；测试失败路径（审计故障）由事务回滚验证，价表/有效期用例仅在各自随机测试租户内临时改窗并在测试结束清理，不触碰 `t_demo`/`t_other` 种子数据。

## 6. 遗留边界与实接 / 替身 / 待接入

- **未包含/未验证（不在 T12 范围）**：T13 `POST /v1/quotes/{id}/reviews`、`GET /v1/review-tasks`、`POST /v1/review-tasks/{id}/decisions` 与 `no_eligible_approver` 校验；T14 交付包生成与授权下载；P3 轮次锁、迟到事件对账、唯一恢复事件与 C06 完整验收（T19）；D04/D05 前端页面（CB-6/R7 延后/单列）；P4 模型差价解释。本分支未实现也未以 Mock/Fixture 通过冒充上述能力。
- **集成行增删比较边界**：P2 Schema 限制每商机仅 1 份 `rev=1` 方案（`ck_proposals_rev`/`uq_proposals_rev`），真实 E04/E05/E06/E07 API 链路无法在报价后切换行集合；`changed/unchanged/added/removed`、`added_lines`/`removed_lines` 及技术裁剪对增删行金额置 `null` 由纯领域单测覆盖，集成 `GET /compare` 覆盖真实 API 的金额/折扣/合计差值与全权限矩阵。
- **传输与并发边界**：集成测试通过 FastAPI `TestClient`（进程内真实 ASGI 栈）驱动真实本地 PostgreSQL 16，未启动外部 `uvicorn` 进程、未做网络/TLS/多实例压测；并发修订用单进程双线程 Barrier 验证行锁竞争与唯一约束，有效期/截止时间均以数据库 `now()` 判定。
- **实接**：真实 PostgreSQL 16（`0003_p2_sales_loop`）上的报价/行项/需求/匹配/方案/轮次/任务/决定/交付包/幂等/审计/价表/目录真实读写；真实 FastAPI ASGI 路由、中间件、异常处理器与 JWT 实时成员鉴权；E07 修订/比较/共享送审守卫/同步懒过期（含独立事务持久化与审计）；预算阻断、摘要向量、事务回滚（含审计故障 503）、幂等重放与并发行锁。
- **替身**：`K1` 固定引用白名单（`D1@2`/`D2@1`）、`PL-01` 目录/价表/税率、审批策略 `P2-AP-1`、模板版本 `P2-TPL-1`、演示有效期与 30/48h 配置均为合成基线常量/演示配置（`OD-02` 仍 OPEN，非真实财务政策）；测试 JWT 由本地临时密钥签发（真实身份供应商/登录未接入）。
- **待接入**：`T13-BE` 送审/待办/决定与审批人配置校验（复用 `pilot.application.lifecycle.assert_quote_submittable`/`validate_quote_for_submission` 与 `expiry` 辅助）、`T14-BE` 交付包与下载、P3 轮次锁/迟到事件/恢复事件与 C06 完整链路、P5/P6 真实知识发布/检索、`OD-02` 真实财务政策签认、D04/D05 前端页面。

## 7. QA 执行自述

已基于 `origin/feat/p2-t12-be`（`c311176`）创建 `feat/p2-t12`，新增领域单测与真实 PostgreSQL 集成测试共 53 条并完成证据归档；实测发现任务说明将 `product_manager` 对修订端点写成 `403` 与冻结契约 §2.3 的 `404` 不一致，T12-BE 实现符合冻结契约，已按契约保留断言并在证据与 PR 描述中澄清，未改动任何 `src/**` 或既有测试；全套 10 条必测命令退出码均为 0，分支已推送并创建指向 `feat/w1-p0-p1` 的 PR，未合并 PR、未轮询远端 CI。

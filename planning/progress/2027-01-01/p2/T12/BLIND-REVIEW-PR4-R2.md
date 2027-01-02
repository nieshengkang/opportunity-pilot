# PR #4 / T12 第二轮异源独立盲审报告（R2 · 只读）

- **审查对象**：PR #4（`https://github.com/nieshengkang/opportunity-pilot/pull/4`，`feat/p2-t12 -> feat/w1-p0-p1`）
- **基线与最新 HEAD**：
  - Base：`origin/feat/w1-p0-p1`
  - Head：`17937f6c020888f61e197cbacf6ce27cc71e35d8`（较 R1 `6b0392f` 新增 4 个提交：`f216852` T12-BE 返工、`127f600` 合入、`bf5b38d` QA-T12 返工回归、`17937f6` 验收文档 SHA 定稿）
- **审查性质**：完全只读异源独立盲审（零修改仓内文件、零 `commit`/`push`/`approve`/`merge`、单次远端 CI 快照查询）+ 隔离 worktree 内全套 10 条必测命令（含本机真实 PostgreSQL 16 与隔离临时库）独立复跑
- **审查日期**：2027-01-01
- **对照基准**：`AGENTS.md`、`planning/issues/T12.md`、`docs/01-prd/10-P2范围与规则人工裁决补充-v1.0.md`、`docs/03-database/02-P2-schema.md`、`docs/04-api/02-P2-sales-loop.md`（§2.2.8/§2.2.9/§2.3/§3.4/§5.3/§5.4）、R1 报告 `F:\study\opportunity-pilot\planning\progress\2027-01-01\p2\T12\BLIND-REVIEW-PR4-R1.md`

---

## 一、分级统计总览

| 级别 | 数量 | 摘要 |
|---|---:|---|
| **Blocking** | **0** | 无阻断合并项 |
| **High** | **0** | R1 唯一 High（H1）已彻底关闭，无新增 High |
| **Medium** | **1** | N1（可维护性备注，非阻断）：`lifecycle._expire_in_fresh_transaction` 临时摘挂 SQLAlchemy 2.0 私有属性 `conn._trans_context_manager`，在锁定 `SQLAlchemy 2.0.59` 下实测零泄漏/零死锁，存在未来大版本升级耦合与手动事务 `SAWarning`（另：R1 M5 作为安全 fail-closed 边界已在文档登记） |
| **Passed** | **14** | 12 文件严格白名单/UTF-8 无 BOM/LF/零越界、H1 完整关闭（§2.2.9 顺序/权限兜底/加锁后重检/同连接过期持久化/4 项回归）、M1/M2/M3/M4 全部收口、领域层纯度与三视角裁剪、10 条本机必测命令全绿（270/270 与 87/87）、远端 CI 双绿、开发库洁净度 100%、`VERIFICATION.md` 0 断链 |

---

## 二、R1 遗留项逐条关闭表（H1 / M1–M5）

| R1 编号 | R1 问题摘要 | R2 核验结论 | R2 独立核验依据 |
|---|---|---|---|
| **H1**（High） | `validate_quote_for_submission` 校验顺序偏离 §2.2.9、加锁后未重检 TOCTOU、第二连接自死锁/连接池耗尽风险、缺 `sales owner` 防御 | **已关闭（Closed）** | `src/pilot/application/lifecycle.py`（`f216852`）：(1) `_require_sales_owner` 无锁前置校验，非 `sales`/非 owner/跨租户立即 `404`（零锁、零写库）；(2) 严格按 §2.2.9 顺序：`FOR UPDATE` 锁最新行 → 412（`expected_row_version`/`expected_revision`/`expected_content_hash`）→ 409 旧版（`revision != locked.rev` → `version_superseded`）→ 409 非 `DRAFT` 状态 → 加锁后最新 `database_now(conn)` 重检 `quote_will_expire`（同连接短事务落 `EXPIRED` + 审计并抛 `409 quote_expired`）与 `PL-01` 价表窗口（`409 price_expired`）→ `409 quote_blocked`；(3) 4 条新增/更新集成回归全部覆盖并通过（见第三节）；(4) `expiry.persist_quote_expiry` docstring 明确限制仅限未持锁调用方。私有属性耦合单列为非阻断备注 N1。 |
| **M1**（Medium） | `revise_quote` 对 `discount_out_of_range` 校验位于行锁与 `idempotency.reserve` 之后 | **已关闭（Closed）** | `src/pilot/application/quoting.py#L888-L889` 将 `approval.discount_out_of_range(discount_value)` 前移至非锁鉴权与 `parse_if_match` 之后、行锁（`require_sales_owner(..., lock=True)` + `quotes FOR UPDATE`）与 `idempotency.reserve` 之前；`test_revision_discount_out_of_range_precedes_idempotency_replay` 实测复用已成功幂等键提交 `"0.1001"` 返回 `422 discount_out_of_range`（`field_errors=["discount_requested"]`）而非 `409`，不锁行、DB 零变化、原键原参重放仍 `201`。 |
| **M2**（Medium） | `get_quote` 在验 `opportunity.owner_id` 前即 `FOR UPDATE` 加锁 | **已关闭（Closed）** | `src/pilot/application/quoting.py#L1236-L1267` 改为先无锁读 `quotes` 并核验 `opportunities.owner_id == actor.user_id`；仅当快照满足 `expiry.quote_will_expire(conn, row, db_now)` 时才升级 `FOR UPDATE`、重取 `database_now(conn)`、执行 `expire_quote_if_needed` 并以最新 `row_version` 刷新 `ETag`。正常读取与非 owner 404 均零行锁。 |
| **M3**（Medium） | `test_p2_revisions.py` 存在 3 处次要集成覆盖空白 | **已关闭（Closed）** | `tests/integration/test_p2_revisions.py`（`bf5b38d`）新增并实测通过 4 条针对性用例：`test_compare_triggers_lazy_expiry_and_audits_once`（`GET /compare` 懒过期 + 单次审计 + 二次幂等）、`test_revision_triggers_lazy_expiry_for_expired_in_review_round`（`IN_REVIEW` 轮次超期后修订走 `review.round_expired(cause="deadline")` + `quote.expired(cause="round_timeout")` 且无 `review.round_cancelled`，`old_status="EXPIRED"`、`approval_invalidated=false`）、`test_revision_replay_by_disabled_member_is_forbidden`（停用成员同键重放 `403 forbidden`、零金额/摘要泄露）、`test_revision_concurrent_same_key_returns_identical_201`（双线程同幂等键并发 `[201, 201]`、同响应与 `ETag`、仅 1 条 V2 与 1 条审计）；另补齐 H1 组合用例（见上）。 |
| **M4**（Medium） | `VERIFICATION.md` 2 处笔误（`de89fa89…7186`、重复 `required_roles`） | **已关闭（Closed）** | 脚本核验 `VERIFICATION.md`：`7186` 不存在，`de89fa89…b186` 正确出现 2 处，重复 `required_roles` 已消除；单测/集成计数（`35 + 26 = 61`，非 PG `183/87`，全量 `270`，隔离 `87/183`）及返工 SHA（`f216852`/`127f600`/`bf5b38d`）均准确；全部 10 条相对 Markdown 链接校验 `missing=[]`（0 断链）。 |
| **M5**（Medium） | `_resolve_revision_refs` 在存在新 `DRAFT` 需求时仅传 `proposal_rev`/`match_id` 返回 `409 requirement_not_confirmed` | **已接受并登记（Accepted / Documented）** | 保持 fail-closed 安全策略不改代码，已在 `VERIFICATION.md` §2 与 §4 明确登记为后续演进边界，符合 R1 评估口径。 |

---

## 三、H1 同连接过期持久化专项审视与新增发现

### N1（Medium / 可维护性备注，非阻断）· `_expire_in_fresh_transaction` 依赖 SQLAlchemy 2.0 私有属性 `conn._trans_context_manager`

- **位置**：`src/pilot/application/lifecycle.py#L80-L103`
- **实现机制审查**：
  - 针对 FastAPI `transaction()` 统一使用 `with engine.begin() as conn:`（即 `Connection` 处于 `RootTransaction` 上下文管理器内）的现实约束，`_expire_in_fresh_transaction` 先保存 `conn._trans_context_manager`、调用 `conn.rollback()` 释放外层预锁行（如 `opportunities`/`quotes`）并丢弃未提交占位（如 `idempotency.reserve`），随后临时置 `conn._trans_context_manager = None`，在同一物理 DBAPI 连接上以 `with conn.begin():` 执行加锁重检与 `EXPIRED` + 审计提交，并在 `finally` 中恢复原上下文令牌。
- **边界与风险独立实测（SQLAlchemy 2.0.59，对照 `sqlalchemy.engine.base.Connection` 源码与 5 组生命周期探针）**：
  1. **常规 FastAPI `with engine.begin() as conn:` + 抛出 `409 quote_expired`**：外层未提交写入回滚、短事务 `EXPIRED` + 审计成功提交，外层 `RootTransaction.__exit__` 见 `is_active=False` 后优雅清理 `_trans_context_manager=None` 并归还连接池，**零连接泄漏、零异常残留、零 `SAWarning`**。
  2. **短事务内部异常（如审计写库失败）**：内层 `with conn.begin()` 回滚 `EXPIRED`，`finally` 恢复令牌，外层异常退出清理并归还连接，**无脏提交、无状态残留**。
  3. **外层含嵌套 `SAVEPOINT`（`with conn.begin_nested():`）**：`conn.rollback()` 同步取消嵌套保存点并回滚根事务，短事务提交后双层 `__exit__` 依次清理，**无异常**。
  4. **调用方在 `with engine.begin()` 内吞掉 `Problem` 后继续使用 `conn`**：因恢复的是已关闭的 `RootTransaction`，SQLAlchemy `_trans_ctx_check` 立即抛出 `InvalidRequestError("Can't operate on closed transaction inside context manager")`，呈 **fail-closed** 保护而非静默自动提交。
  5. **回滚与重锁之间的并发窗口**：若在 `conn.rollback()` 解锁后、短事务重新 `_latest_quote_row(..., lock=True)` 之间有并发 `POST /revisions` 生成未过期的 `rev+1`，短事务读取到最新 `rev+1` 时 `expire_quote_if_needed` 安全无操作（不误伤新版），调用方仍收到准确的 `409 quote_expired`；若并发读/写已先将目标行置 `EXPIRED`，`expire_quote_if_needed` 幂等跳过、不重复写审计。
  6. **存在的非阻断局限**：
     - **SQLAlchemy 升级脆弱性**：`_trans_context_manager` 为 SQLAlchemy 内部私有属性，未来升级至 SQLAlchemy 2.1/3.x 时如内部字段名或 `_trans_ctx_check` 机制变动，可能触发 `InvalidRequestError`。
     - **非上下文管理器调用提示**：若未来调用方手工使用 `tr = conn.begin()`（未用 `with`）并在捕获 `409` 后再调用 `tr.rollback()`，功能仍正确但会触发一次 `SAWarning: transaction already deassociated from connection`。
- **明确判定**：**该实现在当前锁定依赖（`SQLAlchemy 2.0.59`，`uv.lock` 冻结）及项目统一 `with engine.begin()` 模式中完全可接受，不再构成 High，不阻断 PR #4 合并**；仅登记为 **Medium 可维护性备注**，建议 T13/P3 重构事务边界时优先迁移为纯公开 API 模式（例如在 `with engine.begin()` 外层捕获专用信号后再起短事务持久化过期，或将 `transaction()` 改为 `with engine.connect()` 显式 `commit()/rollback()`）。
- **其他次要观察（Info，不计缺陷）**：`quoting.compare_quotes` 已在加锁前完成 `sales owner` / 受派审批人鉴权（无未授权锁争抢），但对已授权读取方仍无条件执行 `SELECT ... FOR UPDATE`；与 M2 优化后的 `get_quote` 相比略保守，但不违反锁序（`rev DESC`）亦无正确性风险，后续可按需同步为按需升级锁。

### H1 新增集成回归核验清单

`tests/integration/test_p2_revisions.py` 已逐项覆盖以下真实 PostgreSQL 回归场景：
- `test_submission_guard_preconditions_take_priority_over_expired_quote`：过期 `DRAFT` + 错 `expected_row_version`/`expected_revision`/`expected_content_hash` → `412` 且行保持 `DRAFT`/`row_version=1`/`quote.expired=0`；过期最新 `rev=2` + 旧 `revision=1` → `409 version_superseded` 且 `rev=2` 保持 `DRAFT`/`row_version=1`/审计 `0`；
- `test_submission_guard_requires_sales_owner_before_lazy_expiry`：同租户非 owner 销售、`technical`、`finance`、`product_manager`、`knowledge_admin`、跨租户销售均 `404 not_found`，过期行保持 `DRAFT`/审计 `0`；
- `test_submission_guard_expiry_rolls_back_placeholder_without_deadlock`：`with case.db.begin()` 内预锁 `opportunities` + `quotes` 并插入未提交 `idempotency_records` 占位后调用守卫 → **无死锁**，抛 `409 quote_expired`，占位回滚为 `0` 行，`quotes.status="EXPIRED"`/`row_version=2` + 1 条 `quote.expired` 审计持久落库；二次调用返回 `409 quote_expired` 且 `row_version`/`updated_at`/审计数不变；
- `test_lazy_expiry_guard_commits_expiry_on_same_connection`：验证同连接独立短事务落库及二次调用幂等性。

---

## 四、白名单与零越界核验（12 / 12 合法）

`git diff --name-status origin/feat/w1-p0-p1...HEAD` 精确为以下 12 个文件（`T12-BE` 9 + `QA-T12` 3），经脚本逐字节校验全部为 **UTF-8 无 BOM + LF**：

| 切片 | 状态 | 文件路径 | 编码 / 换行 | 结论 |
|---|---|---|---|---|
| T12-BE | M | `src/pilot/api/quotes.py` | UTF-8 无 BOM / LF | ✅ 白名单内 |
| T12-BE | M | `src/pilot/application/errors.py` | UTF-8 无 BOM / LF | ✅ 白名单内 |
| T12-BE | A | `src/pilot/application/expiry.py` | UTF-8 无 BOM / LF | ✅ 白名单内 |
| T12-BE | A | `src/pilot/application/lifecycle.py` | UTF-8 无 BOM / LF | ✅ 白名单内 |
| T12-BE | M | `src/pilot/application/quoting.py` | UTF-8 无 BOM / LF | ✅ 白名单内 |
| T12-BE | M | `src/pilot/domain/approval.py` | UTF-8 无 BOM / LF | ✅ 白名单内 |
| T12-BE | A | `src/pilot/domain/comparison.py` | UTF-8 无 BOM / LF | ✅ 白名单内 |
| T12-BE | M | `src/pilot/domain/pricing.py` | UTF-8 无 BOM / LF | ✅ 白名单内 |
| T12-BE | M | `src/pilot/domain/states.py` | UTF-8 无 BOM / LF | ✅ 白名单内 |
| QA-T12 | A | `tests/unit/test_p2_comparison.py` | UTF-8 无 BOM / LF | ✅ 白名单内 |
| QA-T12 | A | `tests/integration/test_p2_revisions.py` | UTF-8 无 BOM / LF | ✅ 白名单内 |
| QA-T12 | A | `planning/progress/2027-01-01/p2/T12/VERIFICATION.md` | UTF-8 无 BOM / LF | ✅ 白名单内 |

零越界触碰 `src/pilot/web/**`、`migrations/**`、`pyproject.toml`、`uv.lock`、既有测试、`docs/**`、`AGENTS.md`、`.ai/**`、`WORK_STATE.md`、`planning/ISSUE_CATALOG.csv`、`planning/issues/**`、`fixtures/**`、`scripts/**`。本盲审 worktree 亦零修改仓库文件（`git diff -w --stat` 为空、无未跟踪文件）。

---

## 五、10 条必测命令 + 远端 CI + DB 洁净度独立实测证据

> 在盲审隔离 worktree `C:\Users\Lenovo\orca\workspaces\opportunity-pilot\t12-blind-review-r2` 进程内加载 `F:\study\opportunity-pilot\.env`（未复制文件、未打印凭据）独立执行：

| # | 命令 | 退出码 | 实测精确输出 |
|---:|---|---:|---|
| 1 | `python -I -B -X utf8 scripts/check_project.py` | `0` | `校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项` |
| 2 | `uv lock --check` | `0` | `Resolved 42 packages in 1ms` |
| 3 | `uv sync --frozen --group dev` | `0` | `Checked 41 packages in 12ms` |
| 4 | `uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `0` | `All checks passed!` |
| 5 | `uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `0` | `66 files already formatted` |
| 6 | `uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `0` | `Success: no issues found in 66 source files` |
| 7 | `uv run --frozen pytest -q -m "not postgres"` | `0` | `183 passed, 87 deselected in 8.18s` |
| 8 | `$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q` | `0` | `270 passed in 63.63s (0:01:03)` |
| 9 | `uv run --frozen alembic check` | `0` | `No new upgrade operations detected.` |
| 10 | `uv run --frozen python -X utf8 scripts/verify_postgres.py` | `0` | `No new upgrade operations detected.` / `新增 16 行，已有记录保持不变。` / `新增 0 行，已有记录保持不变。` / `87 passed, 183 deselected in 61.07s (0:01:01)` / `隔离验证完成，临时数据库已清理。` |

### 远端 GitHub Actions CI 快照（单次 `gh pr view 4`）

- `state`：`OPEN`、`mergeStateStatus`：`CLEAN`、`headRefOid`：`17937f6c020888f61e197cbacf6ce27cc71e35d8`
- `governance-check`：`COMPLETED` / `SUCCESS`（`2027-01-01T06:02:53Z` → `06:03:00Z`）
- `backend`：`COMPLETED` / `SUCCESS`（`2027-01-01T06:03:04Z` → `06:04:04Z`）

### 本机开发库洁净度核验（10 条命令复跑后实测）

- `tenants`：`['t_demo', 't_other']`（零随机测试租户残留）
- 表行数：`opportunities=1`（仅种子 `OP-001`）、`quotes=0`、`quote_lines=0`、`review_rounds=0`、`review_tasks=0`、`review_decisions=0`、`delivery_packages=0`、`artifacts=0`、`audit_events=0`、`idempotency_records=0`
- 临时库残留（`pilot_check_%` / `pilot_t12_%`）：`[]`

---

## 六、合并建议

- **合并建议**：**`Ready to Merge`**
- **结论依据**：PR #4（HEAD `17937f6c020888f61e197cbacf6ce27cc71e35d8`）严格保持 12 文件白名单与 UTF-8 无 BOM + LF 零越界，R1 的 H1 与 M1–M4 全部高质量关闭并经真实 PostgreSQL 回归验证，全套 10 条必测命令（270/270 与隔离临时库 87/87）、远端 CI 双任务、开发库洁净度及 0 断链全部通过；仅留 1 条非阻断可维护性备注（N1：`lifecycle._expire_in_fresh_transaction` 的 SQLAlchemy 私有属性耦合），可在后续 T13/P3 演进时择机替换为公开 API 边界。

---

## 七、实接 / 替身 / 待接入声明

**实接**：本机真实 PostgreSQL 16（`0003_p2_sales_loop`）及隔离临时库、真实 FastAPI ASGI 路由/鉴权/异常处理、E07 报价修订/逐行比较/三视角裁剪/共享送审守卫（§2.2.9 顺序、owner 404 防御、同连接短事务过期持久化与防死锁回滚）/同步懒过期/双线程并发锁与幂等/审计 503 全量回滚全套 10 条必测命令及远端 GitHub Actions CI；**替身**：`K1` 固定引用白名单（`D1@2`/`D2@1`）、`PL-01` 合成目录/价表/13% 税率/`P2-AP-1`/`P2-TPL-1`、演示有效期配置（`PILOT_DEMO_PRICE_EFFECTIVE_FROM/TO`、`PILOT_QUOTE_VALID_DAYS=30`、`PILOT_REVIEW_DEADLINE_HOURS=48`）及测试临时 JWT 密钥；**待接入**：`T13` 送审/待办/决定端点与 `no_eligible_approver` 校验、`T14` 交付包渲染与授权下载、P3 轮次锁/迟到回调/唯一恢复事件与 C06 完整验收、P5/P6 真实知识发布、`OD-02` 真实财务政策签认、D04/D05 前端页面及 N1 公开事务 API 重构。

# T12（Wave 03 / P2）QA-T12 盲审 R1 返工报告与 PR #4 刷新描述

- **PR**：https://github.com/nieshengkang/opportunity-pilot/pull/4（`feat/p2-t12` → `feat/w1-p0-p1`，OPEN，未合并）
- **最新 HEAD（PR #4）**：`17937f6c020888f61e197cbacf6ce27cc71e35d8`
- **提交链**：
  - `c311176` feat(T12): add quote revisions, budget guards, lazy expiry and comparison views（初始 T12-BE）
  - `6b0392f` test(T12-QA): add revision/compare/lazy-expiry acceptance suites and evidence（初始 QA-T12）
  - `f216852` fix(T12): enforce guard order, lock-safe expiry and non-blocking reads（T12-BE 盲审 R1 返工：H1/M1/M2）
  - `127f600` Merge remote-tracking branch 'origin/feat/p2-t12-be' into feat/p2-t12（零冲突合入 `f216852`）
  - `bf5b38d` test(T12-QA): add R1 H1/M1/M3 regressions and refresh evidence（QA 返工测试与证据）
  - `17937f6` docs(T12-QA): record rework commit SHA in verification evidence（证据 SHA 定稿）
- **验收证据**：[planning/progress/2027-01-01/p2/T12/VERIFICATION.md](https://github.com/nieshengkang/opportunity-pilot/blob/feat/p2-t12/planning/progress/2027-01-01/p2/T12/VERIFICATION.md)

## 1. R1 盲审问题收口（0 Blocking / 1 High / 5 Medium）

盲审 R1 结论为 0 Blocking、1 High（H1）、5 Medium（M1–M5）。本轮已合入 `T12-BE` 修复提交 `f216852` 并补齐 QA 回归，**H1 / M1 / M2 / M3 / M4 全部收口，M5 如实登记为后续演进边界**；QA 严守白名单，未手工修改任何 `src/**`、`migrations/**`、`pyproject.toml`/`uv.lock`、`docs/**`、`WORK_STATE.md`、`planning/ISSUE_CATALOG.csv` 或既有 P1/T10/T11 测试。

- **H1（共享送审守卫 §2.2.9 顺序 / 加锁后重检 / 同连接安全过期持久化 / `sales owner` 404 防御）**：`f216852` 修改 `src/pilot/application/lifecycle.py`（只读 `_require_sales_owner` 前置 → 对最新行 `FOR UPDATE` → `expected_*`/旧 `revision`/状态非破坏校验 → 加锁后 `SELECT now()` 重检懒过期与价表 → 预算阻断；过期时回滚当前事务并在同连接独立短事务提交 `EXPIRED` 与审计后抛 `409 quote_expired`，不借第二连接、无自死锁）。新增集成回归：
  - `test_submission_guard_preconditions_take_priority_over_expired_quote`：最新 `DRAFT` 已过 `valid_until` 时错 `expected_row_version`/`expected_revision` → `412 version_mismatch`、错 `expected_content_hash` → `412 content_hash_mismatch`，行保持 `DRAFT`/`row_version` 不变/`quote.expired` 0 条；最新 rev2 已过期传旧 `revision=1` → `409 version_superseded`，rev2 保持 `DRAFT`/`row_version` 不变/审计 0 条。
  - `test_submission_guard_requires_sales_owner_before_lazy_expiry`：非 owner 销售、非 sales（`technical`/`finance`/`product_manager`/`knowledge_admin`）、跨租户调用守卫访问过期报价均 `404 not_found`，过期报价保持 `DRAFT`、`row_version` 不变、`quote.expired` 0 条。
  - `test_submission_guard_expiry_rolls_back_placeholder_without_deadlock`：`with engine.begin()` 内先对 `opportunities`/`quotes` 执行 `FOR UPDATE` 预锁并插入未提交 `idempotency_records` 占位，再调用守卫面对过期 `DRAFT` → 无死锁、`409 quote_expired`；事后核验占位行 0 行、`quotes.status='EXPIRED'`、`row_version=2`、`quote.expired` 1 条且 trace 正确；第二次调用直接 `409 quote_expired` 且 `row_version`/审计不自增。
  - 原 `test_lazy_expiry_guard_persists_on_independent_transaction` 已更新为 `test_lazy_expiry_guard_commits_expiry_on_same_connection`（验证同连接短事务过期持久化与二次幂等，消除旧 `SAWarning`）；既有 `test_submission_guard_state_matrix_preconditions_and_price_window` 与新顺序完全兼容（`IN_REVIEW` 状态守卫按 §2.2.9 先返回 `409 state_conflict`，不触发懒过期写库；轮次超期由 §5.4 的 `GET quote`/`POST revisions` 懒过期路径覆盖）。
- **M1（`revise_quote` 折扣越界前置）**：`f216852` 将 `discount_out_of_range` 校验前移到行锁与 `idempotency.reserve` 之前。新增 `test_revision_discount_out_of_range_precedes_idempotency_replay`：同一 `Idempotency-Key` 先成功修订 V1→V2，再复用该键提交 `"0.1001"` → `422 discount_out_of_range`（`field_errors=["discount_requested"]`），非 `409 idempotency_conflict`；数据库报价/行项/审计/幂等缓存零变化，原键原参数重放仍返回缓存 `201`。
- **M2（`get_quote` 无锁验权与按需加锁）**：`f216852` 改为无锁读取并验证 `opportunity.owner_id` 后才在 `quote_will_expire` 为真时加行锁并重取数据库时间；既有 `test_lazy_expiry_get_expires_draft_once` 与 T11 `test_get_quote_permissions_assigned_reviewers_and_cross_tenant` 等回归零改动通过（`ETag`/`row_version`/单次审计与权限语义不变）。
- **M3（3 项集成覆盖空白）**：新增 4 条真实 PostgreSQL 回归：
  - `test_compare_triggers_lazy_expiry_and_audits_once`：数据库尚未置 `EXPIRED` 但 `valid_until` 已过的 V2 经 `GET /v1/quotes/{id}/compare` 落库 `EXPIRED`（`old_status="SUPERSEDED"`、`new_status="EXPIRED"`），`quote.expired` 仅 1 条，再次调用不重复写审计/不增 `row_version`。
  - `test_revision_triggers_lazy_expiry_for_expired_in_review_round`：`IN_REVIEW` 活动轮次 `deadline_at` 已过时 `POST /v1/quotes/{id}/revisions` 先按 §5.4 落 `review.round_expired(cause="deadline")` + `quote.expired(cause="round_timeout")`（不写 `review.round_cancelled`），再以 `old_status="EXPIRED"` 成功生成 V2 `DRAFT`（`approval_invalidated=false`；V1 保持 `EXPIRED` + `superseded_by_rev=2` + `row_version=4`；轮次/任务 `EXPIRED`）。
  - `test_revision_replay_by_disabled_member_is_forbidden`：`sales owner` 用某幂等键成功修订后将其 `memberships.active` 置 `false`，同键同参重放 → `403 forbidden`，不泄露缓存金额/摘要，数据库/审计/幂等零变化。
  - `test_revision_concurrent_same_key_returns_identical_201`：双线程携带相同 `Idempotency-Key` 与相同请求体并发修订 → 两者均 `201` 且响应体与 `ETag: "1"` 一致；DB 仅 1 条 V2、1 条 `quote.revised` 审计、1 条幂等记录。
- **M4（证据笔误）**：已修正 `VERIFICATION.md` AC1 中 Vector 2 简写为 `de89fa89…b186`，并删除 AC9 重复的 `required_roles=["technical","finance"]`；链接核验 0 断链。
- **M5（`_resolve_revision_refs` 局部边界）**：未改实现，按 fail-closed 记录为后续演进边界（商机存在新 `DRAFT` 需求时仅显式传 `proposal_rev`/`match_id` 也统一 `409 requirement_not_confirmed`）；`test_revision_reference_changes_and_confirmation_gates` 已覆盖相关 `409` 断言。

## 2. 范围与文件清单（仍严格 12 个白名单文件）

`git diff --name-status origin/feat/w1-p0-p1...HEAD` 精确为 12 个文件（`T12-BE` 9 + `QA-T12` 3），UTF-8 无 BOM + LF；零迁移、零前端、零锁文件、零既有测试改动：

**T12-BE（9，来自 `c311176` 与返工 `f216852`，本 PR 经合并提交 `127f600` 合入）**
- `src/pilot/api/quotes.py`（`POST /v1/quotes/{quote_id}/revisions`、`GET /v1/quotes/{quote_id}/compare`、`GET /v1/quotes/{quote_id}` 传 `trace_id`）
- `src/pilot/application/errors.py`（`quote_expired`/`quote_blocked`/`version_superseded`/`quote_rejected`/`round_expired`/`content_hash_mismatch`/`for_code`）
- `src/pilot/application/expiry.py`（§5.4 同步懒过期；`persist_quote_expiry` docstring 标注仅限无锁调用方）
- `src/pilot/application/lifecycle.py`（H1 返工：共享送审守卫 §2.2.9 顺序、加锁后重检、同连接独立短事务过期持久化、sales-owner 404 防御）
- `src/pilot/application/quoting.py`（E07 修订/比较/懒过期接入；M1 折扣越界前置；M2 `get_quote` 无锁验权与按需加锁）
- `src/pilot/domain/approval.py`（`submission_block_code`）
- `src/pilot/domain/comparison.py`（`build_comparison`/`crop_comparison`）
- `src/pilot/domain/pricing.py`（M3：`format_money`/`format_rate` 先舍入再判零，杜绝负零）
- `src/pilot/domain/states.py`（可修订/可过期状态集合、`approval_invalidated_status`、`quote_revision_error`、`quote_submission_error`）

**QA-T12（3）**
- `tests/unit/test_p2_comparison.py`（35 条纯 Python 单测）
- `tests/integration/test_p2_revisions.py`（26 条 `@pytest.mark.postgres` 真实 PostgreSQL 集成测试；R1 返工新增 8 条）
- `planning/progress/2027-01-01/p2/T12/VERIFICATION.md`

**未触碰（零越界）**：`src/pilot/web/**`（CB-6/R7）、`migrations/**`、`pyproject.toml`、`uv.lock`、`docs/**`、`AGENTS.md`、`.ai/**`、`.github/**`、`WORK_STATE.md`、`planning/ISSUE_CATALOG.csv`、`planning/issues/**`、`planning/UI_ROUTES.csv`、`design-system/**`、`fixtures/**`、`scripts/**`、`compose.yaml`、`.env.example`；既有 P1/T10/T11 测试（`test_foundation.py`、`test_seed.py`、`test_p2_requirements.py`、`test_p2_web_t10.py`、`test_p2_quoting.py` 等）全部零改动通过。

## 3. 全套 10 条必测命令精确结果（最终 HEAD `17937f6`，退出码全部 0）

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
  Checked 41 packages in 10ms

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
  183 passed, 87 deselected in 2.35s

$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q
  exit=0
  270 passed in 68.86s (0:01:08)

uv run --frozen alembic check
  exit=0
  No new upgrade operations detected.

uv run --frozen python -X utf8 scripts/verify_postgres.py
  exit=0
  No new upgrade operations detected.
  新增 16 行，已有记录保持不变。
  新增 0 行，已有记录保持不变。
  ........................................................................ [ 82%]
  ...............                                                          [100%]
  87 passed, 183 deselected in 73.21s (0:01:13)
  隔离验证完成，临时数据库已清理。
```

**测试计数**：新增测试 **61 条 = 35 单测 + 26 集成**（R1 返工集成 18 → 26，新增 8 条）；离线 `183 passed, 87 deselected`；全量 `270 passed`（T11 基线 209 → 270）；隔离临时库 `87 passed, 183 deselected`；全部 0 failed、10/10 退出码 0。`VERIFICATION.md` 相对 Markdown 链接核验 `links=10 unique=9 broken=0`（0 断链）。

**本机开发库洁净核验**：`tenants=['t_demo','t_other']`；`opportunities=1`；`quotes=0`、`quote_lines=0`、`audit_events=0`、`idempotency_records=0`、`review_rounds=0`、`review_tasks=0`、`review_decisions=0`、`delivery_packages=0`；`pg_database` 中 `pilot_check_%`/`pilot_t12_%` 临时库残留 `[]`。

## 4. 验证范围、影响面与回滚方案

- **接口与影响面**：E07 修订 `POST /v1/quotes/{quote_id}/revisions`（`sales owner`、`Idempotency-Key`、`If-Match` 强 ETag + `base_rev`、`changes` 4 键 + `reason` 1–200；旧版 `SUPERSEDED`/终态保留、`IN_REVIEW` 轮次取消、`price_expired` 原子回滚、`discount_out_of_range` 前置）；共享守卫 `lifecycle.assert_quote_submittable`/`validate_quote_for_submission`（§2.2.9 顺序、owner 404 防御、同连接安全过期、预算阻断，供 T13 复用）；比较 `GET /v1/quotes/{quote_id}/compare`（三视角裁剪、默认 `max-1→max`、逐分 `Decimal` 差值、M3 负零修复）；§5.4 同步懒过期（`GET quote`/`GET compare`/`POST revisions`/守卫）；审计 `quote.revised`/`review.round_cancelled`/`quote.expired`/`review.round_expired` 精确白名单与事务回滚；无新增/修改迁移、无 Schema/Event/配置开关/锁文件/前端变更。
- **回滚方案**：本分支仅含 T12-BE 实现（`c311176` + `f216852`，经 `127f600` 合入）与 QA 测试/证据；回滚直接 `git revert` 本 PR 合并提交或撤回 `feat/p2-t12` 即可，无需数据库迁移回滚；测试所有业务写入均在随机隔离租户内并在 fixture `finally` 清理，临时验证库由 `scripts/verify_postgres.py` `DROP DATABASE` 清理，不触碰 `t_demo`/`t_other` 种子数据。

## 5. 遗留边界与实接 / 替身 / 待接入

- **未验证/不在 T12 范围**：T13 `POST /v1/quotes/{id}/reviews`、`GET /v1/review-tasks`、`POST /v1/review-tasks/{id}/decisions` 与 `no_eligible_approver` 校验；T14 交付包生成与授权下载；P3 轮次锁、迟到事件对账、唯一恢复事件与 C06 完整验收（T19）；D04/D05 前端页面；P4 模型差价解释；M5 `_resolve_revision_refs` fail-closed 演进边界。本分支未实现也未以 Mock/Fixture 冒充通过。
- **传输与集成边界**：FastAPI `TestClient`（进程内真实 ASGI 栈）驱动真实 PostgreSQL 16，未启动外部 `uvicorn`/未做网络 TLS/多实例压测；并发用单进程双线程 Barrier 验证 PostgreSQL 行锁与唯一约束（不同键 `[201,412]`、同键 `[201,201]`），有效期/截止以数据库 `now()` 判定；行增删比较因 P2 每商机仅 1 份 `rev=1` 方案由领域单测覆盖并在 `VERIFICATION.md` 如实登记。
- **实接 / 替身 / 待接入（一行声明）**：**实接**：真实 PostgreSQL 16（`0003_p2_sales_loop`）与隔离临时库、真实 FastAPI ASGI 路由/鉴权/异常处理、E07 修订/比较/三视角裁剪/共享送审守卫（H1 返工）/同步懒过期/预算阻断/摘要复用/并发锁与幂等/审计回滚全链路 10 条必测命令；**替身**：`K1` 固定引用白名单（`D1@2`/`D2@1`）、`PL-01` 合成目录/价表/13% 税率/`P2-AP-1`/`P2-TPL-1`、演示有效期配置（`OD-02` 未签认）与测试临时 JWT 密钥；**待接入**：`T13-BE` 送审/待办/决定端点与 `no_eligible_approver`（复用本次收口的守卫）、`T14-BE` 交付包与授权下载、P3 轮次锁/迟到回调/恢复事件与 C06 完整验收、P5/P6 真实知识发布/检索、`OD-02` 真实财务政策签认、D04/D05 前端页面。

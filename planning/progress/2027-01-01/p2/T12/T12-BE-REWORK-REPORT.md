# T12-BE 盲审 R1 返工报告（修复 H1 / M1 / M2）

## 1. 交付状态

- **分支**：`feat/p2-t12-be`（基于 `c311176`，未触碰 `feat/p2-t12`）
- **新提交**：`f21685261f367e2830e09350739a9f8336b59857`
- **推送**：已推送到 `origin/feat/p2-t12-be`（`c311176..f216852`）；未创建 PR
- **变更文件（3 个，均在 T12-BE 返工白名单内，UTF-8 无 BOM + LF）**：
  - `src/pilot/application/lifecycle.py`（H1：共享送审守卫重排 + 同连接独立短事务过期持久化 + sales-owner 404 防御前提）
  - `src/pilot/application/expiry.py`（仅更新 `persist_quote_expiry` docstring：标注仅限无锁调用方、会占用第二连接，不得在持锁事务内调用；函数保留以免破坏任何导入）
  - `src/pilot/application/quoting.py`（M1：折扣越界前置校验；M2：`get_quote` 先无锁验权、仅过期才加行锁）
- **未触碰**：`tests/**`、`src/pilot/web/**`、`migrations/**`、`pyproject.toml`、`uv.lock`、`docs/**`、`planning/**`、`scripts/**`、其他后端模块。

## 2. H1 修复详情（`lifecycle.validate_quote_for_submission` / `assert_quote_submittable`）

函数名与全部必填/可选参数保持完全向后兼容（`conn, actor, quote_id, *, trace_id="", revision=None, expected_revision=None, expected_content_hash=None, expected_row_version=None`）。

### 2.1 权限/归属防御前提（无锁、无过期写库）
- 新增 `_require_sales_owner(conn, actor, quote_id)`：任何行锁或懒过期写库之前执行只读查询：
  - `actor.role != "sales"` → `404 not_found`；
  - 按 `tenant_id + quote_id` 查不到报价（含跨租户）→ `404 not_found`；
  - 按 `tenant_id + opportunity_id + owner_id == actor.user_id` 查不到归属（同租户非 owner 销售 / 异常机会）→ `404 not_found`。
- docstring 明确注明：T13 调用方仍应先按契约 §2.3 处理受派审批人 403 / 停用成员 403；本守卫额外做 `sales owner` 404 防御兜底，防止误用触发锁或懒过期写库。

### 2.2 校验顺序（严格对齐契约 §2.2.9 / §5.3 / §5.4）
1. **加锁**：通过归属前提后，按 §5.3 对最新报价行做 `SELECT ... FROM quotes WHERE tenant_id=:tid AND id=:qid ORDER BY rev DESC LIMIT 1 FOR UPDATE`（`_latest_quote_row(..., lock=True)`）。
2. **§2.2.9 步骤 1（前提校验，非破坏）**：
   - `expected_row_version` 不符 → `412 version_mismatch`
   - `expected_revision` 不符 → `412 version_mismatch`
   - `expected_content_hash` 不符 → `412 content_hash_mismatch`
3. **§2.2.9 步骤 2（旧版/状态校验，非破坏）**：
   - `revision is not None and revision != locked["rev"]` → `409 version_superseded`
   - `status != "DRAFT"` → 按 `states.quote_submission_error(status, is_latest=True)` 映射 `409 version_superseded` / `quote_rejected` / `quote_expired` / `state_conflict`；数据库已是 `EXPIRED` 时直接 `409 quote_expired`，零额外写库。
4. **§2.2.9 步骤 3（加锁后取最新 DB 时间重检）**：
   - 先取得 `FOR UPDATE` 行锁，**之后**才调用 `now = expiry.database_now(conn)`；
   - `expiry.quote_will_expire(conn, locked, now)` 为真：调用 `_expire_in_fresh_transaction` 持久化 `EXPIRED` + 对应审计后抛 `409 quote_expired`；
   - 未到期：使用**同一个加锁后 `now`** 校验 `PL-01` 价表窗口（`price_book_valid` 按契约 `[effective_from, effective_to)`），过期 → `409 price_expired`。
5. **§2.2.9 步骤 4（预算阻断）**：
   - `approval.submission_block_code(bool(locked["can_submit"]), blockers)` 非空（`can_submit=False` 或 `blockers` 非空）→ `409 quote_blocked`。
6. 全部通过返回已 `FOR UPDATE` 锁定的 `dict(locked)`。

### 2.3 不借第二连接、不误提交调用方临时写的过期持久化
`_expire_in_fresh_transaction(conn, actor, quote_id, trace_id)` 推荐实现经实测调整如下：

- **实测发现（SQLAlchemy 2.0.59）**：在 `with engine.begin() as conn:`（或 `with conn.begin():`）内调用 `conn.rollback()` 后，原 context-manager `RootTransaction` 虽已 close 但仍挂在 `conn._trans_context_manager` 上；随后直接 `with conn.begin():` 会抛 `InvalidRequestError: Can't operate on closed transaction inside context manager...`，并且即使异常被捕获外层 `__exit__` 也会报同类错误。因此推荐伪代码不能原样用于 `with engine.begin()` 调用形态。
- **实际实现**（同一 DBAPI 连接、无第二条池连接、无自死锁）：
  1. 保存当前 `conn._trans_context_manager` 上下文令牌；
  2. `conn.rollback()`：释放当前事务持有的 `opportunities`/`quotes` 行锁，并回滚调用方此前在同一事务中尚未提交的临时写（如 `idempotency.reserve` 占位行）；该调用本身不会改变 `RootTransaction` 对象状态，仅关闭当前事务上下文；
  3. 临时解除（置 `None`）已关闭的 context-manager 令牌，使 `with conn.begin():` 可在同一连接上开启新的独立短事务；
  4. 在 `with conn.begin():` 内重新按 §5.3 对最新报价行 `FOR UPDATE`，取 `fresh_now = expiry.database_now(conn)`，调用 `expiry.expire_quote_if_needed(conn, actor, fresh_locked, db_now=fresh_now, trace_id=trace_id)`；退出 `with` 自动提交 `EXPIRED` 状态、轮次/任务联动与审计；
  5. `finally` 恢复原 context-manager 令牌；
  6. 抛出 `409 quote_expired`。
- 该实现不使用 `conn.engine` 第二连接，不再产生 T13 预锁 `quotes` 时的自死锁，也不增加并发连接池占用；调用方已提前写入的幂等占位随 `rollback` 清零。
- `expiry.persist_quote_expiry` 仍保留导出与现有签名（无内部/测试引用），但 docstring 已标注「仅限无锁调用方，持锁事务内调用会自死锁；共享守卫已改用同连接独立短事务」。

## 3. M1 修复详情（`quoting.revise_quote` 折扣越界校验顺序）

- 将 `discount_requested` 越界校验（`approval.discount_out_of_range(Decimal(...))` → `422 discount_out_of_range`，`field_errors=["discount_requested"]`）前移到：
  - 解析请求体并做非锁定鉴权/归属判定（`actor.role`、受派审批人 403/其他 404、`require_sales_owner` 非锁归属检查、`parse_if_match` 格式校验）之后；
  - 获取 `opportunities ... FOR UPDATE`、`quotes ... FOR UPDATE` 行锁与 `idempotency.reserve` 之前。
- 效果：`0.1001` 等非法折扣不再争抢商机/报价行锁；即使复用历史已成功 `Idempotency-Key`，也稳定返回 `422 discount_out_of_range`，不再误返 `409 idempotency_conflict`；源报价行、行项、审计与幂等记录零变化；未授权主体仍先得到 403/404，不泄露校验信息。
- 继承 base 折扣的下限/上限校验仍保留（base 合法时无副作用）。

## 4. M2 修复详情（`quoting.get_quote` 验权前加锁）

- 销售分支改为两阶段：
  1. **无锁读取**：按 `tenant_id + quote_id (+ revision)` 读取目标行（无 `FOR UPDATE`），做 `opportunities.owner_id == actor.user_id` 归属判定；不存在/非 owner → `404 not_found`（零加锁、零懒过期写库）。非销售角色分支保持原有受派审批人 `403 forbidden` / 其他 `404 not_found`，同样不加锁。
  2. **仅按需升级加锁**：仅当无锁快照满足 `expiry.quote_will_expire(conn, row, db_now)` 时，才按 §5.3 对目标 `quotes` 行加 `FOR UPDATE`（默认取最新行、指定 `revision` 取指定行），重新调用 `expiry.database_now(conn)`，执行 `expiry.expire_quote_if_needed(...)`，并用返回行刷新响应体与 `ETag`（过期时 `row_version + 1`）。
- 效果：非 owner / 越权访问与常态未过期读取不再争抢 `quotes` 行锁；过期场景仍保证单次审计幂等与精确 `row_version`/`ETag`。

## 5. 隔离临时库冒烟实测（全新临时库 + 跑完即 `DROP DATABASE`，不落盘脚本）

在全新 `pilot_t12_rework_<hex>` 临时库（`CREATE DATABASE` → `alembic upgrade head` → 合成租户/成员/PL-01 价表）运行不落盘脚本，全部断言通过（`ALL REWORK SMOKE ASSERTIONS PASSED` / `temp db dropped`），覆盖：

### H1
1. **已过期 DRAFT + 错 `expected_row_version=99` / `expected_revision=99` / 错 `content_hash`**：分别返回 `412 version_mismatch` / `412 version_mismatch` / `412 content_hash_mismatch`；行保持 `DRAFT`、`row_version` 不变、`quote.expired` 审计 0 条。
2. **已过期最新 rev2 + 旧 `revision=1`**：返回 `409 version_superseded`；rev2 保持 `DRAFT`、`row_version` 不变、`quote.expired` 审计 0 条。
3. **非 owner / 非 sales（technical、finance、product_manager）/ 跨租户**：一律 `404 not_found`；过期源行保持 `DRAFT`、审计 0 条（零锁、零写库）。
4. **形态 A `with engine.begin() as conn:` 直接调用**（过期 DRAFT）：`409 quote_expired`，事务结束自动提交过期：`status='EXPIRED'`、`row_version=2`、`quote.expired` 审计 1 条且 `trace_id` 正确；第二次调用直接命中步骤 3，`409 quote_expired`，`row_version` 仍 2、审计仍 1 条。
5. **形态 B `with engine.begin() as conn:` 内先预锁 `opportunities FOR UPDATE` + `quotes FOR UPDATE` + 插入未提交 `idempotency_records` 占位**：无死锁、无异常；`409 quote_expired`；外层事务结束后核验：幂等占位行为 0、`quotes.status='EXPIRED'`、`row_version=2`、`quote.expired` 审计 1 条且 trace 正确。
6. **形态 C QA 风格 `conn = engine.connect(); transaction = conn.begin(); ... transaction.rollback()`**：`409 quote_expired`；过期状态与 1 条审计已落库；迟到的 `transaction.rollback()` 不报错（仅 SQLAlchemy 既有 `SAWarning: transaction already deassociated from connection`）。
7. **正常路径**：未过期 DRAFT 守卫成功返回已 `FOR UPDATE` 锁定行（`DRAFT`, `row_version=1`）；随后设置价表过期再调用 → `409 price_expired`。
8. Check `IN_REVIEW` 轮次超期行：按 §2.2.9 步骤 2 状态先于懒过期，守卫直接 `409 state_conflict` 且零改库；`GET /v1/quotes/{id}` 仍能按 §5.4 懒过期轮次/任务/报价并写 `review.round_expired(deadline)` + `quote.expired(round_timeout)`（旧 smoke 回归确认）。

### M1
9. **已成功键复用 + `0.1001`**：先用 key=`m1-key` 成功修订 V1→V2（10%）；再用同一 key 提交 `discount_requested="0.1001"`、`base_rev=2`、`If-Match: "1"` → 返回 `422 discount_out_of_range`（`field_errors=["discount_requested"]`），不是 `409 idempotency_conflict`；仅 rev1/rev2 两行、rev2 仍 `DRAFT` 10% 不变。
10. **锁争用实测**：另一连接对报价行持 `FOR UPDATE` 锁，第三连接设 `SET LOCAL lock_timeout='300ms'` 调用 `revise_quote` 提交 `0.1001` → 立即返回 `422 discount_out_of_range`（未触发锁等待/超时），证明确实未争抢行锁。

### M2
11. **非 owner 读取无锁**：另一连接持有目标 `quotes` 行 `FOR UPDATE` 锁，读取连接设 `SET LOCAL lock_timeout='300ms'` 调用 `get_quote`（同租户非 owner 销售）→ 立即 `404 not_found`（未出现锁超时/DBAPI 错误）。
12. **owner 未过期读取无锁**：持有行锁期间，owner 读取同一未过期报价 → 立即 `200 DRAFT`（未争抢行锁）。
13. **过期读取升级与幂等**：过期 corp 的报价由非 owner HTTP GET → `404`、行仍 `DRAFT`、审计 0；owner GET → `200`、`ETag: "2"`、`status='EXPIRED'`、`row_version=2`、`quote.expired` 审计 1 条；第二次 owner GET → 仍 `ETag: "2"`、`row_version=2`、审计仍 1 条。

### 回归
14. 原有 `smoke_t12_full.py`（修订/三视角比较/幂等/并发/重签/价表过期等）在更新「IN_REVIEW 守卫顺序」预期后全部通过；临时库均已 `DROP DATABASE`，`pg_database` 中 `pilot_t12_%` / `pilot_check_%` 临时库数量为 0。

## 6. 10 条必测命令结果（最终代码，全部退出码 0）

| 命令 | 结果 |
|---|---|
| `python -I -B -X utf8 scripts/check_project.py` | `校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项` |
| `uv lock --check` | `Resolved 42 packages` |
| `uv sync --frozen --group dev` | `Checked 41 packages in 7ms` |
| `uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `All checks passed!` |
| `uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `64 files already formatted` |
| `uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `Success: no issues found in 64 source files` |
| `uv run --frozen pytest -q -m "not postgres"` | `148 passed, 61 deselected` |
| `PILOT_TEST_POSTGRES=1 uv run --frozen pytest -q` | `209 passed in 41.12s` |
| `uv run --frozen alembic check` | `No new upgrade operations detected.` |
| `uv run --frozen python -X utf8 scripts/verify_postgres.py` | 临时库 downgrade/upgrade/check + seed + `61 passed, 148 deselected`；`隔离验证完成，临时数据库已清理。` |

（PostgreSQL 相关命令均在进程内加载 `/f/study/opportunity-pilot/.env`，未复制 `.env` 入库、未输出凭据。）

## 7. 交接与声明

- 本返工只动 3 个白名单源文件；未改测试（`QA-T12` 测试归其分支），未创建 PR，未触碰 `feat/p2-t12`。
- 供 T13-BE 复用注意：守卫现在先做只读 `sales owner` 404 兜底并自行锁定最新报价行（成功后返回已锁行）；T13 仍先执行 §2.3 受派/停用校验与幂等重放预检；过期时守卫会回滚调用方当前事务（含 `idempotency.reserve` 占位）并在同连接提交 `EXPIRED` 后抛 409，调用方不应在捕获该 409 后继续使用同一事务写入。
- **实接 / 替身 / 待接入**：**实接**：共享送审守卫（同连接独立短事务过期持久化、§2.2.9 顺序、owner 404 防御）、`revise_quote` 折扣前置校验、`get_quote` 无锁验权与按需过期升级；本机真实 PostgreSQL 16 + 隔离临时库实测。**替身**：合成 `K1`/`PL-01` 基线、演示有效期与测试 JWT 密钥（OD-02 未签认）。**待接入**：`QA-T12` 测试与证据复核、`T13-BE` 送审/待办/决定端点（含 `no_eligible_approver`）、`T14-BE` 交付与下载、P3 轮次锁/迟到回调/C06 完整验收。

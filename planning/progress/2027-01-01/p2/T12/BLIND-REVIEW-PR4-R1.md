# PR #4 / T12 异源独立盲审与本机实测复核报告

- **审查对象**：PR #4（`https://github.com/nieshengkang/opportunity-pilot/pull/4`，`feat/p2-t12 -> feat/w1-p0-p1`）
- **基线与提交**：
  - Base：`origin/feat/w1-p0-p1`
  - Head：`6b0392f4b770d9ca3c457e40d6650607723338d4`（2 commits：`c311176` `T12-BE` 9 文件 + `6b0392f` `QA-T12` 3 文件）
- **审查性质**：完全只读异源独立盲审（零修改仓内文件、零 commit/push/approve/merge）+ 本机真实 PostgreSQL 16 全套 10 条必测命令独立复跑
- **审查日期**：2027-01-01
- **对照基准**：`AGENTS.md`、`WORK_EXECUTION_PROTOCOL.md`、`.ai/OWNERSHIP.md`、`.ai/roles/qa.md`、`.ai/templates/reviewer-prompt.md`、`planning/issues/T12.md`、`docs/01-prd/10-P2范围与规则人工裁决补充-v1.0.md`、`docs/03-database/02-P2-schema.md`、`docs/04-api/02-P2-sales-loop.md`

---

## 分级统计总览

| 级别 | 数量 | 摘要 |
|---|---:|---|
| **Blocking** | **0** | 无阻断合并项 |
| **High** | **1** | `lifecycle.validate_quote_for_submission` 校验顺序与契约 §2.2.9 偏差、加锁后未重检懒过期及 T13 复用的预锁/连接池/归属前提风险 |
| **Medium** | **5** | `revise_quote` 折扣越界与幂等占位顺序不一致、`get_quote` 验 owner 前加锁、3 项次要集成覆盖空白、`VERIFICATION.md` 2 处笔误、`_resolve_revision_refs` 局部边界 |
| **Passed** | **12** | 白名单/零越界、领域纯度与 M3、逐行比较与三视角裁剪、E07 修订事务/状态机/锁序/并发/审计/幂等、权限矩阵（含 §2.3 `product_manager=404`）、懒过期幂等、10 条本机命令全绿、远端 CI 全绿、DB 洁净与零断链 |

---

## Blocking（0 项）

无。PR #4 在当前 T12 范围（不含 T13 送审接口、不含前端页面、不新增迁移）内无违反 SSOT 硬规则、无越界改文件、无数据完整性破坏、无安全/金额泄露、无测试或 CI 失败项。

---

## High（1 项）

### H1 · 共享送审守卫 `lifecycle.validate_quote_for_submission` 校验顺序偏离契约 §2.2.9、存在加锁后 TOCTOU 窗口及 T13 复用陷阱

- **位置**：`src/pilot/application/lifecycle.py#L78-L109`、`src/pilot/application/expiry.py#L176-L205`
- **对照契约**：`docs/04-api/02-P2-sales-loop.md` §2.2.9（`POST /v1/quotes/{quote_id}/reviews` 校验顺序）、§5.3（锁顺序）、§5.4（同步懒过期）
- **具体问题**：
  1. **校验顺序与 §2.2.9 不一致**：契约 §2.2.9 明确规定送审校验顺序为 **(1) `revision`/`If-Match`（412 `version_mismatch`）与 `content_hash`（412 `content_hash_mismatch`）→ (2) 状态必须 `DRAFT`（409 `version_superseded`/`quote_rejected`/`quote_expired`/`state_conflict`）→ (3) 懒过期与价表窗口检查 → (4) `can_submit`/`blockers`（409 `quote_blocked`）**。但当前实现在第 78–84 行先对未加锁读到的 `row` 执行 `quote_will_expire` + `persist_quote_expiry` 并立即抛 `409 quote_expired`，早于 `expected_row_version`、`expected_revision`、`expected_content_hash` 与 `revision != latest.rev` 校验。当最新版本恰好到期时，传入错误 `If-Match`/`content_hash` 或旧版 `revision=1` 会先落库过期状态并返回 `409 quote_expired`，而不是契约要求的 `412` 或 `409 version_superseded`。
  2. **加锁后未重检 TOCTOU 窗口**：第 81 行在未加锁读取后取 `now = expiry.database_now(conn)`，第 85 行再 `SELECT ... FOR UPDATE` 获取 `locked`，之后不再用加锁后的 `database_now(conn)` 重检 `quote_will_expire(conn, locked, now)`，也不更新 `price_book_valid` 所用 `now`。若在等待行锁期间跨过 `valid_until` 或 `effective_to` 边界，已过期行可能绕过守卫。
  3. **T13 集成时的隐式前提风险**：
     - `persist_quote_expiry(conn.engine, ...)` 在外层 `conn` 事务仍打开时另起第二条数据库连接并对同一 `quotes` 行执行 `SELECT ... FOR UPDATE`。若 T13 调用方在调用 `validate_quote_for_submission` 之前已锁住 `quotes` 行，将直接**自死锁**；同时高并发下每个请求同时占用 2 条连接池连接存在连接池耗尽死锁风险。
     - 函数本身未校验 `actor.role == "sales"` 及 `opportunity.owner_id == actor.user_id`（且 docstring 未注明），若 T13 未先执行 `require_sales_owner`，非 owner 可能触发独立事务的懒过期写库。
- **影响与建议**：由于 T12 尚未暴露 `POST /v1/quotes/{quote_id}/reviews` 端点（归属 T13），本项不阻断 T12 验收，但**强烈建议在 T13-BE 实现 `POST /reviews` 前（或本次合并前小修）调整 `validate_quote_for_submission`**：先做权限/前提明确化与非破坏的 412/旧版检查，再在 `FOR UPDATE` 后用最新数据库时间重检有效期/价表（独立持久化过期时须在未持行锁前或明确释放/独立事务边界处理），并补齐「最新版已过期 + 传旧 `revision=1` / 错 `expected_*`」的集成测试。

---

## Medium（5 项）

### M1 · `revise_quote` 对 `discount_out_of_range` 的校验位于 `idempotency.reserve` 与加锁之后

- **位置**：`src/pilot/application/quoting.py#L906-L955`（对比 `create_quote` `#L483-L495`）
- **详情**：`create_quote` 在加锁/幂等占位前先校验 `approval.discount_out_of_range(discount)`（越界直接 422）；而 `revise_quote` 先锁 `opportunities` + `quotes` 并调用 `idempotency.reserve`，直到第 950 行才校验折扣越界。新键虽会随异常回滚不留占位，但若复用已成功旧键提交 `"0.1001"` 会返回 `409 idempotency_conflict` 而非 `422 discount_out_of_range`，且非法折扣会不必要地争抢商机与报价行锁。建议将 `provided_discount` 的范围校验提前到加锁与 `idempotency.reserve` 之前。

### M2 · `get_quote` 在校验 `opportunity.owner_id` 之前即对 `quotes` 加 `FOR UPDATE` 锁

- **位置**：`src/pilot/application/quoting.py#L1231-L1246`
- **详情**：`get_quote` 先对目标 `quotes` 行执行 `SELECT ... FOR UPDATE`，随后才查询 `opportunities.owner_id` 并对非 owner 销售抛 `404`。虽在 `expire_quote_if_needed` 之前即回滚、不会泄露或篡改数据，但同租户非 owner 销售并发读取仍会短暂与 owner 的写事务争抢行锁。建议改为 `JOIN opportunities` 或先验归属后再对行加锁。

### M3 · 集成测试仍有 3 处次要路径未直接覆盖

- **位置**：`tests/integration/test_p2_revisions.py`
- **详情**：
  1. 同步懒过期已实测 `GET /v1/quotes/{id}` 与 `lifecycle.assert_quote_submittable`，但未直接测试 `GET /v1/quotes/{id}/compare` 与 `POST /v1/quotes/{id}/revisions` 面对「数据库尚未置 `EXPIRED` 但已过 `valid_until`/`deadline_at` 的行」时的自动懒过期行为（含 `IN_REVIEW` 超期后修订走 `quote.expired`/`review.round_expired` 而非 `review.round_cancelled` 的路径）。
  2. 未显式测试 `POST /v1/quotes/{id}/revisions` 成员停用后同键重放返回 `403` 及双线程**同幂等键**并发修订返回 `[201, 201]`（虽共享底层 `member()` 与 `opportunities FOR UPDATE` + `idempotency.reserve` 机制）。
  3. 未覆盖 `lifecycle.assert_quote_submittable` 面对「最新 rev 已过期 + 传入旧 `revision=1` 或错误 `expected_*`」的组合（见 H1）。

### M4 · `VERIFICATION.md` 存在 2 处不影响结论的文字笔误

- **位置**：`planning/progress/2027-01-01/p2/T12/VERIFICATION.md#L24`、`#L32`
- **详情**：
  1. 第 24 行（AC1）将 Vector 2 简写为 `content_hash=de89fa89…7186`，实际 Vector 2（第 28 行 AC5 已正确给出全文 `de89fa899faa4ec2cd61c34ce19091d3ca74143efc84e464e1e5f6aed37fb186`）末 4 位为 `b186` 而非 `7186`。
  2. 第 32 行（AC9）重复书写了 `required_roles=["technical","finance"]`（`required_roles=["technical","finance"]`、`required_roles=["technical","finance"]` 为 `DRAFT` 时应派岗位）。

### M5 · `_resolve_revision_refs` 在仅显式传入 `proposal_rev`/`match_id` 且存在新 `DRAFT` 需求时一律报 `409 requirement_not_confirmed`

- **位置**：`src/pilot/application/quoting.py#L680-L693`
- **详情**：当商机已基于 `req rev=1 (CONFIRMED)` 建单、后又新建 `req rev=2 (DRAFT)` 时，若调用方修订 `changes={"proposal_rev": 1}`（未传 `requirement_rev`），因 `provided_prop=True` 触发检查 `latest_req.status == "CONFIRMED"` 而返回 `409 requirement_not_confirmed`。作为 fail-closed 策略本身安全，仅记录为后续演进边界说明。

---

## Passed（12 项关键核验通过）

1. **所有权、白名单与零越界（100% 通过）**：`git diff --name-status origin/feat/w1-p0-p1...HEAD` 精确为 12 个文件（`c311176` `T12-BE` 9 文件 + `6b0392f` `QA-T12` 3 文件），全部 UTF-8 无 BOM + LF，100% 落在 `planning/issues/T12.md` 白名单内；零触碰 `src/pilot/web/**`（CB-6/R7）、`migrations/**`、`pyproject.toml`、`uv.lock`、既有 P1/T10/T11 测试、`docs/**`、`AGENTS.md`、`.ai/**`、`WORK_STATE.md`、`planning/ISSUE_CATALOG.csv`、`fixtures/**`、`scripts/**`。
2. **领域层纯度（通过）**：逐文件审阅 `src/pilot/domain/*.py`（含新增 `comparison.py` 与修改 `pricing.py`/`approval.py`/`states.py`），零导入 FastAPI/Pydantic/SQLAlchemy/psycopg/Starlette，且 `tests/unit/test_p2_comparison.py` 通过 AST 扫描守护。
3. **M3 负零格式化修复（通过）**：`src/pilot/domain/pricing.py` 的 `format_money`/`format_rate` 均先按 `ROUND_HALF_UP` 舍入再判断 `rounded == 0`，实测 `Decimal("-0.001") -> "0.00"`、`Decimal("-0.005") -> "-0.01"`、`Decimal("-0.0000004") -> "0.000000"`、`Decimal("-0.0000005") -> "-0.000001"`，彻底杜绝 `"-0.00"` / `"-0.000000"`。
4. **逐行比较算法 `build_comparison`（通过）**：全程 `Decimal` 运算，17 个顶层键与 `totals`/`lines`/`added_lines`/`removed_lines` 结构严格符合契约 §3.4；`lines` 按 `to_revision` `line_no` 升序并追加 `removed` 行；正确输出 `added`/`removed`/`changed`/`unchanged`、`delta` 固定小数位（`"0.00"` 不省略）、`evidence_changed` 对引用顺序无关并对引用或 `release_id` 变化敏感。
5. **三视角比较裁剪 `crop_comparison`（通过）**：`sales` 与受派 `finance`（含历史任务记录）返回深拷贝全量金额/折扣/合计视图且无 `technical_changes` 键；受派 `technical` 将 `discount_rate`、`totals` 全部 6 个金额键（保留 `can_submit`）、`lines`/`added_lines`/`removed_lines` 全部 5 个价格/净额/税额/含税字段严格置 `null`，响应 JSON 零价格/折扣数字泄露，保留 `qty`/`line_no`/`sku`/`name`/`change`/版本对/`approval_invalidated`/`evidence_changed`。
6. **E07 修订事务原子性、锁序与状态机（通过）**：`revise_quote` 遵循 `opportunities -> quotes -> review_rounds -> review_tasks` 统一锁序；先校验 `If-Match`/`base_rev`/源状态/折扣上限/引用一致性/价表窗口，再改源状态并插新版本，价表过期（409 `price_expired`）与折扣 >10%（422 `discount_out_of_range`）零污染源行；`DRAFT`/`IN_REVIEW`/`APPROVED` 置 `SUPERSEDED`+`superseded_by_rev`、`REJECTED`/`EXPIRED` 保持原终态并写 `superseded_by_rev`、`DELIVERED`/`CANCELLED` 拒 409 `state_conflict`；`IN_REVIEW` 修订取消 PENDING 轮次与 PENDING 任务、保留已 APPROVED 任务与历史 `review_decisions`，且 `approval_invalidated` 仅在源为 `IN_REVIEW`/`APPROVED` 时为 `true`。
7. **审计目录与回滚原子性（通过）**：`quote.revised`（7 键）、`review.round_cancelled`（5 键）、`quote.expired`（3 键）、`review.round_expired`（5 键）均通过 `audit.record_audit` 白名单校验、与业务写同事务，不含 `reason`/原话/令牌/路径；审计抛 `SQLAlchemyError` 时完整回滚业务行与幂等占位并返回 503，故障恢复后同键可重试成功。
8. **并发与幂等安全（通过）**：双线程并发修订（同 `If-Match`/`base_rev`、不同幂等键）精确 `[201, 412]`，数据库仅 1 条 V2、V1 仅 `SUPERSEDED` 一次、1 条 `quote.revised` 审计；同键同参重放返回原 201 与原 `ETag`（新 `X-Trace-ID`）不二次修订/不增审计，同键异参 `409 idempotency_conflict`。
9. **权限矩阵严格对齐契约 §2.3（通过）**：逐项对照 `docs/04-api/02-P2-sales-loop.md` §2.3 与 §2.2.8 确认：`POST /v1/quotes/{id}/revisions` 上 `sales owner` 201、受派 `technical`/`finance` 403、停用成员 403、未认证 401（含 `WWW-Authenticate: Bearer`）、未受派 `technical`/`finance` 与同租户非 owner 销售与跨租户销售与 `product_manager`/`knowledge_admin` 均为 `404 not_found`——`QA-T12` 在 `VERIFICATION.md` 披露的 `product_manager=404` 100% 符合冻结契约 §2.3。
10. **同步懒过期幂等性（通过）**：`expiry.py` 使用 PostgreSQL `SELECT now()`，`IN_REVIEW` 下轮次 `deadline_at` 优先于 `valid_until`（对应 `round_timeout`/`deadline` vs `quote_validity`），已过期/终态行重复读取不修改 `row_version`、不重复写 `quote.expired`/`review.round_expired` 审计；`lifecycle.py` 在外层回滚场景仍可通过 `persist_quote_expiry` 持久落库过期状态。
11. **证据文档真实性与零断链（通过）**：`planning/progress/2027-01-01/p2/T12/VERIFICATION.md` 全部 10 条相对 Markdown 链接经脚本逐一校验 `missing=[]`（0 断链）；每条 AC 论述与 `test_p2_comparison.py`/`test_p2_revisions.py` 实际断言一致；严守 Anti-Fake，明确未宣称 P3 C06 完整验收通过、未宣称 T13/T14 或 UI 已完成。
12. **本机 10 条必测命令、远端 CI 与数据库洁净度全部通过（通过）**：见下文精确证据。

---

## 变更文件与白名单核验（12/12 合法）

| 提交 | 切片 | 状态 | 文件路径 | 编码/换行 | 白名单结论 |
|---|---|---|---|---|---|
| `c311176` | T12-BE | M | `src/pilot/api/quotes.py` | UTF-8 无 BOM / LF | ✅ 白名单内 |
| `c311176` | T12-BE | M | `src/pilot/application/errors.py` | UTF-8 无 BOM / LF | ✅ 白名单内 |
| `c311176` | T12-BE | A | `src/pilot/application/expiry.py` | UTF-8 无 BOM / LF | ✅ 白名单内 |
| `c311176` | T12-BE | A | `src/pilot/application/lifecycle.py` | UTF-8 无 BOM / LF | ✅ 白名单内 |
| `c311176` | T12-BE | M | `src/pilot/application/quoting.py` | UTF-8 无 BOM / LF | ✅ 白名单内 |
| `c311176` | T12-BE | M | `src/pilot/domain/approval.py` | UTF-8 无 BOM / LF | ✅ 白名单内 |
| `c311176` | T12-BE | A | `src/pilot/domain/comparison.py` | UTF-8 无 BOM / LF | ✅ 白名单内 |
| `c311176` | T12-BE | M | `src/pilot/domain/pricing.py` | UTF-8 无 BOM / LF | ✅ 白名单内 |
| `c311176` | T12-BE | M | `src/pilot/domain/states.py` | UTF-8 无 BOM / LF | ✅ 白名单内 |
| `6b0392f` | QA-T12 | A | `tests/unit/test_p2_comparison.py` | UTF-8 无 BOM / LF | ✅ 白名单内 |
| `6b0392f` | QA-T12 | A | `tests/integration/test_p2_revisions.py` | UTF-8 无 BOM / LF | ✅ 白名单内 |
| `6b0392f` | QA-T12 | A | `planning/progress/2027-01-01/p2/T12/VERIFICATION.md` | UTF-8 无 BOM / LF | ✅ 白名单内 |

> 注：当前 Windows worktree `git status` 显示 16 个历史文档/脚本文件的纯 CRLF/LF 行尾差异（`git diff -w --stat` 为空），非 PR #4 变更。

---

## AC1–AC11 逐条盲审核验结论

| AC | 核验结论 | 盲审依据 |
|---|---|---|
| **AC1（修订版本与前提）** | **通过** | `quoting.revise_quote` 强制 `sales owner`、`If-Match`（缺/畸形 422 `["if-match"]`，不符 412）与 `base_rev`（不符 412）；201 返回 `{quote, comparison, approval_invalidated}`，新行 `rev=base+1`、`status='DRAFT'`、`row_version=1`、`submitted_by/at=NULL`、`change_reason` trim 落库并重算金额/有效期/摘要/行项。 |
| **AC2（旧版状态与 C06 前置不变量）** | **通过** | `DRAFT`/`IN_REVIEW`/`APPROVED` → `SUPERSEDED`+`superseded_by_rev`；`REJECTED`/`EXPIRED` 保持终态写 `superseded_by_rev`；`IN_REVIEW` 取消活动轮次与 PENDING 任务并保留已 APPROVED 任务与历史决定、审计 `review.round_cancelled`；`DELIVERED`/`CANCELLED` 拒 409 `state_conflict`；旧版不可提交（409 `version_superseded`）；`approval_invalidated` 口径准确。 |
| **AC3（可变更集与 R2/R3 校验）** | **通过** | `RevisionChanges` `extra="forbid"` 仅允许 4 键且拒显式 `null`；`reason` trim 后 1–200；`discount_requested > 0.10` → 422 `discount_out_of_range` 零落库；引用一致性与未确认需求阻断（412/409/404）；价表过期 409 `price_expired` 先检后改、源行零污染且恢复后同键可重试。 |
| **AC4（预算阻断 C02）** | **通过** | 5% 报价 `gross_total=364990.00`、`over_budget_by=4990.00`、`can_submit=false`、`blockers` 与 `required_roles=["technical"]` 精确一致；`test_budget_blocks_submission_before_tasks` 实测通过（`409 quote_blocked`、0 轮次/0 任务）；`10.01%` 422 拒绝不落库。 |
| **AC5（快照摘要）** | **通过** | 唯一复用 `src/pilot/domain/content_hash.py`；10% 向量 `de89fa89…b186` 与 5% 向量 `376f8a3e…a163` 在单测、集成响应、DB `quotes.content_hash` 与审计详情中逐字节一致；客户端传 `content_hash` 被 422 拒；旧版金额/行项/摘要不可变。 |
| **AC6（逐行比较 E07）** | **通过** | `GET /v1/quotes/{id}/compare` 默认 `max(rev)-1 -> max(rev)`，单版本 `409 state_conflict`，非法参数 422/不存在 404；返回 §3.4 完整 17 键 `Comparison`，全 `Decimal` 逐分差且 `"0.00"` 不省略，`added`/`removed`/`changed`/`unchanged` 与 `evidence_changed` 均实测通过。 |
| **AC7（比较视角裁剪）** | **通过** | `sales` 全量；受派 `finance`（含历史任务）保留金额/折扣/合计且无 `technical_changes`；受派 `technical` 所有价格/折扣/税额/含税（含 `added_lines`/`removed_lines`）严格为 `null`、JSON 零金额泄露；其余主体 404、停用 403、未认证 401。 |
| **AC8（不可提交状态与不可变）** | **通过** | `assert_quote_submittable` 覆盖全部 8 种状态映射（409 `version_superseded`/`quote_rejected`/`quote_expired`/`state_conflict`）与 `expected_*`（412）及价表过期（409 `price_expired`）；旧版可 `GET ?revision=` 只读、快照内容不变。*（注：最新版已过期叠传旧 `revision`/错 `expected_*` 的优先级见 H1，不违反 T12 当前已测路径，但建议在 T13 前收口。）* |
| **AC9（C06 口径，仅 P2 范围）** | **通过** | 10% 修订 V2 `revision=2`、`status='DRAFT'`、`gross_total="345780.00"`、`can_submit=true`、`required_roles=["technical","finance"]`；未送审前 `review_rounds`/`review_tasks`/`delivery_packages` 均 0 行；旧任务取消、旧决定保留且不作用于 V2；未宣称 P3 C06 完整验收通过。 |
| **AC10（权限/租户/审计/幂等/并发）** | **通过** | 权限矩阵与 §2.3 逐项一致；跨租户 404、越权/停用 403、未认证 401；`quote.revised`（7 键）与 `review.round_cancelled`（5 键）同事务、审计故障 503 全量回滚；同键重放 201 不增行/不增审计、异参 409；双线程并发修订 `[201, 412]`，旧行仅 `SUPERSEDED` 一次。 |
| **AC11（迁移与回归）** | **通过** | 零新增/修改迁移、`alembic check` 无差异、零改 `src/pilot/web/**` 与 `uv.lock`/既有测试；全套 262 用例与隔离临时库 79 用例 100% 通过。 |

---

## 本机 10 条必测命令 + 远端 CI + 数据库洁净度独立复核证据

> 在盲审隔离 worktree `C:\Users\Lenovo\orca\workspaces\opportunity-pilot\t12-blind-review` 进程内加载 `F:\study\opportunity-pilot\.env`（未复制文件、未打印凭据）独立执行：

| # | 命令 | 退出码 | 实测关键输出 |
|---:|---|---:|---|
| 1 | `python -I -B -X utf8 scripts/check_project.py` | `0` | `校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项` |
| 2 | `uv lock --check` | `0` | `Resolved 42 packages in 2ms` |
| 3 | `uv sync --frozen --group dev` | `0` | `Installed 41 packages in 1.87s` |
| 4 | `uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `0` | `All checks passed!` |
| 5 | `uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `0` | `66 files already formatted` |
| 6 | `uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `0` | `Success: no issues found in 66 source files` |
| 7 | `uv run --frozen pytest -q -m "not postgres"` | `0` | `183 passed, 79 deselected in 8.23s` |
| 8 | `$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q` | `0` | `262 passed in 65.06s (0:01:05)` |
| 9 | `uv run --frozen alembic check` | `0` | `No new upgrade operations detected.` |
| 10 | `uv run --frozen python -X utf8 scripts/verify_postgres.py` | `0` | `No new upgrade operations detected.` / `新增 16 行` / `新增 0 行` / `79 passed, 183 deselected in 56.99s` / `隔离验证完成，临时数据库已清理。` |

- **远端 GitHub Actions CI（`gh pr view 4`）**：
  - `state`: `OPEN`、`mergeStateStatus`: `CLEAN`、`headRefOid`: `6b0392f4b770d9ca3c457e40d6650607723338d4`
  - `governance-check`: `COMPLETED` / `SUCCESS`（`2027-01-01T05:33:25Z`）
  - `backend`: `COMPLETED` / `SUCCESS`（`2027-01-01T05:34:26Z`）
- **测试后本机开发库洁净度核验**：
  - `tenants`: `['t_demo', 't_other']`（无残留随机测试租户）
  - `opportunities=1`（仅种子 `OP-001`），`quotes=0`、`quote_lines=0`、`review_rounds=0`、`review_tasks=0`、`review_decisions=0`、`delivery_packages=0`、`idempotency_records=0`、`audit_events=0`
  - 临时验证库 `pilot_check_%`: `[]`（已彻底清理）
- **`VERIFICATION.md` 相对链接核验**：共 10 条相对链接，`missing=[]`（0 断链）。

---

## 合并建议

- **合并建议**：**建议合并**
- **一句话依据**：PR #4 零越界、零 Blocking、AC1–AC11 逐条核验通过且本机 10 条必测命令（含真实 PostgreSQL 262 用例与隔离临时库 79 用例）与远端 GitHub Actions CI 全绿，唯一 High 项（H1 `lifecycle.validate_quote_for_submission` 守卫校验顺序/加锁后重检/T13 预锁前提）不影响 T12 范围，强烈建议在合并前小修或作为 T13-BE 接入 `POST /v1/quotes/{quote_id}/reviews` 的首个前置修补项一并收口。

---

## 实接 / 替身 / 待接入声明

**实接**：本机真实 PostgreSQL 16（`0003_p2_sales_loop`）与隔离临时库、`FastAPI TestClient` 完整 ASGI 路由/鉴权/异常处理、E07 修订/比较/三视角裁剪/共享送审守卫/同步懒过期/并发锁/幂等与审计回滚全链路 10 条必测命令及远端 GitHub Actions CI；**替身**：`K1` 固定引用白名单（`D1@2`/`D2@1`）、`PL-01` 合成目录/价表/13% 税率/`P2-AP-1`/`P2-TPL-1`、演示有效期配置与测试临时 JWT 密钥；**待接入**：`T13` 送审/待办/决定端点与 `no_eligible_approver` 校验（并建议同步收口 H1）、`T14` 交付包生成与授权下载、P3 轮次锁/迟到回调/唯一恢复事件与 C06 完整验收、P5/P6 真实知识发布、`OD-02` 真实财务政策签认及 D04/D05 前端页面。

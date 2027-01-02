# T13 / PR #6 异源独立盲审报告（只读）

- **审查对象**：PR #6（分支 `feat/p2-t13`，基准 `origin/feat/w1-p0-p1`，HEAD `67a7f15249a66c64754def69cd8afe5d059f0d86`）
- **审查方式**：异源独立盲审（只读隔离 worktree `t13-blind-review`，未修改任何仓库文件，未合并/approve PR，未轮询 CI）
- **审查时间**：2027-01-01
- **合并建议**：**`Revise`**（发现 **2 项 Blocking**、**2 项 High**、**3 项 Medium** 问题；`T13-BE` 与 `QA-T13` 需定点修复后复验，`T13-FE` 无阻塞项）

---

## 1. 一句话结论与分级统计

PR #6 整体架构清晰（纯领域规则零框架导入、SSR 模板视角裁剪严格、6 张截图确为真实 `uvicorn` 渲染、10 条必测命令与远端 CI 全绿），但存在 **2 项契约级阻塞缺陷**（`record_decision` 锁序倒置引发 AB-BA 死锁风险、决定入口缺失价表有效期 `409 price_expired` 校验）与 **2 项高优先级问题**（幂等重放绕过改岗/失权撤权、`test_p2_reviews.py` 每次运行向开发库泄漏 104 条 `users` 孤儿行），建议 **`Revise`** 后再合入。

| 级别 | 数量 | 条目摘要 |
|---|---:|---|
| **Blocking** | **2** | **B1** `record_decision` 锁序为 `task → quote → round`，违背 §5.3 `quotes → review_rounds → review_tasks` 统一锁序，存在 AB-BA 死锁风险；**B2** `POST /v1/review-tasks/{task_id}/decisions` 缺失价表有效期 `409 price_expired` 校验（违背 R3 / §5.1 / §5.4） |
| **High** | **2** | **H1** `submit_review` 与 `record_decision` 的幂等重放提前返回缓存，绕过改岗/失权撤权校验（违背 §6.1 / §6.4）；**H2** `tests/integration/test_p2_reviews.py:614` teardown 漏删 `extra_users`，每次跑全量测试向本机开发库 `users` 表泄漏 104 条孤儿记录（已累计 2,203 条） |
| **Medium** | **3** | **M1** 报价因 `valid_until` 懒过期后再次调用 `POST /decisions` 返回 `409 round_expired` 而非 §5.2 规定的 `409 quote_expired`；**M2** `_listed_rows` 外连接缺 `rr.tenant_id == rt.tenant_id` 条件，且 `read_review_task` 未校验 `actor.role == task.required_role`（改岗后仍可读旧岗位快照）；**M3** `VERIFICATION.md` §5 命令 7 计数滞后（写 `113 deselected`，实际 `122 deselected`），`test_p2_web_t13.py` 产生 15 条 Starlette `DeprecationWarning`，且 `test_p2_reviews.py` 有 2 处测试未覆盖注释声称分支及缺「决定 vs 懒过期」并发用例 |
| **Passed** | **26** | 三切片白名单零越界、Git Blob 全量 UTF-8 无 BOM + LF、全量 `domain/*.py` 纯度、阈值唯一落点 `domain/approval.py`、R5 校验与零写入、M1 P1 旧行 6 筛选全隐藏、三视角零泄露（API + HTML 模板 + 截图）、CSRF 双提交与标准库 `parse_qs`、零创建 `delivery_packages`/`artifacts`、6 张真实截图逐张目检通过、`VERIFICATION.md` 13 条相对链接 0 断链、10 条必测命令全通过、远端 CI 全绿 |

> 另附 **5 项非阻塞 Low / UI 体验观察**（见 §2.4），不构成合入阻塞。

---

## 2. 问题详情与修复指引

### 2.1 Blocking（必须修复）

#### [B1] `record_decision` 锁序倒置（`task → quote → round`），违背 §5.3 统一锁序并导致 AB-BA 死锁风险
- **位置**：`src/pilot/application/reviews.py:817-853`
- **契约依据**：`docs/04-api/02-P2-sales-loop.md` §5.3「统一锁顺序（防死锁）：`opportunities` → `quotes` → `review_rounds` → `review_tasks` → `review_decisions` 插入；任何多行操作保持同一顺序」。
- **现状分析**：尽管第 817 行注释写明 `# §5.3 lock order: quote -> round -> task`，实际第 819 行首先执行 `task = _assigned_task_row(conn, actor, task_id, lock=True)` 对 `review_tasks` 加 `FOR UPDATE` 行锁，随后第 828 行才锁 `quotes`、第 841 行才锁 `review_rounds`。
- **死锁路径**：
  1. **相反决定并发**：技术驳回先锁 `tech_task` → `quote` → `round` → `UPDATE review_tasks`（需要锁 `fin_task`）；同时财务先锁 `fin_task` → 等 `quote` → **AB-BA 死锁**。
  2. **决定 vs 修订（E07）**：`quoting.py:revise_quote` 按 `opportunities → quotes → review_rounds → review_tasks` 加锁；`record_decision` 反向先锁 `review_tasks` 再等 `quotes` → **AB-BA 死锁**。
  3. **决定 vs 懒过期（R4）**：`expiry.py:expire_quote_if_needed` 按 `quotes → review_rounds → review_tasks` 加锁；`record_decision` 反向加锁 → **AB-BA 死锁**。
- **修复建议**：第 809 行已无锁读取 `task`，直接从中提取 `round_id/quote_id/quote_rev`（并检查 `round_id is None` → `state_conflict`），然后严格按 **`quotes` (`FOR UPDATE`) → `review_rounds` (`FOR UPDATE`) → `review_tasks` (`FOR UPDATE`)** 顺序加锁并重新读取权威 `task` 行。

#### [B2] `POST /v1/review-tasks/{task_id}/decisions` 缺失价表有效期 `409 price_expired` 校验
- **位置**：`src/pilot/application/reviews.py:870-904`
- **契约依据**：`docs/01-prd/10-P2范围与规则人工裁决补充-v1.0.md` R3；`docs/04-api/02-P2-sales-loop.md` §5.1（`IN_REVIEW` 决定前置校验「价表有效」，失败码含 `409 price_expired`）及 §5.4 第 6 条（「若价表过期，不再推进决定/新交付；对已存在的轮次，决定时若 `price_expired` 则返回 409 `price_expired`（轮次不自动终结；可由修订/过期处理）」）。
- **现状分析**：`record_decision` 仅执行 `expiry.detect_round_expiry`（校验轮次 `deadline_at` 与报价 `valid_until`），从未调用 `lifecycle.load_price_book` / `lifecycle.price_book_valid`；当 `PL-01` 价表过期时，审批人仍可将报价推进至 `APPROVED`。
- **修复建议**：在确认任务/轮次仍为 `PENDING`、版本/摘要/自审/理由校验通过且未触发 `round_expired`/`quote_expired` 后（写入决定前），以同一 `db_now` 校验 `lifecycle.price_book_valid(lifecycle.load_price_book(conn, actor.tenant_id), db_now)`，失效则抛 `errors.price_expired()`（409，不改变轮次状态，不缓存幂等结果），并补充集成测试。

### 2.2 High（强烈建议合入前修复）

#### [H1] `submit_review` 与 `record_decision` 幂等重放绕过改岗/失权实时鉴权
- **位置**：`src/pilot/application/reviews.py:166-195`（`submit_review`）、`809-816`（`record_decision`）
- **契约依据**：`docs/04-api/02-P2-sales-loop.md` §6.1 第 3 步（「先执行 `member()`；再按端点重新执行资源可见性/owner/受派校验（不可见 → 404，角色越权 → 403）」）与 §6.4（「重放前成员停用 → 403；改岗/失去 owner/受派 → 403/404；重放不绕过权限」）。
- **现状分析**：
  1. `submit_review` 在检查 `actor.role == "sales"` 与 `owner_id == actor.user_id` 之前即调用 `idempotency.reserve` 并返回缓存 201；若销售后续被改岗或失去商机所有权，重放原 `Idempotency-Key` 仍返回 201。
  2. `record_decision` 在 `_assigned_task_row`（仅校 `assignee_id`）之后即调用 `idempotency.reserve` 并返回缓存 200，跳过了 `reviewer_role_allowed(actor.role)` 与 `actor.role == required_role` 校验；若审批人决定后被改岗（如 `technical → sales/finance`），重放原 `Idempotency-Key` 仍返回 200 而非 403。
- **修复建议**：
  - `submit_review` 在 `idempotency.reserve` 之前（或命中 `cached` 返回前）执行非 `sales` 角色检查（受派审批人 403、其余 404）及当前商机 `owner_id == actor.user_id` 校验（对齐 `quoting.py:revise_quote` 的做法）。
  - `record_decision` 在命中 `cached` 返回前（或 `reserve` 之前）校验 `actor.role == task.required_role` 且 `reviewer_role_allowed(actor.role)`（改岗 → 403）以及非自审。

#### [H2] `tests/integration/test_p2_reviews.py` teardown 漏删 `extra_users`，每跑一次泄漏 104 条 `users` 孤儿行
- **位置**：`tests/integration/test_p2_reviews.py:557, 560, 614`
- **现状分析**：fixture 在第 560 行插入 `[*roles, *extra_users]`（其中 `extra_users` 含 4 个随机 UUID 用户），第 614 行 teardown 仅执行 `t.users.delete().where(t.users.c.id.in_(list(roles)))`，漏删 `extra_users`（对比 `test_p2_web_t13.py:346` 已正确清理 `[*roles, *extra_users]`）。
- **实测证据**：本轮复跑命令 8 前后查询开发库 `pilot`，无 `memberships` 关联的孤儿 `users` 行从 **2,099** 增至 **2,203**（精确 `+104 = 26 条测试 × 4`）。
- **修复建议**：将第 614 行改为 `[*roles, *extra_users]`，并在维护阶段清理开发库中已积累的历史孤儿测试用户（注意勿删种子 6 用户）。

### 2.3 Medium（建议一并收口）

#### [M1] 报价因 `valid_until` 懒过期后再次调用 `POST /decisions` 返回 `409 round_expired` 而非 `409 quote_expired`
- **位置**：`src/pilot/domain/review_rules.py:103-105`、`src/pilot/application/reviews.py:875-895`
- **契约依据**：`docs/04-api/02-P2-sales-loop.md` §5.2（「`round_expired`（EXPIRED 且 deadline 已到）/`quote_expired`（EXPIRED 因报价有效期）」）。
- **现状分析**：当 `quote.valid_until <= db_now` 而 `round.deadline_at > db_now` 时，首次读待办或首次 `POST /decisions` 已将 `round.status` 落库为 `EXPIRED`；后续再调用 `POST /decisions` 时 `detect_round_expiry` 返回 `None`，`closed_decision_code("EXPIRED", "EXPIRED")` 恒返回 `"round_expired"`，与首次返回的 `"quote_expired"` 及 §5.2 不一致。
- **修复建议**：在 `DecisionInputs` / `closed_decision_code` 中传入 `round_deadline_passed: bool`（由 `round_row["deadline_at"] <= db_now` 计算），`round_status == "EXPIRED"` 时按 `deadline` 是否已到分别映射 `"round_expired"` / `"quote_expired"`。

#### [M2] `_listed_rows` 外连接缺租户等值条件 & `read_review_task` 改岗后未校验 `actor.role == task.required_role`
- **位置**：`src/pilot/application/reviews.py:495`、`src/pilot/application/reviews.py:536-573`
- **现状分析**：
  1. `_listed_rows` 外连接写成 `.join(review_rounds, rr.id == rt.round_id, isouter=True)`，未包含复合主键的 `rr.tenant_id == rt.tenant_id`（违背多租户复合键连接规范，且不利于命中 `(tenant_id, id)` 主键索引）。
  2. 若成员由 `technical` 改岗为 `finance`，`reviewer_role_allowed(actor.role)` 仍为真，`read_review_task` 未校验 `actor.role == row["required_role"]`，导致改岗后的财务成员仍可读取旧任务的技术视角快照（而 `record_decision` 已正确返回 403）。
- **修复建议**：外连接补齐 `and_(rr.tenant_id == rt.tenant_id, rr.id == rt.round_id)`；对 P2 任务读取按 `actor.role == row["required_role"]` 校验（不匹配返回 403 或 404，并在 `_listed_rows` 中同步按岗位隔离或遵循改岗撤权口径）。

#### [M3] `VERIFICATION.md` 计数滞后、15 条 Starlette 弃用警告与 3 处测试覆盖细节
- **位置**：`planning/progress/2027-01-01/p2/T13/VERIFICATION.md:93`、`tests/integration/test_p2_web_t13.py:398`、`tests/integration/test_p2_reviews.py:1179-1231`
- **现状分析**：
  1. `VERIFICATION.md` §5 命令 7 记录 `201 passed, 113 deselected`，实际 HEAD `67a7f15` 为 **`201 passed, 122 deselected`**（`113` 为新增 9 条 Web 测试前的旧输出，`201 + 122 = 323`）。
  2. `test_p2_web_t13.py:398` 使用 `client.post(..., cookies=cookies)` 触发 15 条 Starlette `DeprecationWarning`（改为 `headers |= cookie_header(cookies)` 可清零）。
  3. `test_p2_reviews.py` 中：`test_r5_submitter_or_owner_as_sole_candidate_blocks_submission` 实际仅测 0 候选人（与前一条重复）；`test_self_approval_is_refused_even_when_task_was_misassigned` 第二段注释称 `submitter = colleague` 但代码仍传 `actor=case.owner`；AC9 要求的「决定 vs 懒过期并发」未单独设并发用例。

### 2.4 Non-blocking Low / UI 体验观察（仅供参考）
1. `src/pilot/web/templates/reviews/detail.html:5`：`status_labels` 未包含 `IN_REVIEW`，导致 `03`/`04` 截图中「报价状态」显示英文 `IN_REVIEW` 而 `REJECTED` 显示中文 `已驳回`。
2. `src/pilot/web/templates/reviews/list.html:11`：副标题「金额与方案详情请进入任务详情页查看」对技术角色略易引起误解（实际无任何金额泄露）。
3. `src/pilot/web/templates/opportunities/detail.html:142-164`：`06` 截图中 340px 右栏内的 4 列审批进度表第 4 列「决定时间」需要横向滚动；`required_roles`/`rejection.role` 显示英文 `technical`/`finance`。
4. `src/pilot/web/templates/opportunities/detail.html:194-197`：`DRAFT`/`REJECTED` 状态下亦展示「进入交付中心」按钮（T14 前目标页 404，`VERIFICATION.md` §6 已如实说明）。
5. `src/pilot/web/routes.py:854-862`：`review_decision_submit` 若用户填写驳回理由但漏选单选框，`parse_decision_form` 在赋值 `reason` 前抛 422，导致重渲染时已填 `reason` 被清空（先取 `first_value` 再校验即可保留）。

---

## 3. 三切片白名单、编码与零越界核验表

命令：`git diff --name-status origin/feat/w1-p0-p1...HEAD`
结果：共 **27 个文件**（注：任务书描述为「28 个（8+9+11）」，实际 `QA-T13` 为 **10** 个文件：`6 PNG + 1 VERIFICATION.md + 3 tests`，`8 + 9 + 10 = 27`，**0 越界、0 禁止文件触碰**）。

| 切片 | 文件数 | 状态 | 文件路径 | Git Blob 编码/EOL（HEAD） | 白名单核验 |
|---|---:|---|---|---|---|
| T13-BE | 1 | M | `src/pilot/api/main.py` | UTF-8 无 BOM · LF | 通过 |
| T13-BE | 2 | M | `src/pilot/api/opportunities.py` | UTF-8 无 BOM · LF | 通过 |
| T13-BE | 3 | A | `src/pilot/api/reviews.py` | UTF-8 无 BOM · LF | 通过 |
| T13-BE | 4 | M | `src/pilot/application/expiry.py` | UTF-8 无 BOM · LF | 通过 |
| T13-BE | 5 | M | `src/pilot/application/lifecycle.py` | UTF-8 无 BOM · LF | 通过 |
| T13-BE | 6 | M | `src/pilot/application/quoting.py` | UTF-8 无 BOM · LF | 通过 |
| T13-BE | 7 | A | `src/pilot/application/reviews.py` | UTF-8 无 BOM · LF | 通过 |
| T13-BE | 8 | A | `src/pilot/domain/review_rules.py` | UTF-8 无 BOM · LF | 通过 |
| T13-FE | 9 | M | `src/pilot/web/forms.py` | UTF-8 无 BOM · LF | 通过 |
| T13-FE | 10 | M | `src/pilot/web/rendering.py` | UTF-8 无 BOM · LF | 通过 |
| T13-FE | 11 | M | `src/pilot/web/routes.py` | UTF-8 无 BOM · LF | 通过 |
| T13-FE | 12 | M | `src/pilot/web/static/app.css` | UTF-8 无 BOM · LF（注 1） | 通过 |
| T13-FE | 13 | M | `src/pilot/web/templates/base.html` | UTF-8 无 BOM · LF（注 1） | 通过 |
| T13-FE | 14 | M | `src/pilot/web/templates/errors/error.html` | UTF-8 无 BOM · LF（注 1） | 通过 |
| T13-FE | 15 | M | `src/pilot/web/templates/opportunities/detail.html` | UTF-8 无 BOM · LF（注 1） | 通过 |
| T13-FE | 16 | A | `src/pilot/web/templates/reviews/detail.html` | UTF-8 无 BOM · LF（注 1） | 通过 |
| T13-FE | 17 | A | `src/pilot/web/templates/reviews/list.html` | UTF-8 无 BOM · LF（注 1） | 通过 |
| QA-T13 | 18 | A | `tests/unit/test_p2_reviews_unit.py` | UTF-8 无 BOM · LF | 通过 |
| QA-T13 | 19 | A | `tests/integration/test_p2_reviews.py` | UTF-8 无 BOM · LF | 通过 |
| QA-T13 | 20 | A | `tests/integration/test_p2_web_t13.py` | UTF-8 无 BOM · LF | 通过 |
| QA-T13 | 21 | A | `planning/progress/2027-01-01/p2/T13/VERIFICATION.md` | UTF-8 无 BOM · LF | 通过 |
| QA-T13 | 22–27 | A | `planning/progress/2027-01-01/p2/T13/01..06-*.png`（6 张） | 合法 PNG 签名 `89504e470d0a1a0a` | 通过 |

- **注 1**：Git 对象库（`HEAD` Blob）中全部 21 个文本文件均为纯 LF + UTF-8 无 BOM；Windows 本地检出受 `core.autocrlf` 影响将 6 个 `.html`/`.css` 工作区副本展开为 CRLF（同工作区未改动的 `docs/*.md` 一致），仓库提交内容本身合规。
- **零越界核验**：`migrations/**`、`pyproject.toml`、`uv.lock`（确认未引入 `python-multipart`）、P1/T10/T11/T12 既有测试、`docs/**`、`AGENTS.md`、`.ai/**`、`WORK_STATE.md`、`planning/ISSUE_CATALOG.csv`、`planning/issues/**`、`design-system/**`、`fixtures/**`、`scripts/**`、`compose.yaml` **全部 0 改动**。
- **领域纯度与零交付物核验**：`src/pilot/domain/*.py` 全部 8 个模块 AST 检查 0 框架/ORM 导入；阈值常量仅存 `domain/approval.py`；`src/` 变更 diff 中 `delivery_packages`/`artifacts`/`python-multipart` 命中数为 0。

---

## 4. AC1–AC11 逐条核验表

| AC | 结论 | 独立盲审核验依据与缺口 |
|---|---|---|
| **AC1 阈值派单** | **通过** | 阈值/角色常量仅存 `domain/approval.py`（AST 复核通过）；0%/5%/5.0001%/5.01%/8%/10%/>10% 派单与超预算阻断经单测与集成测试验证通过。 |
| **AC2 审批逻辑独立成用例** | **通过** | `domain/review_rules.py` 纯 Python 零框架导入；`application/reviews.py` 独立于 HTTP；`api/reviews.py` 与 `web/routes.py` 均直接委托同一用例且不复制业务阈值/状态机；18 条纯离线单测通过。 |
| **AC3 送审 E08（R1/R5）** | **部分通过（H1）** | 权限矩阵、If-Match/revision/hash 412、非 DRAFT 409、价表过期 409、超预算 409、R5 422 零写入、48h `deadline_at`、审计 `review.submitted`（无敏感原文）全部实现并通过；**缺口**：幂等重放绕过改岗/失权校验（**H1**）。 |
| **AC4 待办可见性与 P1 兼容** | **部分通过（M2）** | 非审批角色 404、M1 修复（`290d650`）后关闭 P1 旧行在全部 6 筛选下隐藏、P2 行只读历史、P1 `visible()` 审批后立即回收为 404 全部验证通过；**缺口**：`_listed_rows` 外连接缺租户条件、`read_review_task` 改岗后未校验 `actor.role == required_role`（**M2**）。 |
| **AC5 三视角字段裁剪** | **通过** | 技术快照仅含需求分布/容量/依赖/方案与引用，零价格/折扣/预算/税率泄露（API + HTML 模板 + `03` 截图三重确认）；财务快照零技术专属块；销售 `review_progress` 仅含进度与驳回理由，永不返回通过意见或内部备注。 |
| **AC6 决定与驳回** | **未通过（B1 / B2 / H1）** | 自审 403 优先级、驳回理由 1–100 字与同意禁带理由、驳回关闭轮次并取消同轮 `PENDING` 任务且保留 `APPROVED` 任务、全员通过收敛 `APPROVED`、审计不含 `reason` 与 503 回滚均正确；**阻塞缺口**：锁序倒置（**B1**）、缺价表过期 `409 price_expired` 校验（**B2**）、重放绕过改岗校验（**H1**）。 |
| **AC7 同步懒过期（R4）** | **部分通过（M1）** | 读待办/详情、决定、送审、报价读取均触发数据库 UTC 懒过期；`deadline` 优先于 `valid_until`；同连接回滚占位后提交 `EXPIRED`；幂等不重复写审计；无后台 Worker；**缺口**：报价因 `valid_until` 过期后二次调用决定返回 `round_expired` 而非 `quote_expired`（**M1**）。 |
| **AC8 版本/摘要绑定与 C04** | **通过** | 路线图指定用例 `test_previous_revision_cannot_approve_current` 断言充分且通过；C04 全流程（技术同意 → 财务驳回 → 旧版不可重提/交付 → 修订新版本）通过；`delivery_packages`/`artifacts` 全程 0 行。 |
| **AC9 并发竞态** | **未通过（B1 / M3）** | 现有 6 条并发测试（不同键/同键决定、互补通过、相反决定 3 轮、决定 vs 修订、同键送审）本轮全通过；**阻塞缺口**：`record_decision` 锁序倒置导致相反决定/修订/懒过期并发存在真实 AB-BA 死锁风险（**B1**）；另缺「决定 vs 懒过期」并发用例（**M3**）。 |
| **AC10 本地待办 UI 真实运行** | **通过** | 6 张 PNG 经逐张高分辨率目检确为真实 `uvicorn` + Jinja2 + `app.css` 渲染，非 D06 原型；CSRF 双提交、隐藏域、错误重渲染换新幂等键、标准库 `parse_qs` 解析全部落实；`VERIFICATION.md` 13 条相对链接 0 断链（仅 §5 命令 7 计数待更正，见 **M3**）。 |
| **AC11 权限/审计/迁移回归** | **部分通过（H1 / H2）** | 401/403/404 边界、不新增 admin、审计 503 全回滚、`alembic check` 零差异、P1/T10–T12 零回归、不改锁文件均通过；**缺口**：重放改岗撤权绕过（**H1**）与 `test_p2_reviews.py` 测试清理漏删 `extra_users`（**H2**）。 |

---

## 5. 6 张真实截图逐张目检记录

均位于 `planning/progress/2027-01-01/p2/T13/`，已全部使用 `read_file`（`high` 分辨率）逐张目检：

| # | 文件名 | 大小 | 逐张目检核验结果 |
|---:|---|---:|---|
| 1 | `01-sales-quote-submit.png` | 87,622 B | 真实 `uvicorn` + Jinja2 + `app.css` 渲染（非 D06 原型）。顶部身份 `sales_1 / sales / t_demo`，左栏仅展示「商机列表 / 新建商机」（无「我的待办」）。主栏展示 OP-001 商机摘要，右栏展示需求 `CONFIRMED v1` 与报价 `v1 DRAFT`（含税总额 `353464.00 CNY`、折扣率 `0.080000`、必审岗位 `technical、finance`、摘要 `421cf87c...`）及绿色「提交审批」主按钮。中文排版清晰完整。 |
| 2 | `02-tech-todo-list.png` | 60,939 B | 真实渲染。身份 `tech_1 / technical / t_demo`，左栏「我的待办」高亮。展示 6 个状态筛选按钮（当前选中「待处理」）、1 行受派任务（`RT-79d9...`、`OP-001`、报价 `v1`、`技术审核`、`第 1 轮`、`待处理`、`截止时间`、「查看详情」按钮），列表零金额字段。 |
| 3 | `03-tech-task-detail.png` | 125,375 B | 真实渲染。身份 `tech_1 / technical / t_demo`。主栏「审批材料 · 技术视角」依次展示需求分布（园区1/2/3 各 80 个、总数 240、平台/安装=是）、容量与匹配（3 园区、20 个/台、4/4/4 台、合计 12 台、依赖 `READER → CTRL → PLATFORM`、未知项无）、方案配置 4 行（仅数量/单位/数量依据）、引用证据（`D1@2`、`D2@1`）与决定表单。**视觉逐行核对：零价格、零单价、零折扣、零税率、零预算、零金额泄露**。 |
| 4 | `04-fin-task-reject-validation.png` | 139,031 B | 真实渲染。身份 `fin_1 / finance / t_demo`。顶部红色错误栏显示「请检查请求字段。`invalid_request` / 请检查字段：`reason`」。主栏「审批材料 · 财务视角」完整展示币种 CNY、预算 `360000.00`、折扣率 `0.080000`、税率 `0.130000`、未税小计 `340000.00`、折后净额 `312800.00`、税额 `40664.00`、含税总额 `353464.00 CNY` 及 4 行报价明细；**零技术专属块**（无园区分布/容量/依赖/引用）。底部决定表单回显「驳回该报价」选中态且理由框标红高亮。 |
| 5 | `05-fin-task-readonly-rejected.png` | 141,403 B | 真实渲染。身份 `fin_1 / finance / t_demo`。右上标签与右栏轮次/报价状态均为「已驳回」。底部「审批决定」区标注「只读」，**无任何表单或操作按钮**，展示红色终态框「本轮已驳回 / 处理时间 / 驳回岗位：财务审核 / 驳回理由：需调整折扣 / 驳回时间」及「销售需新建报价修订版本后方可重新送审」提示。 |
| 6 | `06-sales-rejected-resubmit-hint.png` | 100,069 B | 真实渲染。身份 `sales_1 / sales / t_demo`。W04 商机详情右栏显示报价状态 `REJECTED`、「审批进度（第 1 轮）`REJECTED`」表（`technical APPROVED` / `finance REJECTED`）、红色框「报价已被驳回 / 驳回岗位：finance / 驳回理由：需调整折扣 / 驳回时间」及「被驳回的报价不可重提：需新建报价修订版本后方可重新送审」提示，**无送审表单、无通过意见**。（注：右栏 4 列表格第 4 列「决定时间」在 340px 宽度下需横向滚动。） |

---

## 6. 全套 10 条必测命令独立复跑结果

执行方式：进程内加载 `F:\study\opportunity-pilot\.env`（未复制 `.env`、未打印任何凭据），在隔离 worktree `t13-blind-review`（HEAD `67a7f15`）上逐条独立运行：

| # | 命令 | 退出码 | 精确输出摘要 |
|---:|---|---:|---|
| 1 | `python -I -B -X utf8 scripts/check_project.py` | `0` | `校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项` |
| 2 | `uv lock --check` | `0` | `Using CPython 3.12.14` / `Resolved 42 packages in 1ms` |
| 3 | `uv sync --frozen --group dev` | `0` | `Installed 41 packages in 2.14s`（零 `python-multipart`） |
| 4 | `uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `0` | `All checks passed!` |
| 5 | `uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `0` | `72 files already formatted` |
| 6 | `uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `0` | `Success: no issues found in 72 source files` |
| 7 | `uv run --frozen pytest -q -m "not postgres"` | `0` | `201 passed, 122 deselected in 11.58s`（注：`VERIFICATION.md` 误记为 `113 deselected`） |
| 8 | `$env:PILOT_TEST_POSTGRES='1'; uv run --frozen pytest -q` | `0` | `323 passed, 15 warnings in 115.70s`（含 P1 + T10–T13 全量，15 条为 `test_p2_web_t13.py` Starlette cookies 弃用警告） |
| 9 | `uv run --frozen alembic check` | `0` | `No new upgrade operations detected.` |
| 10 | `uv run --frozen python -X utf8 scripts/verify_postgres.py` | `0` | `No new upgrade operations detected.` / `新增 16 行` / `新增 0 行` / `122 passed, 201 deselected, 15 warnings in 95.57s` / `隔离验证完成，临时数据库已清理。` |

---

## 7. 远端 CI 快照与本机开发库洁净度核验

### 7.1 远端 CI 单次快照（`gh pr view 6`）
- `state`: `OPEN`
- `mergeStateStatus`: `CLEAN`
- `headRefOid`: `67a7f15249a66c64754def69cd8afe5d059f0d86`（与本地 HEAD 一致）
- `statusCheckRollup`:
  - `CI / governance-check`: `COMPLETED` / **`SUCCESS`**
  - `CI / backend`: `COMPLETED` / **`SUCCESS`**

### 7.2 本机开发库洁净度核验
- **租户表 `tenants`**：仅 `['t_demo', 't_other']`（正常）
- **残留临时库**：`pilot_check_%` / `pilot_t13_%` 列表为 `[]`（正常）
- **业务表行数**：`opportunities=1`（种子行 `OP-001`），`quotes=0`、`quote_lines=0`、`review_rounds=0`、`review_tasks=0`、`review_decisions=0`、`audit_events=0`、`idempotency_records=0`、`delivery_packages=0`、`artifacts=0`（正常）
- **`users` 表异常（对应 H2）**：
  - 命令 8 运行前：`users_total=2105`，无 `memberships` 孤儿用户 **`2099`** 行；
  - 命令 8 运行后：`users_total=2209`，无 `memberships` 孤儿用户 **`2203`** 行（净增 `+104` 行，确证由 `test_p2_reviews.py:614` 漏删 `extra_users` 引起）。

---

## 8. 合并建议与实接 / 替身 / 待接入声明

- **合并建议**：**`Revise`**。请优先修复 **B1**（`record_decision` 严格按 `quotes → review_rounds → review_tasks` 锁序）、**B2**（`record_decision` 补齐 `409 price_expired` 校验）、**H1**（`submit_review`/`record_decision` 幂等重放实时校角色与所有权）、**H2**（`test_p2_reviews.py:614` 补删 `extra_users` 并清理开发库孤儿用户），并顺带收口 **M1–M3**，复跑 10 条必测命令后即可进入合入审批。
- **实接 / 替身 / 待接入声明**：
  - **实接**：本轮盲审在真实 PostgreSQL 16 与真实 FastAPI `TestClient` 上独立复跑全部 10 条必测命令（323 条测试 + 隔离库迁移回退演练），逐文件代码审阅 27 个 PR 文件，逐张高分辨率目检 6 张真实 `uvicorn` + 无头 Edge 截图，并拉取 GitHub PR #6 远端 CI 快照与本机 PostgreSQL 洁净度；
  - **替身**：集成与演示依赖契约允许的 `PL-01` 合成价表、`fixtures/park.json` 合成目录/商机、演示有效期（`PILOT_DEMO_PRICE_*`，OD-02 仍 OPEN）、`K1` 固定引用白名单及本地临时签发 HS256 JWT；
  - **待接入**：T14 交付中心与授权下载（W11–W13）、P3 超时撤销/恢复/迟到回调对账（T15–T19）、飞书卡片回调（P7）与真实身份供应商登录。

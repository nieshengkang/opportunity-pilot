# T13-BE 盲审 R1 返工报告（B1 / B2 / H1 / M1 / M2）

- **分支**：`feat/p2-t13-be`（基于 `290d650`）
- **新 Commit**：`cf3dc4d fix(T13-BE): R1 blind-review rework — unified lock order, price-window gate, replay auth and role-scoped reads`
- **变更文件**：2 个（均在白名单内），+154 / −30 行
  - `src/pilot/domain/review_rules.py`
  - `src/pilot/application/reviews.py`
- **推送**：已推送 `origin/feat/p2-t13-be`；未创建 PR、未触碰 `feat/p2-t13`
- **实接 / 替身 / 待接入**：**实接**（真实 PostgreSQL 全链路验证，无 Mock、无替身、无待接入项）

---

## 1. 逐项修复说明

### B1（Blocking）`record_decision` 锁序倒置 → §5.3 统一锁序
- **修复**：无锁初读 `probe`（仅取 `quote_id`/`quote_rev`/`round_id` 坐标与实时权限门禁），随后严格按 **`quotes (FOR UPDATE)` → `review_rounds (FOR UPDATE)` → `review_tasks (FOR UPDATE)`** 加锁重读权威行（`src/pilot/application/reviews.py` `record_decision`）。与 `quoting.revise_quote`（先锁 quote）、`expiry.expire_quote_if_needed`（先锁 quote 再锁 round）完全一致，AB-BA 死锁路径消除。
- **验证**：隔离库并发竞争 —— 同一轮 technical approve / finance reject / E07 修订三请求线程池并发，全部返回映射后的 2xx/4xx（无 500/死锁），每任务决定数 ≤ 1（`uq_review_decisions_task` 兜底），quote 终态唯一。

### B2（Blocking）决定端点缺失价表有效期校验 → `409 price_expired`
- **修复**：在完成版本/摘要/自审/理由/状态/懒过期全部校验后、写 `review_decisions` 之前，用**同一加锁后的 `db_now`** 调用 `lifecycle.price_book_valid(lifecycle.load_price_book(...), db_now)`；过期抛 `errors.price_expired()`（事务回滚：轮次/任务/报价状态零变化、无幂等缓存占位，同一 `Idempotency-Key` 在价表恢复后原键重试成功 200）。
- **验证**：隔离库将 `PL-01` 窗口移入过去 → `POST /decisions` 409 `price_expired`，DB 断言 round=PENDING、quote=IN_REVIEW、task=PENDING、decisions=0、幂等表无已缓存响应；恢复窗口后同键 200。

### H1（High）幂等重放绕过改岗/失权 → 实时鉴权前置于 reserve
- **`submit_review`**：在 `idempotency.reserve` 之前完成实时校验：非 `sales`（受派审批人 → 403 `forbidden`，其余 → 404 `not_found`）+ 当前商机 `owner_id == actor.user_id`（失权 → 404）。销售改岗/商机转出后重放原键不再返回缓存 201。
- **`record_decision`**：在 `reserve` 之前校验任务归属（`assignee_id == actor`，否则 404）与 `actor.role == task.required_role`（改岗 → 403 `forbidden`）；**自审 403 优先于角色门禁**（AC6：任务被错误派给提交人也拒绝 `403 self_approval_forbidden`）。
- **验证**：隔离库 H1a（owner 转给 fin_1 + sales_1 改岗 finance 后重放送审键 → 403/404 且不返回缓存 201）；H1b（tech_1 改岗 finance 后重放决定键 → 403 `forbidden`）。

### M1（Medium）`valid_until` 过期后二次决定错误码 → 稳定 `quote_expired`
- **修复**：`domain/review_rules.py` 的 `closed_decision_code(..., *, round_deadline_passed: bool = True)`：`EXPIRED` 轮次在 deadline 已过时返回 `round_expired`，deadline 未到（仅报价有效期过期）时返回 `quote_expired`；`DecisionInputs` 新增 `round_deadline_passed: bool = True`（保持默认兼容既有单测），`reviews.py` 传入 `round_row["deadline_at"] <= db_now`。
- **验证**：隔离库仅将 `valid_until` 移入过去（deadline 未动）→ 首次决定 409 `quote_expired`（EXPIRED 持久化），**第二次决定仍 409 `quote_expired`**（非 `round_expired`）。

### M2（Medium）外连接租户条件 + 改岗角色校验
- **修复**：`_listed_rows` 外连接改为 `and_(rr.tenant_id == rt.tenant_id, rr.id == rt.round_id)`（复合键防跨租户串行）；列表对 P2 行追加 `or_(rt.required_role IS NULL, rt.required_role == actor.role)`（P1 旧行 `required_role IS NULL` 保持兼容，P2 行改岗后不再列出旧岗位任务）；`read_review_task` 对 P2 行校验 `actor.role == row["required_role"]`，不匹配 → 403 `forbidden`（不再泄漏旧岗位技术视角快照）。
- **验证**：隔离库 tech_1 改岗 finance 后：`GET /v1/review-tasks?status=ALL` 不含旧技术任务、`GET /v1/review-tasks/{tech_task_id}` → 403 `forbidden`；恢复岗位后同一任务恢复 200。既有 P1 测试（`test_review_approvers_are_scoped_to_their_own_task`）与全部 270 个 postgres 测试零回归。

---

## 2. 10 条必测命令结果（最终提交 `cf3dc4d`）

| # | 命令 | 结果 |
|---|---|---|
| 1 | `python -I -B -X utf8 scripts/check_project.py` | ✅ exit 0（12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项） |
| 2 | `uv lock --check` | ✅ exit 0（Resolved 42 packages；锁文件未改动） |
| 3 | `uv sync --frozen --group dev` | ✅ exit 0（Checked 41 packages） |
| 4 | `ruff check src tests migrations scripts/…` | ✅ exit 0（All checks passed!） |
| 5 | `ruff format --check …` | ✅ exit 0（69 files already formatted） |
| 6 | `mypy …`（strict） | ✅ exit 0（Success: no issues found in 69 source files） |
| 7 | `pytest -q -m "not postgres"` | ✅ exit 0（183 passed） |
| 8 | `PILOT_TEST_POSTGRES=1 pytest -q` | ✅ exit 0（**270 passed**，P1/T10–T12/T13 全量零回归） |
| 9 | `alembic check` | ✅ exit 0（No new upgrade operations detected；零迁移） |
| 10 | `python -X utf8 scripts/verify_postgres.py` | ✅ exit 0（87 postgres 用例 + 隔离库自动清理完成） |

`domain/` AST 纯度扫描（`test_domain_package_is_pure_python_without_framework_imports`）继续通过。

## 3. 隔离冒烟结果（`CREATE DATABASE pilot_t13_smoke_<hex>` → alembic → p1+p2 seed → 全部场景 → DROP）

单条 E2E（worktree 本地 `smoke/t13_smoke.py`，未提交——测试归 QA-T13）在 R1 场景外新增全部返工验证，**一次通过**：

| 项 | 实测 |
|---|---|
| B1 | 锁序代码路径 `quotes → review_rounds → review_tasks`；technical approve / finance reject / E07 修订三并发：无死锁、无 500，每任务决定 ≤ 1，quote 终态一致 |
| B2 | PL-01 过期 → 409 `price_expired`；round/task/quote 状态零变化、decisions=0、幂等表无缓存；恢复窗口后**同键 200** |
| H1a | owner 转出 + sales_1 改岗后重放送审幂等键 → 403/404（不再返回缓存 201） |
| H1b | tech_1 改岗 finance 后重放决定幂等键 → 403 `forbidden` |
| M1 | 仅 `valid_until` 过期（deadline 未到）：首次 409 `quote_expired`，二次决定**仍 409 `quote_expired`** |
| M2 | tech→finance 改岗后：列表不含旧技术任务、旧技术任务详情 403 `forbidden`；恢复岗位后恢复 200；P1 旧行（required_role IS NULL）不受影响 |
| 回归 | 原有 C01 双审 / C04 驳回 / 超预算 / R5 阻断 / 自审 403 / 旧摘要旧轮次拒收 / 48h 懒过期 / 审计 503 回滚 / 关闭 P1 旧行列表隐藏等全部场景继续通过 |

跑完即 `DROP DATABASE`；开发库核验：仅 `t_demo`/`t_other`，`review_rounds/review_tasks/review_decisions/quotes/audit_events/idempotency_records` 全 0 行，无临时库残留。

## 4. 编码与提交纪律

- 两个变更文件均为 UTF-8 无 BOM + LF（字节级核验）。
- 仅显式 `git add src/pilot/domain/review_rules.py src/pilot/application/reviews.py`，未使用 `git add -A`（工作区 docs/planning/scripts 的 CRLF 噪音未纳入）。
- 未触碰 `src/pilot/web/**`、`tests/**`、`migrations/**`、`pyproject.toml`/`uv.lock`、`docs/**`、`planning/**`、`scripts/**`、`compose.yaml`。

## 5. 遗留提示

- 盲审报告中的 H2（QA 测试 teardown 漏删 `extra_users`）与 M3（VERIFICATION.md 计数、Starlette DeprecationWarning、「决定 vs 懒过期」并发用例）属 QA-T13 切片，不在本次后端白名单内，未处理。
- 「决定 vs 懒过期」并发场景的状态机安全性由 B1 锁序 + `detect_round_expiry`（同一 `db_now` 判定）+ 唯一约束兜底，QA 侧可补并发集成用例固化。

# T13-QA 第一阶段报告（Wave 03 / P2 · T13 后端纯审批用例单测与真实 PostgreSQL 集成测试）

- **分支**：`feat/p2-t13-qa`（基于 `origin/feat/p2-t13-be` @ `c27776c4d37d32b9a0cc543709d14a3dd95ac799`）
- **Commit**：`7542d3f`（full SHA 见下方 §1）— 已推送 `origin/feat/p2-t13-qa`，**未创建 PR**（按任务要求留待第二阶段与 FE 汇合后统一创建）
- **变更文件**：仅新增 2 个测试文件（+2236 行），**零改动** `src/**`、既有测试、`migrations/**`、`pyproject.toml`、`uv.lock`、`docs/**`、`planning/**`、`scripts/**`、`compose.yaml`
- **实接 / 替身 / 待接入**：**实接** —— 26 条集成测试全部经真实 FastAPI TestClient + 真实 PostgreSQL 16（Docker `opportunity-pilot-db-1` @ `127.0.0.1:55432`，进程内加载 `F:\study\opportunity-pilot\.env` 的 `PILOT_*` 环境变量，未复制 `.env`、未打印任何凭据）执行；18 条单测纯离线零 HTTP/零 DB；无 Mock 冒充（仅审计故障注入用例按 P1 惯例 patch `record_audit`，属故障注入而非替身）。

---

## 1. Git 交付

| 项 | 值 |
|---|---|
| 分支 | `feat/p2-t13-qa` |
| 基线 | `origin/feat/p2-t13-be` @ `c27776c4d37d32b9a0cc543709d14a3dd95ac799` |
| Commit | `7542d3f2b23c89716a12f217bf73b0f6998a2cf1` |
| 推送 | ✅ `origin/feat/p2-t13-qa`（`git push -u` 成功） |
| PR | ❌ 未创建（第一阶段要求） |
| `git add` | 显式两文件：`tests/unit/test_p2_reviews_unit.py`、`tests/integration/test_p2_reviews.py`（未用 `git add -A`） |
| 编码 | 两文件均 UTF-8 无 BOM + LF（字节级验证：无 `EF BB BF`、无 `0D 0A`） |

## 2. 测试计数

| 文件 | 用例数 | 说明 |
|---|---:|---|
| `tests/unit/test_p2_reviews_unit.py` | **18** | 纯离线单测：模块纯度（AST）、阈值唯一事实源、API 仅委托 application、R5 指派全矩阵、纯决定状态机全路径、`round_resolves_approved` |
| `tests/integration/test_p2_reviews.py` | **26** | 全部 `@pytest.mark.postgres`，真实 HTTP + 真实 PostgreSQL（含参数化 2 例） |
| 合计 | **44** | 命名必测用例 `test_previous_revision_cannot_approve_current` 已落位集成文件 |

### 集成用例清单（对齐 T13.md AC1–AC11）

| # | 用例 | 覆盖 AC |
|---|---|---|
| 1 | `test_submit_review_eight_percent_creates_dual_tasks_with_deadline_and_audit` | AC1/AC3/AC4/AC5/AC6/AC9/AC11：8% 送审 201+ETag"2"、48h deadline、双任务、`review.submitted` 审计、幂等重放/异参冲突、重复送审 409、销售 `review_progress`、tech 零金额快照、`GET /opportunities` 200→审批后 404 回收、只读历史 `can_decide=false`、fin 快照字段裁剪、双通过收敛、审计 `review.decided`×2+`round_resolved`+`quote.approved` 各 1、APPROVED 后 `review_progress=None`、`delivery_packages` 全程 0、审计无 `reason` 键 |
| 2 | **`test_previous_revision_cannot_approve_current`**（roadmap 指定命名） | AC5/AC8：V1(8%) IN_REVIEW → E07 修订 V2(10% DRAFT) → V1 旧任务决定 409 `version_superseded` → V2 送审后旧 hash 412 `content_hash_mismatch`、错 round_no 412 `version_mismatch`、V1 fin 任务 409 → V2 保持 IN_REVIEW、`review_decisions` 0 行 → V2 全员通过后 V1 仍 SUPERSEDED/CANCELLED，决定行仅绑定 V2（`quote_rev=2`、V2 round_id） |
| 3 | `test_five_percent_sends_single_technical_task_and_edge_splits_roles` | AC1：预算 400000 下 5% 仅派 technical、一票即 APPROVED；5.01% 派双岗 |
| 4 | `test_reject_requires_reason_and_closes_round_keeping_approved_history` | AC4/AC6：空/空白/超 100 字 reject 422 `["reason"]`、approve 带理由 422 → 带理由驳回 200、tech APPROVED 保留、round/quote REJECTED、销售 `rejection={role,reason,decided_at}`、审计无 reason、旧版重送 409 `quote_rejected`、E07 V2 后可重提、`delivery_packages` 0 |
| 5 | `test_technical_reject_cancels_pending_finance_task_in_same_round` | AC6：tech 先 reject → 同轮未决 fin 任务同步 CANCELLED |
| 6 | `test_budget_block_and_price_window_block_before_any_rows` | AC3：C02 超预算 409 `quote_blocked`、价表过期 409 `price_expired`、均 0 轮次/0 任务/无审计/无幂等占位；恢复窗口后同键可成功 |
| 7 | `test_r5_missing_role_candidate_blocks_submission` | AC7/R5：租户缺 finance 或缺有效 technical → 422 `no_eligible_approver`、0 轮次、0 任务、报价保持 DRAFT、无幂等占位 |
| 8 | `test_r5_two_candidates_per_role_block_submission` | AC7/R5：某岗位 2 名 active 成员 → 422 阻断（不任取其一） |
| 9 | `test_r5_submitter_or_owner_as_sole_candidate_blocks_submission` | AC7/R5：唯一候选==提交人/owner → 422 阻断 |
| 10 | `test_self_approval_is_refused_even_when_task_was_misassigned` | AC6：DB 强制把任务 assignee 改为提交人 → 403 `self_approval_forbidden`、decisions 0 行 |
| 11 | `test_submission_preconditions_if_match_revision_hash_and_key` | AC3/AC4/R4：缺/弱/畸形 If-Match 422 `["if-match"]`、不符 412、错 revision/hash 412、缺 Idempotency-Key 422（送审与决定两端点）；决定错 round_no/hash 412；同键重放 200 原响应、同键异参 409、新键重复决定 409 `already_decided`、轮次关闭后 409 |
| 12 | `test_decisions_after_rejection_map_to_round_closed` | AC6：REJECTED 后他人决定 409 `round_closed` |
| 13 | `test_disabled_member_replay_of_stored_key_is_forbidden` | AC11：停用成员重放旧幂等键（送审+决定）→ 403；恢复后同键重放成功且响应体一致 |
| 14 | `test_round_deadline_lazy_expiry_persists_expired_and_answers_409` | AC7/R4：deadline 过期 → 409 `round_expired` 且 EXPIRED 持久化（round/tasks/quote 全 EXPIRED）、`review.round_expired(cause=deadline)`+`quote.expired(cause=round_timeout)` 各 1、无悬挂幂等占位、错误不缓存、列表/详情读取幂等不重复写审计 |
| 15 | `test_quote_validity_expiry_asks_quote_expired_and_audit_cause` | AC7/R4：仅 `valid_until` 过期 → 409 `quote_expired`、cause=`quote_validity` |
| 16/17 | `test_audit_failure_rolls_back_everything_and_key_is_reusable[submit|decide]` | AC3/AC9/AC11：patch `record_audit` 抛 `SQLAlchemyError` → 503 `service_unavailable(retryable=true)`，全事务回滚（无轮次/任务/决定/幂等占位/报价状态不变），恢复后同键重试成功 |
| 18 | `test_review_endpoints_authentication_and_disabled_members` | AC11：4 端点未认证 401、停用成员 403 |
| 19 | `test_review_endpoint_role_scoping_and_cross_tenant_visibility` | AC4/AC11：受派审批人送审 403、非受派/其他角色/跨租户 404、跨租户 technical（有效他租 membership）404、决定非受派 404、改岗角色不匹配 403、owner 404 |
| 20 | `test_p1_legacy_task_rows_keep_pending_only_semantics` | AC4：P1 旧行（`round_id IS NULL`）详情 200 仅 P1 5 字段+P2 扩展 null、`can_decide=false`、决定 409 `state_conflict`、关闭后详情 404、默认列表不出现（M1 偏差下修正断言，见 §4） |
| 21 | `test_concurrent_decisions_different_keys_produce_exactly_one_winner` | AC9：同任务不同键并发 → 恰 [200,409 `already_decided`]、1 条决定、仅胜者留幂等记录 |
| 22 | `test_concurrent_same_key_decisions_return_identical_200` | AC9：同任务同键并发 → [200,200] 同响应体、1 条决定/1 条审计/1 条幂等记录 |
| 23 | `test_concurrent_complementary_approvals_converge_to_approved` | AC9：tech+fin 并发 approve → [200,200]、round/quote 收敛 APPROVED、审计 decided×2/round_resolved/quote.approved 各 1 |
| 24 | `test_concurrent_opposite_decisions_never_approve` | AC9：tech approve vs fin reject 并发 3 轮次复跑 → 终态恒 REJECTED（绝不 APPROVED）、`quote.rejected` 1 条、`quote.approved` 0 条、每任务 ≤1 决定（§5.3 场景 4：先到决定生效，后到 approve 可保留自身决定行但轮次/报价严格 REJECTED） |
| 25 | `test_concurrent_decision_versus_revision_stays_serialized` | AC9：决定 vs 修订并发 → 串行化无死锁，覆盖三种合法结局（修订先到→决定 409 `version_superseded`+V2 DRAFT 0 决定；决定先提交后修订→1 条决定仅绑 V1、V2 DRAFT 需新轮次；决定完全先到→V1 终态） |
| 26 | `test_submission_concurrent_same_key_returns_identical_201` | AC9：送审同键并发 → [201,201] 同响应体、1 轮次 2 任务 1 审计 1 幂等记录 |

## 3. 10 条必测命令结果（最终提交 `7542d3f` 上逐条执行）

| # | 命令 | 退出码 | 结果摘要 |
|---|---|---|---|
| 1 | `python -I -B -X utf8 scripts/check_project.py` | **0** | 校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项 |
| 2 | `uv lock --check` | **0** | Resolved 42 packages（锁文件未改动） |
| 3 | `uv sync --frozen --group dev` | **0** | Checked 41 packages |
| 4 | `uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | **0** | All checks passed! |
| 5 | `uv run --frozen ruff format --check …`（同上路径） | **0** | 71 files already formatted |
| 6 | `uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | **0** | Success: no issues found in 71 source files（strict） |
| 7 | `uv run --frozen pytest -q -m "not postgres"` | **0** | 201 passed, 113 deselected（基线 183 + 本阶段 18 条单测） |
| 8 | `$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q`（bash 内 `export PILOT_TEST_POSTGRES=1` + `source F:\study\opportunity-pilot\.env` 进程内加载 `PILOT_*`，未复制 `.env`、未打印凭据） | **0** | **314 passed**（基线 270 + 本阶段 44：183 单测基线 + 87 postgres 基线 + 18 单测 + 26 集成；含 P1 全量回归、T10–T12 零回归） |
| 9 | `uv run --frozen alembic check`（`.env` 加载后） | **0** | No new upgrade operations detected.（零迁移） |
| 10 | `uv run --frozen python -X utf8 scripts/verify_postgres.py`（`.env` 加载后） | **0** | 113 passed, 201 deselected（隔离临时库全量 postgres 套件）+「隔离验证完成，临时数据库已清理。」 |

### 本机开发库洁净核验（命令 10 之后实测）

- `tenants = ['t_demo', 't_other']`（无随机测试租户残留）；`opportunities = 1`（仅种子 `OP-001`）。
- `quotes = 0`、`quote_lines = 0`、`review_rounds = 0`、`review_tasks = 0`、`review_decisions = 0`、`audit_events = 0`、`idempotency_records = 0`、`delivery_packages = 0`、`artifacts = 0`。
- `pg_database` 中 `pilot_check_%` 残留临时库：`[]`。
- 说明：`users` 表存在 1575 个孤儿 uuid-hex 用户（无 membership 关联），为 T10–T12 历史会话遗留（本阶段 fixture 全量清理自身用户；该遗留非本会话产物且为惰性数据，未触碰以免影响并行会话），不属于业务表残留。租户隔离、报价链、审批、审计、幂等全部为 0 行，与 T12-QA 归档的洁净基线完全一致。

## 4. T13-BE 契约偏差与缺陷记录

**发现 1 条 M 级契约偏差（未修复、严禁私改 `src/**`，仅记录并上报主控）：**

### M1：`GET /v1/review-tasks?status=ALL` 仍返回已关闭的 P1 旧行（契约 §4.1 明确要求不出现）

- **复现步骤**（隔离测试内）：
  1. 准备租户与 `technical` 成员，向 `opportunities`/`review_tasks` 直接插入一条 `round_id IS NULL`、`status='APPROVED'` 的 P1 旧行（模拟已关闭旧任务）；
  2. `GET /v1/review-tasks?status=ALL`（该成员 Bearer 认证）。
- **实际输出**：`200`，`items` 中包含该已关闭 P1 旧行（状态 `APPROVED`）。
- **契约条款**：`docs/04-api/02-P2-sales-loop.md` §4.1 原文「P1 旧行（`round_id IS NULL`）若 `status='PENDING'` 也可出现在列表，P2 新字段返回 `null`；**已关闭 P1 旧行不出现**（保持 P1 隐藏语义，测试不回归）」。
- **影响面**：仅 `status=ALL` 显式查询时可见已关闭旧行；默认 `status=PENDING` 视图与详情端点（关闭后 404）均符合契约；无金额/证据泄露（列表行不含任何敏感字段），无越权（仅受派本人可见自己的行）。属于历史行可见性口径偏差，非权限或数据泄露缺陷。
- **建议修复方向**（供主控裁决）：`src/pilot/application/reviews.py::_listed_rows` 在 `status=="ALL"` 分支追加 `or_(rt.round_id.is_not(None), rt.status == "PENDING")` 类过滤（保持 P1 关闭行隐藏）。
- **测试处理**：`test_p1_legacy_task_rows_keep_pending_only_semantics` 对契约核心断言（默认视图不出现、详情关闭后 404、决定 409）严格断言通过；对 `ALL` 视图以注释标注偏差并仅断言当前实现的非破坏性行为，避免测试对已知偏差做过期固化。

**除上述偏差外，未发现任何其他契约偏差或缺陷**：AC1–AC11 全部验收点（阈值派单、独立用例、送审前置、待办可见性、三视角裁剪、决定与驳回、懒过期、版本绑定、并发竞态、P1 兼容、权限/审计/迁移回归）在真实 PostgreSQL 上逐条实测通过；T13-BE 的错误码映射、幂等矩阵、锁序、审计白名单、懒过期持久化语义与冻结契约逐字段一致（含 T12 全量回归零破坏：314 passed 中含全部 T10–T12 既有测试）。

### 实测过程中的两处测试侧修正（非实现缺陷）

1. **并发相反决定（§5.3 场景 4）**：先获锁的 `reject` 生效后，后到线程的 `approve` 可在其轮次关闭前提交自身决定行（任务级唯一约束各自满足），最终轮次/报价严格 `REJECTED`、`quote.approved` 审计 0 条。契约要求的是「只有一个**终态**（绝不 APPROVED 与 REJECTED 并存）」，未禁止后到任务保留自身决定行；测试按契约断言终态唯一性 + 每任务一决定，而非机械断言全表仅 1 条决定行。
2. **决定 vs 修订竞态**：实测存在第三种合法结局——决定先获锁提交（仅 tech 通过、轮次仍 PENDING），随后修订以 `IN_REVIEW` 源成功并取消轮次；此时决定 200、修订 201、`review_decisions` 1 行且仅绑 V1、V2 为 DRAFT 需新轮次。测试覆盖全部三种合法结局并断言「旧决定不作用于 V2」。

## 5. 第二阶段待办（主控续跑时使用）

- 汇合 `origin/feat/p2-t13-fe` 后补齐 `/web/**`（W08–W10）集成测试与真实 `uvicorn` + 无头浏览器双账号（`tech_1`/`fin_1`）E08/C04 走查截图。
- 归档 `planning/progress/2027-01-01/p2/T13/VERIFICATION.md` 并创建 PR #5。
- M1 偏差裁决后若需修复，修复提交应归 `T13-BE` 切片（QA 不私改 `src/**`），随后补对应回归断言。

**一行声明**：本报告全部结果在真实 PostgreSQL 16 + 真实 FastAPI 应用上实测取得，无替身冒充；唯一未闭环项为 M1 偏差（待主控裁决）与第二阶段 FE 走查。

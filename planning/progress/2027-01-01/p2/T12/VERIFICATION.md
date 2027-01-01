# T12 验收记录 · 2027-01-01（Wave 03 / P2 QA-T12，含盲审 R1 返工）

[任务卡](../../../../../planning/issues/T12.md) · [人工裁决补充 R1/R2/R3/R7](../../../../../docs/01-prd/10-P2范围与规则人工裁决补充-v1.0.md) · [P2 API 契约](../../../../../docs/04-api/02-P2-sales-loop.md) · [P2 数据库契约](../../../../../docs/03-database/02-P2-schema.md) · [比较领域单测](../../../../../tests/unit/test_p2_comparison.py) · [E07 修订/比较/懒过期集成测试](../../../../../tests/integration/test_p2_revisions.py) · [既有 content_hash 向量单测](../../../../../tests/unit/test_p2_content_hash.py) · [既有定价单测](../../../../../tests/unit/test_p2_pricing.py) · [既有状态枚举单测](../../../../../tests/unit/test_p2_states.py)

**范围**　`T12` 按 CB-6/R7 只包含后端服务与接口（无前端 D05 页面切片）。本记录为 `QA-T12` 切片证据：交付分支 `feat/p2-t12` 以 `origin/feat/p2-t12-be`（初始 `c311176ed0d4f45d6b93cd8263362d7c3139ef25`，父基线 `origin/feat/w1-p0-p1` @ `155a6a075c126b8793a3d207d9045abd81ce7f3b`）为起点；盲审 R1 返工已合入 `origin/feat/p2-t12-be` 最新提交 `f21685261f367e2830e09350739a9f8336b59857`（合并提交 `127f6000a08b1827d21aaec8465eccce2c1a71cf`），QA 返工测试与证据提交 `bf5b38d835c69cf3496cc8e9840cc4840198aa40`（本文件定稿提交见 PR #4 最新 HEAD），QA 仅修改 `tests/integration/test_p2_revisions.py` 与本文件（另有既有新增的 `tests/unit/test_p2_comparison.py`）；未手工修改任何 `src/**`、既有 P1/T10/T11 测试、`migrations/**`、`pyproject.toml`、`uv.lock`、`docs/**`、`scripts/**` 或其他受保护文件。

## 1. 执行环境与真实依赖

| 项 | 值 |
|---|---|
| 工作区 | `C:\Users\Lenovo\orca\workspaces\opportunity-pilot\qa-t12`（Windows 11，PowerShell） |
| Python | CPython 3.12.14（`uv` 管理的项目 `.venv`） |
| 数据库 | 本机真实 PostgreSQL 16，`alembic current = 0003_p2_sales_loop (head)` |
| 测试服务 | FastAPI `TestClient` 加载真实 `create_app(Settings(...))`（完整 ASGI 路由、中间件、异常处理器与 JWT 实时成员鉴权），**非 Mock 路由** |
| 环境加载 | 必测命令执行前在进程内加载 `F:\study\opportunity-pilot\.env` 的 `PILOT_*` 变量（未复制入仓、未打印凭据）；第 8 条设置 `PILOT_TEST_POSTGRES=1` |
| 隔离方式 | 每个集成用例生成随机唯一租户（含跨租户对照租户）、随机用户、独立 `PL-01` 价表/4 SKU 目录行；fixture `finally` 按外键逆序删除两个租户的全部测试数据（含审计/幂等/轮次/决定/行项/报价/方案/匹配/需求/账户/成员/用户/租户），不触碰 `t_demo`/`t_other` 种子数据 |

**测试文件与用例数（实测收集）**：

| 文件 | 标记 | 用例数 |
|---|---|---:|
| `tests/unit/test_p2_comparison.py` | 纯 Python（离线） | 35 |
| `tests/integration/test_p2_revisions.py` | `@pytest.mark.postgres` | 26 |
| **合计** | | **61（35 单测 + 26 集成；R1 返工在集成 18 条基础上新增 8 条）** |

指定命名用例存在并实测通过：`test_budget_blocks_submission_before_tasks`（`tests/integration/test_p2_revisions.py`）。

## 2. 验收条件 AC1–AC11 逐项核对

| AC | 核对结果 | 实测依据（测试用例与真实断言） |
|---|---|---|
| **AC1 修订版本与前提** | 通过 | 集成 `test_revision_eight_to_ten_percent_versions_compare_hash_audit_and_superseded_guard`：`POST /v1/quotes/{id}/revisions`（`If-Match: "1"`、`base_rev=1`、`changes.discount_requested="0.10"`、`reason` 含首尾空白）→ `201`、响应 `ETag: "1"`、响应键精确 `{quote, comparison, approval_invalidated}`；V2 行 `rev=2`、`base_rev=1`、`status="DRAFT"`、`row_version=1`、`submitted_by/at=NULL`、`change_reason` 为 trim 后文本、`discount_rate="0.100000"`、`net_total="306000.00"`、`tax_total="39780.00"`、`gross_total="345780.00"`、`over_budget_by="0.00"`、`can_submit=true`、`blockers=[]`、`required_roles=["technical","finance"]`、`content_hash=de89fa89…b186`、`valid_until > created_at` 且差值恰为 30 天，DB `quote_lines` 4 行逐字段与 API 一致。`test_revision_preconditions_changes_reason_and_inherit_empty_changes`：缺/弱/畸形 `If-Match`（缺头、空、`W/"1"`、`"abc"`、`*`、多值、裸整数、`"01"`）→ `422 invalid_request ["if-match"]`；`If-Match` 不匹配（`"2"`/`"0"`）或 `base_rev` 不匹配 → `412 version_mismatch`；`base_rev=0`/缺省 → `422 ["base_rev"]`；`reason` 空/纯空白/201 字符/缺省 → `422 ["reason"]`。`test_revision_discount_out_of_range_precedes_idempotency_replay`：复用已成功 `Idempotency-Key` 提交 `"0.1001"` → `422 discount_out_of_range`（`field_errors=["discount_requested"]`）而非 `409 idempotency_conflict`，DB 零变化（M1 修复回归）。 |
| **AC2 旧版状态与 C06 前置不变量** | 通过 | 8%→10% 用例：V1 行 `SUPERSEDED`、`superseded_by_rev=2`、`row_version=2`，V1 金额/摘要/4 行明细逐字段不变；`GET /v1/quotes/{id}?revision=1` 只读 `200` 返回 `SUPERSEDED`、`ETag: "2"`；`assert_quote_submittable(revision=1)` 抛 `Problem(409, "version_superseded")`，最新 V2 结构可送审（未创建轮次/任务）。`test_revision_from_in_review_cancels_pending_round_and_tasks_and_audits`：源 `IN_REVIEW`（PENDING 轮次 + `APPROVED` 任务 + `PENDING` 任务 + 既有 `APPROVE` 决定）修订 → 源 `SUPERSEDED`/`superseded_by_rev=2`/`row_version=3`，旧轮次 `CANCELLED`（`resolved_at` 非空、`row_version=2`），PENDING 任务 `CANCELLED`（`row_version=2`），已 `APPROVED` 任务与 `review_decisions` 行原样保留，`approval_invalidated=true`，审计同时写 `review.round_cancelled`（精确 5 键）与 `quote.revised`（精确 7 键），`GET /compare` 返回 `approval_invalidated=true`。`test_revision_triggers_lazy_expiry_for_expired_in_review_round`：`IN_REVIEW` 活动轮次 `deadline_at` 已过时修订先按 §5.4 落 `review.round_expired(cause="deadline")` + `quote.expired(cause="round_timeout")`（不写 `review.round_cancelled`），随后以 `old_status="EXPIRED"` 生成 V2 `DRAFT`（`approval_invalidated=false`，V1 保持 `EXPIRED` + `superseded_by_rev=2` + `row_version=4`，轮次/任务 `EXPIRED`，`quote.revised` 1 条）。`test_revision_from_approved_source_marks_invalidated_and_keeps_round`：源 `APPROVED` → 源 `SUPERSEDED`、旧轮次保持 `APPROVED`、V2 `DRAFT`、`approval_invalidated=true`、`GET /compare` 为 `true`。`test_revision_from_rejected_source_keeps_rejected_and_records_superseded_by`：源保持 `REJECTED` + `superseded_by_rev=2` + `row_version=3`、V2 `DRAFT`、`approval_invalidated=false`、旧轮次/任务/驳回决定保留、`GET /compare` 为 `false`。`test_revision_from_expired_source_keeps_expired_and_records_superseded_by`：源保持 `EXPIRED` + `superseded_by_rev=2`、V2 重算新有效期。`test_revision_from_delivered_or_cancelled_is_state_conflict`：`DELIVERED`/`CANCELLED` 源修订均 `409 state_conflict`，源行状态/版本号/金额/`updated_at` 不变、0 新版本/0 审计/0 幂等残留。 |
| **AC3 可变更集与 R2/R3 校验** | 通过 | `test_revision_preconditions_changes_reason_and_inherit_empty_changes`：`changes` 额外键 `unit_price`/`lines`/`total`/`discount_rate`/`content_hash` 全部 `422 invalid_request`（额外未知键映射 `["request"]`、已知名映射自身），显式 `null`（`discount_requested`/`requirement_rev`/`proposal_rev`/`match_id`）全部 `422` 精确到对应字段，缺 `changes`/`changes=null`/`changes=[]` → `422 ["changes"]`；`changes={}` 继承 base 成功创建 rev2 `DRAFT`，4 行全部 `change="unchanged"`、金额/摘要与 V1 一致（摘要命中向量 1）、`discount_rate.delta="0.000000"`、`evidence_changed=false`、审计精确 7 键。`test_revision_reference_changes_and_confirmation_gates`：`requirement_rev=99`/`proposal_rev=99` → `412 version_mismatch`，未知 `match_id` → `404 not_found`；显式引用最新 `requirement_rev=1/proposal_rev=1/match_id` + 10% 折扣成功并重算命中向量 2；创建 rev2 `DRAFT` 需求后引用 `requirement_rev=2` → `409 requirement_not_confirmed` 且不留新版本/审计/幂等。`test_revision_price_book_window_expired_rolls_back_and_recovers`：`PL-01` 窗口过期 → `409 price_expired`（`retryable=false`），源 `quotes` 行与读前完全相等（状态/`row_version=1`/金额/摘要/`updated_at`），无新版本、无新行项、无审计、无幂等残留；恢复窗口后同一 `Idempotency-Key` 重试 `201` 成功。`test_budget_blocks_submission_before_tasks`：`"0.1001"` 修订入口 → `422 discount_out_of_range` `field_errors=["discount_requested"]`，不产生新版本/任务/幂等占位。`test_revision_discount_out_of_range_precedes_idempotency_replay`：已成功键复用 + `"0.1001"` 仍先命中 `422` 且缓存原响应保持不变（M1）。 |
| **AC4 预算阻断 C02** | 通过 | `test_budget_blocks_submission_before_tasks`：5% 报价 `gross_total="364990.00"`、`over_budget_by="4990.00"`、`can_submit=false`、DB `blockers` 与响应精确一致 `[{"code":"over_budget","message":"超出预算 4990.00 元，禁止送审。","over_budget_by":"4990.00"}]`、`required_roles=["technical"]`、`content_hash=376f8a3e…a163`（DB 同值）；`lifecycle.assert_quote_submittable` 抛 `Problem(409, "quote_blocked")`（`retryable=false`），`review_rounds` 与 `review_tasks` 均 0 行、无 `review.submitted` 审计；`10.01%`（`"0.1001"`）同样被拒且不落库。 |
| **AC5 快照摘要** | 通过 | 复用既有 `pilot.domain.content_hash` 唯一实现（`src/**` 只读复核）；集成 8%→10% 响应与 DB `quotes.content_hash` 同值 `de89fa899faa4ec2cd61c34ce19091d3ca74143efc84e464e1e5f6aed37fb186`，5% 超预算与 DB 同值 `376f8a3e750c480beb54d3de268b0cc89b23543455e21322422787f77f90a163`，`quote.revised` 审计 `content_hash` 同值；`changes` 附带 `content_hash` 被 `422` 拒绝（客户端不能覆写）；`changes={}` 未改快照字段时 hash 保持向量 1；V1 旧行 hash/金额/行项在多次修订后逐字段不变。既有 `tests/unit/test_p2_content_hash.py`（8 条，零改动）继续验证三组固定向量与 20 个快照字段任一变化均使摘要变化。 |
| **AC6 逐行比较 E07** | 通过 | 单测 `test_build_comparison_eight_to_ten_percent_is_cent_exact`：17 个顶层键齐全，`totals.gross_total={from:"353464.00",to:"345780.00",delta:"-7684.00"}`、`net_total.delta="-6800.00"`、`tax_total.delta="-884.00"`，逐行 `READER` 等 `net/tax/gross` 分位差精确，`delta="0.00"` 不省略，`qty.delta` 为整数；`test_build_comparison_covers_changed_unchanged_added_and_removed_lines` 覆盖四类 `change`、`added_lines`/`removed_lines` 扁平 9 键结构、`added`/`removed` 缺失侧为 `null`；`test_build_comparison_evidence_changed_flips_on_citation_or_release_change` 验证证据集合或 `release_id` 变化翻转；`test_comparison_money_deltas_use_m3_signed_zero_formatting` 验证极小负差不输出 `"-0.00"`。集成 8%→10% 与 `test_compare_three_views_permissions_parameters_and_cropping`：默认无参比较 `from_revision=1`/`to_revision=2`；单版本默认比较 `409 state_conflict`；仅传 `from_rev` 或 `to_rev` → `422` 精确缺字段，`from_rev>=to_rev`/`<=0`/非整数 → `422`，版本不存在 → `404`；显式 `from_rev=1&to_rev=2` 与默认响应完全一致；`totals`/`lines` 逐分差与单测一致。`test_compare_triggers_lazy_expiry_and_audits_once`：数据库尚未置 `EXPIRED` 但 `valid_until` 已过的 V2 经 `GET compare` 落库 `EXPIRED`（`old_status="SUPERSEDED"`/`new_status="EXPIRED"`）、`quote.expired` 仅 1 条，重复调用不自增（M3 回归）。 |
| **AC7 比较视角裁剪** | 通过 | 单测 `test_crop_comparison_sales_finance_keep_money_and_technical_nulls_every_price` 与 `test_crop_comparison_technical_also_nulls_added_and_removed_line_money`：`sales`/`finance` 保留全量且深拷贝隔离（修改返回视图不影响原对象）；`technical` 将 `discount_rate`、`totals.budget_incl_tax` 与 5 个金额键、`lines[]` 5 个金额字段、`added_lines`/`removed_lines` 5 个金额字段全部置 `None`，保留 `qty`、`line_no`、`sku`、`name`、`change`、版本对、`required_roles`、`totals.can_submit`、`evidence_changed`、`approval_invalidated`，序列化文本无任何十进制数字；非法角色抛 `ValueError`。集成 `test_compare_three_views_permissions_parameters_and_cropping`：受派 `finance`（以 `quote_rev=1` 历史 `CANCELLED` 轮次/任务记录授权）`200` 且与销售全量响应完全一致并保留金额/折扣/合计、无 `technical_changes` 键；受派 `technical` `200`，所有价格/折扣/税额/合计字段为 `null`，响应 JSON 文本匹配 `\d+\.\d+` 为 0 且不含契约金额/折扣字符串，数量/行号/SKU/版本/`approval_invalidated=true` 保留；未认证 `401`（`WWW-Authenticate: Bearer`）；停用成员 `403`；未受派 `technical`/`finance`、同租户非 owner 销售、跨租户销售（C07）、`product_manager`、`knowledge_admin` 一律 `404 not_found` 且不泄露金额。 |
| **AC8 不可提交状态与不可变** | 通过 | `test_submission_guard_state_matrix_preconditions_and_price_window`：`assert_quote_submittable` 对 DRAFT 返回已锁定最新行；`SUPERSEDED→409 version_superseded`、`REJECTED→409 quote_rejected`、`EXPIRED→409 quote_expired`、`CANCELLED/DELIVERED/IN_REVIEW/APPROVED→409 state_conflict` 全枚举逐一验证，且均 0 轮次/0 任务/无新审计；`expected_row_version`/`expected_revision` 不符 → `412 version_mismatch`，`expected_content_hash` 不符 → `412 content_hash_mismatch`，不存在的报价 → `404 not_found`；价表过期 → `409 price_expired`；8%→10% 用例验证旧版 `revision=1` → `409 version_superseded`；`GET ?revision=1` 只读旧版；`DELIVERED`/`CANCELLED` 修订 `409 state_conflict`；`IN_REVIEW`/`APPROVED`/`REJECTED` 旧版金额/行项/摘要均未被改写。H1 回归：`test_submission_guard_preconditions_take_priority_over_expired_quote`（最新 DRAFT 已过 `valid_until` 时错 `expected_row_version`/`expected_revision`/`expected_content_hash` 分别 `412 version_mismatch`/`412 version_mismatch`/`412 content_hash_mismatch` 且行保持 `DRAFT`/`row_version` 不变/`quote.expired` 0 条；最新 rev2 已过期传旧 `revision=1` → `409 version_superseded` 且 rev2 保持 `DRAFT`/`row_version` 不变/审计 0 条）；`test_submission_guard_requires_sales_owner_before_lazy_expiry`（非 owner 销售、`technical`/`finance`/`product_manager`/`knowledge_admin`、跨租户 → `404 not_found`，过期行保持 `DRAFT`/审计 0 条）；`test_submission_guard_expiry_rolls_back_placeholder_without_deadlock`（`with engine.begin()` 内预锁 `opportunities`/`quotes` `FOR UPDATE` 并插入未提交 `idempotency_records` 占位后守卫无死锁 → `409 quote_expired`，占位回滚 0 行，`quotes.status="EXPIRED"`/`row_version=2`/`quote.expired` 1 条且 trace 正确，二次调用 `409 quote_expired` 且 `row_version`/审计不自增）；`test_lazy_expiry_guard_commits_expiry_on_same_connection` 验证同连接独立短事务过期持久化与二次幂等（不再借用第二连接）。 |
| **AC9 C06 口径（仅 P2 范围）** | 通过 | `test_revision_eight_to_ten_percent_versions_compare_hash_audit_and_superseded_guard`：V2 `revision=2`、`status="DRAFT"`、`gross_total="345780.00"`、`can_submit=true`、`required_roles=["technical","finance"]` 为 `DRAFT` 时应派岗位；V2 未送审前 `review_rounds` 该 `quote_rev=2` 为 0 行（全表 0 行）、`review_tasks` 0 行、`delivery_packages` 0 行；IN_REVIEW 用例验证旧 PENDING 任务 `CANCELLED`、旧 `APPROVED` 任务保留历史、旧决定不能作用于 V2（V2 为新 `DRAFT` 且无轮次）。本记录**不宣称 C06 完整验收通过**（`late_event` 对账/轮次锁/恢复事件仍归 P3 T19），也未验证 T13 送审接口（未实现）。 |
| **AC10 权限/租户/审计/幂等/并发** | 通过 | `test_revision_permissions_tenant_isolation_and_idempotency`：直接向 `POST /v1/quotes/{id}/revisions` 发送请求并断言未认证 `401`（含 `WWW-Authenticate: Bearer`）、受派 `technical`/`finance` 与停用成员 `403 forbidden`、未受派 `technical`/`finance`、同租户非 owner 销售、跨租户销售（C07）、`product_manager`、`knowledge_admin` 均 `404 not_found`，失败请求前后报价行/行项/审计/轮次/任务/幂等行数不变且 0 写入；缺 `Idempotency-Key` → `422 ["idempotency-key"]`；首次修订 `201`、同键同参重放 `201` 返回原响应体与 `ETag`（新 `X-Trace-ID`）且 `quotes`/`quote_lines`/审计/幂等行数不增、V1 不再二次 `SUPERSEDED`；同键改折扣或理由 → `409 idempotency_conflict` 且行数不变；幂等记录 `operation="quote.revise"`、`route="/v1/quotes/{quote_id}/revisions"`、`resource_id=quote_id`、`status_code=201`、`response_json` 与响应相等。`test_revision_replay_by_disabled_member_is_forbidden`：成功修订后将 owner `memberships.active=false`，同键同参重放 → `403 forbidden`，不泄露缓存金额/摘要/`content_hash`，报价/行项/审计/幂等行数不变（M3 回归）。`test_revision_audit_failure_rolls_back_all_and_key_is_reusable`：patch `pilot.application.audit.record_audit` 抛 `SQLAlchemyError` → `503 service_unavailable`（`retryable=true`、不回显内部错误），源行恢复 `DRAFT`/`row_version=1`，新版本/新行项/幂等占位全部回滚 0 残留，解除故障后同键重试 `201` 成功。`test_revision_concurrent_requests_only_one_wins`：双线程同 `If-Match: "1"`/`base_rev=1` 不同幂等键并发 → 状态码恰好 `[201, 412]`，失败方 `412 version_mismatch`；DB 仅 1 条 `rev=2`、V1 仅 `SUPERSEDED` 一次（`row_version=2`）、`quote.revised` 审计 1 条、仅 1 条成功幂等记录。`test_revision_concurrent_same_key_returns_identical_201`：双线程同 `Idempotency-Key` 同参数并发 → 两者均为 `201`、响应体与 `ETag: "1"` 一致，DB 仅 1 条 V2、1 条 `quote.revised` 审计、1 条幂等记录（M3 回归）。`test_revision_discount_out_of_range_precedes_idempotency_replay`：旧成功键复用越界折扣 → `422` 且缓存/行/审计不变（M1 回归）。审计细节：`quote.revised` 精确 7 键 `{opportunity_id, base_revision, revision, content_hash, discount_rate, gross_total, approval_invalidated}`；`review.round_cancelled` 精确 5 键 `{quote_id, quote_rev, round_no, cause, cancelled_at}`；`quote.expired` 精确 3 键 `{revision, cause, expired_at}`；`review.round_expired` 精确 5 键 `{quote_id, quote_rev, round_no, cause, expired_at}`；`actor_id`/`trace_id` 与响应一致，审计文本不含修订理由原文/令牌/路径。 |
| **AC11 迁移与回归** | 通过 | 本分支未新增/修改 `migrations/**`、`src/pilot/web/**`、`pyproject.toml`/`uv.lock`、`docs/**`、`scripts/**` 或任何既有测试；`git diff origin/feat/w1-p0-p1...HEAD --name-only` 仍仅含 `T12-BE` 9 个文件与 `QA-T12` 3 个文件（共 12 个，UTF-8 无 BOM + LF）；`uv run --frozen alembic check` → `No new upgrade operations detected.`；既有 P1/T10/T11 测试零改动通过（非 postgres `183 passed, 87 deselected`；全量 `270 passed`；隔离临时库 `87 passed, 183 deselected`）。 |

### R1 盲审返工回归覆盖（0 Blocking / 1 High / 5 Medium）

- **H1（共享送审守卫 §2.2.9 顺序 / 加锁后重检 / 同连接过期持久化 / sales owner 404 防御）**：`origin/feat/p2-t12-be` `f216852` 修复 `src/pilot/application/lifecycle.py`（只读 `_require_sales_owner` 前置 → `FOR UPDATE` 锁最新行 → `expected_*`/旧 `revision`/状态非破坏校验 → 加锁后 `SELECT now()` 重检懒过期与价表 → 预算阻断；过期时回滚当前事务、在同连接独立短事务提交 `EXPIRED` 与审计后抛 `409 quote_expired`，无第二连接/无自死锁）。QA 新增 `test_submission_guard_preconditions_take_priority_over_expired_quote`、`test_submission_guard_requires_sales_owner_before_lazy_expiry`、`test_submission_guard_expiry_rolls_back_placeholder_without_deadlock`，并将原独立事务守卫用例更新为 `test_lazy_expiry_guard_commits_expiry_on_same_connection`；既有 `test_submission_guard_state_matrix_preconditions_and_price_window` 与新顺序完全兼容（`IN_REVIEW` 守卫按 §2.2.9 先命中状态 `409 state_conflict` 且不触发懒过期写库；轮次超期仍由 §5.4 的 `GET /v1/quotes/{id}`/`POST revisions` 懒过期路径覆盖）。
- **M1（`revise_quote` 折扣越界前置）**：`f216852` 将 `approval.discount_out_of_range` 前移到行锁与 `idempotency.reserve` 之前；`test_revision_discount_out_of_range_precedes_idempotency_replay` 验证已成功键复用 `"0.1001"` → `422 discount_out_of_range` `field_errors=["discount_requested"]`（非 `409 idempotency_conflict`），数据库报价/行项/审计/幂等缓存零变化且原键原参数重放仍 `201`。
- **M2（`get_quote` 无锁验权与按需加锁）**：`f216852` 改为无锁读并验 `opportunity.owner_id` 后才在 `quote_will_expire` 为真时加行锁并重取数据库时间；既有 `test_lazy_expiry_get_expires_draft_once` 与 T11 `test_get_quote_permissions_assigned_reviewers_and_cross_tenant` 等回归零改动通过（owner 读取 `ETag`/`row_version`/单次审计与权限语义不变）。
- **M3（3 项集成覆盖空白）**：已新增 `test_compare_triggers_lazy_expiry_and_audits_once`（`GET compare` 触发 V2 `DRAFT→EXPIRED`，`quote.expired` 仅 1 条，二次不重复）、`test_revision_triggers_lazy_expiry_for_expired_in_review_round`（`POST revisions` 先落 `review.round_expired(cause="deadline")` + `quote.expired(cause="round_timeout")`、不写 `review.round_cancelled`，再以 `old_status="EXPIRED"` 创建 V2 `DRAFT` 且 `approval_invalidated=false`）、`test_revision_replay_by_disabled_member_is_forbidden`（停用成员同键重放 `403`）与 `test_revision_concurrent_same_key_returns_identical_201`（同键双线程并发 `[201, 201]`、响应体与 `ETag` 一致、仅 1 条 V2 与 1 条审计）。
- **M4（`VERIFICATION.md` 2 处笔误）**：已修正 AC1 中 Vector 2 简写为 `de89fa89…b186`，并删除 AC9 中重复的 `required_roles=["technical","finance"]`。
- **M5（`_resolve_revision_refs` 局部边界）**：未改实现；该 fail-closed 行为（商机存在新 `DRAFT` 需求时仅显式传 `proposal_rev`/`match_id` 也会 `409 requirement_not_confirmed`）登记为后续演进边界说明，`test_revision_reference_changes_and_confirmation_gates` 已覆盖创建 `DRAFT` 需求后显式引用 `requirement_rev=2` → `409 requirement_not_confirmed`。

### 口径澄清（防盲审误判：`POST /v1/quotes/{id}/revisions` 的 `product_manager`）

任务说明第 4 节把 `product_manager` 与 `technical`/`finance`/`disabled` 同列为 `403`；但冻结契约 [P2 API 契约](../../../../../docs/04-api/02-P2-sales-loop.md) 模块 2.3 权限矩阵与 2.2.8 明确规定：`POST /quotes/{id}/revisions` 仅 `sales owner` 允许，受派 `technical`/`finance` 为 `403 forbidden`，未受派 `technical`/`finance` 与 `product_manager`/`knowledge_admin` 均按不可见返回 `404 not_found`。T12-BE 实现实测与冻结契约一致（受派审批人 `403`、`product_manager`/`knowledge_admin` `404`）。本记录按冻结契约断言全部矩阵，未把 `404` 改写为 `403`，也未修改 `src/**`；若主控要求据此调整任务说明，请由主控/契约层澄清。

## 3. 10 条必测命令精确输出（最终代码状态，退出码全部为 0）

> 执行前在进程内加载 `F:\study\opportunity-pilot\.env` 的 `PILOT_*` 变量；第 8 条同时设置 `PILOT_TEST_POSTGRES=1`。以下为合入 `f216852` 与 QA 返工后的实际输出（`uv` 部分进度行位于 stderr，退出码均为 0）：

```text
python -I -B -X utf8 scripts/check_project.py
  exit=0
  校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项

uv lock --check
  exit=0
  Resolved 42 packages in 1ms

uv sync --frozen --group dev
  exit=0
  Checked 41 packages in 6ms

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
  183 passed, 87 deselected in 2.53s

$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q
  exit=0
  270 passed in 72.69s (0:01:12)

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
  87 passed, 183 deselected in 78.76s (0:01:18)
  隔离验证完成，临时数据库已清理。
```

**测试计数对比（证明新增覆盖且无回归）**：

- 非 PostgreSQL 套件：T11 基线 148 passed / 61 deselected → **183 passed / 87 deselected**（+35 条纯 Python 单测；26 条 `@pytest.mark.postgres` 被语义排除）。
- 全量套件：T11 基线 209 passed → **270 passed**（+61 条：35 单测 + 26 条 `@pytest.mark.postgres` 集成；R1 返工在集成 18 条基础上新增 8 条回归），0 failed。
- `scripts/verify_postgres.py` 隔离临时库：T11 基线 61 passed / 148 deselected → **87 passed / 183 deselected**（+26 条 postgres 集成），临时库已清理。

**本机开发库洁净核验（返工后实测）**：

- `tenants = ['t_demo', 't_other']`（无随机测试租户残留）；`opportunities = 1`（仅种子 `OP-001`）。
- `quotes = 0`、`quote_lines = 0`、`audit_events = 0`、`idempotency_records = 0`、`review_rounds = 0`、`review_tasks = 0`、`review_decisions = 0`、`delivery_packages = 0`。
- `pg_database` 中 `pilot_check_%` / `pilot_t12_%` 残留临时库：`[]`。

## 4. 未验证项、边界与回滚说明

- **无界面变更**：按 CB-6/R7，T12 仅后端服务与接口，未新增/修改任何 `/web/**` 页面或模板；D05 版本比较页面延后/单列，不产生页面截图证据；未以 Mock 页面冒充 UI 验收。
- **不在 T12 范围且未验证**：T13 的 `POST /v1/quotes/{id}/reviews`、`GET /v1/review-tasks`、`POST /v1/review-tasks/{id}/decisions`、`no_eligible_approver` 审批人配置校验（由 T13 复用本任务共享守卫）；T14 的 `POST /quotes/{id}/artifacts` 与 `GET /artifacts/{id}/download`；P3 的轮次锁、迟到事件对账、唯一恢复事件与 C06 完整验收（T19）；D04/D05 前端页面；P4 模型差价解释。本分支未实现也未以替身冒充通过。
- **M5 后续演进边界**：`_resolve_revision_refs` 在商机存在更新 `DRAFT` 需求时，即使仅显式传入 `proposal_rev`/`match_id` 也统一 fail-closed 返回 `409 requirement_not_confirmed`（不自动降级继承旧 base）；不属于 R1 阻断项，记录为后续演进边界，本任务未改实现。
- **集成行增删比较边界**：P2 Schema 限制每个商机仅 1 份 `rev=1` 方案（`ck_proposals_rev`/`uq_proposals_rev`），真实 E04/E05/E06/E07 API 链路无法在报价后切换行集合；因此 `changed/unchanged/added/removed` 四类行、`added_lines`/`removed_lines` 扁平结构及技术视角对增删行金额置 `null` 由 `tests/unit/test_p2_comparison.py` 覆盖，集成 `GET /compare` 覆盖折扣变化下的全行 `changed`、金额/折扣/合计裁剪与权限矩阵。该边界如实登记，不以单测冒充真实 API 联调。
- **替身与合成边界**：`K1` 引用白名单、`PL-01` 目录/价表、税率 13%、`P2-AP-1`/`P2-TPL-1`、演示有效期与 30/48h 配置均为合成基线常量/演示配置（`OD-02` 仍 OPEN，非真实财务政策）；测试 JWT 由本地临时密钥签发（真实身份供应商/登录仍未接入）；报价/方案快照已复制引用，测试 monkeypatch/常量替换不改变历史快照（既有 T11 测试覆盖）。
- **传输与并发边界**：集成测试通过 FastAPI `TestClient`（进程内真实 ASGI 栈）驱动真实 PostgreSQL，不启动外部 `uvicorn` 进程、未做网络/TLS/多实例压测；并发用例用单进程双线程 Barrier 触发 PostgreSQL 行锁竞争与唯一约束（含不同键 `[201, 412]` 与同键 `[201, 201]`），未覆盖跨地域时钟偏差（有效期/截止时间均以数据库 `now()` 判定）。
- **回滚方案**：本分支仅包含 T12-BE 实现（`c311176` + 返工 `f216852`，经合并提交 `127f600` 合入）与 QA 测试/证据文件，未新增迁移、未改锁文件或既有测试；回滚 revert 本分支对应提交即可，无需数据库迁移回滚；测试所有业务写入均在随机隔离租户内并在 fixture `finally` 清理，临时验证库由 `scripts/verify_postgres.py` `DROP DATABASE` 清理。若后续发现 `T12-BE` 实现与冻结契约偏差，按任务约束保留复现断言并回报主控返工，不在 QA 切片修改 `src/**`。

## 5. 实接 / 替身 / 待接入声明

- **实接**：真实 PostgreSQL 16（`0003_p2_sales_loop`）上的 `quotes`/`quote_lines`/`requirements`/`product_matches`/`proposals`/`review_rounds`/`review_tasks`/`review_decisions`/`delivery_packages`/`idempotency_records`/`audit_events`/`price_books`/`price_items`/`products` 真实读写；真实 FastAPI ASGI 路由/中间件/异常处理与 JWT 实时成员鉴权；E07 修订、共享送审守卫（§2.2.9 顺序、owner 404 防御、同连接独立短事务过期持久化、无第二连接/无自死锁）、同步懒过期（`GET quote`/`GET compare`/`POST revisions` 与守卫）、三视角 `GET compare`、预算阻断、摘要复用与 30 天有效期重算；真实数据库行锁/唯一约束/事务回滚（含审计故障 503 回滚）与幂等重放。
- **替身**：`K1` 固定引用白名单（`D1@2`/`D2@1`）、`PL-01` 目录/价表/税率/审批策略与模板版本、演示有效期（`PILOT_DEMO_PRICE_EFFECTIVE_FROM/TO`、`PILOT_QUOTE_VALID_DAYS=30`、`PILOT_REVIEW_DEADLINE_HOURS=48`）、测试 JWT 签发（本地合成常量/演示配置，待 P5/P6 真实知识发布与身份供应商替换）。
- **待接入**：`T13-BE` 送审/待办/决定端点与 `no_eligible_approver` 配置校验（复用 `pilot.application.lifecycle.assert_quote_submittable`/`validate_quote_for_submission` 与 `expiry` 辅助）、`T14-BE` 交付包与授权下载、P3 轮次锁/迟到事件/恢复事件与 C06 完整验收、P5/P6 真实知识发布/检索、`OD-02` 真实财务有效期与折扣政策签认、D04/D05 前端页面。

**链接核验**：本文件全部相对 Markdown 链接已用脚本逐一解析并检查目标存在（0 断链）。

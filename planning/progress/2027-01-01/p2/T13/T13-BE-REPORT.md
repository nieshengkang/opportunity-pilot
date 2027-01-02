# T13-BE 执行报告（Wave 03 / P2 · 本地待办、双人决定、驳回与权限校验）

- **分支**：`feat/p2-t13-be`（基于 `origin/feat/w1-p0-p1` @ `b3f0d8d`）
- **Commit**：`c27776c4d37d32b9a0cc543709d14a3dd95ac799`
- **变更文件**：8 个（新增 3，修改 5），+1751 / −6 行
- **推送**：已推送 `origin/feat/p2-t13-be`；**未创建 PR**（待 T13-FE 与 QA-T13 汇合后统一创建）
- **实接 / 替身 / 待接入**：**实接** —— 全部 4 个 `/v1` E08 端点、纯领域规则、应用用例、同步懒过期与审计均为真实实现并实接真实 PostgreSQL（无 Mock、无替身、无待接入项）。

---

## 1. 精确变更文件清单

| 文件 | 类型 | 内容 |
|---|---|---|
| `src/pilot/domain/review_rules.py` | 新增 | 纯 Python 审批规则（R5 指派、AC5 绑定、决定状态机、轮次收敛判定），零框架导入 |
| `src/pilot/application/reviews.py` | 新增 | 独立于 HTTP 的 E08 应用用例：`submit_review` / `list_review_tasks` / `read_review_task` / `record_decision` / `assign_reviewers` |
| `src/pilot/api/reviews.py` | 新增 | `/v1` 路由：`POST /quotes/{id}/reviews`、`GET /review-tasks`、`GET /review-tasks/{id}`、`POST /review-tasks/{id}/decisions` |
| `src/pilot/api/main.py` | 修改 | 注册 `reviews_router` |
| `src/pilot/api/opportunities.py` | 修改 | 移除与 P2 详情路由重复的 P1 `GET /review-tasks/{task_id}` 处理器（同路径唯一路由，详见 §3 口径核对 #2） |
| `src/pilot/application/expiry.py` | 修改 | 新增 `detect_round_expiry`（决定路径 R4 探测） |
| `src/pilot/application/lifecycle.py` | 修改 | 新增 `commit_round_expiry`（决定路径懒过期短事务提交） |
| `src/pilot/application/quoting.py` | 修改 | `GET /v1/quotes/{id}` 回补 `review_progress`（按状态填充，§2.2.7） |

**红线遵守**：未创建/修改 `src/pilot/web/**`、`tests/**`、`migrations/**`、`pyproject.toml`、`uv.lock`、`docs/**`、`planning/**`、`scripts/**`、`compose.yaml`。所有文件 UTF-8 无 BOM + LF。

---

## 2. 供 T13-FE / QA-T13 直接复用的函数签名与数据结构

### 2.1 应用用例（`src/pilot/application/reviews.py`）——`/v1` 与 `/web` 共用

```python
class ReviewSubmit(BaseModel):           # POST /v1/quotes/{quote_id}/reviews 请求体（extra="forbid"）
    revision: StrictInt                  # ≥1，必须等于最新 revision
    content_hash: str                    # ^[0-9a-f]{64}$，必须等于最新行 content_hash

class DecisionInput(BaseModel):          # POST /v1/review-tasks/{task_id}/decisions 请求体（extra="forbid"）
    round_no: StrictInt                  # ≥1，必须等于 round.round_no
    content_hash: str                    # ^[0-9a-f]{64}$，必须等于 round.content_hash
    decision: str                        # "approve" | "reject"
    reason: str | None                   # reject 必填 trim 后 1–100 字；approve 必须省略/null/空白

@dataclass(frozen=True)
class ReviewResult:
    status_code: int                     # 201（submit 重放/新建）或 200（decision）
    body: dict[str, Any]

def assign_reviewers(conn, tenant_id, required_roles: Sequence[str], *,
                     submitter_id: str, owner_id: str) -> list[tuple[str, str]]
    # R5 指派；任一违反抛 Problem(422, "no_eligible_approver", field_errors=[])，不落任何行

def submit_review(conn, actor: Member, quote_id: str, *, payload, idempotency_key: str,
                  if_match: str | None, trace_id: str,
                  review_deadline_hours: int) -> ReviewResult
    # 权限：受派审批人 403 forbidden（引导走决定端点）；非 sales 非受派/跨租户 404；
    #       停用成员 403（member() 实时）；If-Match 缺失/畸形 422 ["if-match"]，不符 412 version_mismatch
    # 幂等：operation="quote.submit_review"，route="/v1/quotes/{quote_id}/reviews"，resource_id=quote_id
    #       reserve 先于守卫（E07 模式），同键同参重放返回缓存 201（即使 row_version 已变）

def list_review_tasks(conn, actor: Member, *, status: str, limit: int, offset: int,
                      trace_id: str) -> dict            # {"items": [...], "limit": ..., "offset": ...}

def read_review_task(conn, actor: Member, task_id: str, *, trace_id: str) -> dict

def record_decision(conn, actor: Member, task_id: str, *, payload, idempotency_key: str,
                    trace_id: str) -> ReviewResult      # 成功 200；幂等 operation="review.decide"
```

**Member**（`application/context.py`）：`Member(tenant_id: str, user_id: str, role: str)`。

### 2.2 领域规则（`src/pilot/domain/review_rules.py`，纯 Python，QA 可离线单测）

```python
REVIEWER_ROLES = ("technical", "finance")

class ApproverProblem(Exception):        # .code ∈ 下表错误码
class ApproverCandidate(NamedTuple式):    # user_id: str, role: str

def reviewer_role_allowed(role) -> bool
def assign_approvers(candidates, required_roles, *, submitter_id, owner_id)
    -> list[tuple[str, str]]             # 违反 R5 → ApproverProblem("no_eligible_approver")
def round_no_error(expected, actual) -> str | None    # 不符 → "version_mismatch"
def content_hash_error(expected, actual) -> str | None  # 不符 → "content_hash_mismatch"
def decision_reason_error(verdict, reason) -> bool     # True = 422 invalid_request ["reason"]
def closed_decision_code(round_status, quote_status) -> str
    # CANCELLED→"version_superseded"；APPROVED/REJECTED→"round_closed"；
    # EXPIRED→"round_expired"；quote EXPIRED→"quote_expired"；其余→"state_conflict"

@dataclass DecisionInputs:  task_status, round_status, quote_status, round_no_matches,
                            content_hash_matches, self_approval, task_decided,
                            verdict, reason
@dataclass DecisionOutcome: task_status: str, round_status: str|None, quote_status: str|None
                            # None = 轮次/报价保持 PENDING/IN_REVIEW（非终局 approve）
def decide(inputs) -> DecisionOutcome    # 顺序：reason→decided task→round_no→hash→closed→自审
def round_resolves_approved(required_roles, approved_roles, pending_task_roles) -> bool
```

阈值/策略唯一事实源仍为 `domain/approval.py`（`FINANCE_THRESHOLD=0.05`、`BLOCK_THRESHOLD=0.10`、`required_roles()`、`submission_block_code()`），T13 未复制任何常量。

### 2.3 新增/修改的共享 helper

```python
# application/expiry.py
def detect_round_expiry(conn, quote_row, round_row | None, *, db_now) -> str | None
    # "deadline" | "quote_validity" | None（deadline 优先，R4）

# application/lifecycle.py
def commit_round_expiry(conn, actor: Member, quote_id, *, trace_id) -> None
    # 决定路径 409 前先在同连接短事务提交 EXPIRED（回滚调用方事务与幂等占位后）

# application/quoting.py
def get_quote(conn, actor, quote_id, revision=None, *, trace_id) -> QuoteResult
    # 200 响应体新增 "review_progress"（仅 sales owner 视角；受派审批人 403，其他 404 不变）
```

### 2.4 响应数据结构（与冻结契约逐字段对齐）

**`POST /v1/quotes/{quote_id}/reviews` → 201**（ETag: `"<quote_row_version>"`）：
```json
{"round_id":"RR-…","round_no":1,"quote_id":"Q-…","quote_rev":1,"status":"PENDING",
 "content_hash":"<64hex>","approval_policy_version":"P2-AP-1",
 "required_roles":["technical","finance"],"deadline_at":"…Z","resolved_at":null,
 "tasks":[{"task_id":"RT-…","required_role":"technical","assignee_id":"tech_1",
           "status":"PENDING","deadline_at":"…Z"}],
 "quote_row_version":2}
```

**`GET /v1/review-tasks` → 200** `{items, limit, offset}`，`items[]` = ReviewTaskSummary：
`id, tenant_id, opportunity_id, assignee_id, status, round_id, round_no, quote_id, quote_rev, required_role, content_hash, deadline_at, decided_at, created_at, row_version`（不返回任何金额/证据/意见；P1 旧行 P2 字段为 null）。

**`GET /v1/review-tasks/{task_id}` → 200** = Summary + P2 扩展：
`round{id,quote_id,quote_rev,round_no,status,content_hash,approval_policy_version,required_roles,deadline_at,resolved_at}`、
`quote{quote_id,revision,status,currency,content_hash,valid_until,row_version}`、
`snapshot`（技术视角：`role/requirement{revision,site_readers,readers_total,needs_platform,needs_install}/match{capacity_result,dependency_path,unknowns}/proposal{revision,lines,citations}`，**零金额**；财务视角：`role/financial{currency,budget_incl_tax,discount_rate,tax_rate,subtotal_excl_tax,net_total,tax_total,gross_total,over_budget_by,can_submit,required_roles,approval_policy_version,price_version,release_id,requirement_rev,proposal_rev}/lines[{line_no,sku,name,qty,unit_price_excl_tax,line_subtotal_excl_tax,net,tax,gross}]`，**零需求分布/容量/依赖/引用**）、
`resolution{outcome,rejection:{role,reason,decided_at}|null,resolved_at}|null`、
`can_decide: bool`（PENDING 任务+PENDING 轮次+assignee+非提交人+非 owner）。
P1 旧行：`round/quote/snapshot/resolution = null`、`can_decide=false`；P2 行任意状态可读（只读历史）。

**`POST /v1/review-tasks/{task_id}/decisions` → 200**：
```json
{"round_id":"RR-…","round_no":1,"status":"PENDING|APPROVED|REJECTED",
 "quote_id":"Q-…","quote_rev":1,"quote_status":"IN_REVIEW|APPROVED|REJECTED",
 "decision":{"task_id":"RT-…","verdict":"APPROVE","decided_at":"…Z"},
 "tasks":[{"task_id":"RT-…","required_role":"technical","status":"APPROVED"}],
 "resolved_at":null}
```

**`GET /v1/quotes/{quote_id}`（sales owner）`review_progress`**：
- `DRAFT/EXPIRED/SUPERSEDED/APPROVED` → `null`；
- `IN_REVIEW` → `current_round{round_id,round_no,status,required_roles,deadline_at,resolved_at:null,tasks[{task_id,required_role,assignee_id,status,decided_at}],rejection:null}, history:[]`（tasks 按 technical→finance 契约顺序）；
- `REJECTED` → `current_round{…,rejection:{role,reason,decided_at}}, history:[]`（唯一对销售可见的审批文本；**永不返回通过意见/内部备注**）。

### 2.5 错误码映射（`_for_domain` / 路由层）

| 场景 | HTTP / code | field_errors |
|---|---|---|
| 非受派/跨租户/其他角色读列表/详情/决定；销售送审非 owner | 404 `not_found` | `[]` |
| 受派审批人调用送审；决定时成员改岗角色不匹配 | 403 `forbidden` | `[]` |
| actor == round.submitted_by 或 == owner | 403 `self_approval_forbidden` | `[]` |
| 未认证 / 停用成员 | 401 `unauthorized` / 403 `forbidden`（member() 实时） | `[]` |
| Idempotency-Key 缺失/畸形；If-Match 缺失/畸形 | 422 `invalid_request` | `["idempotency-key"]` / `["if-match"]` |
| If-Match/revision 不符最新行 | 412 `version_mismatch` | `[]` |
| content_hash 不符 | 412 `content_hash_mismatch` | `[]` |
| 状态非 DRAFT：REJECTED/EXPIRED/SUPERSEDED/IN_REVIEW | 409 `quote_rejected`/`quote_expired`/`version_superseded`/`state_conflict` | `[]` |
| 价表过期 / 超预算 / 报价过期（守卫内） | 409 `price_expired` / `quote_blocked` / `quote_expired` | `[]` |
| R5 任一不满足 | 422 `no_eligible_approver`（文案：需管理员配置审批成员…） | `[]` |
| 驳回理由缺失/空白/超长；approve 带非空 reason | 422 `invalid_request` | `["reason"]` |
| 决定 round_no 不符 / content_hash 不符 | 412 `version_mismatch` / `content_hash_mismatch` | `[]` |
| 懒过期后决定 | 409 `round_expired`（deadline 优先）/ `quote_expired`（仅报价有效期） | `[]` |
| 任务已有决定（不同键）/ 轮次 APPROVED/REJECTED 后 / CANCELLED 后 | 409 `already_decided` / `round_closed` / `version_superseded` | `[]` |
| P1 旧行决定（round_id IS NULL） | 409 `state_conflict` | `[]` |
| 同键异参 / 审计失败 | 409 `idempotency_conflict` / 503 `service_unavailable`(retryable=true) | `[]` |

幂等键矩阵（契约 §6.1 精确值）：送审 `operation="quote.submit_review"`、`resource_id=quote_id`；决定 `operation="review.decide"`、`resource_id=task_id`。错误响应不写幂等缓存（重放同一 key 可修正后重试）。

---

## 3. 契约关键口径核对记录

1. **`GET /v1/review-tasks` 非审批角色返回**：按 §2.2.9/§4.1 原文 —— 仅 `role ∈ (technical, finance)`；sales/product_manager/knowledge_admin 一律 **404**（沿用 P1 隐藏策略），停用成员 403，未认证 401。已实现并在冒烟验证。
2. **`GET /v1/review-tasks/{task_id}` 终态口径**：§2.2.11/§4.2 明确 —— P1 旧行（`round_id IS NULL`）仅 PENDING 可读、关闭 404（P1 测试 `test_review_approvers_are_scoped_to_their_own_task` 零回归）；**P2 行（`round_id IS NOT NULL`）受派人任意状态可读 200**（只读历史），决定仍被状态机拒绝（409）。实现为**同一路由**：因 FastAPI 首个匹配路由生效，`api/opportunities.py` 中旧的 P1-only 处理器（response_model 会剥离 P2 字段导致 P2 行 500）被移除，统一由 `api/reviews.py::review_task_detail` 服务两种形态；P1 行返回 5 字段 + P2 扩展全 null（契约 §4.2 “P1 旧行…新字段 null”）。
3. **`GET /v1/quotes/{id}` 新增/保持字段**：`review_progress` 为唯一新增键（**按状态填充**：仅 `IN_REVIEW`/`REJECTED` 非空，其余状态保持 `null` —— 与 T12 既有的 `review_progress: null` 断言 100% 兼容，DRAFT 报价即使残留历史轮次行也返回 null）。其余所有字段、ETag、错误码与 T10–T12 既有测试零差异（270 个 postgres 测试全绿）。
4. **受派审批人送审**：§2.3 矩阵为 403（受派走审批端点）；未受派 technical/finance 404（隐藏存在性）。实现在守卫之前（与 `get_quote`/`revise_quote` 同模式）。
5. **自审 403 优先级**：AC6 “即使任务被错误派给提交人也拒绝” —— `self_approval_forbidden` 403 在角色门禁与状态映射之前判定。
6. **决定路径懒过期（R4/§5.3）**：deadline 优先于 valid_until；409 前在同连接短事务**提交** EXPIRED + `review.round_expired` + `quote.expired` 审计（复用 T12 `_expire_in_fresh_transaction` 模式，无第二连接、无自死锁、幂等占位随回滚丢弃）。
7. **驳回/通过联动**：reject → task REJECTED、round REJECTED(resolved_at、row_version+1)、同轮其余 PENDING 任务 CANCELLED（已 APPROVED 保留）、quote REJECTED、审计 `review.decided`+`review.round_resolved`+`quote.rejected`（**details 不含 reason**，QA 可断言 `jsonb_object_keys(details)` 无 reason 键）；approve 最后一人 → round APPROVED、quote APPROVED、审计 `quote.approved`；未全员通过仅写 `review.decided`。
8. **幂等 reserve 时序**：送审按 E07 模式 reserve 在守卫之前 —— 同键重放返回缓存 201（送审已把 row_version 推到 2，重放 If-Match "2" 也返回原 201）；错误不缓存。决定同样 reserve 先行，重放即使轮次已终结仍返回原 200。
9. **T12 R2 备注 N1（顺手检查）**：`lifecycle.validate_quote_for_submission` 无需任何修改即完全安全（复用验证：T12 全部 26 个 revision/submission-guard 测试零回归），未做任何重构。

---

## 4. 10 条必测命令结果（最终提交 `c27776c` 上执行）

| # | 命令 | 结果 |
|---|---|---|
| 1 | `python -I -B -X utf8 scripts/check_project.py` | ✅ exit 0 —— “校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项” |
| 2 | `uv lock --check` | ✅ exit 0 —— “Resolved 42 packages”（锁文件未改动） |
| 3 | `uv sync --frozen --group dev` | ✅ exit 0 —— “Checked 41 packages” |
| 4 | `uv run --frozen ruff check src tests migrations scripts/…` | ✅ exit 0 —— “All checks passed!” |
| 5 | `uv run --frozen ruff format --check …` | ✅ exit 0 —— “69 files already formatted” |
| 6 | `uv run --frozen mypy …` | ✅ exit 0 —— “Success: no issues found in 69 source files”（strict） |
| 7 | `uv run --frozen pytest -q -m "not postgres"` | ✅ exit 0 —— 183 passed |
| 8 | `$env:PILOT_TEST_POSTGRES='1'; pytest -q`（进程内加载 `F:\study\opportunity-pilot\.env` 的 PILOT_*，未复制 .env、未打印凭据） | ✅ exit 0 —— **270 passed**（含 P1 全量回归、T10–T12 全量、既有 87 个 postgres 标记用例） |
| 9 | `uv run --frozen alembic check` | ✅ exit 0 —— “No new upgrade operations detected.”（零迁移） |
| 10 | `uv run --frozen python -X utf8 scripts/verify_postgres.py` | ✅ exit 0 —— 87 postgres 用例通过 + “隔离验证完成，临时数据库已清理。” |

领域纯度：`tests/unit/test_p2_pricing.py::test_domain_package_is_pure_python_without_framework_imports` 通过（`domain/review_rules.py` 仅依赖 `collections.abc/dataclasses/enum` + `pilot.domain.states`）。

## 5. 隔离冒烟（不落盘，`CREATE DATABASE pilot_t13_smoke_<hex>` → alembic → p1+p2 seed → DROP）

单条 E2E（`uv run --frozen pytest -q smoke/t13_smoke.py`，未提交到仓库 —— 测试归 QA-T13，脚本保留在 worktree `smoke/` 目录供 QA 参考）实测覆盖，**全部通过**：

- **C01 双审（8%）**：sales_1 送审 → `review_rounds` 1 行 + `review_tasks` 2 行（tech_1/fin_1）→ tech_1 视角零金额泄露（响应文本断言无 `800.00`/`353464`/`budget_incl_tax`/`discount`）并 APPROVE → 仍 `IN_REVIEW` → fin_1 APPROVE → quote `APPROVED`、round `APPROVED`、审计 1/2/1/1（submitted/decided/round_resolved/quote.approved）→ 两审批人 `GET /v1/opportunities/{id}` 立即 404；P2 任务详情只读 200 + `can_decide=false`，重复决定 409 `already_decided`。
- **C04 驳回**：tech APPROVE → fin 空理由 422 `["reason"]`（超长同样 422；approve 带理由同样 422）→ fin 带理由「需调整折扣」REJECT → round/quote `REJECTED`、tech 的 APPROVED 保留、旧版重送审 409 `quote_rejected`（新鲜 If-Match）/412（过期 If-Match）、销售 `review_progress.rejection={role:"finance",reason:"需调整折扣",decided_at}`、审计 details 不含 reason。
- **C02 超预算（5%）**：`can_submit=false`、`required_roles=["technical"]` → 送审 409 `quote_blocked`、rounds/tasks 0 行。
- **R5 阻断**：双 technical 成员 → 422 `no_eligible_approver`（rounds/tasks/quote 状态/审计/幂等占位全零）；tech_1 停用后仅提交人可任 technical → 422（R5 自审指派阻断）。
- **自审拒绝**：任务错误派给 sales_1（提交人）→ 403 `self_approval_forbidden`、decisions 0 行。
- **绑定**：旧摘要 412 `content_hash_mismatch`、错误 round_no 412 `version_mismatch`、If-Match 缺失 422 `["if-match"]`/不符 412、送审 revision 不符 412。
- **48h 懒过期**：deadline 过期后决定 409 `round_expired` 且 **EXPIRED 持久化**（round/tasks/quote 全 EXPIRED + `review.round_expired`/`quote.expired` 审计各 1 次）；重复读取/列表零新审计（幂等）。
- **审计 503**：mock `record_audit` 抛 SQLAlchemyError → 决定 503，decisions/任务状态/幂等记录全回滚；同 key 重试成功。
- **权限**：sales/跨租户列表 404（member 语义 403）、未认证 401、停用 sales_2 403、受派技术 `GET /quotes/{id}` 403、非受派 404、重放幂等缓存 201/200 响应体逐字节一致、`delivery_packages` 0 行（T13 不产交付）。
- **本机开发库洁净**：仅 `t_demo`/`t_other`，`review_rounds/review_tasks/review_decisions/quotes/audit_events/idempotency_records` 全 0 行，无 `pilot_t13_*` 临时库残留（`pilot` 库内直接核验）。

## 6. 遗留与交接提示

- T13-FE（W08–W10）直接复用 `application/reviews.py` 四个用例（签名见 §2.1）；详情页 `task` 对象即 §2.4 第三块结构；决定表单隐藏字段取 `round.round_no` 与 `round.content_hash`（或 summary 顶层 `round_no`/`content_hash`）。
- QA-T13 命名用例 `test_previous_revision_cannot_approve_current` 尚未存在（测试归 QA 切片）；AC8 语义已实现并被冒烟覆盖（REJECTED/SUPERSEDED 旧版不可送审/不可决定、旧轮次决定按 §2.2.12 步骤 4 映射 409）。
- AC9 并发竞态（同轮互补并发 approve、同任务不同 key 并发、相反决定并发、决定 vs 修订）由 §5.3 锁序（quote→round→task→decision 唯一约束）与幂等 reserve 结构保证，QA 侧需补并发集成用例。
- 工作区遗留的 CRLF 噪音（docs/planning/scripts 下 17 个文件）与本切片无关，未纳入提交。

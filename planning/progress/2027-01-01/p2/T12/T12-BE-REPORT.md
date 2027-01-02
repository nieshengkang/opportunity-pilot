# T12-BE 执行报告（P2 / Wave 03 · 报价修订、预算阻断守卫、同步懒过期、快照摘要复用、三视角逐行比较）

## 1. 交付状态

- **分支**：`feat/p2-t12-be`（基于 `origin/feat/w1-p0-p1` = `155a6a075c126b8793a3d207d9045abd81ce7f3b`）
- **提交**：`c311176ed0d4f45d6b93cd8263362d7c3139ef25`
- **推送**：已 `git push -u origin feat/p2-t12-be`（未提 PR，按任务要求待 `QA-T12` 补齐测试与证据后统一提 T12 PR）
- **提交文件（9 个，100% 在 T12-BE 白名单内；无 `web/`、无 `migrations/`、无 `tests/`、无 `pyproject.toml`/`uv.lock`、无 `docs/`/`planning/`/`scripts/`）**：
  - `src/pilot/domain/pricing.py`（M3：`format_money`/`format_rate` 先舍入再判零）
  - `src/pilot/domain/approval.py`（`submission_block_code`）
  - `src/pilot/domain/states.py`（可修订/可过期状态集合、`approval_invalidated_status`、`quote_revision_error`、`quote_submission_error`）
  - `src/pilot/domain/comparison.py`（新增：比较与三视角裁剪纯函数）
  - `src/pilot/application/errors.py`（`quote_expired`/`quote_blocked`/`version_superseded`/`quote_rejected`/`round_expired`/`content_hash_mismatch`/`for_code`）
  - `src/pilot/application/expiry.py`（新增：§5.4 同步懒过期）
  - `src/pilot/application/lifecycle.py`（新增：共享送审前阻断与不可提交状态守卫）
  - `src/pilot/application/quoting.py`（E07 修订、比较、懒过期接入、共享快照/定价/摘要计算）
  - `src/pilot/api/quotes.py`（`POST /v1/quotes/{quote_id}/revisions`、`GET /v1/quotes/{quote_id}/compare`、`GET /v1/quotes/{quote_id}` 传 trace_id）
- **未改动**：`src/pilot/adapters/tables.py`、`migrations/**`、`src/pilot/web/**`、`tests/**`、`pyproject.toml`、`uv.lock`、`docs/**`、`planning/**`、`scripts/**`。

## 2. 实现要点（对照 T12 AC1–AC11 与契约）

### AC1 修订版本与前提
- `POST /v1/quotes/{quote_id}/revisions`：仅 `sales owner`；`Idempotency-Key` 必填；`If-Match` 强 ETag（缺失/弱 ETag/`*`/畸形 → 422 `invalid_request` `field_errors:["if-match"]`；不匹配 → 412 `version_mismatch`）；body `base_rev` 必须等于最新 `rev`（否则 412 `version_mismatch`）。
- 成功 201：`{"quote": QuoteDetail, "comparison": Comparison, "approval_invalidated": bool}`，响应头 `ETag: "1"`；新行同 `quote_id`，`rev=base_rev+1`、`base_rev=base_rev`、`status='DRAFT'`、`row_version=1`、`submitted_by/at=NULL`、`change_reason=reason.trim()`；重算金额、`blockers`、`required_roles`、`valid_until`（DB `now()+PILOT_QUOTE_VALID_DAYS`）、`content_hash`、`quote_lines`。
- 事务锁顺序：非锁定定位商机/归属 → `opportunities ... FOR UPDATE` → `quotes WHERE tenant_id AND id ORDER BY rev DESC LIMIT 1 FOR UPDATE` → 幂等占位/重放 → `If-Match`/`base_rev` → 懒过期 → 状态/变更集/引用/价表校验 → 写入 → 审计 → 幂等结果。

### AC2 旧版状态与 C06 前置不变量
- 源 `DRAFT`/`IN_REVIEW`/`APPROVED` → `SUPERSEDED`，`superseded_by_rev=新 rev`，`row_version+1`，`updated_at=db now()`。
- 源 `IN_REVIEW`：活动 `PENDING` 轮次 → `CANCELLED`（`resolved_at=db now()`、`row_version+1`），该轮 `PENDING` 任务 → `CANCELLED`（`row_version+1`），已 `APPROVED` 任务保留；写审计 `review.round_cancelled`（details：`quote_id, quote_rev, round_no, cause="superseded", cancelled_at`）。
- 源 `REJECTED`/`EXPIRED`：保留原终态，仅写 `superseded_by_rev`、`row_version+1`、`updated_at`，`approval_invalidated=False`。
- 源 `DELIVERED`/`CANCELLED` → 409 `state_conflict`；最新行自身 `SUPERSEDED` → 409 `version_superseded`；旧 `base_rev` 先命中 412 `version_mismatch`。
- `approval_invalidated = source_status in {IN_REVIEW, APPROVED}`；旧决定/旧行金额/行项/摘要永不改；旧版可 `GET ?revision=` 只读。

### AC3 可变更集与 R2/R3 校验
- `changes` 模型 `extra="forbid"`，仅 `discount_requested`、`requirement_rev`、`proposal_rev`、`match_id`；未知/额外键 422 `invalid_request`；显式 `null` 也 422（字段名精确到 leaf）。
- `reason` 必填、trim 后 1–200 字符（`StringConstraints(strip_whitespace=True, min_length=1, max_length=200)`），落库 trim 后文本。
- `discount_requested > 0.10` → 422 `discount_out_of_range`（`field_errors:["discount_requested"]`），不落库、不生成新版本、不留幂等占位。
- `requirement_rev`/`proposal_rev`/`match_id` 若提供：需求必须最新 `CONFIRMED`（否则 409 `requirement_not_confirmed`/412 `version_mismatch`），方案/匹配必须最新且彼此自洽（否则 412 `version_mismatch`/404 `not_found`）；`changes={}` 继承 base 全部引用并重算（各行为 `unchanged`）。
- 价表 `PL-01` 校验先于任何源状态 UPDATE；价表窗口外 → 409 `price_expired`，事务回滚、源版本完全不变（含 `row_version`/状态/无新行/无审计/无幂等记录）。

### AC4 预算阻断 C02
- 5% 修订：`gross_total="364990.00"`、`over_budget_by="4990.00"`、`can_submit=false`、`blockers=[{"code":"over_budget","message":"超出预算 4990.00 元，禁止送审。","over_budget_by":"4990.00"}]`、`required_roles=["technical"]`、`content_hash=376f8a3e...`。
- 共享守卫 `assert_quote_submittable`/`validate_quote_for_submission` 抛出 `Problem(409, "quote_blocked")`，不创建任何 `review_rounds`/`review_tasks` 行。

### AC5 快照摘要
- 唯一复用 `pilot.domain.content_hash.build_quote_hash_payload` + `quote_content_hash`；修订 10% 向量 `de89fa899faa4ec2cd61c34ce19091d3ca74143efc84e464e1e5f6aed37fb186`，5% 向量 `376f8a3e750c480beb54d3de268b0cc89b23543455e21322422787f77f90a163`；客户端不能提交 `content_hash`（`changes` 额外键 422）；数据库与 API 同值；旧版摘要/行项/金额不变。

### AC6 逐行比较 E07
- `GET /v1/quotes/{quote_id}/compare`：默认 `from_rev=max-1, to_rev=max`；仅 1 个版本 → 409 `state_conflict`；仅传其一 → 422 `invalid_request`（缺的字段名）；`from_rev >= to_rev` / `<=0` → 422 `invalid_request`；版本不存在 → 404。
- 返回契约 §3.4 结构：`quote_id, opportunity_id, from_revision, to_revision, old_status, new_status, approval_invalidated, currency, discount_rate{from,to,delta}, required_roles{from,to}, totals{budget_incl_tax, subtotal_excl_tax/net_total/tax_total/gross_total/over_budget_by {from,to,delta}, can_submit{from,to}}, lines[qty/5 金额字段 {from,to,delta} + change], added_lines, removed_lines, requirement_rev{from,to}, proposal_rev{from,to}, evidence_changed`。
- 全程 `Decimal` + `ROUND_HALF_UP`，`delta` 固定小数位（`"0.00"` 不省略；`qty.delta` 为整数）；M3 修复保证极小负差不出 `"-0.00"`。
- `lines` 以 `to` 行序为主并含并集；`added` 的 `from`/`delta` 为 `null`，`removed` 的 `to`/`delta` 为 `null`；`unchanged` 比较 qty + 5 个金额字段；`added_lines`/`removed_lines` 为扁平快照行；`evidence_changed` 比较引用证据键集合与 `release_id`。
- `POST revisions` 的 `old_status` = 修订前有效源状态（`DRAFT`/`IN_REVIEW`/`APPROVED`/`REJECTED`/`EXPIRED`）；`GET compare` 的 `old_status` = `from_rev` 当前落库状态（`SUPERSEDED`/`REJECTED`/…）、`new_status` = `to_rev` 当前落库状态；`GET compare` 的 `approval_invalidated` = `from_rev` 存在 `review_rounds.status IN ('CANCELLED','APPROVED')`。

### AC7 比较视角裁剪
- 权限：`sales owner` 全量；受派 `finance`（该 `quote_id` 任一版本/任一状态存在 `review_tasks` 记录，含历史）财务视角；受派 `technical` 技术视角；未受派审批人/同租户非 owner 销售/跨租户/product_manager/knowledge_admin → 404；停用成员 → 403；未认证 → 401（全局身份层）。
- 财务视角：保留 `totals`/`discount_rate`/金额/数量/版本与 `evidence_changed`（Comparison 结构内无技术专属的容量/需求/引用块；不输出 `technical_changes` 键）。
- 技术视角：`discount_rate=null`；`totals.budget_incl_tax=null` 且 `subtotal_excl_tax/net_total/tax_total/gross_total/over_budget_by=null`；`lines[]` 的 `unit_price_excl_tax/line_subtotal_excl_tax/net/tax/gross=null`；`added_lines[]`/`removed_lines[]` 的 5 个金额字段 `null`；保留 `line_no/sku/name/change/qty`、`requirement_rev/proposal_rev/evidence_changed`、`approval_invalidated`、`old_status/new_status/from_revision/to_revision/currency/required_roles/totals.can_submit`。响应模型允许上述字段为 null。

### AC8 不可提交状态与不可变
- 共享守卫状态映射：非最新/`SUPERSEDED` → 409 `version_superseded`；`REJECTED` → 409 `quote_rejected`；`EXPIRED` → 409 `quote_expired`；`CANCELLED`/`DELIVERED`/`IN_REVIEW`/`APPROVED` → 409 `state_conflict`。已提交/已批准快照只新建版本不改旧快照。

### AC9 C06 口径（仅 P2 范围）
- 10% 修订后 V2：`revision=2`、`status='DRAFT'`、`gross_total="345780.00"`、`can_submit=true`、`required_roles=["technical","finance"]`；V2 未提交前 `review_rounds` 该 rev 0 行；V1 旧任务仅 PENDING 被 `CANCELLED`、旧决定保留；不宣称 C06 完整验收通过。

### AC10 权限/租户/审计/幂等/并发
- 权限矩阵按契约 §2.3；停用成员 403；跨租户/非 owner/非受派 404。
- 审计与业务写同事务：`quote.revised`（details 精确 7 键：`opportunity_id, base_revision, revision, content_hash, discount_rate, gross_total, approval_invalidated`）；`review.round_cancelled`；`quote.expired`（`revision, cause, expired_at`）；`review.round_expired`（`quote_id, quote_rev, round_no, cause, expired_at`）；审计写入失败 → 全事务回滚 → 503 `service_unavailable`。
- 幂等：`operation="quote.revise"`、`route="/v1/quotes/{quote_id}/revisions"`、`resource_id=quote_id`；同键同参重放返回原 201 与原响应体/ETag（不再修订、不新增审计，即使后续已过期/被替代）；同键异参 409 `idempotency_conflict`；业务错误回滚占位，同键修正后可成功。
- 并发：先锁商机再锁最新报价行；并发同 `If-Match`/`base_rev` 不同键仅一个 201，另一个 412 `version_mismatch`；旧行仅 `SUPERSEDED` 一次。

### AC11 迁移与回归
- 未新增/修改迁移；`alembic check` 无差异；既有 P1/T10/T11 测试全绿；无界面/锁文件改动。

### 同步懒过期（契约 §5.4）
- 接入：`get_quote`、`compare_quotes`、`revise_quote`（同事务持久化，随后正常返回/继续修订）；共享守卫 `assert_quote_submittable`/`validate_quote_for_submission`（在独立事务/独立连接持久化过期状态与审计后再抛 409 `quote_expired`，避免被调用方外层回滚）。
- 规则：使用 PostgreSQL `now()`；`DRAFT`/`APPROVED`/`DELIVERED` 到期 → `EXPIRED` + `quote.expired(cause="quote_validity")`；`IN_REVIEW` 且 PENDING 轮次 `deadline_at <= now()`（优先）→ 轮次/任务 `EXPIRED` + `review.round_expired(cause="deadline")` + `quote.expired(cause="round_timeout")`；`IN_REVIEW` 报价到期 → 轮次/任务 `EXPIRED` + `review.round_expired(cause="quote_validity")` + `quote.expired(cause="quote_validity")`；已 `EXPIRED`/终态再次读取不重复写审计（幂等）；`row_version` 每次 UPDATE +1。

### M3 修复
- `format_money` / `format_rate` 改为先 `quantize(ROUND_HALF_UP)` 再判零：`format_money(Decimal("-0.001")) == "0.00"`，`format_rate(Decimal("-0.0000004")) == "0.000000"`，绝不输出 `"-0.00"` / `"-0.000000"`；正负非零值保持原格式。

## 3. 供 QA-T12 与 T13-BE 复用的函数签名清单

### 3.1 领域层（纯 Python，仅标准库 + `Decimal`，零框架/ORM 导入）
```python
# pilot.domain.pricing
def format_money(value: Decimal | str) -> str
def format_rate(value: Decimal | str) -> str

# pilot.domain.approval
def submission_block_code(can_submit: bool, blockers: Sequence[Mapping[str, object]]) -> str | None
#   返回 None 或 "quote_blocked"；can_submit=False 或 blockers 非空即阻断

# pilot.domain.states
REVISABLE_ACTIVE_STATUSES: frozenset[str]      # {"DRAFT","IN_REVIEW","APPROVED"}
REVISABLE_TERMINAL_STATUSES: frozenset[str]    # {"REJECTED","EXPIRED"}
EXPIRABLE_QUOTE_STATUSES: frozenset[str]       # {"DRAFT","IN_REVIEW","APPROVED","DELIVERED"}
def approval_invalidated_status(status: str) -> bool
def quote_revision_error(status: str) -> str | None          # None/"version_superseded"/"state_conflict"
def quote_submission_error(status: str, *, is_latest: bool) -> str | None
#   None/"version_superseded"/"quote_rejected"/"quote_expired"/"state_conflict"

# pilot.domain.comparison
def build_comparison(
    *, quote_id: str, opportunity_id: str,
    from_row: Mapping[str, Any], to_row: Mapping[str, Any],
    from_lines: Sequence[Mapping[str, Any]], to_lines: Sequence[Mapping[str, Any]],
    from_citations: Sequence[Mapping[str, Any]], to_citations: Sequence[Mapping[str, Any]],
    old_status: str, new_status: str, approval_invalidated: bool,
) -> dict[str, Any]
def crop_comparison(comparison: Mapping[str, Any], role: str) -> dict[str, Any]
#   role in {"sales","finance","technical"}；technical 将折扣/合计金额/行金额字段置 None
```

### 3.2 应用层错误工厂
```python
# pilot.application.errors
def quote_expired() -> Problem        # 409 quote_expired
def quote_blocked() -> Problem        # 409 quote_blocked
def version_superseded() -> Problem   # 409 version_superseded
def quote_rejected() -> Problem       # 409 quote_rejected
def round_expired() -> Problem        # 409 round_expired
def content_hash_mismatch() -> Problem # 412 content_hash_mismatch
def for_code(code: str) -> Problem    # 领域错误码 -> Problem（未知回落 state_conflict）
```

### 3.3 共享送审守卫（T13 `POST /v1/quotes/{quote_id}/reviews` 直接复用）
路径：`pilot.application.lifecycle`（并已从 `pilot.application.quoting` 重导出同名符号）
```python
def assert_quote_submittable(
    conn: Connection, actor: Member, quote_id: str, *,
    trace_id: str = "",
    revision: int | None = None,              # 旧版本语义：!= 最新 rev -> 409 version_superseded（T12 AC2）
    expected_revision: int | None = None,     # 请求前提语义：!= 最新 rev -> 412 version_mismatch（T13 body revision）
    expected_content_hash: str | None = None, # != 最新行 content_hash -> 412 content_hash_mismatch
    expected_row_version: int | None = None,  # != 最新行 row_version -> 412 version_mismatch（T13 If-Match）
) -> dict[str, Any]                            # 成功返回已 FOR UPDATE 锁定的最新 quotes 行映射

def validate_quote_for_submission(...同上签名...) -> dict[str, Any]   # 同实现别名
```
行为顺序：查最新报价（不存在 404 `not_found`）→ 读 DB `now()` → 检测有效期/轮次到期（需要时用独立连接持久化 `EXPIRED` 与审计后抛 409 `quote_expired`）→ `SELECT ... FOR UPDATE` 锁定最新行 → `expected_row_version`/`expected_revision`/`expected_content_hash`（412）→ `revision` 非最新（409 `version_superseded`）→ 状态映射（非 DRAFT → `version_superseded`/`quote_rejected`/`quote_expired`/`state_conflict`）→ 价表 `PL-01` 窗口（409 `price_expired`）→ 预算阻断（`can_submit=False` 或 `blockers` 非空 → 409 `quote_blocked`）→ 返回锁定行。

**T13 复用注意**：
- 守卫不检查商机 owner/角色（调用方先按 §2.2.9 做 owner/权限/幂等重放/`Idempotency-Key`），不创建轮次/任务，不写 `review.submitted` 审计，不检查审批人配置（T13 按 R5 校验 → 422 `no_eligible_approver`）。
- 守卫成功时最新 quote 行已在调用方事务中 `FOR UPDATE` 锁定，可直接在同事务插入 `review_rounds`/`review_tasks` 并更新 quote。
- 守卫触发懒过期时使用 `conn.engine` 的第二个连接持久化过期状态（应用引擎 `pool_size=2`）；正常（未过期）路径不额外占连接。并发送审遇过期时如需控制连接占用，T13 可改用 `expiry.expire_quote_if_needed` 在自己的事务内处理并自行提交过期后再返回 409。
- 守卫不缓存幂等错误响应（错误不写成功缓存）。

### 3.4 同步懒过期辅助
```python
# pilot.application.expiry
def database_now(conn: Connection) -> datetime
def quote_will_expire(conn: Connection, row: Mapping[Any, Any], db_now: datetime) -> bool
def expire_quote_if_needed(conn: Connection, actor: Member, row: Mapping[Any, Any], *,
                           db_now: datetime, trace_id: str) -> dict[str, Any]
def persist_quote_expiry(engine: Engine, actor: Member, quote_id: str, *, trace_id: str) -> bool
```

### 3.5 报价用例
```python
# pilot.application.quoting
class QuoteCreate(BaseModel)        # proposal_rev, match_id, discount_requested
class RevisionChanges(BaseModel)    # discount_requested/requirement_rev/proposal_rev/match_id, extra="forbid"
class QuoteRevision(BaseModel)      # base_rev, changes, reason
@dataclass(frozen=True) class QuoteResult: status_code: int; body: dict[str, Any]; etag: str
@dataclass(frozen=True) class CompareResult: status_code: int; body: dict[str, Any]

def create_quote(conn, actor, opportunity_id, *, payload, idempotency_key, trace_id, quote_valid_days) -> QuoteResult
def revise_quote(conn, actor, quote_id, *, payload, idempotency_key, if_match: str | None,
                 trace_id: str, quote_valid_days: int) -> QuoteResult
def compare_quotes(conn, actor, quote_id, *, from_rev: int | None = None, to_rev: int | None = None,
                   trace_id: str = "") -> CompareResult
def get_quote(conn, actor, quote_id, revision: int | None = None, *, trace_id: str = "") -> QuoteResult
```

### 3.6 API 路由与响应模型
- `POST /v1/quotes/{quote_id}/revisions`（201）→ `QuoteRevisionOut{quote: QuoteDetailOut, comparison: ComparisonOut, approval_invalidated: bool}`，响应头 `ETag: "<new_row_version>"`（= `"1"`）。
- `GET /v1/quotes/{quote_id}/compare?from_rev=&to_rev=`（200）→ `ComparisonOut`；参数 `Query(ge=1)` 校验失败 → 422 `invalid_request`（`field_errors:["from_rev"]` / `["to_rev"]`）。
- `GET /v1/quotes/{quote_id}?revision=`（200）已接入懒过期并把 `trace_id` 传入服务；`ETag` 为返回行（可能已 `EXPIRED` 且 `row_version+1`）。
- 响应模型：`MoneyDeltaOut`/`QtyDeltaOut`/`BoolPairOut`/`RolesPairOut`/`RevisionPairOut`/`TotalsOut`/`ComparedLineOut`/`FlatLineOut`/`ComparisonOut`/`QuoteRevisionOut`（`from` 键通过 Pydantic alias 输出）。
- 未新增 `POST /v1/quotes/{id}/reviews` 或决定端点（归 T13）。

## 4. 实现决策与口径说明（供 QA 对齐）
1. **技术裁剪形状**：按契约“无权字段一律 `null`”把整个字段值置 `null`（`discount_rate=null`；`totals.budget_incl_tax` 与五个金额键 `=null`；`lines[].unit_price_excl_tax/line_subtotal_excl_tax/net/tax/gross=null`；`added_lines`/`removed_lines` 金额字段 `null`），保留 `qty`（`{from,to,delta}` 整数）、`line_no/sku/name/change`、版本对、`evidence_changed`、`approval_invalidated`、`old_status/new_status/from_revision/to_revision/currency/required_roles` 与 `totals.can_submit`。响应模型字段均为 Optional 以容纳 null。
2. **财务视角**：保留全量 Comparison 字段（契约允许财务看到全部金额/折扣/合计/数量；Comparison 不携带需求原文/容量/引用块，也不输出 `technical_changes` 键）。
3. **增删行/变更判定**：`lines` 先按 `to` 的 `line_no` 升序给出，再追加仅存在于 `from` 的 removed 行（按 `from` 行序）；`changed` 判定比较 qty 与 5 个金额字段（不含 name）；added 行 `from/delta=null`，removed 行 `to/delta=null`；`added_lines`/`removed_lines` 为扁平快照行（含 name）。
4. **`totals.budget_incl_tax`**：返回 `to_revision` 的预算快照字符串（契约示例为标量）。
5. **`GET compare` 的 `approval_invalidated`**：采用契约指定的判定——`from_rev` 存在 `review_rounds.status IN ('CANCELLED','APPROVED')`；与 `POST revisions` 在 `IN_REVIEW`（轮次被取消）/`APPROVED`（轮次已批准）后语义一致。
6. **`changes` 额外键 `field_errors`**：沿用既有 `validation.field_errors_from` 行为（已知字段名如 `discount_rate`/`content_hash` 映射自身，未知键如 `unit_price`/`lines`/`total` 回落 `"request"`）；未修改 T10 既有校验器以免破坏现有回归。
7. **`changes` 显式 `null`**：视为非法（422 `invalid_request` 精确到 `discount_requested`/`requirement_rev`/`proposal_rev`/`match_id`）；省略才表示继承 base。
8. **修订响应 `old_status`**：取懒过期处理后的有效源状态（正常即 `DRAFT`/`IN_REVIEW`/`APPROVED`/`REJECTED`/`EXPIRED`）；若请求同时触发源报价到期，先落 `EXPIRED` 再以 `EXPIRED` 为源重开 `DRAFT`（审计含 `quote.expired` + `quote.revised`）。
9. **修订/比较/读取中的懒过期**：在请求事务内执行；若后续校验失败（如 422 `discount_out_of_range` / 409 `price_expired`）整事务回滚（源版本不变）；成功路径则过期状态、审计与新版本同事务提交。守卫（用于将来 409 返回）用独立事务提交过期状态后再抛 409，保证不被调用方回滚。
10. **`GET compare` 参数**：仅传 `from_rev` → 422 `fields:["to_rev"]`；仅传 `to_rev` → 422 `fields:["from_rev"]`；`from_rev >= to_rev` → 422 `fields:["from_rev","to_rev"]`；单版本省略两者 → 409 `state_conflict`；显式不存在的 rev → 404 `not_found`。

## 5. 必测命令结果（全部退出码 0）

> 说明：PostgreSQL 相关命令先 `set -a; . /f/study/opportunity-pilot/.env; set +a` 进程内加载本地配置（未把凭据写入仓库或输出）。

| 命令 | 结果 |
|---|---|
| `python -I -B -X utf8 scripts/check_project.py` | `校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项` |
| `uv lock --check` | `Resolved 42 packages`（退出 0） |
| `uv sync --frozen --group dev` | `Checked 41 packages in 8ms`（环境已同步） |
| `uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `All checks passed!` |
| `uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `64 files already formatted` |
| `uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `Success: no issues found in 64 source files` |
| `uv run --frozen pytest -q -m "not postgres"` | `148 passed, 61 deselected` |
| `PILOT_TEST_POSTGRES=1 uv run --frozen pytest -q` | `209 passed in 48.91s` |
| `uv run --frozen alembic check` | `No new upgrade operations detected.` |
| `uv run --frozen python -X utf8 scripts/verify_postgres.py` | 临时库迁移 downgrade/upgrade/check + seed + `61 passed, 148 deselected`；`隔离验证完成，临时数据库已清理。` |

## 6. 隔离临时库端到端冒烟结果（`uv run --frozen python -X utf8 -` / 不落盘脚本）

在全新临时数据库（`CREATE DATABASE pilot_t12_smoke_<hex>` → `alembic upgrade head` → 建租户/成员/目录/PL-01 价表 → 跑完 `DROP DATABASE`）验证全部通过（输出 `ALL SMOKE ASSERTIONS PASSED` / `temp db dropped`），覆盖：

- **8% V1 → 10% V2**：`If-Match: "1"`、`base_rev=1`、`reason` 带前后空白；V1 `SUPERSEDED` + `superseded_by_rev=2` + `row_version=2` + 旧 hash `421cf87c...` 不变；V2 `DRAFT` + `row_version=1` + `base_revision=1` + `change_reason` trim 后落库 + hash `de89fa89...`；`comparison.totals.gross_total.delta="-7684.00"`、`net_total.delta="-6800.00"`、`tax_total.delta="-884.00"`、`discount_rate.delta="0.020000"`、逐行 `change="changed"`；响应 `ETag: "1"`；`quote.revised` 审计 exact 7 键；`GET ?revision=1` 只读旧版（`SUPERSEDED`、`ETag: "2"`）。
- **幂等**：同键同参重放返回 201 相同 body/ETag、不新增行/审计；同键异参 409 `idempotency_conflict`；422 折扣越界/409 价表过期均回滚幂等占位；审计故障（patch `pilot.application.audit.record_audit` 抛 `SQLAlchemyError`）→ 503、全部回滚、同键重试成功。
- **`IN_REVIEW` 修订**：旧 `PENDING` 轮次 → `CANCELLED`（`resolved_at` 非空、`row_version=2`）；PENDING 任务 → `CANCELLED`，已 `APPROVED` 任务保留；`approval_invalidated=True`；响应 `old_status="IN_REVIEW"`；审计同时含 `review.round_cancelled`（exact 5 键）与 `quote.revised`；`GET compare` 的 `old_status="SUPERSEDED"` 且 `approval_invalidated=True`。另验证 `APPROVED` 源：重开 `DRAFT`、`approval_invalidated=True`、旧轮次保持 `APPROVED`、`GET compare` 可见 `approval_invalidated=True`。
- **预算阻断 C02 与守卫**：5% 报价 `gross_total=364990.00`、`over_budget_by=4990.00`、`can_submit=false`、`required_roles=["technical"]`、hash `376f8a3e...`、blockers 文案精确；`assert_quote_submittable` 抛 `Problem(409, "quote_blocked")`，`review_rounds`/`review_tasks` 0 行；正常 DRAFT 守卫返回锁定行；旧版本 `revision=1` 守卫抛 409 `version_superseded`；`REJECTED/EXPIRED/CANCELLED/DELIVERED/SUPERSEDED/IN_REVIEW` 映射精确；`expected_row_version`/`expected_content_hash` 412 映射。
- **懒过期**：守卫对过期 `DRAFT`（外层事务回滚场景）在独立事务持久化 `EXPIRED`（`row_version=2`、`quote.expired` cause `quote_validity` 仅 1 条，重复调用不再写审计）；`GET quote` 返回 `EXPIRED` + `ETag: "2"` 且审计幂等；`IN_REVIEW` 轮次 deadline 到期 → 轮次/任务 `EXPIRED`、`review.round_expired(cause="deadline")` + `quote.expired(cause="round_timeout")`；`GET compare` 对过期最新版落 `EXPIRED`（`new_status="EXPIRED"`、审计仅 1 次）；过期 `DRAFT` 修订续期为 `DRAFT`（`old_status="EXPIRED"` + `quote.expired` + `quote.revised`）。
- **修订校验**：缺失/弱 `If-Match` 422 `["if-match"]`；`If-Match`/`base_rev` 不匹配 412；未知键（`unit_price`/`lines`/`discount_rate`）422；`reason` 空/纯空白/201 字符 422 `["reason"]`；`changes` 缺失/显式 null 422；`base_rev=0` 422；10.01% → 422 `discount_out_of_range` 且无版本/无幂等占位；`requirement_rev=99`/`proposal_rev=99` 412；未知 `match_id` 404；权限（受派/未受派/非 owner/跨租户 404、停用 403、缺幂等键 422）；价表过期 409 `price_expired` 且源行金额/状态/`row_version` 无变化、无新版本/无审计/无幂等记录（恢复价表后可修订）。
- **`changes={}`、`REJECTED`、终态**：`changes={}` 生成新版本且 4 行全 `unchanged`、hash 与 V1 一致；`REJECTED` 源保留 `REJECTED` + `superseded_by_rev=2`、`approval_invalidated=False`、`old_status="REJECTED"`；`DELIVERED/CANCELLED` → 409 `state_conflict`，`SUPERSEDED` → 409 `version_superseded`；显式引用 `requirement_rev/proposal_rev/match_id` 修订成功并重算为向量 2。
- **三视角比较**：sales 全量；受派 finance 保留 `totals/discount_rate/lines` 金额；受派 technical 所有金额/折扣字段为 `null`（JSON 全文不含 `353464`/`345780`/`312800`/`306000`/`199603.20`/`195264.00`/`0.080000`/`0.100000`/`68000`/`800.00`），数量/版本/`approval_invalidated` 保留；未受派、非 owner 销售、跨租户、product_manager 404；停用 403；未认证 401；单版本默认 409 `state_conflict`；参数非法 422；不存在 rev 404。
- **并发双修订**：同 `If-Match`/`base_rev` 不同键并发 → 恰好 `[201, 412]`（另一个 `version_mismatch`），仅 1 条 rev2、旧行仅 `SUPERSEDED` 一次、`quote.revised` 审计 1 条。
- **领域纯度/边界**：`build_comparison` 的 added/removed/unchanged 与 `added_lines`/`removed_lines`、技术裁剪、`evidence_changed` 翻转；`format_money(Decimal("-0.001"))=="0.00"`、`format_money(Decimal("-0.005"))=="-0.01"`、`format_rate(Decimal("-0.0000004"))=="0.000000"`；`submission_block_code`/状态映射纯函数断言。

## 7. 遗留与后续交接
- **未写入 `tests/**`**（按白名单归 `QA-T12` 唯一编辑）：本切片没有新增/修改测试；`QA-T12` 需补齐 `test_budget_blocks_submission_before_tasks`、旧版不可提交、新版重置 DRAFT、摘要随字段变化、逐行比较逐分一致、并发修订仅一成功、三视角裁剪等用例（可复用上节函数签名与 HTTP 契约）。
- **未实现 T13 端点**：`POST /v1/quotes/{id}/reviews`、`GET /v1/review-tasks`、`POST /v1/review-tasks/{id}/decisions` 及 `no_eligible_approver` 审批人配置校验仍归 `T13-BE`；请直接复用 `lifecycle.assert_quote_submittable`/`validate_quote_for_submission` 与 `expiry` 辅助。
- **未实现 T14 交付/下载** 与 P3 轮次锁/迟到回调/C06 完整验收；本报告不宣称 C06 完整验收通过。
- **PR 未创建**：按任务要求先推送分支，待 `QA-T12` 补证据后由主控统一提 T12 PR。

## 8. 实接 / 替身 / 待接入
**实接**：E07 修订（`POST /v1/quotes/{quote_id}/revisions`）、E07 三视角比较（`GET /v1/quotes/{quote_id}/compare`）、`GET /v1/quotes/{quote_id}` 懒过期、共享送审守卫、PL-01 CNY 冻结价表与 K1 模板引用、`quote.revised`/`review.round_cancelled`/`quote.expired`/`review.round_expired` 审计、`quote.revise` 幂等、数据库真实行锁/唯一索引/事务回滚；**替身**：K1/PL-01 仍为合成基线常量（与 T10/T11 一致，OD-02 未签认）；**待接入**：`QA-T12` 测试与证据归档、`T13-BE` 送审/待办/决定端点、`T14-BE` 交付包与下载、P3 轮次锁/迟到事件/C06 完整链路。

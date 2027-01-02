# T11-BE 执行报告（Wave 03 / P2 T11 后端切片）

## 1. 基线与交付定位

- 基线：`origin/feat/w1-p0-p1` @ `939b52083736cec89ea0aea6eb9d9f98343e7751`（PR #2，含 `0003_p2_sales_loop`、`--stage p2` Seed、审计白名单 `audit.py`、6 列幂等 `idempotency.py`、E01–E03 与 `/web` W01–W07）。
- 交付分支：`feat/p2-t11-be`（已推送 `origin/feat/p2-t11-be`）。
- 提交：`9ccba506f34ee23230ae9fd6b109af1c491d4ae3` — `feat(T11-BE): add pure domain pricing, K1 catalog/proposals and E04-E06 quote APIs`。
- 未提 PR（按要求待 `QA-T11` 补齐 `tests/**` 与验收证据后统一提 T11 PR）。

## 2. 提交文件清单（14 个，全部在 T11-BE 白名单内）

新增：
- `src/pilot/domain/__init__.py`（纯 Python 领域包声明）
- `src/pilot/domain/states.py`（对象状态枚举与终态/活动态集合，T11–T14 共用）
- `src/pilot/domain/approval.py`（审批阈值、应审岗位、预算阻断策略；阈值只存在于策略模块）
- `src/pilot/domain/pricing.py`（按园区向上取整容量、Decimal ROUND_HALF_UP 逐行定价、汇总/阻断）
- `src/pilot/domain/content_hash.py`（`canonical_json` / `build_quote_hash_payload` / `quote_content_hash` / `sha256_hex`）
- `src/pilot/domain/reference_data.py`（PL-01 目录/价表、K1 引用白名单 D1@2/D2@1、容量示例、版本常量）
- `src/pilot/application/catalog.py`（E04 matches、E05 proposals 用例与共享读取辅助）
- `src/pilot/application/quoting.py`（E06 quotes 创建、`GET /v1/quotes/{quote_id}` 用例）
- `src/pilot/api/catalog.py`（E04/E05 路由与响应模型）
- `src/pilot/api/quotes.py`（E06 创建、报价详情读取路由与响应模型）

修改：
- `src/pilot/application/errors.py`（新增 `requirement_not_confirmed` / `price_expired` / `quote_exists` / `state_conflict`）
- `src/pilot/application/opportunities.py`（新增 `require_sales_owner`；`fetch_one` 追加 `latest_quote_summary`）
- `src/pilot/api/opportunities.py`（`OpportunityDetail` 追加 `latest_quote_summary` 模型字段）
- `src/pilot/api/main.py`（注册 catalog / quotes 路由）

未触碰：`src/pilot/web/**`、`migrations/**`、`pyproject.toml`、`uv.lock`、`tests/**`、`docs/**`、`AGENTS.md`、`.ai/**`、`.github/**`、`WORK_STATE.md`、`planning/**`、`design-system/**`、`fixtures/**`、`scripts/**`、`compose.yaml`、`.env.example`。`alembic check` 无差异（未改 `tables.py`）。

## 3. 必测命令结果（提交前最终代码状态，全部退出码 0）

| 命令 | 结果 |
|---|---|
| `python -I -B -X utf8 scripts/check_project.py` | 校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项 |
| `uv lock --check` | Resolved 42 packages；Checked 41 packages |
| `uv sync --frozen --group dev` | 成功 |
| `uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | All checks passed! |
| `uv run --frozen ruff format --check ...`（同上路径集） | 56 files already formatted |
| `uv run --frozen mypy ...`（同上路径集，strict） | Success: no issues found in 56 source files |
| `uv run --frozen pytest -q -m "not postgres"` | 97 passed, 45 deselected |
| `PILOT_TEST_POSTGRES=1 uv run --frozen pytest -q`（进程内加载 `F:\study\opportunity-pilot\.env`） | 142 passed in 34.63s |
| `uv run --frozen alembic check` | No new upgrade operations detected. |
| `uv run --frozen python -X utf8 scripts/verify_postgres.py` | 45 passed（隔离临时库）；隔离验证完成，临时数据库已清理 |

## 4. 隔离临时库端到端冒烟（全新库：`alembic upgrade head` + `--stage p1` + `--stage p2`，跑完 `DROP DATABASE ... WITH (FORCE)`）

脚本通过标准输入执行（不落仓库盘），全部断言通过，输出 `=== SMOKE PASSED ===`，覆盖：

1. **领域层**：`[80,80,80]→[4,4,4]`、`[79,80,81]→[4,4,5]`（合计 13）、`[20]→1`、`[21]→2`；两行 0.50 元未税、折扣 0、税率 13% → 每行税额 `0.07`、合计 `0.14`；`0.05` 仅 `technical`、`0.050001`/`0.10` 双审、`0` 仅技术、`0.1001` 越界。
2. **`content_hash` 3 个向量逐字节命中**：
   - 8% → `421cf87c889c5dd2d2159612d843ee430fb12ee16d76779cbe2eb532a80ea441`
   - 10% → `de89fa899faa4ec2cd61c34ce19091d3ca74143efc84e464e1e5f6aed37fb186`
   - 5% → `376f8a3e750c480beb54d3de268b0cc89b23543455e21322422787f77f90a163`
3. **E04**：`sales_1` 201；同键重放 201 同对象；不同键同自然键 200 同对象且 `product_matches` 仅 1 行、`match.created` 审计仅 1 条；`capacity_result`、`dependency_path`、`unknowns=[]`、`items`（含条件 PLATFORM/INSTALL）精确；`tech_1`→403、跨租户→404、缺幂等键→422 `["idempotency-key"]`、未确认需求→409 `requirement_not_confirmed`、`requirement_rev` 过期→412 `version_mismatch`、额外字段→422 `["request"]`。
4. **E05**：201、同键重放 201、不同键 200 同行；`citations=[D1@2, D2@1]` 且 `release_id=K1`，响应文本无 `D1@1`；行 `line_no` 1..4 与 `basis`/`source_refs` 精确；`proposal.created` 审计 `details` 精确含 `"rev": 1`；`needs_platform=false, needs_install=true` 时省略 `PLATFORM`，行 `line_no` 连续 `1..3`（READER/CTRL/INSTALL），引用仍为 `D1@2,D2@1`；跨商机 `match_id`→404、`requirement_rev` 不符→412。
5. **E06 C01 8%**：逐行金额与 AC4 完全一致；`subtotal_excl_tax=340000.00`、`net_total=312800.00`、`tax_total=40664.00`、`gross_total=353464.00`、`over_budget_by=0.00`、`can_submit=true`、`blockers=[]`、`required_roles=["technical","finance"]`、hash 向量 1；`rev=1/base_rev=null/change_reason=null/row_version=1/status=DRAFT`、`price_version=PL-01/release_id=K1/P2-AP-1/P2-TPL-1`、`valid_until>created_at` 且以 `Z` 结尾、`ETag: "1"`、`review_progress=null`、`citations` 等于方案快照；`quote.created` 审计 `details` 精确 7 键；同键重放 201 同对象；不同键二次创建 409 `quote_exists` 且 `quotes` 仍 1 行；`quote_lines` 4 行。
6. **E06 C02 5%**：`364990.00`、`over_budget_by=4990.00`、`can_submit=false`、blocker 文案 `超出预算 4990.00 元，禁止送审。`、`required_roles=["technical"]`、hash 向量 3；缺失 match→404、`proposal_rev` 不符→412。
7. **E06 C06 10%**：`345780.00`、`can_submit=true`、双审、hash 向量 2。
8. **R2 边界**：`0.1001` → 422 `discount_out_of_range` `["discount_requested"]`，不落 `quotes`、不落幂等占位；同键改合法 `0.10` 重试 201（失败键可复用）；`"-0.01"` → 422 `invalid_request ["discount_requested"]`；`unit_price` 额外字段 → 422 `invalid_request ["request"]`。
9. **R3 价表有效期**：将 `PL-01` 窗口改为过去 → 409 `price_expired`，`quotes` 0 行、无幂等占位；恢复窗口后同键重试 201（以数据库 UTC `now()` 判定）。
10. **`GET /v1/quotes/{quote_id}`**：`sales_1` 200 + `ETag: "1"` 且响应体与创建一致；`?revision=1` 200；`?revision=2` 404；`?revision=0` 422 `["revision"]`；`tech_1`（未受派）404；`tech_1`/`fin_1` 插入该 `quote_id` 的 `review_tasks` 记录后 → 403 `forbidden`；跨租户 `sales_2` 404；同租户非 owner 销售 404。
11. **`GET /v1/opportunities/{opportunity_id}`**：报价创建后 `latest_quote_id`、`latest_quote_rev=1`、`quote_status=DRAFT`，并追加 `latest_quote_summary={quote_id, revision, status, gross_total, discount_rate, can_submit, valid_until}` 如实反映最新报价（非 owner 为 `null`）。
12. **条件行报价**：`needs_platform=false, needs_install=true` 时 3 行 `line_no` 连续 `1..3`，引用仍为 `D1@2,D2@1`，`required_roles=["technical"]`（0% 折扣）。

## 5. 给 `QA-T11` 与后续 `T12-BE` 的函数签名清单

### 5.1 `pilot.domain.*`（纯 Python，仅标准库 + `pilot.domain` 内部互引）

`pilot.domain.states`：
- 枚举：`QuoteStatus`（DRAFT/IN_REVIEW/APPROVED/DELIVERED/REJECTED/EXPIRED/SUPERSEDED/CANCELLED）、`RequirementStatus`、`ReviewRoundStatus`、`ReviewTaskStatus`、`ReviewRole`（technical/finance）、`ReviewVerdict`（APPROVE/REJECT）、`DeliveryStatus`、`ArtifactStatus`（均为 `StrEnum`）。
- 集合：`ACTIVE_QUOTE_STATUSES`、`TERMINAL_QUOTE_STATUSES`、`TERMINAL_REVIEW_STATUSES`、`REVIEWER_ROLES`。

`pilot.domain.pricing`：
- 常量：`READERS_PER_CONTROLLER = 20`、`QUANTUM = Decimal("0.01")`、`RATE_QUANTUM = Decimal("0.000001")`
- `money(value: Decimal) -> Decimal`
- `format_money(value: Decimal | str) -> str`（2 位小数，无负零）
- `format_rate(value: Decimal | str) -> str`（6 位小数，无负零）
- `ceil_div(value: int, divisor: int) -> int`
- `controllers_by_site(site_readers: Sequence[int], readers_per_controller: int = 20) -> list[int]`
- `capacity_result(site_readers: Sequence[int], readers_per_controller: int = 20) -> dict[str, object]`
- `class LineInput(sku: str, name: str, qty: int, unit_price_excl_tax: Decimal)`
- `class PricedLine(line_no, sku, name, qty, unit_price_excl_tax, line_subtotal_excl_tax, net, tax, gross)`
- `class PricedQuote(lines: tuple[PricedLine, ...], subtotal_excl_tax, net_total, tax_total, gross_total, over_budget_by, can_submit, blockers: tuple[dict[str,str], ...], required_roles: tuple[str, ...])`
- `price_line(qty: int, unit_price: Decimal, discount: Decimal, tax_rate: Decimal) -> tuple[Decimal, Decimal, Decimal, Decimal]`（返回 subtotal, net, tax, gross）
- `price_lines(lines: Sequence[LineInput], *, discount_rate: Decimal, tax_rate: Decimal, budget_incl_tax: Decimal) -> PricedQuote`

`pilot.domain.approval`：
- 常量：`MIN_DISCOUNT = Decimal("0.00")`、`FINANCE_THRESHOLD = Decimal("0.05")`、`BLOCK_THRESHOLD = Decimal("0.10")`、`MAX_DISCOUNT = Decimal("0.10")`、`QUANTUM = Decimal("0.01")`
- `validate_discount(discount_rate: Decimal) -> None`
- `validate_tax_rate(tax_rate: Decimal) -> None`
- `discount_out_of_range(discount_rate: Decimal) -> bool`
- `finance_required(discount_rate: Decimal) -> bool`
- `required_roles(discount_rate: Decimal) -> list[str]`（固定顺序 `["technical"]` 或 `["technical","finance"]`；严格 `> 0.05`）
- `over_budget(gross_total: Decimal, budget_incl_tax: Decimal) -> tuple[Decimal, bool, list[dict[str, str]]]`（返回 `(over_budget_by, can_submit, blockers)`）

`pilot.domain.content_hash`：
- 常量：`SCHEMA_VERSION = "p2-quote-v1"`
- `canonical_json(obj: Any) -> str`
- `sha256_hex(value: str | bytes) -> str`
- `build_quote_hash_payload(*, requirement_rev: int, proposal_rev: int, price_version: str, release_id: str, approval_policy_version: str, template_version: str, currency: str, budget_incl_tax: Decimal | str, discount_rate: Decimal | str, tax_rate: Decimal | str, rounding: str, quantum: Decimal | str, required_roles: Sequence[str], lines: Sequence[Mapping[str, Any]], subtotal_excl_tax: Decimal | str, net_total: Decimal | str, tax_total: Decimal | str, gross_total: Decimal | str, citations: Sequence[Mapping[str, Any]]) -> dict[str, Any]`
  - `lines` 元素键：`sku, qty, unit_price_excl_tax, net, tax, gross`（若含 `line_no` 则按 `line_no` 升序排序后取用）；`citations` 元素键：`document_id, release_id, page, paragraph`（内部按 `(release_id, document_id)` 升序）。
- `quote_content_hash(payload: Mapping[str, Any]) -> str`

`pilot.domain.reference_data`：
- 常量：`RELEASE_ID="K1"`、`PRICE_BOOK_ID="PL-01"`、`PRICE_VERSION="PL-01"`、`CURRENCY="CNY"`、`TAX_RATE=Decimal("0.130000")`、`ROUNDING="ROUND_HALF_UP"`、`QUANTUM=Decimal("0.010000")`、`READERS_PER_CONTROLLER=20`、`APPROVAL_POLICY_VERSION="P2-AP-1"`、`TEMPLATE_VERSION="P2-TPL-1"`、`SCHEMA_VERSION="p2-quote-v1"`、`TRANSITIVE_PREDICATES`、`K1_ACTIVE_DOCUMENTS=("D1@2","D2@1")`、`K1_EXCLUDED_DOCUMENTS=("D1@1",)`、`K1_EDGES`、`DEPENDENCY_PATH=(("READER","CTRL","PLATFORM"),)`、`CAPACITY_RULE`、`PRICE_CALCULATION_RULE`、`CAPACITY_EXAMPLES`、`CATALOG_SKUS=("READER","CTRL","PLATFORM","INSTALL")`
- `class ProductSpec(sku, name, unit, capacity_per_controller, unit_price_excl_tax)`；`PRODUCTS`（READER 800.00/个、CTRL 4600.00/台/cap20、PLATFORM 68000.00/套、INSTALL 24800.00/项）；`PRODUCTS_BY_SKU`
- `class KnowledgeDocument(document_id, title, page, paragraph, text)`；`KNOWLEDGE_DOCUMENTS`（含 D1@2、D2@1、D1@1 与 fixture 逐字一致）；`DOCUMENTS_BY_ID`；`K1_CITATIONS=(D1@2, D2@1)`
- `dependency_path() -> list[list[str]]`（每次返回新副本 `[["READER","CTRL","PLATFORM"]]`）
- `k1_citations() -> list[dict[str, Any]]`（每次返回新副本，仅 D1@2、D2@1，按 `(release_id, document_id)` 升序，含 `document_id/release_id/title/page/paragraph/quote`）
- `source_refs_for(sku: str) -> list[dict[str, Any]]`（READER/CTRL→D1@2 p4¶2；PLATFORM/INSTALL→D2@1 p2¶3）
- `product_specs() -> Iterable[ProductSpec]`

### 5.2 `pilot.application.*`

`pilot.application.catalog`：
- `class MatchCreate(BaseModel)`：`requirement_rev: StrictInt(ge=1)`，`extra="forbid"`
- `class ProposalCreate(BaseModel)`：`match_id: str(1..128)`、`requirement_rev: StrictInt(ge=1)`，`extra="forbid"`
- `class MatchResult(status_code: int, body: dict[str, Any])`
- `class ProposalResult(status_code: int, body: dict[str, Any])`
- `create_match(conn, actor, opportunity_id, *, payload, idempotency_key, trace_id) -> MatchResult`
  - 幂等：`operation="match.create"`，`route="/v1/opportunities/{opportunity_id}/matches"`，`resource_id=opportunity_id`
  - 201 首次插入 + `match.created` 审计；同键重放 201；不同键自然键已存在 200（不新增审计）
- `create_proposal(conn, actor, opportunity_id, *, payload, idempotency_key, trace_id) -> ProposalResult`
  - 幂等：`operation="proposal.create"`，`route="/v1/opportunities/{opportunity_id}/proposals"`，`resource_id=opportunity_id`
  - 201 首次插入 + `proposal.created` 审计（`details` 含 `rev: 1`）；同键重放 201；不同键自然键已存在 200
- 共享读取辅助（T12–T14 可复用）：
  - `load_catalog(conn, tenant_id) -> dict[str, Any]`（缺 `products` 激活 4 SKU → 503 `service_unavailable`）
  - `requirement_fields(row) -> dict[str, Any]`
  - `confirmed_site_readers(fields) -> list[int]`（缺分布/非法 → 409 `requirement_not_confirmed`）
  - `latest_confirmed_requirement(conn, tenant_id, opportunity_id) -> Mapping[Any, Any]`（无需求或最新非 CONFIRMED → 409 `requirement_not_confirmed`）
  - `find_match(conn, tenant_id, opportunity_id, requirement_rev)`
  - `find_match_by_id(conn, tenant_id, match_id)`

`pilot.application.quoting`：
- `class QuoteCreate(BaseModel)`：`proposal_rev: StrictInt(ge=1)`、`match_id: str(1..128)`、`discount_requested: str`（正则 `^(0|[1-9][0-9]{0,5})(\.[0-9]{1,6})?$`），`extra="forbid"`
- `class QuoteResult(status_code: int, body: dict[str, Any], etag: str)`
- `create_quote(conn, actor, opportunity_id, *, payload, idempotency_key, trace_id, quote_valid_days: int) -> QuoteResult`
  - 幂等：`operation="quote.create"`，`route="/v1/opportunities/{opportunity_id}/quotes"`，`resource_id=opportunity_id`
  - 校验顺序：sales owner（403/404）→ 折扣 `>0.10` 422 `discount_out_of_range` → 幂等重放 → `quote_exists` 409 → 最新需求 CONFIRMED 409 → match 404/412 → proposal 404/412 → PL-01 存在且 `effective_from <= db now() < effective_to` 否则 409 `price_expired` → 定价/哈希/落库/审计 `quote.created`/幂等 201
- `get_quote(conn, actor, quote_id, revision: int | None = None) -> QuoteResult`
  - 销售 owner 200（`etag='"<row_version>"'`）；`technical`/`finance` 在 `review_tasks` 存在该 `quote_id` 受派记录 → 403 `forbidden`；其余/跨租户/不存在 → 404

`pilot.application.opportunities`（新增/扩展）：
- `require_sales_owner(conn, actor, opportunity_id, *, lock: bool = False) -> Any`（非 sales 角色 → 403 `forbidden`；同租户非 owner / 跨租户 / 不存在 → 404；`lock=True` 对 `opportunities` 行 `FOR UPDATE`，E06 用于并发首次创建串行化）
- `fetch_one(...)` 响应追加 `latest_quote_summary`（仅销售 owner 非空，非 owner 为 `None`）

`pilot.application.errors`（新增工厂）：
- `requirement_not_confirmed() -> Problem`（409）
- `price_expired() -> Problem`（409）
- `quote_exists() -> Problem`（409）
- `state_conflict() -> Problem`（409）

### 5.3 HTTP 端点（新增，`/v1`）

| 方法与路径 | 成功码 | 响应模型 | 备注 |
|---|---|---|---|
| `POST /v1/opportunities/{opportunity_id}/matches` | 201 新建 / 201 重放 / 200 自然键复用 | `api.catalog.ProductMatchOut` | `Idempotency-Key` 必填；body `{"requirement_rev": int>=1}` |
| `POST /v1/opportunities/{opportunity_id}/proposals` | 201 新建 / 201 重放 / 200 复用 | `api.catalog.ProposalOut` | body `{"match_id": str, "requirement_rev": int>=1}` |
| `POST /v1/opportunities/{opportunity_id}/quotes` | 201（重放 201） | `api.quotes.QuoteDetailOut` + `ETag: "<row_version>"` | body `{"proposal_rev", "match_id", "discount_requested"}` |
| `GET /v1/quotes/{quote_id}` | 200 | `api.quotes.QuoteDetailOut` + `ETag: "<row_version>"` | 可选 `?revision=`（默认最新） |

`GET /v1/opportunities/{opportunity_id}` 既有响应新增 `latest_quote_summary`（`{quote_id, revision, status, gross_total, discount_rate, can_submit, valid_until}` | null）。

## 6. 关键口径与实现决策（供 QA 对齐）

1. **权限口径（R1）**：E04/E05/E06 非 `sales` 角色（`technical`/`finance`/`product_manager`/`knowledge_admin`）→ **403 `forbidden`**；同租户非 owner 销售、跨租户、商机不存在 → **404 `not_found`**；停用成员由 `member()` 统一 403。`GET /v1/quotes/{id}`：`sales owner` 200；`technical`/`finance` 在该 `quote_id` 存在任意受派 `review_tasks` 记录 → **403**；其余（含未受派审批人、同租户非 owner、跨租户、不存在）→ 404。
2. **审计 `details` 严格白名单**：`match.created`（仅首次 201）：`opportunity_id, requirement_rev, release_id`；`proposal.created`（仅首次 201）：`opportunity_id, requirement_rev, match_id, release_id, rev`（`rev=1`）；`quote.created`（仅首次 201）：`opportunity_id, revision, content_hash, discount_rate, gross_total, required_roles, can_submit`。200 复用、幂等重放、失败请求均不写审计。
3. **幂等失败不占位**：折扣/价表/状态等 4xx 通过事务回滚撤销 `idempotency_records` 占位，修正后同一 key 可复用（冒烟已验证 `0.1001 → 0.10` 与 `price_expired → 恢复窗口` 两条路径）。自然键 200 复用会以本次新键登记 200，同一新键再次重放稳定返回 200。
4. **E04/E05/E06 校验顺序**：严格按 `docs/04-api/02-P2-sales-loop.md §2.2.4–2.2.6` 与任务 spec；其中 E04/E05 先判“最新需求已 CONFIRMED”（无确认版本或最新为 DRAFT → 409 `requirement_not_confirmed`），再判 `requirement_rev` 与最新不符 → 412 `version_mismatch`。
5. **E06 缺失前置对象**：`match_id` 不存在/不属该商机 → 404；最新 `proposal` 不存在 → **404 `not_found`**（任务允许 404 或 409，本实现取 404）；`proposal_rev`/`proposal.requirement_rev`/`proposal.match_id` 不自洽 → 412 `version_mismatch`。`PL-01` 不存在或窗口无效 → 409 `price_expired`；价表存在但 4 个 `price_items`/目录缺失（未跑 `--stage p2` seed）→ 503 `service_unavailable`（不臆造单价/目录）。
6. **`line_no` 连续编号**：方案行与报价行均按实际输出行从 1 递增（READER→CTRL→[PLATFORM]→[INSTALL]；省略某行时 `1..k` 连续）。`citations` 始终为 K1 固定白名单 `D1@2, D2@1`（按 `(release_id, document_id)` 升序），永不出现 `D1@1`；即使 `PLATFORM/INSTALL` 均省略也保留两条 active citations，与 `content_hash` 向量的 citations 结构一致。
7. **数据库时间与有效期**：`effective_from <= db_now < effective_to` 用 PostgreSQL `SELECT now()`；`valid_until = now() + make_interval(days => PILOT_QUOTE_VALID_DAYS)`（同一事务内 `now()` 一致，满足 `valid_until > created_at`）。
8. **报价正文来源**：`budget_incl_tax` 取已确认需求 `fields["budget_incl_tax"]`（缺失时回退商机预算）；单价/税率/币种/舍入/精度全部来自 `PL-01` 表行；`citations` 冻结复制自 `proposals.citations` 快照。
9. **`review_progress`**：T11 恒为 `null`（无轮次；T13 实现轮次填充）。
10. **懒过期**：T11 不做 `EXPIRED` 状态推进（属 T12/T13 范围）；`GET /v1/quotes/{id}` 仅按既有行返回。

## 7. 实接 / 替身 / 待接入声明

- **实接**：PostgreSQL 真实表读写（`products`/`price_books`/`price_items`/`product_matches`/`proposals`/`quotes`/`quote_lines`/`opportunity_messages`/`requirements`/`idempotency_records`/`audit_events`/`opportunities`/`review_tasks`）；数据库 UTC `now()` 判价表窗口与报价有效期；E01–E03 既有真实用例；JWT 实时成员鉴权；白名单审计与 6 列幂等真实落库；`content_hash` 纯 Python 规范算法（3 个向量逐字节命中）。
- **替身**：K1 固定引用白名单（`D1@2` p4¶2、`D2@1` p2¶3）与依赖路径/容量 20 来自受控常量 `pilot.domain.reference_data`（`fixtures/park.json` 镜像，P5/P6 替换为真实知识发布/检索）；报价/方案的 `citations` 已按契约复制进快照，后续常量变更不漂移历史快照。
- **待接入**：T12（`POST /quotes/{id}/revisions`、`GET /quotes/{id}/compare`、逐行比较与 `quote.revised`/`review.round_cancelled`）、T13（`POST /quotes/{id}/reviews`、待办列表/详情/决定、轮次与任务裁剪快照、懒过期）、T14（交付包生成/下载）；`GET /quotes/{id}.review_progress` 待 T13 填充；`QA-T11` 需补齐 `tests/unit/test_p2_pricing.py`、`test_p2_content_hash.py`、`test_p2_reference_data.py`、`tests/integration/test_p2_quoting.py` 及命名用例 `test_site_capacity_uses_independent_ceiling`、`test_quote_8_percent_matches_every_line`。

## 8. 合规核对

- [x] 无迁移新增/修改，`alembic check` 无差异。
- [x] 未改 `pyproject.toml` / `uv.lock`。
- [x] 未触碰 `src/pilot/web/**`、`tests/**`、`docs/**`、`scripts/**`、`fixtures/**`、`planning/**` 等禁止路径。
- [x] 新增/修改文件均为 UTF-8 无 BOM + LF 行尾；`git diff --cached --name-only` 14 个文件 100% 在 `T11-BE` 白名单内。
- [x] `pilot.domain.*` 仅依赖 Python 标准库与 `pilot.domain` 内部模块（无 FastAPI/Pydantic/SQLAlchemy/psycopg/模型 SDK 导入）。

# T10-BE 执行报告（Wave 03 / P2 后端切片）

- **任务**：T10-BE（迁移 0003 + 两阶段 Seed + Jinja2 依赖 + E01–E03 API 与应用用例）
- **分支**：`feat/p2-t10-be`（已推送 `origin/feat/p2-t10-be`）
- **基线**：`origin/feat/w1-p0-p1` @ `461bee95db5fa0c25905e701cd2ad23cad9e7461`（PR #1 合入）
- **提交**：`b984aecd68fa303c3485f00b5b4c0ce8482d5d91` — `feat(T10-BE): add P2 schema 0003, two-stage seed and E01-E03 use cases`
- **工作树**：`C:\Users\Lenovo\orca\workspaces\opportunity-pilot\t10-be`
- **未创建 PR**（按任务要求，待 `T10-FE` 与 `QA-T10` 接力后统一提 T10 PR）

## 1. 提交文件清单（19 个，全部在 T10-BE 白名单内）

新增：
- `migrations/versions/0003_p2_sales_loop.py`
- `src/pilot/api/requirements.py`
- `src/pilot/application/audit.py`
- `src/pilot/application/context.py`
- `src/pilot/application/idempotency.py`
- `src/pilot/application/requirements.py`
- `src/pilot/application/serialization.py`
- `src/pilot/application/validation.py`

修改：
- `pyproject.toml`（新增 `jinja2>=3.1,<4` 运行依赖）
- `uv.lock`（`uv lock` 更新：新增 jinja2 3.1.6 / markupsafe 等）
- `src/pilot/config.py`（5 项 P2 演示配置与校验）
- `src/pilot/cli.py`（`seed --stage p1|p2`，默认 `p1`）
- `src/pilot/adapters/seed.py`（`seed_p2_fixture(conn, path, settings)` + 阶段分派）
- `src/pilot/adapters/tables.py`（13 张 P2 新表 + 4 张 P1 表非破坏增量）
- `src/pilot/application/errors.py`（`Problem.field_errors` 与 P2 错误助手）
- `src/pilot/application/opportunities.py`（E01 扩展、客户历史查询、W04/W06 只读查询）
- `src/pilot/api/responses.py`（§2.5 `field_errors` 白名单 + Problem 透传）
- `src/pilot/api/opportunities.py`（E01 响应扩展、`?account_id=`、ETag、可选 raw_request/message_id）
- `src/pilot/api/main.py`（注册 requirements 路由 + 动态可选挂载 `pilot.web.routes:router`）

未触碰禁止路径：`src/pilot/web/**`（未创建）、`tests/**`、`docs/**`、`planning/**`、`scripts/**`、`AGENTS.md`、`.ai/**`、`.github/**`、`WORK_STATE.md`、`design-system/**`、`fixtures/**`、`compose.yaml`、`.env.example`、`0001`/`0002`/`migrations/env.py`。

## 2. 实现摘要

### 2.1 依赖（R7 / AC12）
- `pyproject.toml` `dependencies` 新增 `"jinja2>=3.1,<4"`；`uv lock` 更新 `uv.lock`；`uv lock --check` 通过。P2 后续切片不再改锁文件。

### 2.2 配置（`src/pilot/config.py`）
| 配置 | 字段 | 默认 | 校验 |
|---|---|---|---|
| `PILOT_DEMO_PRICE_EFFECTIVE_FROM` | `demo_price_effective_from: datetime` | `2026-01-01T00:00:00Z` | 支持 ISO-8601 UTC 或纯日期；naive 视为 UTC；统一转 UTC |
| `PILOT_DEMO_PRICE_EFFECTIVE_TO` | `demo_price_effective_to: datetime` | `2028-12-31T23:59:59Z` | 同上；`effective_to > effective_from` |
| `PILOT_QUOTE_VALID_DAYS` | `quote_valid_days: int` | `30` | `>= 1` |
| `PILOT_REVIEW_DEADLINE_HOURS` | `review_deadline_hours: int` | `48` | `>= 1` |
| `PILOT_ARTIFACT_DIR` | `artifact_dir: Path` | `tmp/artifacts` | `Path` 解析；本切片不创建目录、不静态挂载 |

均为本地演示配置；OD-02 保持 OPEN（合成演示有效期，非真实财务政策）。

### 2.3 迁移 `0003_p2_sales_loop.py`（AC10）
- `revision = "0003_p2_sales_loop"`，`down_revision = "0002_tenant_foundation"`，单 head。
- `upgrade()` 按数据库契约 §1.3 顺序：
  1. `opportunities` + `updated_at NOT NULL DEFAULT now()`、`ix_opportunities_account_history (tenant_id, account_id, updated_at DESC, id)`、`ix_opportunities_owner_updated (tenant_id, owner_id, status, updated_at DESC)`（保留 P1 `ix_opportunities_owner`）。
  2. `idempotency_records` + `route varchar(256) NOT NULL DEFAULT ''`、`resource_id varchar(128) NOT NULL DEFAULT ''`；drop `idempotency_records_pkey`，create `pk_idempotency_records (tenant_id, actor_id, operation, route, resource_id, key)`。
  3. `audit_events` + `details jsonb NOT NULL DEFAULT '{}'::jsonb`、`ck_audit_details_object`、`ix_audit_events_resource`。
  4–11. 13 张新表：`products`、`price_books`、`price_items`、`opportunity_messages`、`requirements`、`product_matches`、`proposals`、`quotes`、`quote_lines`、`review_rounds`、`review_tasks` 增量、`review_decisions`、`delivery_packages`、`artifacts`；全部按契约命名 PK/UK/Check/FK/索引（含部分唯一索引 `uq_quotes_one_active_per_opportunity`、`uq_review_rounds_one_pending`、`uq_review_tasks_round_role`、`uq_review_decisions_event_key`；DESC 索引 `ix_requirements_latest`、`ix_quotes_opportunity_latest`、`ix_review_rounds_quote`）。
- `downgrade()` 按契约 §1.3 逆序：`artifacts`→`delivery_packages`→`review_decisions` → `review_tasks` 去新增索引/FK/Check/列（保留 P1 5 列及主键/索引/P1 行）→ `review_rounds`→`quote_lines`→`quotes`→`proposals`→`product_matches`→`requirements`→`opportunity_messages`→`price_items`→`price_books`→`products` → `audit_events` 去索引/Check/details → `idempotency_records`：先 `DELETE FROM idempotency_records WHERE route <> '' OR resource_id <> ''`，再 drop `pk_idempotency_records`、重建 `idempotency_records_pkey (tenant_id, actor_id, operation, key)`、drop `route`/`resource_id` → `opportunities` 去新索引/`updated_at`。
- `tables.py` 与迁移严格对齐；`uv run --frozen alembic check` 结果为 `No new upgrade operations detected.`（DESC 索引在 `tables.py` 中以 `.desc()` 表达式声明以匹配 PG 反射）。
- 演练：隔离库 `upgrade head → downgrade -1 → upgrade head`、`downgrade 0001_enable_vector → upgrade head` 均成功；另在含 P1+P2 数据的隔离库演练 `downgrade 0002_tenant_foundation → upgrade head`，`review_tasks` 旧行与 `opportunities` 保留、P2 作用域幂等缓存行按契约清空。
- 开发库（`.env` 指向的 `pilot`）原为 `0002_tenant_foundation`，为满足必测命令执行了**前进升级**至 `0003_p2_sales_loop`（未回退、未删除卷/数据）。

### 2.4 两阶段 Seed（AC11）
- `pilot seed --fixture fixtures/park.json`（默认 `--stage p1`）：仍写入 16 行，二次 0 行（`seed_fixture` 行为/返回值不变）。
- `pilot seed --fixture fixtures/park.json --stage p2`：首次新增 9 行（`tenant_id = fixture.opportunity.tenant_id`，即 `t_demo`）：
  - `products` 4 行：`READER` 门禁读头/个/NULL、`CTRL` 控制器/台/20、`PLATFORM` 统一管理平台/套/NULL、`INSTALL` 安装调试/项/NULL；
  - `price_books` 1 行：`PL-01`，CNY，`0.130000`，`ROUND_HALF_UP`，`0.010000`，`effective_from/to` 取 Settings；
  - `price_items` 4 行：READER 800.00、CTRL 4600.00、PLATFORM 68000.00、INSTALL 24800.00。
- `on_conflict_do_nothing()` 幂等；二次运行 0 行，已有行编辑保留；未修改 `fixtures/park.json`。

### 2.5 E01–E03 与审计/幂等/ETag
- **E01 `POST /v1/opportunities`**：P1 字段全保留；新增可选 `raw_request`（trim 后 1–4000，禁 NUL）与 `message_id`（`^[A-Za-z0-9_.:-]{1,128}$`，仅当提供 `raw_request` 时允许，否则 422 `invalid_request` `field_errors:["message_id"]`）；提供 `raw_request` 时写 `opportunity_messages`，`message_id` 缺省生成 `m-<uuid4().hex>`；响应追加 `revision`（无需求 0）、`message_id`（无原话 null）、`updated_at`（ISO-8601 UTC `Z`），`ETag: "<row_version>"`；审计 `opportunity.create` `details={}`；幂等 scope `route="/v1/opportunities"`, `resource_id="-"`；旧 P1 请求体行为不变。
- **`GET /v1/opportunities`**：新增 `?account_id=`（1–128 无控制字符），叠加 `visible(actor)`；`account_id` 不存在/跨租户返回 200 空 `items`；列表项 = P1 字段 + `revision` + `message_id`。
- **`GET /v1/opportunities/{id}`**：追加 `revision`、`message_id`、`updated_at`、`raw_request`（仅 sales owner，否则 null）、`latest_quote_id`、`latest_quote_rev`、`quote_status`；`visible()` 语义不变；响应带 `ETag`。
- **`GET /v1/opportunities/{id}/requirements?rev=`**：仅 sales owner（technical/finance 即使有 PENDING 任务、非 owner sales、跨租户、产品/知识角色均 404）；无版本/指定版本不存在 404；固定 7 键 `fields`（缺键为 null）、`missing`/`ask_for` 固定必填顺序 `["site_readers","budget_incl_tax","currency","needs_platform","needs_install","discount_requested"]`、`source_refs`、`status`、`confirmed`、`confirmed_by/at`、`created_by/at`；响应头 `ETag: "<revision>"`。
- **`POST .../requirements/drafts`**（201）与 **`PUT .../requirements`**（200）：
  - `extra="forbid"`；`Idempotency-Key` 必填；`If-Match` 必须为双引号非负整数强 ETag（`"0"`/`"1"`…），缺失/畸形（含弱 ETag `W/"1"`）→ 422 `invalid_request` `field_errors:["if-match"]`；与当前最新 `rev`（无版本 0）不符 → 412 `version_mismatch`。
  - `site_readers`：null 或 1–100 项、每项 1–1000000 的正整数（StrictInt）；显式 `[]` → 422 `invalid_request` `field_errors:["site_readers"]`。
  - `readers_total`：null 或 1–100000000。
  - `budget_incl_tax`：null 或 P1 正则字符串；归一化 2 位小数。
  - `currency`：null 或 `"CNY"`；`needs_platform`/`needs_install`：null 或 StrictBool。
  - `discount_requested`：null 或 0–0.10 十进制字符串（≤6 位小数，归一化 6 位小数）；语法/负数非法 → 422 `invalid_request` `field_errors:["discount_requested"]`；`> 0.10` 一律 → **422 `discount_out_of_range`** `field_errors:["discount_requested"]`（E02/E03、无论 `confirm`，不落库、不生成版本）。
  - `site_readers` 与 `readers_total` 同时非空且合计不等 → **422 `site_total_mismatch`** `field_errors:["readers_total","site_readers"]`（sorted）。
  - `source_refs`（默认 `[]`）每项 `{message_id, field, span}`（extra forbid）；`message_id` 必须属于该 opportunity 的 `opportunity_messages`，否则 422 `invalid_request` `field_errors:["source_refs"]`。
  - 幂等：`request_hash = sha256(json.dumps(normalized_body, sort_keys=True, separators=(",",":"), ensure_ascii=False))`；drafts 操作 `requirement.draft.create` route `/v1/opportunities/{opportunity_id}/requirements/drafts`；PUT 操作 `requirement.confirm` route `/v1/opportunities/{opportunity_id}/requirements`；`resource_id=opportunity_id`；同键同参重放返回原 201/200 与同 ETag、不新增版本/审计/消息；同键异参 409 `idempotency_conflict`；4xx 失败不缓存（占位随事务回滚），同 key 修正后可成功。
  - E03 唯一口径：必填缺项（含 C03 `readers_total=240, site_readers=null`）→ **200 `DRAFT` `confirmed=false` `missing=["site_readers"]` `ask_for=["site_readers"]`**，落库/复用最新相同 DRAFT（不新增 CONFIRMED、无 match/proposal/quote/审批任务）；`confirm=false` → 200 `DRAFT`（落库新 DRAFT 版本 + 审计 `requirement.draft_saved`）；字段齐全且 `confirm=true` → 200 `CONFIRMED`（`missing=[]`、`ask_for=[]`、`confirmed_by/at`）；最新已 `CONFIRMED` 且归一化 `fields`/`source_refs` 完全一致 → 复用最新版本 200、不递增 rev、不重复审计。
  - 审计：`requirement.draft_saved` / `requirement.confirmed`，`resource_id=新 requirement id`，`details={"opportunity_id", "rev"}`；写入失败（`SQLAlchemyError` → 503 或审计白名单校验失败 → 500）事务整体回滚（含幂等占位与占位行）。
  - 每次新建版本更新 `opportunities.updated_at = now()`（不改 `row_version`，保持 P1 语义）。
- **审计唯一入口** `src/pilot/application/audit.py::record_audit`：完整落地 §7.2 全部 P2 `action` 与 `details` 键白名单（含 T11–T14 后续 action），fail-closed 校验类型/长度/可打印字符/数组上限/4KB 上限；P1 `opportunities.record_audit` 保留为可 patch 包装（委托到 `audit.record_audit`，`action="opportunity.create"`, `details={}`）。
- **`responses.py`**：`known` 扩展为 §2.5 全量并集；`Problem` 异常处理透传 `field_errors`；`RequestValidationError` 映射支持列表索引定位到父字段（`site_readers[0]` → `site_readers`），未知/额外字段回落 `"request"`。
- **`api/main.py`**：`try: importlib.util.find_spec("pilot.web.routes")` + `importlib.import_module` + `isinstance(router, APIRouter)` 动态挂载；当前 `src/pilot/web` 不存在时不报错、通过 mypy，`T10-FE` 新建 `src/pilot/web/routes.py` 导出 `router: APIRouter` 后自动生效，无需修改 `main.py`。已实测当前 `/web/**` 返回 404 `http_error`。

## 3. 供 `T10-FE` 与 `QA-T10` 对接的应用层函数签名与返回值

> 所有函数位于 `pilot.application.*`；`conn: sqlalchemy.Connection` 必须在调用方 `engine.begin()` 事务内（`conn` 由 `Engine.begin()` 提供）。`actor: Member(tenant_id, user_id, role)` 由 `pilot.application.opportunities.member(conn, tenant_id, user_id)` 实时解析；成员停用时该方法抛 `Problem(403,"forbidden")`。所有失败统一抛出 `Problem(status, code, message, retryable, field_errors)`，Web 路由可直接将 `exc.status/code/message/field_errors` 放入错误页 Context。

### 3.1 `pilot.application.opportunities`（E01 + W04/W05/W06 只读能力）

```python
class CreateOpportunity(BaseModel):
    account_id: str; title: str; budget_incl_tax: str; currency: Literal["CNY"]
    raw_request: str | None = None; message_id: str | None = None

def member(conn, tenant_id: str, user_id: str) -> Member

def create_opportunity(conn, actor: Member, key: str, trace_id: str, *,
    payload: Mapping[str, Any] | CreateOpportunity) -> dict[str, Any]
# E01 带校验入口（API 与 Web 共用）。返回 E01 201 响应体：
# {id, tenant_id, account_id, owner_id, title, budget_incl_tax("x.xx"), currency, status,
#  row_version, revision, message_id(str|null), updated_at(str Z), created_at(str Z)}
# 不返回 raw_request。Web 表单空原话请传 None（不要传 ""，否则 422 ["raw_request"]）。

def register(conn, actor, key, trace_id, *, account_id, title, budget_incl_tax: Decimal,
    currency, raw_request=None, message_id=None) -> dict[str, Any]   # 底层入口（已校验字段）

def fetch_one(conn, actor: Member, resource: str) -> dict[str, Any]
# W04 详情：可见范围沿用 P1 visible()；返回 P1 字段 + revision, message_id, updated_at,
# raw_request(仅 sales owner，否则 None), latest_quote_id, latest_quote_rev, quote_status。
# 不可见统一 404。

def list_visible(conn, actor, limit: int, offset: int, account_id: str | None = None) -> list[dict[str, Any]]
# W01 列表：items = {id, tenant_id, account_id, owner_id, title, budget_incl_tax, currency, status,
# row_version, revision, message_id, created_at}；按 created_at DESC, id。

def list_for_account(conn, actor, account_id: str, limit: int, offset: int) -> dict[str, Any]
# W05 客户历史：{"items": [...同 list_visible 项...], "limit": limit, "offset": offset}；
# 叠加 visible(actor) AND account_id；不存在/跨租户 → 200 空 items（不泄露存在性）。

def account_if_visible(conn, actor, account_id: str) -> dict[str, str] | None
# W05 页头客户：{"id", "name"}；仅 sales 且本租户存在时返回，否则 None。

def opportunity_messages_for_owner(conn, actor, opportunity_id: str) -> list[dict[str, Any]]
# W06 原话只读对照：严格 sales owner（否则 404）；
# 返回 [{"message_id", "body", "created_at"(Z)}]，按 created_at ASC, id ASC。

def latest_message(conn, actor, opportunity_id: str) -> dict[str, Any] | None
# W06 便捷读取最新一条；无消息返回 None（仍先校验 sales owner）。

def latest_quote_summary(conn, actor, opportunity_id: str) -> dict[str, Any] | None
# W04 quote_summary：仅 sales owner 且 owned 时返回
# {"quote_id", "revision", "status", "gross_total", "discount_rate", "can_submit", "valid_until"}；
# 无报价或非 sales owner 返回 None。

def require_owned_opportunity(conn, actor, opportunity_id: str) -> RowMapping
# sales owner 校验（非 sales/非 owner/跨租户统一 404），返回 opportunities 行。

def assigned_task(conn, actor, task_id: str) -> dict[str, Any]   # P1 不变
def visible(actor: Member) -> ColumnElement[bool]               # P1 不变
```

### 3.2 `pilot.application.requirements`（E02/E03 + W06/W07）

```python
class RequirementFields(BaseModel)   # extra="forbid", 7 键均默认 None
class SourceRef(BaseModel)           # extra="forbid": message_id, field, span: str|None=None
class DraftInput(BaseModel)          # extra="forbid": fields, source_refs=[], confirm 无
class ConfirmInput(BaseModel)        # extra="forbid": fields, source_refs=[], confirm: bool=True

@dataclass(frozen=True)
class RequirementResponse:
    status_code: int      # drafts=201; PUT=200
    body: dict[str, Any]  # requirement 响应对象（见下）
    etag: str             # 形如 '"1"'，可直接写 Response.headers["ETag"]

def get_requirement(conn, actor, opportunity_id: str, rev: int | None = None) -> dict[str, Any]
# W06 读取；仅 sales owner（否则 404）；rev 省略取最新；无版本/版本不存在 404。
# 返回值固定键：
# {"requirement_id", "opportunity_id", "revision", "base_revision", "status", "confirmed",
#  "fields": {7 键均存在，缺失为 None，折扣为 6 位小数字符串，预算为 2 位小数字符串},
#  "missing": [...固定必填顺序], "ask_for": 同 missing, "source_refs": [...],
#  "confirmed_by", "confirmed_at", "created_by", "created_at"}
# 响应头 ETag 规则：f'"{body["revision"]}"'。

def find_latest_requirement(conn, actor, opportunity_id: str) -> dict[str, Any] | None
# W04/W06 读取最新需求；无版本返回 None（仍先校验 sales owner，非 owner 404）。

def parse_if_match(value: str | None) -> int
# 解析强 ETag（缺省/畸形抛 Problem(422,"invalid_request", field_errors=("if-match",))）。

def save_draft(conn, actor, opportunity_id: str, *, payload: Mapping[str, Any] | DraftInput,
    idempotency_key: str, if_match: str | None, trace_id: str) -> RequirementResponse
# W07 intent=save_draft；payload = {"fields": {...}, "source_refs": [...]}；
# 201；同键同参重放返回缓存 201 与同 ETag。

def confirm_requirement(conn, actor, opportunity_id: str, *, payload: Mapping[str, Any] | ConfirmInput,
    idempotency_key: str, if_match: str | None, trace_id: str) -> RequirementResponse
# W07 intent=confirm；payload = {"fields": {...}, "source_refs": [...], "confirm": True/False}；
# 200；缺项返回 200 DRAFT（body["status"]=="DRAFT", body["ask_for"]==[...]），
# 故 W07 收到 200 且 body["status"]=="DRAFT" 时应重新渲染 requirements/edit.html（HTTP 200）
# 并展示 missing/ask_for，不显示报价入口；CONFIRMED 时 303 回 W06。
```

**W07 表单转换提示（供 `T10-FE`）**：
- `fields.site_readers` / `fields.readers_total` 用 JSON `int` 或 `None`；空字符串请转 `None`；`site_readers` 表单可用逗号分隔转 `list[int]`，`[]` 会 422（属于缺项请传 `None`）。
- `fields.needs_platform` / `fields.needs_install` 必须是 JSON `true/false` 或 `None`（`StrictBool`，字符串 `"true"` 会被 422）；未选择时传 `None`。
- `fields.budget_incl_tax` 为字符串或 `None`；`currency` 为 `"CNY"` 或 `None`；`discount_requested` 为十进制字符串或 `None`。
- `source_refs` 每项 `{"message_id","field","span"}`（`span` 可为 `None` 或省略）。
- `if_match` 使用页面 Context `etag`（含引号，如 `'"0"'` 或 `'"1"'`），直接传给 `if_match`。
- `idempotency_key` 用 Context 中 UUID4 hex；`trace_id=request.state.trace_id`。
- 捕获 `Problem`：`exc.status/exc.code/exc.message/exc.field_errors` 可直接填错误页 Context。

### 3.3 其他公共能力（供后续 T13/T14 沿用与 QA patch）
- `pilot.application.audit.record_audit(conn, actor, action, resource_id, trace_id, details=None) -> None`：唯一审计写入入口；`details` 按 §7.2 全目录白名单 fail-closed 校验（当前已含 `match.created`、`proposal.created`、`quote.*`、`review.*`、`artifact.*` 等全部 P2 action）。
- `pilot.application.idempotency.reserve/store/request_hash`：P2 scope 幂等助手。
- `pilot.application.validation.KNOWN_FIELDS/field_errors_from`、`parse_model`。
- `pilot.application.errors`: `Problem(status, code, message, *, retryable=False, field_errors=())`；助手 `invalid_request / version_mismatch / idempotency_conflict / discount_out_of_range / site_total_mismatch / not_found / forbidden / unavailable`。
- `pilot.application.opportunities.member` 用 `secrets`/JWT 之外的实时 memberships 查询；Web 路由应通过 `pilot.api.identity.verify_identity(token, settings)` 验 JWT，再在事务中调用 `member()`。

### 3.4 `T10-FE` 挂载约定
- 新建 `src/pilot/web/routes.py` 并导出 `router: APIRouter`（以及 `src/pilot/web/__init__.py`）即可被 `pilot.api.main` 自动 `include_router`；无需改动 `src/pilot/api/main.py`。
- `src/pilot/web/**` 本任务未创建；`T10-FE` 拥有该目录唯一编辑权。

### 3.5 `QA-T10` 测试对接提示
- 新表/约束/索引全部可由 `pilot.adapters.tables` 引用；`audit_events.details` 默认 `{}`；`idempotency_records` 6 列复合主键 `pk_idempotency_records`。
- 审计失败回滚：patch `pilot.application.audit.record_audit`（P2 端点）或 `pilot.application.opportunities.record_audit`（P1 `opportunity.create`）。
- `seed_p2_fixture(conn, path, settings)` 可直接在事务中调用（同 `seed_fixture` 模式），返回新增行数（首次 9、重放 0）；租户取 fixture `opportunity.tenant_id`，便于隔离前缀测试。
- `tests/integration/test_p2_requirements.py`、`tests/integration/test_seed_p2.py` 由 QA 新建（本任务未触碰 `tests/**`）。

## 4. 必测命令实测结果（全部退出码 0）

> PostgreSQL 命令前从 `F:\study\opportunity-pilot\.env` 仅向当前 shell 进程加载 `PILOT_*`（未复制入仓、未打印凭据）；开发库已前进升级到 `0003_p2_sales_loop`。

| 命令 | 结果 |
|---|---|
| `python -I -B -X utf8 scripts/check_project.py` | `校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项` |
| `uv lock --check` | `Resolved 42 packages in 1ms` |
| `uv sync --frozen --group dev` | `Checked 41 packages` |
| `uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `All checks passed!` |
| `uv run --frozen ruff format --check ...` | `37 files already formatted` |
| `uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `Success: no issues found in 37 source files` |
| `uv run --frozen pytest -q -m "not postgres"` | `20 passed, 13 deselected` |
| `PILOT_TEST_POSTGRES=1 uv run --frozen pytest -q` | `33 passed`（P1 既有 33 项零回归） |
| `uv run --frozen alembic check` | `No new upgrade operations detected.` |
| `uv run --frozen python -X utf8 scripts/verify_postgres.py` | `13 passed, 20 deselected`；`隔离验证完成，临时数据库已清理。` |

## 5. 隔离临时库端到端冒烟实测（脚本不落仓，验证后临时库已 `DROP`）

在全新临时库执行 `alembic upgrade head` → `pilot seed` p1（16 行）→ `--stage p2`（9 行），再通过真实 `TestClient(create_app())` + 真实 PostgreSQL 验证并全部通过：

- `0003` `upgrade head → downgrade -1 → upgrade head` 及 `downgrade 0001_enable_vector → upgrade head` 往返成功；含 P2 数据时 `downgrade 0002_tenant_foundation → upgrade head` 成功且 `alembic check` 无差异。
- `--stage p1` 首跑 16 行 / 二跑 0 行；`--stage p2` 首跑 9 行 / 二跑 0 行。
- E01 带 `raw_request` 创建：201、`revision=0`、`message_id` 为 `m-…`、`updated_at/created_at` 以 `Z` 结尾、`ETag '"1"'`、写入 1 条 `opportunity_messages`、审计 `opportunity.create` `details={}`；同键同参重放同响应、新 trace、消息与审计不增；同键异参 409 `idempotency_conflict`；旧请求体（无 `raw_request`）201 且 `message_id=null`；单独 `message_id` 422 `field_errors:["message_id"]`。
- 客户历史 `GET /v1/opportunities?account_id=ACME` 命中；`account_id=NOPE` 200 空 `items`；`t_other` 的 `sales_2` 查询 `ACME` 200 空 `items`；详情 owner 返回 `raw_request`，技术/跨租户 404；技术/财务在 PENDING 任务期间 `raw_request=null` 且 requirements 仍 404。
- E02 草稿：201 `rev=1`、`ETag '"1"'`、7 键 `fields`、缺失 `site_readers`、`missing=ask_for=["site_readers"]`、`source_refs` 回显、`discount_requested="0.080000"`；同键重放同 201 且不新增；GET 最新/`?rev=1` 200 带 ETag、`?rev=99` 404；`extra` → 422（`request`）、`site_readers=[]` → 422 `["site_readers"]`、合计不一致 → 422 `site_total_mismatch` `["readers_total","site_readers"]`、`0.1001` → 422 `discount_out_of_range` `["discount_requested"]`、非法 `source_refs` → 422 `["source_refs"]`、缺/弱 `If-Match` → 422 `["if-match"]`、失配 → 412 `version_mismatch`，均不新增版本。
- E03 C03：`readers_total=240, site_readers=null` 确认（默认 `confirm=true`，`If-Match "1"`）→ **200 `DRAFT` `confirmed=false` `missing=ask_for=["site_readers"]`**（内容与最新 DRAFT 相同则复用 rev=1、ETag `'"1"'`，无新版本/CONFIRMED/quote/review_round/review_task）；同键重放一致；`confirm=true` 齐全（`site_readers=[80,80,80]`）→ 200 `CONFIRMED` rev=2（`base_revision=1`、`confirmed_by="sales_1"`、`confirmed_at` Z、`missing=ask_for=[]`、`ETag '"2"'`、审计 `requirement.confirmed` `{"opportunity_id": opp, "rev": 2}`）；相同内容再次确认 → 复用 rev=2、不新增版本/审计；`If-Match "1"` 失配 → 412 `version_mismatch`；折扣 `0.1001` 确认 → 422 `discount_out_of_range` 不落库，且同一幂等 key 修正后成功（错误不缓存）。
- 审计 `details` 序列化全文不含客户原话与 `span` 文本；P2 幂等记录 `route` / `resource_id` 精确匹配契约模板；当前无 `src/pilot/web` 时 `/web/opportunities` 返回 404 `http_error`。

## 6. 已知边界 / 待后续切片
- T11–T14 的端点（matches/proposals/quotes/revisions/reviews/tasks/artifacts/download）与 `content_hash`、定价、审批、交付渲染均未实现；`quotes`/`products` 等表与审计目录已就绪。
- `PILOT_ARTIFACT_DIR` 仅配置项，本切片不创建目录、不静态挂载。
- OD-02 仍 OPEN；`PILOT_DEMO_PRICE_EFFECTIVE_*` / `PILOT_QUOTE_VALID_DAYS` / `PILOT_REVIEW_DEADLINE_HOURS` 为本地演示配置。
- 开发库已由 `0002` 前进升级至 `0003`（未回退）；临时验证库均已清理。
- 未创建 PR（按要求待 T10-FE/QA-T10 接力）。

**一行声明（实接 / 替身 / 待接入）**：迁移 `0003`、两阶段 Seed、5 项配置、E01–E03 应用用例与 `/v1` 接口、白名单审计与扩展幂等主键均为**实接**真实 PostgreSQL 并已实测通过；`products`/`price_books`/`price_items` 的演示有效期与合成目录数据、以及后续 `K1`/`D1@2`/`D2@1` 证据常量为**合成替身/演示配置**（OD-02 OPEN）；`/web/**` 页面、T11–T14 端点与交付渲染为**待接入**（分别由 `T10-FE`、`T11`–`T14` 接力，`pilot.web.routes:router` 已在 `main.py` 预留自动挂载钩子）。

# Wave 03 / P2 共享契约包草案（人工门禁 #3 审批版）

- **文件状态**：DRAFT FOR HUMAN GATE #3（重大共享契约 API / Schema / Event 变更审批）
- **任务**：`p2-contract-package`（基于 `out-p2-contract-audit.md` 与 2026-12-31 已批准的人工门禁 #1 / 范围归属裁决起草）
- **审计基线**：当前 worktree `HEAD = 715b6e9`（`feat/w1-p0-p1` 同指；T10–T14 均为 `BACKLOG`；P1 仅落地 `migrations/versions/0002_tenant_foundation.py` 的 8 张表与 `src/pilot/api/` 的 6 组路由）
- **权威依据**：`AGENTS.md`、`WORK_EXECUTION_PROTOCOL.md` §3、`docs/README.md`（`00-ssot > 01-prd > 02-architecture > 03-database > 04-api > 05-ui-design > 06-prototype > 07-testing > 08-engineering > 09-deployment`）、`docs/00-ssot/01-SSOT-DRAFT.md`、`docs/01-prd/01-PRD-DRAFT.md`、`docs/01-prd/02-业务模型.md`、`docs/02-architecture/01-TECH-BASELINE-DRAFT.md`、`docs/02-architecture/02-V0.1-decisions.md`、`docs/01-design.md` §03–§07、`docs/04-api/README.md`、`docs/05-ui-design/README.md`、`docs/05-ui-design/01-操作路径.md`、`docs/07-testing/01-样例矩阵.md`、`fixtures/park.json`、`planning/OPEN_DECISIONS.md`。
- **只读声明**：本文件写入 `C:\Users\Lenovo\AppData\Roaming\orca\chat-scratch\e7fd48bf8485648582adede7821d4427\p2-prep\out-p2-contract-package.md`；仓库内任何文件均未修改，未 commit/push。文中所有表/接口/事件/页面路由均为**待门禁 #3 批准后落盘**的契约草案。

## 0. 已批准门禁 #1 / 范围裁决的强制约束（R1–R7）

| 编号 | 已批准裁决（不得反推修改） | 本契约包落点 |
|---|---|---|
| R1（CCR-P2-03） | P2 本地最小闭环中，E01–E06（含需求确认、产品匹配、方案起草、报价编制）均由**商机销售所有者**发起；售前技术仅在 E08 受派审批时核对容量与选型证据；P2 **不新增商机协作者表与指派接口** | 模块 1 不建 collaborator 表；模块 2 端点权限矩阵 E01–E06 仅 `sales owner`；模块 4 技术/财务只通过 `review_tasks` 受派读取裁剪快照 |
| R2（CCR-P2-05） | `discount_rate > 0.10` 接口直接返回 **422 `discount_out_of_range`** 拒绝入库（不生成草稿、不计算正式报价）；`0.00–0.10` 内超预算允许保存 `DRAFT`（含 `over_budget_by`、`blockers`、`can_submit=false`），禁止送审；D04 原型同步修改列入批准后变更清单 | 模块 1 `ck_quotes_discount_range`；模块 2 E06/E07 错误码；模块 3 规范化；模块 8/9 D04 原型修复清单 |
| R3（CCR-P2-01） | P2 增加可配置演示有效期（`price_books.effective_from/effective_to` 与 `quotes.valid_until`，均用数据库 UTC 时间判定）；过期阻断定价/送审/交付与下载（409 `price_expired` / `quote_expired`）；真实财务有效期仍留 `OD-02` 待签认 | 模块 1 列与 Check；模块 2 端点错误码；模块 5 状态机懒过期；模块 9 配置/Seed/OD-02 声明 |
| R4（CCR-P2-02） | `review_rounds` 与 `review_tasks` 落库 `deadline_at`（默认可配置 48h，数据库 UTC 时间）；在读待办/提交决定/送审查询时执行**同步懒过期**（不引入后台 Worker）：到期轮次置 `EXPIRED`、未决任务关闭、报价转 `EXPIRED` 退回提交人，后续决定返回 **409 `round_expired`** | 模块 1 列/索引；模块 5 懒过期算法与竞态；模块 2 读/决定/送审触发点 |
| R5（CCR-P2-04） | 每必审岗位在租户内须**恰有 1 名 `active` 成员**，审批人 ≠ 提交人、技术 ≠ 财务；无合格成员或冲突时送审阻断（**422 `no_eligible_approver`**，不创建任何任务），错误文案提示需管理员配置成员；P2 **不新增 admin 角色** | 模块 2 E08 送审校验；模块 4 字段裁剪；模块 5 状态机；模块 7 审计 `review.submitted` 仅成功时写入 |
| R6（CCR-P2-06） | 下载时再次实时鉴权（当前成员 active + 销售角色 + 商机 owner + 当前 `APPROVED`/`DELIVERED` 版本 + 价表/报价有效）；撤权复用 P1 成员停用/改岗（P2 **不新增按文件单独撤权管理端**）；旧版/被替代/驳回/过期文件对销售不可下载，仅保留私有目录供后续审计角色使用 | 模块 1 `artifacts`/`delivery_packages`；模块 2 下载端点；模块 5 状态机；模块 8 授权与旧版规则 |
| R7（CB-6） | T11/T12 仅做后端接口与定价/修订服务，不扩大本波前端人日，D04/D05 页面延后或单列；P2 仅 **T10/T13/T14** 含 `src/pilot/web/**` 前端切片；**Jinja2 依赖与 `uv.lock` 由 `T10-BE` 一次性引入**，T11–T14 不再改锁文件 | 模块 8 页面/模板路由仅覆盖 T10/T13/T14；模块 9 变更清单与岗位分工 |

### 0.1 需 CTO 在门禁 #3 重点核对的 5 项核心变更（摘要）

1. **Schema 增量与非破坏演进（CCR-P2-07）**：新增 12 张表 + 4 张 P1 表增量修改；`review_tasks` 以“新增可空列 + 旧行 PENDING-only 行为保留”方式保证 `tests/integration/test_foundation.py` 与 `tests/integration/test_seed.py`（`==16`）零回归；`idempotency_records` 主键扩展为 `(tenant, actor, operation, route, resource_id, key)`。
2. **P2 同步 API 表面与统一错误码（CCR-P2-08）**：E02–E09 全部端点、请求/响应、权限矩阵、P2 同步 200/201 与 P3 202 演进；统一 E03 缺项口径为 **200 + DRAFT + `missing`/`ask_for`**（422 仅用于字段格式/业务矛盾）。
3. **报价修订 + `content_hash` 规范化（CCR-P2-09）**：稳定 `quote_id` + 单调 `revision`，`base_rev` + `If-Match` 双重前提；给出无歧义 canonical JSON 算法与 OP-001 8% 的 SHA-256 测试向量 `421cf87c889c5dd2d2159612d843ee430fb12ee16d76779cbe2eb532a80ea441`。
4. **审批状态机/懒过期/并发 + C06 口径（CCR-P2-10/11/12/13）**：受派审批人对已结束轮次只读可用（仅 P2 新行），P1 旧行保持 404；技术/财务/销售三视角字段裁剪；统一 C06 `can_submit=true` 表示“政策可提交”，`pending_roles` 表示“当前最新版本尚待的决定岗位（DRAFT 时为应派岗位）”；同步懒过期与首拒/全过/替代竞态；完整审计事件目录与禁止落盘清单。
5. **交付包 4 文件最终口径 + 本地文件/页面契约（CCR-P2-14）**：最终采用 `[QUOTE:html, PROPOSAL:html, CITATIONS:csv, MANIFEST:json]` 一版一包；`PILOT_ARTIFACT_DIR` 默认 `tmp/artifacts`；补齐 T10/T13/T14 的 Jinja2 页面路由、模板文件名、Context 与表单幂等/CSRF 契约；Seed 采用独立 `pilot seed --fixture fixtures/park.json --stage p2`（默认 `--stage p1` 保持 16 行不变）。

### 0.2 通用约定（全模块适用）

- **Base URL**：`/v1`（JSON API）；`/web`（Jinja2 页面，仅 T10/T13/T14）；`/health/live`、`/health/ready` 保持 P1 语义（`src/pilot/api/main.py`）。
- **ID**：`String(128)`，与 P1 一致（`src/pilot/adapters/tables.py`）；`quote_id` 生成后跨 revision 稳定（UUID4 hex/短横线 36 字符或项目自定义均可，≤128）；`tenant_id`、`user_id` 沿用 P1。
- **金额/比率**：数据库 `numeric(18,2)`（金额）、`numeric(9,6)`（比率/quantum）；API 一律十进制字符串；比率输出固定 6 位小数（如 `"0.080000"`、`"0.130000"`、`"0.010000"`），金额输出固定 2 位小数（如 `"353464.00"`）。禁止科学计数法、`NaN`、`Infinity`、负零。
- **时间**：`timestamptz`（UTC）；P2 新增 API 时间字段输出 ISO-8601 UTC 且以 `Z` 结尾（如 `2026-12-31T12:00:00Z`）；判定有效期/超时一律以 PostgreSQL `now()`（UTC）为准，**不信任应用主机时钟**。
- **JSON**：请求体 `extra="forbid"`（P1 `CreateOpportunity` 同风格，`src/pilot/api/opportunities.py`）；未知字段 422 `invalid_request`；响应默认 `omit` 无意义字段？为避免键漂移，P2 新接口响应**固定返回所有定义字段**（nullable 字段返回 `null`，集合返回 `[]`），P1 既有响应保持原字段并只做向后兼容追加。
- **认证**：API 沿用 P1 Bearer JWT（`Authorization: Bearer <token>`，HS256/issuer `opportunity-pilot`/audience `pilot-api`，校验 `sub/tenant_id/iss/aud/iat/exp`，角色/租户来自实时 `memberships`，`src/pilot/api/identity.py`、`tests/unit/test_identity.py`）。`/web/**` 使用同一 JWT，来源为 cookie `pilot_access_token` 或 Bearer 头（详见模块 8.4）。P2 仍**不提供登录或发令牌接口**（`docs/04-api/README.md`）。
- **追踪/错误包络**：所有响应带 `X-Trace-ID`；错误体固定 `{"code","message","trace_id","retryable","field_errors"}`；401 带 `WWW-Authenticate: Bearer`；不返回堆栈、SQL、原始输入、令牌、文件路径、客户原话（`src/pilot/api/responses.py`、`docs/04-api/README.md`）。
- **权限错误口径**（`docs/02-architecture/02-V0.1-decisions.md` 统一口径）：401 身份无效；403 已认证但成员停用/角色无权/动作越权/自审；404 对象不可见（跨租户、非本人、非受派、旧版 artifact 等，隐藏存在性）；409 状态/幂等/领域冲突；412 版本/内容摘要前提失配；422 字段或业务规则校验失败；503 依赖不可用（`retryable=true`）。
- **P2 同步与 P3 演进**：依据 `docs/01-design.md` 第 294 行，P2 端点**同步完成并直接返回 200/201 与实际结果**；P3 将慢操作（matches/proposals/reviews/artifacts 等）切换为 202 + `run_id`/查询地址，并新增 SSE；P2 响应不返回 `run_id`，本契约保留 `review_rounds`/`quotes` 等业务主键以便 P3 挂接 `run_id`（P3 另行 CCR，不在本包批准范围）。

---

## 模块 1 · CCR-P2-07 数据库 Schema 与迁移 `0003` 契约

> 文件：拟新增 `migrations/versions/0003_p2_sales_loop.py`（`revision = "0003_p2_sales_loop"`, `down_revision = "0002_tenant_foundation"`），同步修改 `src/pilot/adapters/tables.py`；`migrations/env.py`、`0001_enable_vector.py`、`0002_tenant_foundation.py` 不改。所有复合外键目标均为父表 `(tenant_id, ...)` 的唯一/主键约束；P1 已确立“租户复合外键 + 应用层范围过滤，未启用 RLS”（`docs/03-database/README.md`、`migrations/versions/0002_tenant_foundation.py`）。所有新表含 `tenant_id` 与 `created_at`（`docs/01-design.md` §03）。

### 1.1 P1 表增量变更（非破坏）

#### (1) `opportunities`（扩展）

| 列 | 类型 | 可空 | 默认 | 说明 |
|---|---|---|---|---|
| `updated_at` | `timestamptz` | NOT NULL | `now()` | 每次需求确认/报价创建/修订/状态变化更新；索引用 |
| 既有列全部保留 | 见 `0002_tenant_foundation.py` | — | — | `tenant_id,id,account_id,owner_id,title,budget_incl_tax numeric(18,2),currency,status,row_version,created_at` |

新增索引（保留 P1 `ix_opportunities_owner` 不删，避免 P1 回归）：
- `ix_opportunities_account_history (tenant_id, account_id, updated_at DESC, id)`（客户历史页 `GET /v1/opportunities?account_id=`）。
- `ix_opportunities_owner_updated (tenant_id, owner_id, status, updated_at DESC)`（对应 `docs/01-design.md §03` 设计索引；与 P1 旧索引并存）。
- Check 约束保持 P1 `ck_opportunity_budget`、`ck_opportunity_version` 不变。

#### (2) `audit_events`（扩展）

| 列 | 类型 | 可空 | 默认 | 说明 |
|---|---|---|---|---|
| `details` | `jsonb` | NOT NULL | `'{}'::jsonb` | 结构化事件详情；键白名单见模块 7；P1 现有插入（`src/pilot/application/opportunities.py`、`tests/integration/test_seed.py`）不传该列仍成功 |

- Check：`ck_audit_details_object CHECK (jsonb_typeof(details) = 'object')`（P1 默认 `'{}'` 满足）。
- 索引：新增 `ix_audit_events_resource (tenant_id, resource_id, created_at)`；保留 `ix_audit_events_trace`。
- P1 既有 7 列与 `id` Identity 不变；审计只追加（应用层禁止 UPDATE/DELETE；不新增触发器，按 `docs/03-database/README.md` 权限模型约束）。

#### (3) `idempotency_records`（主键扩展）

| 列 | 类型 | 可空 | 默认 | 说明 |
|---|---|---|---|---|
| `route` | `varchar(256)` | NOT NULL | `''` | FastAPI 路由模板，如 `/v1/opportunities/{opportunity_id}/quotes`；P1 既有行/旧语义默认空串 |
| `resource_id` | `varchar(128)` | NOT NULL | `''` | 路径资源 ID（如 `opportunity_id`/`quote_id`/`task_id`）；集合级或 P1 既有行用 `''` 或 `'-'`（统一见模块 6） |

- 删除 P1 默认主键 `idempotency_records_pkey` `(tenant_id, actor_id, operation, key)`；新建 `pk_idempotency_records (tenant_id, actor_id, operation, route, resource_id, key)`。
- 其余列保留：`request_hash varchar(128) NOT NULL`、`response_json jsonb NULL`、`status_code integer NULL`、`created_at timestamptz NOT NULL DEFAULT now()`；保留 FK `(tenant_id, actor_id)`→`memberships`。
- `operation` 常量与 `route`/`resource_id` 取值见模块 6；P1 `opportunity.create` 行的 `route='/v1/opportunities'`, `resource_id='-'`。

#### (4) `review_tasks`（P1 桩表非破坏演进）

P1 现有列（**全部保留，不改类型/可空/默认**）：`tenant_id varchar(128) NOT NULL`、`id varchar(128) NOT NULL`、`opportunity_id varchar(128) NOT NULL`、`assignee_id varchar(128) NOT NULL`、`status varchar(32) NOT NULL DEFAULT 'PENDING'`；PK `(tenant_id, id)`；FK `(tenant_id, opportunity_id)`→`opportunities`、`(tenant_id, assignee_id)`→`memberships`；索引 `ix_review_tasks_assignee (tenant_id, assignee_id, status)`。

新增列（**全部允许 NULL（除 `created_at`/`row_version` 带安全默认）**，保证 P1 测试直接 5 列插入成功）：

| 列 | 类型 | 可空 | 默认 | 说明 |
|---|---|---|---|---|
| `round_id` | `varchar(128)` | NULL | NULL | P2 任务绑定 `review_rounds.id`；P1 旧行/测试行为 NULL |
| `quote_id` | `varchar(128)` | NULL | NULL | 对应报价稳定 ID |
| `quote_rev` | `integer` | NULL | NULL | 对应报价 revision |
| `required_role` | `varchar(32)` | NULL | NULL | `technical` / `finance`（P2 行必填；P1 行 NULL） |
| `content_hash` | `char(64)` | NULL | NULL | 与轮次/报价一致的 SHA-256 hex |
| `deadline_at` | `timestamptz` | NULL | NULL | 任务截止时间（= round.deadline_at） |
| `decided_at` | `timestamptz` | NULL | NULL | 决定写入时间 |
| `created_at` | `timestamptz` | NOT NULL | `now()` | P1 插入未显式提供也自动填充 |
| `row_version` | `integer` | NOT NULL | `1` | `CHECK (row_version >= 1)` |

新增约束/索引：
- `ck_review_tasks_status`: `status IN ('PENDING','APPROVED','REJECTED','EXPIRED','CANCELLED')`（P1 测试插入 `'PENDING'`/更新 `'APPROVED'` 均合法）。
- `ck_review_tasks_p2_fields`: `round_id IS NULL OR (quote_id IS NOT NULL AND quote_rev IS NOT NULL AND required_role IN ('technical','finance') AND content_hash IS NOT NULL AND deadline_at IS NOT NULL)`。
- `ck_review_tasks_role`: `required_role IS NULL OR required_role IN ('technical','finance')`。
- FK `(tenant_id, round_id)`→`review_rounds(tenant_id, id)`（`ON DELETE RESTRICT`；NULL 时 PostgreSQL 自动通过）。
- FK `(tenant_id, quote_id, quote_rev)`→`quotes(tenant_id, id, rev)`（NULL 时通过）。
- **部分唯一索引**：`uq_review_tasks_round_role ON review_tasks (tenant_id, round_id, required_role) WHERE round_id IS NOT NULL`（每轮每岗位一项任务；P1 旧行 NULL 不参与）。
- 索引：保留 `ix_review_tasks_assignee`；新增 `ix_review_tasks_round (tenant_id, round_id)`、`ix_review_tasks_deadline (tenant_id, status, deadline_at)`（懒过期扫描/列表）。

**P1 兼容行为（必须保持不回归）**：
- `tests/integration/test_foundation.py::test_review_approvers_are_scoped_to_their_own_task` 仅插入 5 列旧行、后将 `status` 更新为 `'APPROVED'`、并断言**关闭后 GET `/v1/review-tasks/{id}` 返回 404、且技术 GET `/v1/opportunities/{id}` 返回 404**。因此：
  1. `GET /v1/opportunities/{id}` 的 `visible()` 保持 P1 语义不变：技术/财务仅在与同一商机关联且 `review_tasks.status='PENDING'` 且受派本人时可读商机（`src/pilot/application/opportunities.py::visible`）。
  2. `GET /v1/review-tasks/{id}`：**P1 旧行（`round_id IS NULL`）**继续要求 `role IN ('technical','finance') AND assignee_id=actor AND status='PENDING'`，关闭返回 404；**P2 行（`round_id IS NOT NULL`）**允许受派人在轮次结束后读取只读快照（200），决定/动作仍按状态机拒绝（详见模块 4/5）。这条迁移边界同时满足 `docs/05-ui-design/01-操作路径.md`“旧轮次变只读”和 P1 测试零回归。
- P1 旧行 `status` 可为 P1 的既有值（当前测试用 `PENDING/APPROVED`）；不新增 NOT NULL 列、不删除 P1 列/索引。

### 1.2 P2 新增表（完整定义）

> 通用：所有 `tenant_id` 为 `varchar(128) NOT NULL`；主键均含 `tenant_id`；所有 `FK` 均为 `ON DELETE RESTRICT`（默认）；时间默认 `now()`；`jsonb` 列应用层校验形状；以下列出的 Check 名均需在 Alembic 明确命名。

#### 1.2.1 `opportunity_messages`（E01/E02 原话）

| 列 | 类型 | 可空 | 默认 |
|---|---|---|---|
| `tenant_id`, `id` | `varchar(128)` | NOT NULL | — |
| `opportunity_id` | `varchar(128)` | NOT NULL | — |
| `body` | `text` | NOT NULL | — |
| `created_by` | `varchar(128)` | NOT NULL | — |
| `created_at` | `timestamptz` | NOT NULL | `now()` |

- PK `(tenant_id, id)`；唯一 `(tenant_id, opportunity_id, id)`（便于复合引用/按商机查；与 PK 不冲突）。
- FK `(tenant_id, opportunity_id)`→`opportunities(tenant_id, id)`；FK `(tenant_id, created_by)`→`memberships(tenant_id, user_id)`。
- Check `ck_opportunity_messages_body_length`: `char_length(body) BETWEEN 1 AND 4000`。
- 索引 `ix_opportunity_messages_opportunity (tenant_id, opportunity_id, created_at)`；只追加不可变（无 UPDATE 接口）。

#### 1.2.2 `requirements`（E02/E03 需求版本，只追加）

| 列 | 类型 | 可空 | 默认 |
|---|---|---|---|
| `tenant_id`, `id` | `varchar(128)` | NOT NULL | — |
| `opportunity_id` | `varchar(128)` | NOT NULL | — |
| `rev` | `integer` | NOT NULL | — |
| `base_rev` | `integer` | NULL | NULL |
| `status` | `varchar(16)` | NOT NULL | `'DRAFT'` |
| `fields` | `jsonb` | NOT NULL | — |
| `missing` | `jsonb` | NOT NULL | `'[]'::jsonb` |
| `source_refs` | `jsonb` | NOT NULL | `'[]'::jsonb` |
| `confirmed_by` | `varchar(128)` | NULL | NULL |
| `confirmed_at` | `timestamptz` | NULL | NULL |
| `created_by` | `varchar(128)` | NOT NULL | — |
| `created_at` | `timestamptz` | NOT NULL | `now()` |

- PK `(tenant_id, id)`；唯一 `uq_requirements_opportunity_rev (tenant_id, opportunity_id, rev)`。
- FK `(tenant_id, opportunity_id)`→`opportunities(tenant_id, id)`；FK `(tenant_id, created_by)`、`(tenant_id, confirmed_by)`→`memberships`。
- Check：
  - `ck_requirements_rev`: `rev >= 1`。
  - `ck_requirements_base`: `(rev = 1 AND base_rev IS NULL) OR (rev > 1 AND base_rev = rev - 1)`。
  - `ck_requirements_status`: `status IN ('DRAFT','CONFIRMED')`。
  - `ck_requirements_confirmed`: `(status = 'CONFIRMED' AND confirmed_by IS NOT NULL AND confirmed_at IS NOT NULL) OR (status = 'DRAFT' AND confirmed_by IS NULL AND confirmed_at IS NULL)`。
  - `ck_requirements_json`: `jsonb_typeof(fields)='object' AND jsonb_typeof(missing)='array' AND jsonb_typeof(source_refs)='array'`。
- 索引 `ix_requirements_latest (tenant_id, opportunity_id, rev DESC)`；行只追加，不 UPDATE/DELETE。

`fields` 规范对象（API 层校验，缺键等价 null）：
```json
{
  "site_readers": [80, 80, 80],
  "readers_total": 240,
  "budget_incl_tax": "360000.00",
  "currency": "CNY",
  "needs_platform": true,
  "needs_install": true,
  "discount_requested": "0.080000"
}
```
- `site_readers`: `null` 或长度 1–100 的正整数数组（每项 `1..1000000`，JSON 整数）；显式 `[]` 视为格式非法 422（不是“缺项”）；`null` 表示未知（C03）。
- `readers_total`: `null` 或 `1..100000000` 整数；若与 `site_readers` 同时非空且 `sum(site_readers) != readers_total` → 422 `site_total_mismatch`；若 `site_readers` 为空则必填项缺 `site_readers`。
- `budget_incl_tax`: `null` 或十进制字符串（非负、≤16 位整数、≤2 位小数，同 P1 正则 `^(0|[1-9][0-9]{0,15})(\.[0-9]{1,2})?$`）。
- `currency`: `null` 或 `"CNY"`（P2 仅 CNY）。
- `needs_platform` / `needs_install`: `null` 或 bool。
- `discount_requested`: `null` 或十进制字符串 `0`–`0.10`、≤6 位小数（`^(0|0\.[0-9]{1,6}|1\.0{1,6})$` 风格；`> 0.10` 在 E02 草稿与 E03 确认均直接返回 **422 `discount_out_of_range`** 拒绝入库，不生成草稿/版本，严格遵循 R2/SSOT 不变量 4）。
- `source_refs`: 数组，每项 `{"message_id": str, "field": str, "span": str|null}`；`message_id` 必须属于该 opportunity 的 `opportunity_messages`（不存在 → 422 `invalid_request` `field_errors:["source_refs"]`）。
- 确认必填字段固定顺序：`["site_readers","budget_incl_tax","currency","needs_platform","needs_install","discount_requested"]`；`missing` 为其中值为 `null` 的字段按此顺序排列；`ask_for` 在 API 输出中等于 `missing`（满足 C03 `ask_for=["site_readers"]`）。

#### 1.2.3 `products`（固定目录，T10/11 Seed）

| 列 | 类型 | 可空 | 默认 |
|---|---|---|---|
| `tenant_id` | `varchar(128)` | NOT NULL | — |
| `sku` | `varchar(64)` | NOT NULL | — |
| `name` | `text` | NOT NULL | — |
| `unit` | `varchar(32)` | NOT NULL | — |
| `capacity_per_controller` | `integer` | NULL | NULL |
| `active` | `boolean` | NOT NULL | `true` |
| `created_at` | `timestamptz` | NOT NULL | `now()` |

- PK `(tenant_id, sku)`；Check `ck_products_capacity`: `capacity_per_controller IS NULL OR capacity_per_controller > 0`。
- P2 Seed 4 行：`READER` 门禁读头/个/null；`CTRL` 控制器/台/`20`；`PLATFORM` 统一管理平台/套/null；`INSTALL` 安装调试/项/null（见模块 9）。

#### 1.2.4 `price_books` / `price_items`（冻结价表 PL-01，T11/T12）

`price_books`：

| 列 | 类型 | 可空 | 默认 |
|---|---|---|---|
| `tenant_id`, `id` | `varchar(128)` | NOT NULL | — |
| `currency` | `varchar(3)` | NOT NULL | `'CNY'` |
| `tax_rate` | `numeric(9,6)` | NOT NULL | — |
| `rounding` | `varchar(16)` | NOT NULL | `'ROUND_HALF_UP'` |
| `quantum` | `numeric(9,6)` | NOT NULL | `0.010000` |
| `effective_from` | `timestamptz` | NOT NULL | — |
| `effective_to` | `timestamptz` | NOT NULL | — |
| `created_at` | `timestamptz` | NOT NULL | `now()` |

- PK `(tenant_id, id)`（`id` 即 `price_version`，如 `PL-01`）。
- Check：`ck_price_books_currency CHECK (currency = 'CNY')`；`ck_price_books_tax CHECK (tax_rate >= 0 AND tax_rate <= 1)`；`ck_price_books_rounding CHECK (rounding = 'ROUND_HALF_UP')`；`ck_price_books_quantum CHECK (quantum > 0)`；`ck_price_books_window CHECK (effective_to > effective_from)`。
- 索引 `ix_price_books_window (tenant_id, effective_from, effective_to)`；价表行创建后不原地改价，新版本新建 `id`（P2 仅 `PL-01`）。

`price_items`：

| 列 | 类型 | 可空 | 默认 |
|---|---|---|---|
| `tenant_id`, `price_book_id` | `varchar(128)` | NOT NULL | — |
| `sku` | `varchar(64)` | NOT NULL | — |
| `unit_price_excl_tax` | `numeric(18,2)` | NOT NULL | — |
| `created_at` | `timestamptz` | NOT NULL | `now()` |

- PK `(tenant_id, price_book_id, sku)`；Check `ck_price_items_price CHECK (unit_price_excl_tax >= 0)`。
- FK `(tenant_id, price_book_id)`→`price_books(tenant_id, id)`；FK `(tenant_id, sku)`→`products(tenant_id, sku)`。

#### 1.2.5 `product_matches` / `proposals`（E04/E05）

`product_matches`：

| 列 | 类型 | 可空 | 默认 |
|---|---|---|---|
| `tenant_id`, `id` | `varchar(128)` | NOT NULL | — |
| `opportunity_id` | `varchar(128)` | NOT NULL | — |
| `requirement_rev` | `integer` | NOT NULL | — |
| `release_id` | `varchar(64)` | NOT NULL | — |
| `capacity_result` | `jsonb` | NOT NULL | — |
| `dependency_path` | `jsonb` | NOT NULL | — |
| `unknowns` | `jsonb` | NOT NULL | `'[]'::jsonb` |
| `created_by` | `varchar(128)` | NOT NULL | — |
| `created_at` | `timestamptz` | NOT NULL | `now()` |

- PK `(tenant_id, id)`；唯一 `uq_product_matches_requirement (tenant_id, opportunity_id, requirement_rev)`。
- FK `(tenant_id, opportunity_id, requirement_rev)`→`requirements(tenant_id, opportunity_id, rev)`；FK `(tenant_id, created_by)`→`memberships`。
- Check `ck_product_matches_json`: `jsonb_typeof(capacity_result)='object' AND jsonb_typeof(dependency_path)='array' AND jsonb_typeof(unknowns)='array'`。
- Check `ck_product_matches_release`: `release_id = 'K1'`（P2 固定证据版本；P5/P6 接真实发布后迁移扩展）。

`proposals`：

| 列 | 类型 | 可空 | 默认 |
|---|---|---|---|
| `tenant_id`, `id` | `varchar(128)` | NOT NULL | — |
| `opportunity_id` | `varchar(128)` | NOT NULL | — |
| `rev` | `integer` | NOT NULL | `1` |
| `match_id` | `varchar(128)` | NOT NULL | — |
| `requirement_rev` | `integer` | NOT NULL | — |
| `release_id` | `varchar(64)` | NOT NULL | — |
| `lines` | `jsonb` | NOT NULL | — |
| `citations` | `jsonb` | NOT NULL | — |
| `created_by` | `varchar(128)` | NOT NULL | — |
| `created_at` | `timestamptz` | NOT NULL | `now()` |

- PK `(tenant_id, id)`；唯一 `uq_proposals_requirement (tenant_id, opportunity_id, requirement_rev)`（P2 一需求版本仅一份模板方案）；唯一 `uq_proposals_rev (tenant_id, opportunity_id, rev)`；Check `ck_proposals_rev CHECK (rev = 1)`（P2 固定 rev=1；未来多方案另 CCR）。
- FK `(tenant_id, match_id)`→`product_matches(tenant_id, id)`；FK `(tenant_id, opportunity_id, requirement_rev)`→`requirements(tenant_id, opportunity_id, rev)`；FK `(tenant_id, created_by)`→`memberships`。
- Check `ck_proposals_json`: `jsonb_typeof(lines)='array' AND jsonb_typeof(citations)='array'`。

#### 1.2.6 `quotes` / `quote_lines`（报价快照，核心）

`quotes`（每行 = 一个报价版本；同一 `(tenant_id,id)` 跨 `rev` 稳定）：

| 列 | 类型 | 可空 | 默认 | 说明 |
|---|---|---|---|---|
| `tenant_id` | `varchar(128)` | NOT NULL | — | |
| `id` | `varchar(128)` | NOT NULL | — | 稳定 `quote_id`（跨 revision 不变） |
| `rev` | `integer` | NOT NULL | — | 单调 `revision`（1 起） |
| `base_rev` | `integer` | NULL | NULL | 修订基线；rev=1 为 NULL |
| `opportunity_id` | `varchar(128)` | NOT NULL | — | |
| `status` | `varchar(16)` | NOT NULL | `'DRAFT'` | 状态机见模块 5 |
| `requirement_rev` | `integer` | NOT NULL | — | 冻结的需求版本引用 |
| `proposal_rev` | `integer` | NOT NULL | — | 冻结的方案版本引用（P2 恒 1） |
| `match_id` | `varchar(128)` | NOT NULL | — | 冻结的匹配引用 |
| `price_book_id` | `varchar(128)` | NOT NULL | — | 冻结价表版本（`PL-01`） |
| `release_id` | `varchar(64)` | NOT NULL | — | 冻结知识发布号（`K1`） |
| `approval_policy_version` | `varchar(64)` | NOT NULL | `'P2-AP-1'` | 合成审批策略版本常量 |
| `template_version` | `varchar(64)` | NOT NULL | `'P2-TPL-1'` | 交付模板版本常量 |
| `currency` | `varchar(3)` | NOT NULL | `'CNY'` | |
| `budget_incl_tax` | `numeric(18,2)` | NOT NULL | — | 快照预算（来自需求/商机） |
| `discount_rate` | `numeric(9,6)` | NOT NULL | — | 0–0.10（含端点） |
| `tax_rate` | `numeric(9,6)` | NOT NULL | — | 快照税率（PL-01 `0.130000`） |
| `rounding` | `varchar(16)` | NOT NULL | `'ROUND_HALF_UP'` | |
| `quantum` | `numeric(9,6)` | NOT NULL | `0.010000` | |
| `subtotal_excl_tax` | `numeric(18,2)` | NOT NULL | — | 折前未税合计（`sum(unit*qty)`） |
| `net_total` | `numeric(18,2)` | NOT NULL | — | 折后未税合计 |
| `tax_total` | `numeric(18,2)` | NOT NULL | — | 税额合计 |
| `gross_total` | `numeric(18,2)` | NOT NULL | — | 含税合计 |
| `over_budget_by` | `numeric(18,2)` | NOT NULL | `0.00` | `GREATEST(gross_total - budget_incl_tax, 0)` |
| `can_submit` | `boolean` | NOT NULL | — | `blockers` 为空且无政策阻断时为 true |
| `blockers` | `jsonb` | NOT NULL | `'[]'::jsonb` | 结构见下 |
| `required_roles` | `jsonb` | NOT NULL | — | 固定顺序 `["technical"]` 或 `["technical","finance"]` |
| `content_hash` | `char(64)` | NOT NULL | — | 规范算法见模块 3；小写 hex |
| `valid_until` | `timestamptz` | NOT NULL | — | 创建/修订时由数据库时间 + 可配置演示天数生成 |
| `change_reason` | `text` | NULL | NULL | rev=1 为 NULL；rev>1 必填（1–200 字符，trim 后） |
| `submitted_by` | `varchar(128)` | NULL | NULL | 最近一次送审的销售 ID |
| `submitted_at` | `timestamptz` | NULL | NULL | 最近一次送审时间 |
| `superseded_by_rev` | `integer` | NULL | NULL | 被新版本替代时置 `rev+1`（`docs/02-architecture/02-V0.1-decisions.md` “保留旧版本及理由”） |
| `created_by` | `varchar(128)` | NOT NULL | — | |
| `created_at` | `timestamptz` | NOT NULL | `now()` | |
| `updated_at` | `timestamptz` | NOT NULL | `now()` | |
| `row_version` | `integer` | NOT NULL | `1` | `ETag` 并发令牌；任何 UPDATE +1 |

- PK `(tenant_id, id, rev)`。
- 唯一 `uq_quotes_opportunity_rev (tenant_id, opportunity_id, rev)`（商机内 revision 单调唯一，同时阻止并发创建两条 rev=1；保证一商机仅一条报价链）。
- 部分唯一索引 `uq_quotes_one_active_per_opportunity ON quotes (tenant_id, opportunity_id) WHERE status IN ('DRAFT','IN_REVIEW','APPROVED')`（一商机最多一个活动版本；修订事务内先将旧版转 `SUPERSEDED` 再插入新 `DRAFT`；`REJECTED/EXPIRED` 为终态不占位，支持重提新版本；`DELIVERED` 为终态）。
- Check：
  - `ck_quotes_rev`: `rev >= 1`。
  - `ck_quotes_base_rev`: `(rev = 1 AND base_rev IS NULL) OR (rev > 1 AND base_rev = rev - 1)`。
  - `ck_quotes_status`: `status IN ('DRAFT','IN_REVIEW','APPROVED','DELIVERED','REJECTED','EXPIRED','SUPERSEDED','CANCELLED')`。
  - `ck_quotes_discount_range`: `discount_rate >= 0 AND discount_rate <= 0.10`。
  - `ck_quotes_tax_rate`: `tax_rate >= 0 AND tax_rate <= 1`。
  - `ck_quotes_quantum`: `quantum > 0`。
  - `ck_quotes_currency`: `currency = 'CNY'`。
  - `ck_quotes_rounding`: `rounding = 'ROUND_HALF_UP'`。
  - `ck_quotes_amounts`: `subtotal_excl_tax >= 0 AND net_total >= 0 AND tax_total >= 0 AND gross_total >= 0 AND gross_total = net_total + tax_total`。
  - `ck_quotes_over_budget`: `over_budget_by >= 0 AND ((gross_total <= budget_incl_tax AND over_budget_by = 0) OR (gross_total > budget_incl_tax AND over_budget_by = gross_total - budget_incl_tax))`。
  - `ck_quotes_content_hash`: `content_hash ~ '^[0-9a-f]{64}$'`。
  - `ck_quotes_required_roles`: `jsonb_typeof(required_roles)='array' AND required_roles IN ('["technical"]'::jsonb, '["technical","finance"]'::jsonb)`。
  - `ck_quotes_blockers`: `jsonb_typeof(blockers)='array'`。
  - `ck_quotes_change_reason`: `(rev = 1 AND change_reason IS NULL) OR (rev > 1 AND change_reason IS NOT NULL AND char_length(btrim(change_reason)) BETWEEN 1 AND 200)`。
  - `ck_quotes_submitted`: `(submitted_by IS NULL) = (submitted_at IS NULL)`。
  - `ck_quotes_superseded`: `superseded_by_rev IS NULL OR superseded_by_rev = rev + 1`。
  - `ck_quotes_validity`: `valid_until > created_at`。
  - `ck_quotes_row_version`: `row_version >= 1`。
- FK：`(tenant_id, opportunity_id)`→`opportunities(tenant_id, id)`；`(tenant_id, opportunity_id, requirement_rev)`→`requirements(tenant_id, opportunity_id, rev)`；`(tenant_id, opportunity_id, proposal_rev)`→`proposals(tenant_id, opportunity_id, rev)`；`(tenant_id, match_id)`→`product_matches(tenant_id, id)`；`(tenant_id, price_book_id)`→`price_books(tenant_id, id)`；`(tenant_id, created_by)`、`(tenant_id, submitted_by)`→`memberships`。
- 索引：`ix_quotes_opportunity_latest (tenant_id, opportunity_id, rev DESC)`；`ix_quotes_status_validity (tenant_id, status, valid_until)`（懒过期扫描）；`ix_quotes_content_hash (tenant_id, content_hash)`。
- `blockers` JSONB 元素契约：
  ```json
  [{"code": "over_budget", "message": "超出预算 4990.00 元，禁止送审。", "over_budget_by": "4990.00"}]
  ```
  P2 唯一允许的 blocker `code` 为 `over_budget`；无阻断时 `[]`；`can_submit = (blockers == [])`（在 0–10% 合法折扣与已确认需求前提下；审批人配置问题在送审时另行 422 `no_eligible_approver`，不写入 `blockers`）。

`quote_lines`：

| 列 | 类型 | 可空 | 默认 |
|---|---|---|---|
| `tenant_id`, `quote_id` | `varchar(128)` | NOT NULL | — |
| `quote_rev` | `integer` | NOT NULL | — |
| `line_no` | `integer` | NOT NULL | — |
| `sku` | `varchar(64)` | NOT NULL | — |
| `name` | `text` | NOT NULL | — |
| `qty` | `integer` | NOT NULL | — |
| `unit_price_excl_tax` | `numeric(18,2)` | NOT NULL | — |
| `line_subtotal_excl_tax` | `numeric(18,2)` | NOT NULL | — |
| `net` | `numeric(18,2)` | NOT NULL | — |
| `tax` | `numeric(18,2)` | NOT NULL | — |
| `gross` | `numeric(18,2)` | NOT NULL | — |

- PK `(tenant_id, quote_id, quote_rev, line_no)`；唯一 `uq_quote_lines_sku (tenant_id, quote_id, quote_rev, sku)`。
- FK `(tenant_id, quote_id, quote_rev)`→`quotes(tenant_id, id, rev)`。
- Check：`ck_quote_lines_qty CHECK (qty > 0)`；`ck_quote_lines_amounts CHECK (unit_price_excl_tax >= 0 AND line_subtotal_excl_tax = unit_price_excl_tax * qty AND net >= 0 AND tax >= 0 AND gross = net + tax)`；`ck_quote_lines_line_no CHECK (line_no >= 1)`。
- 行顺序固定：`line_no=1 READER`（`qty=sum(site_readers)`）、`2 CTRL`（`qty=sum(ceil(site_readers/20))`）、`3 PLATFORM`（`needs_platform=true` 时 `qty=1`，否则整行省略）、`4 INSTALL`（`needs_install=true` 时 `qty=1`，否则整行省略）；`tax_rate` 取 `quotes.tax_rate`，逐行计算见模块 3。

#### 1.2.7 `review_rounds`（E08 审批轮次）

| 列 | 类型 | 可空 | 默认 |
|---|---|---|---|
| `tenant_id`, `id` | `varchar(128)` | NOT NULL | — |
| `quote_id` | `varchar(128)` | NOT NULL | — |
| `quote_rev` | `integer` | NOT NULL | — |
| `round_no` | `integer` | NOT NULL | — |
| `subject_type` | `varchar(16)` | NOT NULL | `'QUOTE'` |
| `subject_id` | `varchar(128)` | NOT NULL | — |
| `subject_rev` | `integer` | NOT NULL | — |
| `content_hash` | `char(64)` | NOT NULL | — |
| `approval_policy_version` | `varchar(64)` | NOT NULL | — |
| `required_roles` | `jsonb` | NOT NULL | — |
| `status` | `varchar(16)` | NOT NULL | `'PENDING'` |
| `submitted_by` | `varchar(128)` | NOT NULL | — |
| `deadline_at` | `timestamptz` | NOT NULL | — |
| `resolved_at` | `timestamptz` | NULL | NULL |
| `row_version` | `integer` | NOT NULL | `1` |
| `created_at` | `timestamptz` | NOT NULL | `now()` |
| `updated_at` | `timestamptz` | NOT NULL | `now()` |

- PK `(tenant_id, id)`；唯一 `uq_review_rounds_quote_round (tenant_id, quote_id, quote_rev, round_no)`。
- **部分唯一索引** `uq_review_rounds_one_pending ON review_rounds (tenant_id, quote_id, quote_rev) WHERE status = 'PENDING'`（每版本最多一个活动轮次）。
- FK：`(tenant_id, quote_id, quote_rev)`→`quotes(tenant_id, id, rev)`；`(tenant_id, submitted_by)`→`memberships`。
- Check：`ck_review_rounds_subject CHECK (subject_type = 'QUOTE' AND subject_id = quote_id AND subject_rev = quote_rev)`；`ck_review_rounds_status CHECK (status IN ('PENDING','APPROVED','REJECTED','EXPIRED','CANCELLED'))`；`ck_review_rounds_hash CHECK (content_hash ~ '^[0-9a-f]{64}$')`；`ck_review_rounds_required_roles CHECK (jsonb_typeof(required_roles)='array')`；`ck_review_rounds_round_no CHECK (round_no >= 1)`；`ck_review_rounds_deadline CHECK (deadline_at > created_at)`；`ck_review_rounds_resolved CHECK ((status = 'PENDING' AND resolved_at IS NULL) OR (status <> 'PENDING' AND resolved_at IS NOT NULL))`；`ck_review_rounds_row_version CHECK (row_version >= 1)`。
- 索引 `ix_review_rounds_pending_deadline (tenant_id, status, deadline_at)`（懒过期扫描）；`ix_review_rounds_quote (tenant_id, quote_id, quote_rev, round_no DESC)`。
- `deadline_at` 生成：送审事务内取数据库 `now()` + `make_interval(hours => PILOT_REVIEW_DEADLINE_HOURS)`（默认 48）。`round_no` = 同一 `(quote_id, quote_rev)` 已有最大 round_no + 1（P2 正常仅 1；修订后新版本 rev 变化，旧版轮次 CANCELLED）。

#### 1.2.8 `review_decisions`（E08 决定，只追加）

| 列 | 类型 | 可空 | 默认 |
|---|---|---|---|
| `tenant_id`, `id` | `varchar(128)` | NOT NULL | — |
| `round_id` | `varchar(128)` | NOT NULL | — |
| `task_id` | `varchar(128)` | NOT NULL | — |
| `quote_id` | `varchar(128)` | NOT NULL | — |
| `quote_rev` | `integer` | NOT NULL | — |
| `actor_id` | `varchar(128)` | NOT NULL | — |
| `role` | `varchar(32)` | NOT NULL | — |
| `verdict` | `varchar(8)` | NOT NULL | — |
| `reason` | `text` | NULL | NULL |
| `content_hash` | `char(64)` | NOT NULL | — |
| `event_key` | `varchar(128)` | NULL | NULL |
| `trace_id` | `varchar(128)` | NOT NULL | — |
| `decided_at` | `timestamptz` | NOT NULL | `now()` |
| `created_at` | `timestamptz` | NOT NULL | `now()` |

- PK `(tenant_id, id)`；**唯一** `uq_review_decisions_task (tenant_id, task_id)`（每任务一条最终决定）；**唯一** `uq_review_decisions_round_role (tenant_id, round_id, role)`（每轮每岗位仅一决定）；唯一 `uq_review_decisions_event_key (tenant_id, event_key) WHERE event_key IS NOT NULL`（预留给 P3 回调事件键）。
- FK：`(tenant_id, round_id)`→`review_rounds`；`(tenant_id, task_id)`→`review_tasks(tenant_id, id)`；`(tenant_id, quote_id, quote_rev)`→`quotes`；`(tenant_id, actor_id)`→`memberships`。
- Check：`ck_review_decisions_role CHECK (role IN ('technical','finance'))`；`ck_review_decisions_verdict CHECK (verdict IN ('APPROVE','REJECT'))`；`ck_review_decisions_hash CHECK (content_hash ~ '^[0-9a-f]{64}$')`；`ck_review_decisions_reject_reason CHECK (verdict <> 'REJECT' OR (reason IS NOT NULL AND char_length(btrim(reason)) BETWEEN 1 AND 100))`；`ck_review_decisions_reason_length CHECK (reason IS NULL OR char_length(reason) <= 100)`。
- 索引 `ix_review_decisions_round (tenant_id, round_id, decided_at)`。
- 自审与互异：`actor_id` 不得等于 `round.submitted_by` / `opportunities.owner_id`，且同一轮 `technical`/`finance` 的 `actor_id` 必须不同；由应用事务 + 测试强制（跨表约束不由简单 Check 表达，必要时后续增加触发器但不在 0003 首版引入）。

#### 1.2.9 `delivery_packages` / `artifacts`（E09）

`delivery_packages`：

| 列 | 类型 | 可空 | 默认 |
|---|---|---|---|
| `tenant_id`, `id` | `varchar(128)` | NOT NULL | — |
| `quote_id` | `varchar(128)` | NOT NULL | — |
| `quote_rev` | `integer` | NOT NULL | — |
| `content_hash` | `char(64)` | NOT NULL | — |
| `status` | `varchar(16)` | NOT NULL | `'FORMAL'` |
| `manifest` | `jsonb` | NOT NULL | — |
| `requested_by` | `varchar(128)` | NOT NULL | — |
| `generated_by` | `varchar(128)` | NOT NULL | — |
| `generated_at` | `timestamptz` | NOT NULL | `now()` |
| `created_at` | `timestamptz` | NOT NULL | `now()` |

- PK `(tenant_id, id)`；唯一 `uq_delivery_packages_quote_rev (tenant_id, quote_id, quote_rev)`（P2 一版本一正式包；`delivery_count` 按包计数，SSOT 不变量 6 “交付包可含多个文件”）。
- FK `(tenant_id, quote_id, quote_rev)`→`quotes`；FK `(tenant_id, requested_by)`、`(tenant_id, generated_by)`→`memberships`。
- Check `ck_delivery_packages_status CHECK (status IN ('STAGING','FORMAL','FAILED'))`（P2 对外仅暴露 FORMAL；STAGING/FAILED 为未来预留，P2 写入前校验）；`ck_delivery_packages_hash CHECK (content_hash ~ '^[0-9a-f]{64}$')`；`ck_delivery_packages_manifest CHECK (jsonb_typeof(manifest)='object')`。

`artifacts`：

| 列 | 类型 | 可空 | 默认 |
|---|---|---|---|
| `tenant_id`, `id` | `varchar(128)` | NOT NULL | — |
| `package_id` | `varchar(128)` | NOT NULL | — |
| `quote_id` | `varchar(128)` | NOT NULL | — |
| `quote_rev` | `integer` | NOT NULL | — |
| `kind` | `varchar(16)` | NOT NULL | — |
| `format` | `varchar(8)` | NOT NULL | — |
| `filename` | `varchar(128)` | NOT NULL | — |
| `object_key` | `text` | NOT NULL | — |
| `digest` | `char(64)` | NOT NULL | — |
| `size_bytes` | `bigint` | NOT NULL | — |
| `content_type` | `varchar(128)` | NOT NULL | — |
| `status` | `varchar(16)` | NOT NULL | `'FORMAL'` |
| `generated_by` | `varchar(128)` | NOT NULL | — |
| `trace_id` | `varchar(128)` | NOT NULL | — |
| `created_at` | `timestamptz` | NOT NULL | `now()` |

- PK `(tenant_id, id)`；**唯一** `uq_artifacts_quote_kind_format (tenant_id, quote_id, quote_rev, kind, format)`（`docs/01-design.md §03` 唯一键；每种类/格式/版本仅一份正式文件）。
- FK `(tenant_id, package_id)`→`delivery_packages(tenant_id, id)`；`(tenant_id, quote_id, quote_rev)`→`quotes`；`(tenant_id, generated_by)`→`memberships`。
- Check `ck_artifacts_kind_format`：
  ```sql
  (kind = 'QUOTE'    AND format = 'html' AND filename = 'quote.html') OR
  (kind = 'PROPOSAL' AND format = 'html' AND filename = 'proposal.html') OR
  (kind = 'CITATIONS'AND format = 'csv'  AND filename = 'citations.csv') OR
  (kind = 'MANIFEST' AND format = 'json' AND filename = 'manifest.json')
  ```
  并检查 `jsonb` 不适用；`ck_artifacts_digest CHECK (digest ~ '^[0-9a-f]{64}$')`；`ck_artifacts_size CHECK (size_bytes >= 0)`；`ck_artifacts_object_key CHECK (object_key !~ '(^/|\.\.|\\\\)')`；`ck_artifacts_status CHECK (status IN ('STAGING','FORMAL'))`。
- 索引 `ix_artifacts_package (tenant_id, package_id)`。

### 1.3 `0003` 迁移升级与逆序 `downgrade()` 策略

**`upgrade()` 顺序**（单事务；`op.create_table`/`create_index`/`alter_column`；所有约束显式命名）：
1. `opportunities` 加 `updated_at` + 2 个新索引。
2. `idempotency_records` 加 `route`/`resource_id`（NOT NULL DEFAULT `''`）→ drop 旧主键 `idempotency_records_pkey` → create `pk_idempotency_records`。
3. `audit_events` 加 `details`（NOT NULL DEFAULT `'{}'::jsonb`）+ check + resource 索引。
4. 创建 `products`、`price_books`、`price_items`。
5. 创建 `opportunity_messages`、`requirements`。
6. 创建 `product_matches`、`proposals`。
7. 创建 `quotes`（先表/约束/索引）、`quote_lines`。
8. 创建 `review_rounds`。
9. 修改 `review_tasks`：`add_column`（全部 nullable/default）→ 加 check → 加 FK → 加部分唯一索引与普通索引（先加新列/索引，最后加 FK；无数据回填要求；旧行新列为 NULL）。
10. 创建 `review_decisions`。
11. 创建 `delivery_packages`、`artifacts`。
12. 不触碰 `0001` vector 扩展、不建任何 pgvector/知识/文档/记忆表（P2 范围外）。

**`downgrade()` 逆序**（先删子表/约束再删父表/列；PostgreSQL DDL 事务内执行）：
1. drop `artifacts` → `delivery_packages` → `review_decisions`。
2. drop `review_tasks` 新索引/FK/check → drop 新列（保留 P1 5 列、P1 主键/外键/索引进数据；旧 P2 行将只剩 P1 列，若其 `status` 为 P2 枚举值仍为合法 varchar；不删除 P1 表内行）。
3. drop `review_rounds` → `quote_lines` → `quotes` → `proposals` → `product_matches` → `requirements` → `opportunity_messages` → `price_items` → `price_books` → `products`。
4. `audit_events` drop resource 索引/check/details 列。
5. `idempotency_records`：**先删除 P2 作用域缓存行** `DELETE FROM idempotency_records WHERE route <> '' OR resource_id <> ''`（仅幂等缓存，非业务事实；必须在 Runbook 声明）→ drop 新主键 → 重建旧主键 `(tenant_id, actor_id, operation, key)` → drop `route`/`resource_id`。
6. `opportunities` drop 新索引/`updated_at`。
7. 不删除 `vector` 扩展（`migrations/versions/0001_enable_vector.py` 规则）；不删除本机文件系统 `PILOT_ARTIFACT_DIR` 下文件（回退 Runbook 定义隔离/清理，禁止当正式交付）。

**回滚/验证要求**（`docs/03-database/README.md`、`docs/09-deployment/README.md`、`scripts/verify_postgres.py`）：
- 升级前备份；只在隔离库演练，禁止在业务库直接回退；验证链：空库 `0001→0002→0003`、`0003→0002→0001`、重复升级、`alembic check` 无差异、重复 `pilot seed --fixture fixtures/park.json`（默认 stage p1）与 `--stage p2` 幂等。
- `src/pilot/adapters/tables.py` 与迁移后数据库必须通过 `uv run --frozen alembic check`（`docs/03-database/README.md`）。
- P1 回归门禁：`PILOT_TEST_POSTGRES=1 uv run --frozen pytest -q tests/integration/test_foundation.py tests/integration/test_seed.py tests/unit/test_identity.py` 必须保持通过（尤其 `test_review_approvers_are_scoped_to_their_own_task` 与 `test_seed_replay_preserves_edits == 16`）。

---

## 模块 2 · CCR-P2-08 P2 API 端点、请求/响应 Schema 与错误码注册表

### 2.1 端点总览（P2 同步成功码 / 权限 / 幂等与版本前提）

| # | 方法与路径 | 入口（Task） | 成功码（P2） | 权限主体（详细矩阵见 2.3） | 幂等键 | 版本前提 | P3 演进备注 |
|---:|---|---|---|---|---|---|---|
| 1 | `POST /v1/opportunities`（扩展，P1 已有） | E01（T10） | 201（创建/重放原 201） | `sales`；仅本人新建 | 必须 | 无 | 不变 |
| 2 | `GET /v1/opportunities`（扩展 `account_id` 过滤） | E01/客户历史（T10） | 200 | 可见范围（P1 `visible`） | 不需要 | 无 | 不变 |
| 3 | `GET /v1/opportunities/{opportunity_id}`（扩展字段） | E01/E02 详情（T10） | 200 | 销售本人、受派 PENDING 技术/财务（P1 语义） | 不需要 | 无 | 不变 |
| 4 | `GET /v1/opportunities/{opportunity_id}/requirements` | E02/E03 读取（T10） | 200 | `sales owner` | 不需要 | 可选 `?rev=`；响应 `ETag` | 不变 |
| 5 | `POST /v1/opportunities/{opportunity_id}/requirements/drafts` | E02 手工草稿（T10） | 201 | `sales owner` | 必须 | `If-Match: "<latest_rev or 0>"` | 不变（P4 可加模型抽取端点） |
| 6 | `PUT /v1/opportunities/{opportunity_id}/requirements` | E03 确认/缺项（T10） | **200**（已确认或草稿待澄清） | `sales owner` | 必须 | `If-Match: "<latest_rev or 0>"` | 不变 |
| 7 | `POST /v1/opportunities/{opportunity_id}/matches` | E04 匹配/容量（T11 后端） | 201 新建；200 同自然键已存在 | `sales owner` | 必须 | 无（body `requirement_rev` 必须最新） | 目标 202 + run_id，语义不变 |
| 8 | `POST /v1/opportunities/{opportunity_id}/proposals` | E05 模板方案/引用（T11 后端） | 201 新建；200 已存在 | `sales owner` | 必须 | 无（body 引用最新 match/requirement） | 目标 202 + run_id |
| 9 | `POST /v1/opportunities/{opportunity_id}/quotes` | E06 报价（T11 后端） | 201 | `sales owner` | 必须 | 无（引用最新 proposal/requirement） | 不变（轻操作） |
| 10 | `GET /v1/quotes/{quote_id}`（`?revision=` 默认最新） | E06/E07 详情（T11/T12 后端） | 200 | `sales owner`；受派审批人走模块 4 | 不需要 | 响应 `ETag: "<row_version>"` | 不变 |
| 11 | `POST /v1/quotes/{quote_id}/revisions` | E07 修订（T12 后端） | 201 | `sales owner` | 必须 | `If-Match` + body `base_rev` | 不变 |
| 12 | `GET /v1/quotes/{quote_id}/compare?from_rev=&to_rev=` | E07 逐行比较（T12 后端） | 200 | `sales owner`（全量）；受派财务（财务裁剪）；受派技术（技术裁剪） | 不需要 | 无 | 不变 |
| 13 | `POST /v1/quotes/{quote_id}/reviews` | E08 送审（T13） | **201** | `sales owner` | 必须 | `If-Match` + body `revision/content_hash` | 目标 202 + run_id；语义不变 |
| 14 | `GET /v1/review-tasks` | E08 本地待办列表（T13） | 200 | 仅 `technical`/`finance` 受派本人 | 不需要 | 无（懒过期） | 不变 |
| 15 | `GET /v1/review-tasks/{task_id}`（兼容扩展 P1） | E08 待办详情（T13） | 200 | 受派本人；P1 旧行保持 PENDING-only | 不需要 | 无（懒过期） | 不变 |
| 16 | `POST /v1/review-tasks/{task_id}/decisions` | E08 决定/驳回（T13） | **200** | 受派本人；申请人禁自审 | 必须 | body `round_no/content_hash` | 目标 202 + run_id（决定写入仍 200/202 查询） |
| 17 | `POST /v1/quotes/{quote_id}/artifacts` | E09 交付申请/生成（T14） | 201 新建；200 已存在 | `sales owner` | 必须 | body `revision/content_hash` | 目标 202 + run_id；语义不变 |
| 18 | `GET /v1/artifacts/{artifact_id}/download` | E09 授权下载（T14） | 200 文件流 | `sales owner` + 实时鉴权（R6） | 不需要 | 实时状态/有效期 | 不变 |

> 所有 P1 既有端点（`/health/live`、`/health/ready`、上述 1–3）路径、成功码、P1 字段、错误体保持兼容；新增字段只追加。`GET /v1/review-tasks/{task_id}` 顶层保留 P1 5 字段（见模块 4）。

### 2.2 逐端点请求/响应 Schema（精确字段）

#### 2.2.1 E01 `POST /v1/opportunities`（P1 扩展）

请求（`extra="forbid"`）：
| 字段 | 类型 | 必填 | 约束 | 说明 |
|---|---|---|---|---|
| `account_id` | str | 是 | 1–128，无控制字符（同 P1 `^[^\x00-\x1f]+$`） | 客户引用，必须在当前租户 `accounts` 存在（否则 404 `not_found`） |
| `title` | str | 是 | trim 后 1–200，无控制字符 | 同 P1 |
| `budget_incl_tax` | str | 是 | `^(0|[1-9][0-9]{0,15})(\.[0-9]{1,2})?$` | 同 P1 |
| `currency` | str | 是 | `"CNY"` | 同 P1 |
| `raw_request` | str | 否 | trim 后 1–4000，禁止 `\x00` | 客户原话；提供时写入 `opportunity_messages`；不提供则 `message_id=null`（兼容 P1 调用） |
| `message_id` | str | 否 | `^[A-Za-z0-9_.:-]{1,128}$`；仅当提供 `raw_request` 时允许 | 未提供时服务端生成 `m-<uuid4().hex>` |

响应 201（`Opportunity` 扩展；P1 字段全保留）：
```json
{
  "id": "OP-001", "tenant_id": "t_demo", "account_id": "ACME", "owner_id": "sales_1",
  "title": "三园区门禁项目", "budget_incl_tax": "360000.00", "currency": "CNY",
  "status": "NEW", "row_version": 1,
  "revision": 0, "message_id": "m-001", "updated_at": "2026-12-31T00:00:00Z",
  "created_at": "2026-12-31T00:00:00Z"
}
```
- `revision` = 当前最新需求版本号（无需求为 `0`；对应 `docs/01-design.md §07` “opportunity_id、revision”语义）；`message_id` 无原话时为 `null`。
- 幂等/审计：`Idempotency-Key` 必填（缺失 422，同 P1 `tests/integration/test_foundation.py`）；同键同参重放重新验权后返回缓存的 201 与同一业务对象（新 `X-Trace-ID`、不新增消息/机会/审计）；同键异参 409 `idempotency_conflict`；成功写 `opportunity.create`（`resource_id=opportunity_id`；同事务；失败回滚；`details` 默认 `{}`，不写原话）。
- 错误：401 `unauthorized`；403 `forbidden`（非 sales 或成员停用）；404 `not_found`（客户不可见/跨租户）；409 `idempotency_conflict`；422 `invalid_request`（含缺 `Idempotency-Key`）。

#### 2.2.2 E01/客户历史 `GET /v1/opportunities` 与 `GET /v1/opportunities/{opportunity_id}`

- `GET /v1/opportunities` 查询参数：`limit`（int 1–100，默认 20，同 P1）、`offset`（int 0–1_000_000，默认 0）、新增 `account_id`（可选，str 1–128，无控制字符）。响应 200 `{items, limit, offset}`；`items` 按 `created_at DESC, id`（P1 顺序）；过滤条件 = `visible(actor)` AND (`account_id` 若提供)；销售仅本人商机（`docs/01-prd/02-业务模型.md`“销售限本人商机”）；`account_id` 不存在或跨租户返回 200 空 `items`（不泄露存在性；C07 风格）；`items` 字段 = P1 字段 + `revision`（最新需求版本号，0 为无）+ `message_id`（无原话 null）。
- `GET /v1/opportunities/{opportunity_id}` 响应 200 = P1 字段 + `revision`、`message_id`、`updated_at`，以及（仅销售 owner 可见时）`raw_request`（非 owner 或技术/财务返回 `null`）；新增 `latest_quote_id`（str|null）、`latest_quote_rev`（int|null）、`quote_status`（str|null）。不可见统一 404（P1 语义）。

#### 2.2.3 E02/E03 需求读取、草稿保存与确认

**`GET /v1/opportunities/{opportunity_id}/requirements?rev={int}`**：权限 `sales owner`（其他 404）。`rev` 省略返回该商机最新需求版本；指定 `rev` 返回该历史版本。响应 200（无任何需求版本 404 `not_found`）；响应头 `ETag: "<revision>"`：
```json
{
  "requirement_id": "REQ-...", "opportunity_id": "OP-001",
  "revision": 1, "base_revision": null,
  "status": "DRAFT", "confirmed": false,
  "fields": {
    "site_readers": null, "readers_total": 240,
    "budget_incl_tax": "360000.00", "currency": "CNY",
    "needs_platform": true, "needs_install": true,
    "discount_requested": "0.080000"
  },
  "missing": ["site_readers"], "ask_for": ["site_readers"],
  "source_refs": [{"message_id": "m-001", "field": "readers_total", "span": "240 个读头"}],
  "confirmed_by": null, "confirmed_at": null,
  "created_by": "sales_1", "created_at": "2026-12-31T00:00:00Z"
}
```
- `fields` 键固定输出（null 也返回）；`missing`/`ask_for` 固定按 `["site_readers","budget_incl_tax","currency","needs_platform","needs_install","discount_requested"]` 顺序过滤 null。

**`POST /v1/opportunities/{opportunity_id}/requirements/drafts`**（E02 手工草稿）：
- 头：`Idempotency-Key` 必填；`If-Match` 必填，值 = 最新 requirement `revision` 的带引号字符串，无历史版本时为 `"0"`（如 `If-Match: "0"` 或 `If-Match: "1"`）；缺失/格式非法 422 `invalid_request` (`field_errors:["if-match"]`)；不匹配 412 `version_mismatch`。
- 请求体（`extra="forbid"`）：
  ```json
  {
    "fields": {
      "site_readers": null, "readers_total": 240,
      "budget_incl_tax": "360000.00", "currency": "CNY",
      "needs_platform": true, "needs_install": true,
      "discount_requested": "0.080000"
    },
    "source_refs": [{"message_id": "m-001", "field": "readers_total", "span": "240 个读头"}]
  }
  ```
  - `fields` 对象 `extra="forbid"`，允许缺键（等价 null）；`source_refs` 可省略（默认 `[]`）；`source_refs.message_id` 必须属于该商机；格式非法 422 `invalid_request`；`sum(site_readers) != readers_total`（两者皆非空）→ 422 `site_total_mismatch`（`field_errors:["site_readers","readers_total"]`）；`discount_requested` 非空且 `> 0.10` → **422 `discount_out_of_range`**（`field_errors:["discount_requested"]`，R2：不落库、不生成草稿）；`<0`/格式错误 422 `invalid_request`。
- 行为：插入新 `requirements` 行 `rev = latest.rev + 1`（无历史时 1，`base_rev=null`），`status='DRAFT'`，`confirmed_by/at=null`，`missing` 按确认必填规则计算并落库；**不**改变 opportunity 其他字段（仅 `updated_at=now()`）。成功 **201**，响应 = 需求对象（同上，`status="DRAFT"`），响应头 `ETag: "<new_rev>"`；审计 `requirement.draft_saved`（`details:{opportunity_id, rev}`）；同键重放返回缓存 201 与原对象，不新增版本/审计；非 owner/不可见 404，非销售/越权 403（同通用可见性规则）。

**`PUT /v1/opportunities/{opportunity_id}/requirements`**（E03 确认；唯一缺项口径）：
- 头：`Idempotency-Key` 必填；`If-Match` 必填（最新 requirement `revision` 带引号；无历史 `"0"`）；缺失/格式非法 422 `invalid_request`；不匹配 412 `version_mismatch`。
- 请求体（`extra="forbid"`）：
  ```json
  {
    "fields": { "...同 drafts 字段..." },
    "source_refs": [ { "message_id": "m-001", "field": "site_readers", "span": "各园区 80 个" } ],
    "confirm": true
  }
  ```
  `confirm` 默认 `true`；`false` 强制保留 DRAFT；无论 `confirm` 取值，`discount_requested > 0.10` 一律 **422 `discount_out_of_range`**（R2 无例外）。
- **唯一 E03 缺项口径（消除审计 200 vs 422 冲突）**：
  1. 字段格式/类型/额外键/来源引用非法 → **422 `invalid_request`**（`field_errors` 精确到 leaf）。
  2. `site_readers` 与 `readers_total` 同时非空且合计不一致 → **422 `site_total_mismatch`**（`field_errors:["site_readers","readers_total"]`）。
  3. `discount_requested` 非空且 `> 0.10`（不论 `confirm` 取值）→ **422 `discount_out_of_range`**（`field_errors:["discount_requested"]`；**不落库**；R2）。
  4. 其余“必填字段缺失/为 null”（含 C03 只有 `readers_total=240` 而 `site_readers=null`）→ **成功 200 的业务待澄清结果**：写入/返回 `requirements` 版本 `status="DRAFT"`、`confirmed=false`、`missing` 按固定顺序列出缺失字段、`ask_for = missing`（C03 时精确为 `["site_readers"]`）；**不创建 CONFIRMED 版本、不创建匹配/方案/报价/审批任务/审计事件 `requirement.confirmed`**（只写 `requirement.draft_saved` 或若与最新 DRAFT 完全相同则复用原版本不新增）；响应头 `ETag: "<rev>"`。
  5. 无缺失且 `confirm=true`：若最新需求已是 `CONFIRMED` 且归一化后的 `fields` 与 `source_refs` 完全一致 → 返回最新版本 200（**不递增第二版**，`docs/02-architecture/02-V0.1-decisions.md` E03）；否则插入新 `requirements` 行 `rev=latest.rev+1`、`status="CONFIRMED"`、`confirmed_by=actor`、`confirmed_at=db now()`、`missing=[]`、`ask_for=[]`；成功 200；响应头 `ETag: "<new_rev>"`；审计 `requirement.confirmed`（`details:{opportunity_id, rev}`）。
- 响应 200 schema 同 `GET requirements`（`status` 为 `"CONFIRMED"` 或 `"DRAFT"`；`confirmed` 为 true/false；`missing`/`ask_for` 列表）。
- C03 验收断言：响应 200、`status="DRAFT"`、`confirmed=false`、`missing=["site_readers"]`、`ask_for=["site_readers"]`；数据库 `requirements` 无 CONFIRMED 行、`quotes` 0 行、`review_rounds`/`review_tasks` 0 行（`quote_count=0, approval_task_count=0`）。
- 权限：仅 `sales owner`；非 owner/不可见 404；非销售或越权 403；成员停用 403。

#### 2.2.4 E04 `POST /v1/opportunities/{opportunity_id}/matches`

- 权限：`sales owner`（R1；不新增技术协作接口）；其他 404/403。
- 头：`Idempotency-Key` 必填；无 `If-Match`。
- 请求体（`extra="forbid"`）：`{"requirement_rev": 1}`（int ≥1，必填）。
- 校验：商机存在且 owner；`requirement_rev` 必须等于最新需求 `revision`（否则 412 `version_mismatch`）；最新需求必须 `status="CONFIRMED"`（否则 409 `requirement_not_confirmed`）；价表/固定证据无需价表但需 K1 常量（无数据缺失）；SKU/容量计算规则固定；`site_readers` 每项正整数；`capacity_result`：
  ```json
  {
    "id": "M-...", "opportunity_id": "OP-001", "requirement_rev": 1, "release_id": "K1",
    "capacity_result": {
      "sites": 3, "readers_per_controller": 20,
      "site_readers": [80, 80, 80],
      "controllers_by_site": [4, 4, 4],
      "controllers_total": 12
    },
    "dependency_path": [["READER", "CTRL", "PLATFORM"]],
    "items": [
      {"sku": "READER", "name": "门禁读头", "qty": 240, "unit": "个"},
      {"sku": "CTRL", "name": "控制器", "qty": 12, "unit": "台"},
      {"sku": "PLATFORM", "name": "统一管理平台", "qty": 1, "unit": "套"},
      {"sku": "INSTALL", "name": "安装调试", "qty": 1, "unit": "项"}
    ],
    "unknowns": [],
    "created_at": "2026-12-31T00:00:00Z"
  }
  ```
  - `controllers_by_site = [ceil(x/20) for x in site_readers]`（20→1、21→2、79/80/81→4/4/5、80/80/80→4/4/4）；`PLATFORM`/`INSTALL` 仅在 `needs_* = true` 时出现在 `items`（`qty=1`），否则省略；`dependency_path` 固定 K1 语义路径（不随 `needs_platform=false` 删除产品依赖解释）；`unknowns` 在固定 K1 数据下为 `[]`（不臆造缺失分布；需求未确认时根本不得匹配）。
- 成功：首次/同键重放 **201**；若 `(opportunity_id, requirement_rev)` 已存在（不同幂等键），返回 **200** 同一对象（不重复创建、不新增审计）。match 为不可变只追加行，不设 ETag。
- 审计：`match.created`（仅首次插入；`resource_id=match_id`；`details:{opportunity_id, requirement_rev, release_id}`）。

#### 2.2.5 E05 `POST /v1/opportunities/{opportunity_id}/proposals`

- 权限：`sales owner`。
- 请求体（`extra="forbid"`）：`{"match_id": "M-...", "requirement_rev": 1}`。
- 校验：匹配属于该商机且 `requirement_rev` 最新/已确认；匹配存在且属于该商机（否则 404/412）；方案由固定模板 + K1 白名单引用生成。
- 响应 201（已存在自然键不同键返回 200 同一对象）：
  ```json
  {
    "proposal_id": "P-...", "opportunity_id": "OP-001", "revision": 1,
    "match_id": "M-...", "requirement_rev": 1, "release_id": "K1",
    "lines": [
      {"line_no": 1, "sku": "READER", "name": "门禁读头", "qty": 240, "unit": "个", "basis": "sum(site_readers)", "source_refs": [{"document_id": "D1@2", "page": 4, "paragraph": 2}]},
      {"line_no": 2, "sku": "CTRL", "name": "控制器", "qty": 12, "unit": "台", "basis": "sum(ceil(site_readers/20))", "source_refs": [{"document_id": "D1@2", "page": 4, "paragraph": 2}]},
      {"line_no": 3, "sku": "PLATFORM", "name": "统一管理平台", "qty": 1, "unit": "套", "basis": "needs_platform", "source_refs": [{"document_id": "D2@1", "page": 2, "paragraph": 3}]},
      {"line_no": 4, "sku": "INSTALL", "name": "安装调试", "qty": 1, "unit": "项", "basis": "needs_install", "source_refs": [{"document_id": "D2@1", "page": 2, "paragraph": 3}]}
    ],
    "citations": [
      {"document_id": "D1@2", "release_id": "K1", "title": "门禁设备选型手册", "page": 4, "paragraph": 2, "quote": "每台控制器最多接入 20 台读头。各园区独立配置，控制器数量分别向上取整后相加。仅有读头总数时须追问各园区数量，不可假设平均分配。"},
      {"document_id": "D2@1", "release_id": "K1", "title": "多园区部署说明", "page": 2, "paragraph": 3, "quote": "统一管理项目按一套平台授权，安装调试按整个项目计一次。"}
    ],
    "created_by": "sales_1", "created_at": "2026-12-31T00:00:00Z"
  }
  ```
  - 固定 K1 白名单引用常量仅 `D1@2`、`D2@1`（来源 `fixtures/park.json` `knowledge.releases.K1.active_documents`）；**永不返回 `D1@1`**（C10 规则）；引用按 `(release_id, document_id)` 升序；`PLATFORM/INSTALL` 行仅在需求对应布尔为 true 时出现。
- 审计：`proposal.created`（仅首次；`resource_id=proposal_id`；`details:{opportunity_id, requirement_rev, match_id, release_id}`）。

#### 2.2.6 E06 `POST /v1/opportunities/{opportunity_id}/quotes`

- 权限：`sales owner`；非 owner 404；非销售/越权 403。
- 请求体（`extra="forbid"`，对齐 `docs/01-design.md §07` 示例）：
  ```json
  {"proposal_rev": 1, "match_id": "M-...", "discount_requested": "0.08"}
  ```
  - `proposal_rev`: int ≥1（必须等于该商机最新 proposal revision；P2 恒 1）；
  - `match_id`: str 1–128（必须属于该商机最新匹配/方案）；
  - `discount_requested`: 十进制字符串（非负、≤6 位小数）；解析为 `Decimal` 后：
    - 格式非法/负数/非字符串 → 422 `invalid_request` (`field_errors:["discount_requested"]`)；
    - `> Decimal("0.10")` → **422 `discount_out_of_range`**（R2：拒绝入库、不生成草稿、不计算/不返回正式报价；`field_errors:["discount_requested"]`）；
    - `0..0.10`（含 0 与 0.10）合法。
  - 未知字段（如 `unit_price`/`total`/`lines`）因 `extra="forbid"` → 422 `invalid_request`，服务端永不接受客户端指定单价/金额。
- 校验顺序与错误：
  1. 商机可见/owner（404/403）。
  2. 请求体格式 → 422；折扣 >0.10 → 422 `discount_out_of_range`。
  3. 该商机尚无任何报价链（`quotes` 存在任意行则 409 `quote_exists`，提示走修订端点）；若同键重放在前先按幂等缓存返回原 201。
  4. 最新需求 `CONFIRMED` 且 `requirement_rev`/`proposal_rev`/`match_id` 属于该商机且最新（否则 409 `requirement_not_confirmed` / 412 `version_mismatch` / 404）。
  5. 价表 `PL-01` 在数据库 `now()` 是否处于 `[effective_from, effective_to)`：否 → **409 `price_expired`**（不落库）。
  6. 计算定价（Decimal，模块 3）：逐 SKU 行；`budget_incl_tax` 取已确认需求/商机快照；`over_budget_by = max(gross_total - budget_incl_tax, 0)`；`blockers = []` 或 `[{"code":"over_budget","message":"超出预算 {over_budget_by} 元，禁止送审。","over_budget_by":"..."}]`；`can_submit = (gross_total <= budget_incl_tax)`；`required_roles = ["technical"] + (discount_rate > 0.05 ? ["finance"] : [])`（严格大于 5%；5%=`0.05` 仅技术，5.01%=`0.0501` 双审，8%=双审，10%=双审）。
  7. `content_hash` 按模块 3 规范计算；`valid_until` = 数据库 `now() + make_interval(days => PILOT_QUOTE_VALID_DAYS)`（默认 30 天，须 > created_at）；`status='DRAFT'`；`rev=1, base_rev=null, change_reason=null, row_version=1`；`price_book_id='PL-01'`, `release_id='K1'`, `approval_policy_version='P2-AP-1'`, `template_version='P2-TPL-1'`。
  8. 插入 `quotes` + `quote_lines`；同事务写审计 `quote.created`；返回 201 完整 QuoteDetail（销售视角）。同键重放返回缓存 201 与原对象，不重复建。
- 响应 201 schema（`QuoteDetail`；`GET /quotes/{quote_id}` 同结构，`review_progress` 随状态填充）：
  ```json
  {
    "quote_id": "Q-...", "opportunity_id": "OP-001", "revision": 1, "base_revision": null,
    "status": "DRAFT",
    "requirement_rev": 1, "proposal_rev": 1, "match_id": "M-...",
    "price_version": "PL-01", "release_id": "K1",
    "approval_policy_version": "P2-AP-1", "template_version": "P2-TPL-1",
    "currency": "CNY", "budget_incl_tax": "360000.00",
    "discount_rate": "0.080000", "tax_rate": "0.130000",
    "rounding": "ROUND_HALF_UP", "quantum": "0.010000",
    "subtotal_excl_tax": "340000.00", "net_total": "312800.00",
    "tax_total": "40664.00", "gross_total": "353464.00",
    "over_budget_by": "0.00", "can_submit": true, "blockers": [],
    "required_roles": ["technical", "finance"],
    "content_hash": "421cf87c889c5dd2d2159612d843ee430fb12ee16d76779cbe2eb532a80ea441",
    "valid_until": "2027-01-30T00:00:00Z",
    "change_reason": null,
    "submitted_by": null, "submitted_at": null, "superseded_by_rev": null,
    "row_version": 1, "created_by": "sales_1",
    "created_at": "2026-12-31T00:00:00Z", "updated_at": "2026-12-31T00:00:00Z",
    "lines": [
      {"line_no": 1, "sku": "READER", "name": "门禁读头", "qty": 240, "unit_price_excl_tax": "800.00", "line_subtotal_excl_tax": "192000.00", "net": "176640.00", "tax": "22963.20", "gross": "199603.20"},
      {"line_no": 2, "sku": "CTRL", "name": "控制器", "qty": 12, "unit_price_excl_tax": "4600.00", "line_subtotal_excl_tax": "55200.00", "net": "50784.00", "tax": "6601.92", "gross": "57385.92"},
      {"line_no": 3, "sku": "PLATFORM", "name": "统一管理平台", "qty": 1, "unit_price_excl_tax": "68000.00", "line_subtotal_excl_tax": "68000.00", "net": "62560.00", "tax": "8132.80", "gross": "70692.80"},
      {"line_no": 4, "sku": "INSTALL", "name": "安装调试", "qty": 1, "unit_price_excl_tax": "24800.00", "line_subtotal_excl_tax": "24800.00", "net": "22816.00", "tax": "2966.08", "gross": "25782.08"}
    ],
    "citations": [ "...同 proposal citations（D1@2,D2@1）..." ],
    "review_progress": null
  }
  ```
  - C02 5% 示例关键值：`discount_rate="0.050000"`, `net_total="323000.00"`, `tax_total="41990.00"`, `gross_total="364990.00"`, `over_budget_by="4990.00"`, `can_submit=false`, `blockers=[{"code":"over_budget","message":"超出预算 4990.00 元，禁止送审。","over_budget_by":"4990.00"}]`, `required_roles=["technical"]`（5% 仅技术；超预算仍可保存 DRAFT，禁止送审）。
  - C06 10% 示例关键值：`discount_rate="0.100000"`, `net_total="306000.00"`, `tax_total="39780.00"`, `gross_total="345780.00"`, `over_budget_by="0.00"`, `can_submit=true`, `blockers=[]`, `required_roles=["technical","finance"]`。
  - 10.01%（`"0.1001"`）→ 422 `discount_out_of_range`，不落库（C02/边界规则，`fixtures/park.json`、`docs/07-testing/01-样例矩阵.md`）。

#### 2.2.7 `GET /v1/quotes/{quote_id}`（销售详情；受派审批人请走模块 4）

- 权限：`sales owner` 200；若无权/不可见 404；受派审批人（有任务在该 quote_id 上）调用返回 403 `forbidden`（引导走 `/v1/review-tasks/{id}`）；成员停用 403 `forbidden`。
- 查询 `revision`（可选 int ≥1，默认最新 `max(rev)`）；返回该 revision 的 `QuoteDetail`（与 E06 响应同 schema；历史 revision 为只读状态，`review_progress` 含该 revision 的轮次历史；`superseded_by_rev` 等如实）。响应头 `ETag: "<row_version>"`（针对返回的 revision 行；动作端点 `POST revisions`/`POST reviews` 使用最新 revision 的 `row_version`）。
- `review_progress` 精确结构（仅销售可见；**不包含内部审批备注/通过意见**）：
  ```json
  {
    "current_round": {
      "round_id": "RR-...", "round_no": 1, "status": "PENDING",
      "required_roles": ["technical", "finance"],
      "deadline_at": "2027-01-02T00:00:00Z", "resolved_at": null,
      "tasks": [
        {"task_id": "RT-...", "required_role": "technical", "assignee_id": "tech_1", "status": "PENDING", "decided_at": null},
        {"task_id": "RT-...", "required_role": "finance", "assignee_id": "fin_1", "status": "PENDING", "decided_at": null}
      ],
      "rejection": null
    },
    "history": []
  }
  ```
  - `rejection` 仅在最终/有效驳回时非空：`{"role":"finance","reason":"需调整折扣","decided_at":"...Z"}`（销售需要据此修订，`workbench.js` 文案“根据驳回理由创建新修订”；这是唯一对销售可见的审批理由；通过意见不存在于 P2）。无活动轮次时 `current_round=null`；被修订取消的旧轮次进入 `history`。`tasks` 不返回 `content_hash`/内部字段以外的敏感内容。

#### 2.2.8 `POST /v1/quotes/{quote_id}/revisions` 与 `GET /v1/quotes/{quote_id}/compare`

**修订**（E07；T12 后端）：
- 权限：`sales owner`。
- 头：`Idempotency-Key` 必填；`If-Match: "<latest_rev_row_version>"` 必填（指向最新 revision 行的 `row_version`；缺失/非法 422；不匹配 412 `version_mismatch`）。
- 请求体（`extra="forbid"`）：
  ```json
  {
    "base_rev": 1,
    "changes": {
      "discount_requested": "0.10"
    },
    "reason": "按客户要求调整折扣"
  }
  ```
  - `base_rev`: int ≥1 必填，必须等于当前最新 revision（且等于 If-Match 行的 rev）；不符 412 `version_mismatch`。
  - `changes`: 对象 `extra="forbid"`，P2 允许键集合：
    - `discount_requested`: 可选十进制字符串；省略则继承 base；格式非法 422；`>0.10` → **422 `discount_out_of_range`**（不落库、不生成新版本）；`0–0.10` 合法；
    - `requirement_rev`: 可选 int，若提供必须引用该商机最新 `CONFIRMED` requirement（否则 412/409）；
    - `proposal_rev`: 可选 int；若提供必须引用该商机最新 proposal 且与 `requirement_rev`/`match_id` 自洽；`match_id` 可选 str 同步校验；
    - 禁止 `unit_price`/`lines`/`total`/`discount_rate` 等未知键（422）。
  - `reason`: str，trim 后 1–200 字符，必填；落库 `quotes.change_reason`（保留旧版本及理由，`docs/02-architecture/02-V0.1-decisions.md` 第 39 行）。
- 状态校验/副作用（`FOR UPDATE` 锁定最新 quote 行，详见模块 5）：
  - 源状态允许 `DRAFT`、`IN_REVIEW`、`APPROVED`、`REJECTED`、`EXPIRED`；`DELIVERED`/`SUPERSEDED`/`CANCELLED` → 409 `state_conflict`（P2 不支持交付后再修订；另行任务/CCR）。
  - 源 `DRAFT`/`IN_REVIEW`/`APPROVED` → 置 `SUPERSEDED`，`superseded_by_rev = base_rev + 1`，`row_version += 1`；若源 `IN_REVIEW` 则活动轮次 → `CANCELLED`、`resolved_at=db now()`、PENDING 任务 → `CANCELLED`，审计 `review.round_cancelled`。
  - 源 `REJECTED`/`EXPIRED` → 保留原终态不变，仅 `superseded_by_rev = base_rev + 1`（仍不可提交；审计不额外改状态）。
  - 插入新 `quotes` 行：同 `quote_id`、`rev=base_rev+1`、`base_rev=base_rev`、`status='DRAFT'`、`change_reason=reason`、`row_version=1`、`submitted_by/at=NULL`；按价表/需求重算金额/blockers/required_roles/valid_until/content_hash/quote_lines；价表过期 → 409 `price_expired`（不落库，不改变源版本；先校验价格再改源状态，事务原子）。
  - 成功 **201**，响应 `{ "quote": QuoteDetail, "comparison": Comparison, "approval_invalidated": true|false }`（`approval_invalidated` 在源 `IN_REVIEW/APPROVED` 时为 true；DRAFT/REJECTED/EXPIRED false）；同键重放返回缓存 201 与原对象，不二次修订。
  - 审计：`quote.revised`（`resource_id=quote_id`，`details:{opportunity_id, base_revision, revision, content_hash, discount_rate, gross_total}`）；若取消轮次同时 `review.round_cancelled`（详见模块 7）。旧审批决定保留在 `review_decisions` 历史，不删除；旧版本仍可 GET 只读。
- **比较** `GET /v1/quotes/{quote_id}/compare?from_rev={int}&to_rev={int}`：
  - `from_rev`/`to_rev` 可选，默认 `from_rev = max(rev)-1`、`to_rev = max(rev)`（至少存在两个版本，否则 404/409 `state_conflict`）；两版本必须属于同一 `quote_id`（否则 404/412）。
  - 权限：`sales owner` 返回全量 `Comparison`；受派 `finance`（在 `quote_id` 任一版本有 `review_tasks` 记录，含历史）返回财务裁剪版：保留 `totals`/`discount_rate`/`lines[].unit_price_excl_tax,line_subtotal_excl_tax,net,tax,gross`，`technical_changes` 置 null/省略；受派 `technical` 返回技术裁剪版：保留 `quantity_changes`（`sku,qty,from,to,delta`）、`requirement/proposal` 版本变化，所有价格/税额/折扣/总额字段设为 `null`（字段存在但 null 或按契约裁剪，见模块 4 字段表）；其他主体 404。销售可见 `approval_invalidated=true`。
  - `Comparison` JSON 结构是模块 3.4 的唯一规范。

#### 2.2.9 E08 送审、待办读取与决定

**`POST /v1/quotes/{quote_id}/reviews`**（送审）：
- 权限：`sales owner`；404/403 同 quote 可见性。
- 头：`Idempotency-Key` 必填；`If-Match: "<latest_row_version>"` 必填。
- 请求体（`extra="forbid"`）：`{"revision": 1, "content_hash": "<64hex>"}`（对齐 `docs/01-design.md §07` “revision、content_hash”）。
- 校验顺序（事务内锁最新 quote 行）：
  1. `revision` 必须等于最新 revision，且 If-Match 等于该行 `row_version` → 否则 412 `version_mismatch`；`content_hash` 必须等于该行 `content_hash` → 否则 412 `content_hash_mismatch`。
  2. 状态必须 `DRAFT` → 否则 409 `state_conflict`（若 `REJECTED`→409 `quote_rejected`；`EXPIRED`→409 `quote_expired`；`SUPERSEDED`→409 `version_superseded`；`IN_REVIEW`→409 `state_conflict`）。
  3. 懒过期检查（见模块 5）：轮次/报价有效期/价表有效期；价表过期 → 409 `price_expired`；报价 `valid_until <= now()` → 懒过期置 `EXPIRED` → 409 `quote_expired`。
  4. `can_submit=false` / `blockers` 非空（超预算）→ 409 `quote_blocked`（不创建轮次/任务；`message` 提示需调整折扣/预算，不自动改价）。
  5. 审批人配置校验（R5）：按 `required_roles` 逐岗位查询当前租户 `memberships` 中 `active=true` 且 `role=岗位` 的成员：必须**每岗位恰有 1 名**；该唯一成员不能等于 `quotes.created_by`/`opportunity.owner_id`（提交人）；`technical` 与 `finance` 的 `user_id` 必须不同；任一不满足 → **422 `no_eligible_approver`**（`docs/02-architecture/02-V0.1-decisions.md` 口径“缺字段或违反业务规则为 422”；R5 允许 409/422，本契约统一取 422；不创建任何轮次/任务；`message="需管理员配置审批成员：每个必审岗位须恰有 1 名有效成员，且审批人不能是申请人。"`；`field_errors:[]`）。
  6. 创建 `review_rounds`：`id=uuid`、`quote_id`、`quote_rev=revision`、`round_no = max(round_no)+1`（P2 正常 1）、`subject_type='QUOTE'`、`subject_id=quote_id`、`subject_rev=revision`、`content_hash`、`approval_policy_version`、`required_roles`、`status='PENDING'`、`submitted_by=actor.user_id`、`deadline_at=now()+PILOT_REVIEW_DEADLINE_HOURS`（默认 48h）、`row_version=1`；创建 `review_tasks`（每个 required_role 一行）：`id=uuid`、`opportunity_id`、`assignee_id=该岗位唯一 active 成员`、`status='PENDING'`、`round_id`、`quote_id`、`quote_rev`、`required_role`、`content_hash`、`deadline_at=round.deadline_at`。
  7. 更新 `quotes`：`status='IN_REVIEW'`、`submitted_by=actor`、`submitted_at=now()`、`row_version += 1`、`updated_at=now()`。
  8. 同事务审计 `review.submitted`（`resource_id=round_id`；`details:{quote_id, quote_rev, round_no, required_roles}`）。
- 成功 **201**：
  ```json
  {
    "round_id": "RR-...", "round_no": 1, "quote_id": "Q-...", "quote_rev": 1,
    "status": "PENDING", "content_hash": "...",
    "approval_policy_version": "P2-AP-1", "required_roles": ["technical", "finance"],
    "deadline_at": "2027-01-02T00:00:00Z", "resolved_at": null,
    "tasks": [
      {"task_id": "RT-...", "required_role": "technical", "assignee_id": "tech_1", "status": "PENDING", "deadline_at": "2027-01-02T00:00:00Z"}
    ],
    "quote_row_version": 2
  }
  ```
  同键重放返回缓存 201；重复送审不同键（已有 PENDING 轮次/状态 IN_REVIEW）→ 409 `state_conflict`（唯一约束兜底）。

**`GET /v1/review-tasks`**：
- 权限：仅 `role IN ('technical','finance')`；其他角色（含 sales/product_manager/knowledge_admin）一律 404 `not_found`（沿用 P1 `/review-tasks/{id}` 对非技术/财务返回 404 的隐藏策略，`src/pilot/application/opportunities.py::assigned_task`）；未认证 401；成员停用 403。
- 查询：`status` 可选 `PENDING|APPROVED|REJECTED|EXPIRED|CANCELLED|ALL`，默认 `PENDING`；`limit` 1–100 默认 20；`offset` 0–1_000_000 默认 0。
- 行为：先对该 actor 受派任务的 PENDING 轮次执行同步懒过期（数据库 UTC）；再查询 `tenant_id=actor.tenant_id AND assignee_id=actor.user_id`（若 `status!=ALL` 叠加 status），按 `created_at DESC, id` 排序；响应 200 `{items, limit, offset}`；`items[]` 为 `ReviewTaskSummary`：`id, tenant_id, opportunity_id, assignee_id, status, round_id, round_no, quote_id, quote_rev, required_role, content_hash, deadline_at, decided_at, created_at, row_version`。不返回金额/证据/审批意见。

**`GET /v1/review-tasks/{task_id}`**（兼容扩展 P1；详见模块 4）：
- 权限：`role IN ('technical','finance')` 且 `assignee_id=actor`；否则 404（含销售/跨租户/同租户非受派）。P1 旧行（`round_id IS NULL`）仅 `status='PENDING'` 可读，否则 404（P1 测试保持）；P2 行（`round_id IS NOT NULL`）受派人可读任意状态（轮次结束后只读 200）。
- 懒过期触发后返回最新状态快照；响应 200 见模块 4.2（顶层含 P1 5 字段 + P2 字段 + `round` + `quote` + `snapshot` + `resolution` + `can_decide`）。

**`POST /v1/review-tasks/{task_id}/decisions`**：
- 权限：`role IN ('technical','finance')` 且 `assignee_id=actor`；否则 404（含 sales、其他审批人、跨租户）；成员停用 403。额外自审检查：`actor.user_id == round.submitted_by` 或 `== opportunities.owner_id` → **403 `self_approval_forbidden`**（即使错误配置把任务派给提交人，也拒绝）。
- 头：`Idempotency-Key` 必填；不需要 `If-Match`（版本前提由 body `round_no + content_hash` 承担）。
- 请求体（`extra="forbid"`）：
  ```json
  {"round_no": 1, "content_hash": "<64hex>", "decision": "approve", "reason": null}
  ```
  - `round_no`: int ≥1；`content_hash`: 64 hex；`decision`: `"approve" | "reject"`；`reason`: 可选 str，trim 后 ≤100 字符；`decision="reject"` 时必填且 trim 后 1–100，否则 422 `invalid_request` (`field_errors:["reason"]`)；`decision="approve"` 时 `reason` 必须省略或 null/空白（若提供非空文本 → 422 `invalid_request` `field_errors:["reason"]`，避免通过意见泄露给销售；P2 没有内部意见字段）。
- 校验顺序（锁 quote → round → task，见模块 5）：
  1. 幂等重放：同 `(tenant,actor,operation='review.decide',route,resource_id=task_id,key)` 且 request_hash 相同 → 重新验权（成员 active/受派人）后返回缓存 200；异参 409 `idempotency_conflict`。
  2. 懒过期该 quote/round：若轮次/报价到期 → 状态落库 `EXPIRED`（轮次/任务/报价）→ 若 task/round 因此终结，返回 **409 `round_expired`**（若因报价 `valid_until` 到期而轮次在截止前失效且未到 deadline：返回 409 `quote_expired`；规则见 5.4）。
  3. P1 旧行（`round_id IS NULL`）→ 409 `state_conflict`（P2 不提供旧行决定；P1 无决定接口）。
  4. task `status != PENDING`：若存在该 task 的 `review_decisions` → 409 `already_decided`；否则按 round/quote 状态映射：`CANCELLED` 且 quote `SUPERSEDED` → 409 `version_superseded`；`REJECTED/APPROVED` → 409 `round_closed`；`EXPIRED` → 409 `round_expired`；其余 409 `state_conflict`。
  5. round `status != PENDING` → 同上映射（先看 `round_no`/hash 一致性：若 body round_no 与 round.round_no 不符 → 412 `version_mismatch`；若 content_hash 不符 → 412 `content_hash_mismatch`）。
  6. `round_no` 不等于 round.round_no → 412 `version_mismatch`；`content_hash` 不等于 round.content_hash（或 quote 当前 content_hash）→ 412 `content_hash_mismatch`。
  7. 自审 → 403 `self_approval_forbidden`；成员角色与 `required_role` 不匹配 → 404/409? 任务只应派给对应角色；若成员改岗后角色不匹配：成员当前 role ≠ task.required_role → 403 `forbidden`（P1 改岗撤权语义，`tests/integration/test_foundation.py`）。
- 行为：插入 `review_decisions`（`id`, round_id, task_id, quote_id, quote_rev, actor_id, role=required_role, verdict, reason, content_hash, event_key=null, trace_id, decided_at=now()）；更新 task：approve → `APPROVED`、reject → `REJECTED`，`decided_at=now()`、`row_version += 1`。
  - reject：round → `REJECTED`、`resolved_at=now()`、`row_version += 1`；该轮其余 PENDING 任务 → `CANCELLED`（`row_version += 1`）；quote（最新对应 revision）→ `REJECTED`、`row_version += 1`；审计 `review.decided`、`review.round_resolved`（outcome REJECTED）、`quote.rejected`。
  - approve：若该轮 `required_roles` 全部已有有效 `APPROVE` 决定（每岗位一决定）→ round `APPROVED`、`resolved_at=now()`、`row_version += 1`；quote → `APPROVED`、`row_version += 1`；审计 `review.decided`、`review.round_resolved`（outcome APPROVED）、`quote.approved`。否则 round/quote 保持 `PENDING/IN_REVIEW`，只审计 `review.decided`。
- 响应 **200**：
  ```json
  {
    "round_id": "RR-...", "round_no": 1, "status": "PENDING|APPROVED|REJECTED",
    "quote_id": "Q-...", "quote_rev": 1, "quote_status": "IN_REVIEW|APPROVED|REJECTED",
    "decision": {"task_id": "RT-...", "verdict": "APPROVE", "decided_at": "2026-12-31T00:00:00Z"},
    "tasks": [{"task_id": "RT-...", "required_role": "technical", "status": "APPROVED"}],
    "resolved_at": null
  }
  ```
  同键重放返回缓存 200（即使此时 round 已终结也返回原决定结果；不二次写决定/审计/状态）。

#### 2.2.10 E09 交付申请与授权下载

**`POST /v1/quotes/{quote_id}/artifacts`**：
- 权限：`sales owner`；其他 404/403。
- 头：`Idempotency-Key` 必填。
- 请求体（`extra="forbid"`）：`{"revision": 1, "content_hash": "<64hex>"}`。
- 校验顺序（锁 quote 行、懒过期、读当前轮次/包）：
  1. `revision`/`content_hash` 与最新 revision 及 `quotes.content_hash` 一致 → 否则 412 `version_mismatch` / 412 `content_hash_mismatch`。
  2. 懒过期：同步检查轮次 deadline、`quotes.valid_until`、价表有效期；若 quote 过期 → 落库 `EXPIRED`（及活动轮/任务）→ 409 `quote_expired`；价表过期 → 409 `price_expired`。
  3. 状态：必须 `APPROVED` 或 `DELIVERED`（`DRAFT`/`IN_REVIEW` → 409 `not_approved`；`REJECTED` → 409 `quote_rejected`；`EXPIRED` → 409 `quote_expired`；`SUPERSEDED`/`CANCELLED` → 409 `version_superseded`）；并验证最新已批准轮次 `status='APPROVED'` 且 `content_hash` 一致、`required_roles` 均有有效 `APPROVE` 决定（防绕过）。
  4. 若该 quote revision 已有 `delivery_packages` FORMAL 包：同键重放返回缓存 201；不同键返回 **200** 现有 `PackageManifest`（不重复渲染，不新增审计）；包状态非 FORMAL/生成失败 → 503 `service_unavailable` 或重试清理（见模块 8）。
  5. 渲染 4 个正式文件（模板见模块 8）到 `PILOT_ARTIFACT_DIR` 临时目录并校验 digest/size；原子重命名到正式对象路径；插入 `delivery_packages`（FORMAL）与 4 条 `artifacts`；更新 quote `status='DELIVERED'`、`row_version += 1`、`updated_at=now()`；同事务审计 `artifact.generated`（`resource_id=package_id`）+ `quote.delivered`（`resource_id=quote_id`）。
- 成功 **201**（或已存在 **200**）`PackageManifest`：
  ```json
  {
    "package_id": "PKG-...", "status": "FORMAL",
    "quote_id": "Q-...", "revision": 1, "content_hash": "...",
    "template_version": "P2-TPL-1", "price_version": "PL-01",
    "release_id": "K1", "approval_policy_version": "P2-AP-1",
    "generated_at": "2026-12-31T00:00:00Z",
    "manifest": { "...模块 8.3 manifest JSON 完整对象..." },
    "artifacts": [
      {"id": "ART-...", "kind": "QUOTE", "format": "html", "filename": "quote.html", "size_bytes": 1234, "digest": "<64hex>", "content_type": "text/html; charset=utf-8", "download_url": "/v1/artifacts/ART-.../download"}
    ]
  }
  ```
  `artifacts` 顺序固定 `[QUOTE, PROPOSAL, CITATIONS, MANIFEST]`。

**`GET /v1/artifacts/{artifact_id}/download`**（R6 实时鉴权）：
- 权限/判定顺序：
  1. 认证 401；`member()` active 检查：成员不存在/停用 → 403 `forbidden`；role 非 `sales` → 403 `forbidden`（角色改岗撤权）。
  2. artifact 查询：不存在或 `tenant_id != actor.tenant_id` → 404 `not_found`；role=sales 但 `opportunity.owner_id != actor.user_id` → 404 `not_found`（隐藏）。
  3. 懒过期检查（quote/round/date）；价表过期 → 409 `price_expired`。
  4. quote/版本/状态校验（对 artifact 对应的 `quote_id, quote_rev`）：
     - `quote_rev != 最新 revision` 或 quote `status='SUPERSEDED'`/`superseded_by_rev` 非空 → 409 `version_superseded`；
     - quote `status='REJECTED'` → 409 `quote_rejected`；
     - quote `status='EXPIRED'` 或 `valid_until <= now()`（先懒过期）→ 409 `quote_expired`；
     - quote `status IN ('DRAFT','IN_REVIEW')` → 409 `not_approved`；
     - quote `status IN ('APPROVED','DELIVERED')` 通过（`APPROVED` 尚未生成包则 artifact 不存在 → 404，不触及）。
  5. package/artifact：package `status='FORMAL'`、artifact `status='FORMAL'`、`object_key` 合法且解析路径位于 `PILOT_ARTIFACT_DIR` 内（模块 8.5）；否则 503 `service_unavailable`（`retryable=true`）或 404（DB 行不存在）。
- 成功 **200** 文件流（`StreamingResponse`/`FileResponse`，不静态挂载）响应头：
  - `Content-Type: <artifact.content_type>`
  - `Content-Length: <size_bytes>`
  - `Content-Disposition: attachment; filename="<filename>"`（ASCII 文件名 `quote.html`/`proposal.html`/`citations.csv`/`manifest.json`）
  - `X-Content-SHA256: <artifact.digest>`
  - `X-Trace-ID: <trace>`
  - `Cache-Control: no-store`、`X-Content-Type-Options: nosniff`
- 审计：每次成功返回流时写 `artifact.downloaded`（`resource_id=artifact_id`；`details:{package_id, quote_id, quote_rev, kind, format, digest}`）；下载流中断不补写/不重复；失败/拒绝不写审计（P2 仅记录成功业务/交付事件，见模块 7）。

### 2.3 权限矩阵（主体 × 端点）

| 端点 | sales owner | sales 非 owner | technical/finance（受派本任务） | technical/finance（未受派/PENDING 之外） | product_manager / knowledge_admin | 其他租户 |
|---|---|---|---|---|---|---|
| `POST /v1/opportunities` | ✅ 201 | ✅（只能建自己名下） | 403 | 403 | 403 | 客户 404/403 |
| `GET /v1/opportunities`、`/{id}` | ✅ 本人 | ❌ 404 | ✅ 仅 PENDING 任务期间（P1 `visible`） | 404 | 404/空列表 | 404/空列表 |
| requirements GET/drafts/PUT | ✅ | 404 | 404（不开放审批读需求原文） | 404 | 404 | 404 |
| matches / proposals | ✅ | 404 | 404 | 404 | 404 | 404 |
| `POST /opportunities/{id}/quotes`、`GET /quotes/{id}`、`GET compare` | ✅（compare 全量） | 404 | 仅 compare：财务裁剪/技术裁剪（存在该 `quote_id` 任一任务记录） | 404 | 404 | 404 |
| `POST /quotes/{id}/revisions`、`POST /quotes/{id}/reviews`、`POST /quotes/{id}/artifacts` | ✅ | 404 | 403（受派审批人走审批端点） | 404 | 404 | 404 |
| `GET /review-tasks`、`GET /review-tasks/{id}`、`POST .../decisions` | 404 | 404 | ✅ 仅 `assignee_id=actor`；旧行 PENDING-only，P2 行关闭后只读 200；决定需 PENDING | 404 | 404 | 404 |
| `GET /artifacts/{id}/download` | ✅ 当前 version + 有效期 + 未撤权 | 404 | 404（非销售/非 owner） | 404 | 404 | 404 |

- 成员停用/改岗：`member()` 每次请求实时读取 `memberships`；停用 → 403 `forbidden`（P1 `test_disabled_member_cannot_replay_a_stored_response` 同模式）；改岗后不再满足角色要求 → 403/404（当前 `visible` 返回空/404，写操作 `forbidden` 403；下载按 2.2.10 第 1 步 403）。
- 自审：即使任务被错误派给提交人，`POST decisions` 返回 403 `self_approval_forbidden`；送审时已用 422 `no_eligible_approver` 阻断。

### 2.4 错误码注册表（P1 保留 + P2 新增）

统一响应体：`{"code": str, "message": str, "trace_id": str, "retryable": bool, "field_errors": [str]}`（`src/pilot/api/responses.py`）。`retryable=true` **仅** 503 依赖不可用；其余 false。`message` 为固定中文、安全文案，不含原始输入/令牌/SQL/路径/堆栈/客户原话。

| HTTP | `code` | 触发条件 | `retryable` | `field_errors` 示例 |
|---:|---|---|---|---|
| 401 | `unauthorized` | 无/非法/过期/签名或声明不符 JWT（P1 行为） | false | `[]` |
| 403 | `forbidden` | 成员停用/不存在；角色无权执行可见动作；改岗撤权；非 sales 调用销售写接口 | false | `[]` |
| 403 | `self_approval_forbidden` | 决定人 == 轮次 `submitted_by` / 商机 owner | false | `[]` |
| 404 | `not_found` | 资源不存在、跨租户、非本人/非受派、旧版 artifact 对销售隐藏（本契约明确以 409 表达的场景除外）、P1 旧任务已关闭 | false | `[]` |
| 404/405 | `http_error` | 未匹配路由/方法（P1 `responses.py` HTTPException 兜底，保持） | false | `[]` |
| 409 | `idempotency_conflict` | 同幂等键同 scope 但请求摘要不同（P1 已有） | false | `[]` |
| 409 | `state_conflict` | 状态不允许且无更具体码（如 `IN_REVIEW` 再次送审、`DELIVERED` 修订、P1 旧任务决定） | false | `[]` |
| 409 | `version_superseded` | 操作旧 revision / 旧版 artifact / 已 SUPERSEDED 轮次 | false | `[]` |
| 409 | `quote_rejected` | 报价为 `REJECTED`，送审/生成/下载被拒 | false | `[]` |
| 409 | `quote_expired` | 报价 `valid_until <= now()`（读取/懒过期后）；送审/生成/下载 | false | `[]` |
| 409 | `price_expired` | 价表在当前 DB UTC 时间不在 `[effective_from, effective_to)`；定价/修订/送审/生成/下载 | false | `[]` |
| 409 | `quote_blocked` | 报价 `can_submit=false`（超预算）仍尝试送审 | false | `[]` |
| 409 | `quote_exists` | 商机已有报价链，仍 `POST /opportunities/{id}/quotes`（非重放） | false | `[]` |
| 409 | `requirement_not_confirmed` | 最新需求非 `CONFIRMED` 时调用 E04/E05/E06 | false | `[]` |
| 409 | `not_approved` | `DRAFT`/`IN_REVIEW` 时申请交付/下载 | false | `[]` |
| 409 | `round_closed` | 轮次已 `APPROVED`/`REJECTED` 后他人再提交决定/重复决定 | false | `[]` |
| 409 | `round_expired` | 轮次到期懒过期后提交决定、或读/查询到已过期轮次 | false | `[]` |
| 409 | `already_decided` | 同一 task 已有最终决定，不同幂等键再次提交 | false | `[]` |
| 412 | `version_mismatch` | `If-Match`/`row_version` 不匹配；`base_rev`/`round_no`/payload `revision` 与最新不符 | false | `[]` |
| 412 | `content_hash_mismatch` | 请求 `content_hash` 与当前报价/轮次摘要不符 | false | `[]` |
| 422 | `invalid_request` | Pydantic 字段格式/类型/长度/额外字段/缺 `Idempotency-Key` 或 `If-Match`/非法 reason 等 | false | `["title"]`/`["discount_requested"]`/`["if-match"]`/`["reason"]` 等 |
| 422 | `discount_out_of_range` | `discount_requested > 0.10`（E02 草稿 / E03 确认 / E06 创建 / E07 修订；**拒绝入库**） | false | `["discount_requested"]` |
| 422 | `site_total_mismatch` | `site_readers` 合计 != `readers_total`（E02/E03） | false | `["site_readers","readers_total"]` |
| 422 | `no_eligible_approver` | 送审时某必审岗位 active 成员数 ≠1，或审批人=提交人，或技术=财务 | false | `[]` |
| 503 | `service_unavailable` | 数据库/文件系统/必要依赖不可用；幂等缓存未完成；文件缺失/读取失败（P1 `unavailable()`） | **true** | `[]` |
| 500 | `internal_error` | 未预期异常，已记录 trace，响应不含敏感信息（P1 行为） | false | `[]` |

### 2.5 `src/pilot/api/responses.py` 的 `field_errors` 白名单扩展

现有 `known` 集合（P1）：`title, account_id, budget_incl_tax, currency, limit, offset, idempotency-key`。批准后改为以下并集（全部小写；`loc[-1]` 归一化；未知/额外字段仍回落 `"request"`，不回显用户输入）：

```python
known = {
    # P1 保持
    "title", "account_id", "budget_incl_tax", "currency", "limit", "offset", "idempotency-key",
    # P2 新增（含嵌套 leaf 字段名）
    "raw_request", "message_id",
    "fields", "site_readers", "readers_total", "needs_platform", "needs_install",
    "discount_requested", "source_refs", "confirm",
    "requirement_rev", "match_id", "proposal_rev", "proposal_id",
    "base_rev", "changes", "reason", "revision", "content_hash",
    "discount_rate", "round_no", "decision", "status", "rev",
    "from_rev", "to_rev",
    "if-match",
    "opportunity_id", "quote_id", "task_id", "artifact_id",
}
```
- 校验错误输出：`fields` 为映射后合法名去重排序（现有 `responses.py` 行为 `sorted(fields)`）；未知字段/额外字段统一 `"request"`；不返回用户输入原文/字段值/解析器原始错误。
- P1 测试 `test_invalid_input_never_echoes_the_original_text` 必须继续通过（敏感值不出现在响应）。

### 2.6 统一 E03 缺项口径（总结，唯一）

| 情况 | HTTP / code | 状态与副作用 |
|---|---|---|
| 字段类型/格式非法、额外字段、非法 `source_refs` | 422 `invalid_request` | 不落库 |
| `site_readers` 合计与 `readers_total` 不一致 | 422 `site_total_mismatch` | 不落库 |
| `discount_requested` 非空且 > 0.10（E02 草稿 / E03 确认） | 422 `discount_out_of_range` | 不落库、不生成任何版本 |
| 确认时任一必填字段缺失/null（C03：`site_readers=null, readers_total=240`） | **200**（无错误码；响应 `status="DRAFT"`, `confirmed=false`, `missing=[...]`, `ask_for=[...]`） | 落库/复用 DRAFT 版本；无 CONFIRMED、无 match/proposal/quote、无审批任务；C03：`ask_for=["site_readers"]`, `quote_count=0`, `approval_task_count=0` |
| 字段齐全且合法 + `confirm=true` | **200**（`status="CONFIRMED"`, `confirmed=true`, `missing=[]`, `ask_for=[]`；相同内容已确认时复用最新版本不递增） | 落库 CONFIRMED 版本；审计 `requirement.confirmed` |
| `confirm=false` | **200**（`status="DRAFT"`, `confirmed=false`, `missing`/`ask_for` 按当前字段计算） | 落库 DRAFT 版本；审计 `requirement.draft_saved` |

---

## 模块 3 · CCR-P2-09 报价标识、修订、逐行比较与 `content_hash` 规范化算法

### 3.1 报价标识与版本模型

- **稳定 `quote_id` + 单调 `revision`**：一个商机仅有一条报价链；`POST /v1/opportunities/{opportunity_id}/quotes` 首次创建生成 `quote_id`（UUID4 hex，32 字符小写；如 `Q-` 前缀视实现可省，但须匹配 `^[A-Za-z0-9_-]{1,128}$` 并全链路稳定），`revision=1`。后续修订由 `POST /v1/quotes/{quote_id}/revisions` 在同一 `quote_id` 上生成 `revision = base_rev + 1`；`quote_id` 永不变化。
- 数据库 PK `(tenant_id, quote_id, rev)`；唯一 `(tenant_id, opportunity_id, rev)`；修订链 `base_rev = rev - 1`；`superseded_by_rev = rev + 1`（被新版本替代时写旧行）。`GET /v1/quotes/{quote_id}` 默认返回最新 revision；`?revision=n` 返回指定版本（只读历史）。
- **`base_rev` 与 `If-Match` 语义**：
  - `POST /v1/quotes/{quote_id}/revisions` 请求必须同时提供：
    - `If-Match: "<latest_row_version>"`：最新 revision 行的 `row_version`（从 `GET /v1/quotes/{quote_id}` 响应体 `row_version` 或 `ETag` 获得），不匹配 → **412 `version_mismatch`**；缺失 → 422 `invalid_request` `field_errors:["if-match"]`。
    - body `base_rev`：必须等于最新 revision（`max(rev)`），不匹配 → **412 `version_mismatch`**。
  - 两者都在同一事务内对最新 quote 行 `SELECT ... FOR UPDATE` 后校验；任一失败不产生任何写入。`POST /v1/quotes/{quote_id}/reviews` 同样要求 `If-Match` 等于最新行 `row_version`，body `revision` 等于最新 revision，body `content_hash` 等于最新行 `content_hash`；分别映射 412 `version_mismatch` / `content_hash_mismatch`。
- **可变更集（`changes`）**（`extra="forbid"`）：
  - `discount_requested`（可选十进制字符串，`0.00–0.10`；>0.10 → 422 `discount_out_of_range`；缺省继承 base），
  - `requirement_rev`（可选 int；必须引用该商机最新 `CONFIRMED` 需求版本；缺省继承 base），
  - `proposal_rev`（可选 int；必须引用该商机最新方案版本且与 `requirement_rev`/`match_id` 自洽；缺省继承 base），
  - `match_id`（可选 str；与 `proposal_rev` 成对，缺省继承 base）。
  - 不支持直接改行项数量/单价/SKU/税额：数量由已确认需求按固定目录推导；单价只从冻结价表 PL-01 取；请求出现未知键一律 422（禁止客户端指定价格/金额，`docs/00-ssot` 不变量 3、`docs/02-architecture/02-V0.1-decisions.md` E06）。
  - 若 `requirement_rev` 或 `proposal_rev` 相对 base 发生变化，则重新计算行项、金额、blockers、required_roles、content_hash；否则仅更新折扣重算金额等（仍重算 hash）。
  - `reason` 必填 1–200 字符（trim 后），写 `quotes.change_reason`。

### 3.2 定价算法（唯一口径，Backend/QA 共用一个纯 Python 模块）

输入（全部来自数据库快照，禁止请求提供）：`fields.site_readers`（正整数数组）、`needs_platform`/`needs_install`（bool）、`budget_incl_tax`（Decimal，str 解析）、`discount_rate`（Decimal 0–0.10）、价表 `PL-01`：`tax_rate=0.130000`、`rounding=ROUND_HALF_UP`、`quantum=0.01`、4 个 SKU 单价。

```python
from decimal import Decimal, ROUND_HALF_UP

QUANTUM = Decimal("0.01")

def money(x: Decimal) -> Decimal:
    return x.quantize(QUANTUM, rounding=ROUND_HALF_UP)

def price_line(qty: int, unit_price: Decimal, discount: Decimal, tax_rate: Decimal):
    if type(qty) is not int or qty <= 0:
        raise ValueError("qty must be positive int")
    if unit_price < 0:
        raise ValueError("unit price negative")
    if not (Decimal("0") <= discount <= Decimal("0.10")):
        raise ValueError("discount out of range")
    if not (Decimal("0") <= tax_rate <= Decimal("1")):
        raise ValueError("tax out of range")
    subtotal = money(unit_price * qty)                  # 折前未税行金额
    net = money(subtotal * (Decimal("1") - discount))   # 折后未税，逐行 ROUND_HALF_UP
    tax = money(net * tax_rate)                         # 逐行税额，基于折后未税
    gross = net + tax
    return subtotal, net, tax, gross
```

- 数量推导：`READER.qty = sum(site_readers)`；`CTRL.qty = sum(ceil(n / 20) for n in site_readers)`（Python 整数 `(n + 19)//20`；禁止合并总数取整；20→1、21→2、79/80/81→4/4/5、80×3→12）；`PLATFORM.qty = 1` 当且仅当 `needs_platform is True`（否则该行省略）；`INSTALL.qty = 1` 当且仅当 `needs_install is True`（否则省略）。
- 汇总：`subtotal_excl_tax = Σ subtotal`；`net_total = Σ net`；`tax_total = Σ tax`；`gross_total = Σ gross`；`over_budget_by = max(gross_total - budget_incl_tax, Decimal("0.00"))`；`blockers`：当 `gross_total > budget_incl_tax` 时 `[{"code":"over_budget","message":f"超出预算 {over_budget_by:.2f} 元，禁止送审。","over_budget_by":f"{over_budget_by:.2f}"}]`，否则 `[]`；`can_submit = (len(blockers) == 0)`。
- 审批岗位：`required_roles = ["technical"] + (["finance"] if discount_rate > Decimal("0.05") else [])`（严格大于 5%；`0.05`→仅技术；`0.050001`→双审；`0.10`→双审；`required_roles` 固定顺序，不排序字母序）。
- 舍入验证：`README`/`docs/07-testing/01-样例矩阵.md` 的 0.50 元双行税率 13% 用例：每行 `net=0.50, tax=money(0.065)=0.07`，合计 `tax_total=0.14`（禁止先汇总再舍入得 0.13）。
- 整单样例（OP-001 8%）：`subtotal_excl_tax=340000.00`, `net_total=312800.00`, `tax_total=40664.00`, `gross_total=353464.00`, `over_budget_by=0.00`, `can_submit=true`, `required_roles=["technical","finance"]`（`docs/01-design.md §01`、`docs/07-testing/01-样例矩阵.md`、`fixtures/park.json` C01）。
- 超预算（C02 5%）：`discount_rate=0.050000`, `net_total=323000.00`, `tax_total=41990.00`, `gross_total=364990.00`, `over_budget_by=4990.00`, `can_submit=false`, `required_roles=["technical"]`（5% 仅技术），`blockers=[{"code":"over_budget","message":"超出预算 4990.00 元，禁止送审。","over_budget_by":"4990.00"}]`；不创建任何审批任务（提交时 409 `quote_blocked`）。
- 10% 修订（C06 V2）：`discount_rate=0.100000`, `net_total=306000.00`, `tax_total=39780.00`, `gross_total=345780.00`, `can_submit=true`, `required_roles=["technical","finance"]`；与 V1 8% 含税差 `−7684.00`。

### 3.3 `content_hash` 规范化序列化规范（无歧义）

**输入对象**（固定键集合，全部来自数据库快照；不使用任何请求原始字段、`quote_id`、`revision`、时间戳、状态、`valid_until`、`created_by`、`row_version`、`blockers`/`over_budget_by`/`can_submit`、`name` 等展示字段）：

| 键 | 类型 | 值来源/格式 |
|---|---|---|
| `schema_version` | string | 固定 `"p2-quote-v1"` |
| `requirement_rev` | integer | 冻结需求 revision |
| `proposal_rev` | integer | 冻结方案 revision（P2 `1`） |
| `price_version` | string | `quotes.price_book_id`（`"PL-01"`） |
| `release_id` | string | `"K1"` |
| `approval_policy_version` | string | `"P2-AP-1"` |
| `template_version` | string | `"P2-TPL-1"` |
| `currency` | string | `"CNY"` |
| `budget_incl_tax` | string | 金额固定 2 位（`format(d, ".2f")`） |
| `discount_rate` | string | 比率固定 6 位（`format(d, ".6f")`，如 `"0.080000"`） |
| `tax_rate` | string | 比率固定 6 位（`"0.130000"`） |
| `rounding` | string | `"ROUND_HALF_UP"` |
| `quantum` | string | 比率固定 6 位（`"0.010000"`） |
| `required_roles` | array[string] | 固定顺序：`["technical"]` 或 `["technical","finance"]` |
| `lines` | array[object] | 按 `line_no` 升序（READER→CTRL→PLATFORM→INSTALL，省略的行不出现）；每项仅 `sku`(string), `qty`(integer), `unit_price_excl_tax`(2 位), `net`(2 位), `tax`(2 位), `gross`(2 位) |
| `subtotal_excl_tax` | string | 2 位 |
| `net_total` | string | 2 位 |
| `tax_total` | string | 2 位 |
| `gross_total` | string | 2 位 |
| `citations` | array[object] | 按 `(release_id, document_id)` 升序；每项仅 `document_id`(string), `release_id`(string), `page`(integer), `paragraph`(integer)；不包含 title/text 文案（避免文案改动改变金额快照摘要） |

- **编码算法（规范性）**：`payload_bytes = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")`（键按 Python `sort_keys=True` Unicode 码点升序；无空格；无换行；UTF-8；不转义非 ASCII；对象中禁止浮点数/`NaN`/`None`/二进制，整数仅用于 qty/rev/page/paragraph；字符串为 NFC 形式但本对象全 ASCII）。输出 `content_hash = hashlib.sha256(payload_bytes).hexdigest()`（64 位小写十六进制）。等价约束：所有 Decimal 一律先量化为字符串再入对象，绝不使用 JSON number 表示金额/比率；等价于 RFC 8785 对本受限对象的结果（无浮点、无乱序数组）。
- 实现要求：唯一实现文件 `src/pilot/domain/content_hash.py`（Backend），`build_quote_hash_payload(...) -> dict` + `canonical_json(obj) -> str` + `sha256`；`quotes.content_hash` 与 API `content_hash`、`review_rounds.content_hash`、`review_decisions.content_hash`、`delivery_packages.content_hash`、下载/清单全部引用同一个值；任何决定/修订/交付/下载只比较该值，不重算当前价表。

**测试向量 1（OP-001 8% 折扣，C01）**：
规范 JSON（`json.dumps` 输出，一字不差）：
```json
{"approval_policy_version":"P2-AP-1","budget_incl_tax":"360000.00","citations":[{"document_id":"D1@2","page":4,"paragraph":2,"release_id":"K1"},{"document_id":"D2@1","page":2,"paragraph":3,"release_id":"K1"}],"currency":"CNY","discount_rate":"0.080000","gross_total":"353464.00","lines":[{"gross":"199603.20","net":"176640.00","qty":240,"sku":"READER","tax":"22963.20","unit_price_excl_tax":"800.00"},{"gross":"57385.92","net":"50784.00","qty":12,"sku":"CTRL","tax":"6601.92","unit_price_excl_tax":"4600.00"},{"gross":"70692.80","net":"62560.00","qty":1,"sku":"PLATFORM","tax":"8132.80","unit_price_excl_tax":"68000.00"},{"gross":"25782.08","net":"22816.00","qty":1,"sku":"INSTALL","tax":"2966.08","unit_price_excl_tax":"24800.00"}],"net_total":"312800.00","price_version":"PL-01","proposal_rev":1,"quantum":"0.010000","release_id":"K1","required_roles":["technical","finance"],"requirement_rev":1,"rounding":"ROUND_HALF_UP","schema_version":"p2-quote-v1","subtotal_excl_tax":"340000.00","tax_rate":"0.130000","tax_total":"40664.00","template_version":"P2-TPL-1"}
```
**SHA-256**：`421cf87c889c5dd2d2159612d843ee430fb12ee16d76779cbe2eb532a80ea441`

**测试向量 2（OP-001 10% 修订，C06 V2）**：同字段，`discount_rate="0.100000"`、`net_total="306000.00"`、`tax_total="39780.00"`、`gross_total="345780.00"`，行项：
- READER qty 240, unit 800.00, net 172800.00, tax 22464.00, gross 195264.00
- CTRL qty 12, unit 4600.00, net 49680.00, tax 6458.40, gross 56138.40
- PLATFORM qty 1, unit 68000.00, net 61200.00, tax 7956.00, gross 69156.00
- INSTALL qty 1, unit 24800.00, net 22320.00, tax 2901.60, gross 25221.60
**SHA-256**：`de89fa899faa4ec2cd61c34ce19091d3ca74143efc84e464e1e5f6aed37fb186`

**测试向量 3（OP-001 5% 超预算 C02）**：`discount_rate="0.050000"`、`required_roles=["technical"]`、`net_total="323000.00"`、`tax_total="41990.00"`、`gross_total="364990.00"`，行项：
- READER net 182400.00, tax 23712.00, gross 206112.00
- CTRL net 52440.00, tax 6817.20, gross 59257.20
- PLATFORM net 64600.00, tax 8398.00, gross 72998.00
- INSTALL net 23560.00, tax 3062.80, gross 26622.80
**SHA-256**：`376f8a3e750c480beb54d3de268b0cc89b23543455e21322422787f77f90a163`

（QA 必须把三个向量写入 `tests/unit/test_p2_content_hash.py`，禁止依赖运行时当前时间/价表重新生成期望值。）

### 3.4 逐行比较 `Comparison` JSON 结构（唯一规范）

`POST /quotes/{quote_id}/revisions` 响应中的 `comparison` 与 `GET /quotes/{quote_id}/compare` 响应返回同一结构（角色裁剪版仅把无权字段置 `null`）：

```json
{
  "quote_id": "Q-...",
  "opportunity_id": "OP-001",
  "from_revision": 1,
  "to_revision": 2,
  "old_status": "IN_REVIEW",
  "new_status": "DRAFT",
  "approval_invalidated": true,
  "currency": "CNY",
  "discount_rate": {"from": "0.080000", "to": "0.100000", "delta": "0.020000"},
  "required_roles": {"from": ["technical", "finance"], "to": ["technical", "finance"]},
  "totals": {
    "budget_incl_tax": "360000.00",
    "subtotal_excl_tax": {"from": "340000.00", "to": "340000.00", "delta": "0.00"},
    "net_total": {"from": "312800.00", "to": "306000.00", "delta": "-6800.00"},
    "tax_total": {"from": "40664.00", "to": "39780.00", "delta": "-884.00"},
    "gross_total": {"from": "353464.00", "to": "345780.00", "delta": "-7684.00"},
    "over_budget_by": {"from": "0.00", "to": "0.00", "delta": "0.00"},
    "can_submit": {"from": true, "to": true}
  },
  "lines": [
    {
      "line_no": 1, "sku": "READER", "name": "门禁读头",
      "change": "changed",
      "qty": {"from": 240, "to": 240, "delta": 0},
      "unit_price_excl_tax": {"from": "800.00", "to": "800.00", "delta": "0.00"},
      "line_subtotal_excl_tax": {"from": "192000.00", "to": "192000.00", "delta": "0.00"},
      "net": {"from": "176640.00", "to": "172800.00", "delta": "-3840.00"},
      "tax": {"from": "22963.20", "to": "22464.00", "delta": "-499.20"},
      "gross": {"from": "199603.20", "to": "195264.00", "delta": "-4339.20"}
    }
  ],
  "added_lines": [{"line_no": 3, "sku": "PLATFORM", "name": "统一管理平台", "qty": 1, "unit_price_excl_tax": "68000.00", "line_subtotal_excl_tax": "68000.00", "net": "61200.00", "tax": "7956.00", "gross": "69156.00"}],
  "removed_lines": [],
  "requirement_rev": {"from": 1, "to": 1},
  "proposal_rev": {"from": 1, "to": 1},
  "evidence_changed": false
}
```
规则：
- `lines` 以 `to_revision` 的行顺序（`line_no` 升序）为主，包含并集：`from` 无而 `to` 有的进 `added_lines`（并在 `lines` 中给出 `change="added"`、`from` 各数值字段为 null）；`from` 有而 `to` 无的进 `removed_lines`（`lines` 中 `change="removed"`、`to` 各数值字段为 null）；同 SKU 数值完全一致 `"unchanged"`，否则 `"changed"`。
- `delta` 统一为 `to - from` 的固定小数位十进制字符串（`delta="0.00"` 不省略）；`qty.delta` 为整数；`name` 为 `to` 快照名（removed 时取 `from`）。
- 角色裁剪（模块 4 表）：财务仍看到全部金额/折扣/合计字段，`requirement_rev/proposal_rev/evidence_changed` 保留或置 null？财务查看受派差异（价格依据/折扣）；`requirement_rev/proposal_rev/evidence_changed` 可保留（版本号不泄露商业敏感）；技术裁剪版：`discount_rate`、`totals` 全部金额键、`lines` 中所有价格/税额/净额/小计字段、`added_lines`/`removed_lines` 的金额字段一律 `null`，保留 `qty`、`line_no`、`sku`、`name`、`change`、`requirement_rev`、`proposal_rev`、`evidence_changed`；`approval_invalidated` 对两角色可见；非法角色 404。销售本人全量。
- 修订返回的 `quote` 对象为新 revision 的 `QuoteDetail`（`status="DRAFT"`, `row_version=1`）；`approval_invalidated`：源状态为 `IN_REVIEW`/`APPROVED` 时 true，否则 false。

---

## 模块 4 · CCR-P2-10 审批读取、岗位字段裁剪与历史轮次只读契约

### 4.1 `GET /v1/review-tasks` 列表

- 权限：`technical` / `finance`，仅返回 `assignee_id = actor.user_id` 且 `tenant_id = actor.tenant_id`；其他角色 404；停用成员 403。
- 查询：`status` 可选 `PENDING|APPROVED|REJECTED|EXPIRED|CANCELLED|ALL`（默认 `PENDING`；`ALL` 返回全部历史/当前）；`limit` 1–100 默认 20；`offset` 0–1_000_000 默认 0。查询前先执行同步懒过期（仅对该 actor 受派任务涉及的 PENDING 轮次）。
- 响应 200 `{items, limit, offset}`；`items[]`（`ReviewTaskSummary`）：
  ```json
  {
    "id": "RT-...", "tenant_id": "t_demo", "opportunity_id": "OP-001",
    "assignee_id": "tech_1", "status": "PENDING",
    "round_id": "RR-...", "round_no": 1, "quote_id": "Q-...", "quote_rev": 1,
    "required_role": "technical", "content_hash": "<64hex>",
    "deadline_at": "2027-01-02T00:00:00Z", "decided_at": null,
    "created_at": "2026-12-31T00:00:00Z", "row_version": 1
  }
  ```
  P1 旧行（`round_id IS NULL`）若 `status='PENDING'` 也可出现在列表，P2 新字段返回 `null`；已关闭 P1 旧行不出现（保持 P1 隐藏语义，测试不回归）。列表不返回任何金额/证据/意见字段。

### 4.2 `GET /v1/review-tasks/{task_id}` 详情（P1 兼容 + P2 扩展）

顶层保留 P1 5 字段（`id, tenant_id, opportunity_id, assignee_id, status`），追加 P2 字段与嵌套对象：
```json
{
  "id": "RT-...", "tenant_id": "t_demo", "opportunity_id": "OP-001",
  "assignee_id": "tech_1", "status": "PENDING",
  "round_id": "RR-...", "round_no": 1, "quote_id": "Q-...", "quote_rev": 1,
  "required_role": "technical", "content_hash": "<64hex>",
  "deadline_at": "2027-01-02T00:00:00Z", "decided_at": null,
  "created_at": "2026-12-31T00:00:00Z", "row_version": 1,
  "round": {
    "id": "RR-...", "quote_id": "Q-...", "quote_rev": 1, "round_no": 1,
    "status": "PENDING", "content_hash": "<64hex>",
    "approval_policy_version": "P2-AP-1", "required_roles": ["technical", "finance"],
    "deadline_at": "2027-01-02T00:00:00Z", "resolved_at": null
  },
  "quote": {
    "quote_id": "Q-...", "revision": 1, "status": "IN_REVIEW",
    "currency": "CNY", "content_hash": "<64hex>", "valid_until": "2027-01-30T00:00:00Z",
    "row_version": 2
  },
  "snapshot": { "...按角色裁剪，见 4.3..." },
  "resolution": null,
  "can_decide": true
}
```
- 读取权限/历史只读迁移边界：
  - **P1 旧行（`round_id IS NULL`）**：仅 `role IN ('technical','finance') AND assignee_id=actor AND status='PENDING'` 返回 200（响应仅 P1 5 字段 + 新字段 `null`，`snapshot=null`/`resolution=null`/`can_decide=false`）；其他情况 404 — **完全保持 P1 `test_review_approvers_are_scoped_to_their_own_task` 对关闭旧行 404 的断言与 `visible()` PENDING-only 语义**。
  - **P2 行（`round_id IS NOT NULL`）**：`role IN ('technical','finance') AND assignee_id=actor` 可读 200（无论轮次 PENDING/APPROVED/REJECTED/EXPIRED/CANCELLED），作为“受派人对已结束轮次只读访问”的正式接口；只读历史不恢复 `/v1/opportunities/{id}` 的读取权限（P1 `visible()` 不变），审批人所需信息全部在 `summary` 快照中。非受派、销售、其他租户、其他角色一律 404；停用成员 403。
- `resolution`：轮次终结后非空（对受派审批人可见）：
  ```json
  {"outcome": "REJECTED", "rejection": {"role": "finance", "reason": "需调整折扣", "decided_at": "2026-12-31T01:00:00Z"}, "resolved_at": "2026-12-31T01:00:00Z"}
  ```
  `outcome="APPROVED"` 时 `rejection=null`；`EXPIRED/CANCELLED` 时 `rejection=null` 且 `outcome` 对应值；`PENDING` 时为 `null`。对受派审批人，轮次内的驳回理由可见（D06 展示“本轮已关闭。驳回理由…”）；**无通过意见字段**（P2 无内部审批意见存储）。
- `can_decide`：仅当 `task.status='PENDING' AND round.status='PENDING' AND actor == assignee AND actor != round.submitted_by AND actor != opportunity.owner_id` 且懒过期未发生时 true；否则 false（前端隐藏表单，服务端仍强校验）。
- `snapshot`：按 `task.required_role`（或 actor 角色）二选一，严格字段裁剪：

### 4.3 岗位字段裁剪表（技术 / 财务 / 销售进度）

| 数据块 / 字段 | 技术视角（`required_role='technical'`） | 财务视角（`required_role='finance'`） | 销售视角（`GET /quotes/{id}.review_progress`，仅进度） |
|---|---|---|---|
| `task`/`round` 元数据（id, round_no, status, content_hash, deadline_at, decided_at, row_version） | ✅ | ✅ | ✅（task_id/role/status/assignee_id/decided_at/deadline_at；不含 content_hash? 可含，非敏感） |
| `opportunity` 标识（id, title, account_id） | ✅（仅标题/标识） | ✅（仅标题/标识） | ✅ |
| 原始需求 `fields.site_readers`、`readers_total`、`needs_platform`、`needs_install` | ✅ | ❌ 不返回 | ❌（销售自己的需求页可另行 `GET requirements`） |
| `capacity_result`（controllers_by_site/total, readers_per_controller） | ✅ | ❌ | ❌ |
| `dependency_path`、`unknowns` | ✅ | ❌ | ❌ |
| `proposal.lines`（sku,name,qty,unit,basis,source_refs） | ✅（不含价格） | ❌ | ❌ |
| `citations`（D1@2、D2@1 白名单） | ✅ | ❌ | 销售在 quote 详情可见（客户可见引用） |
| 报价行 `quote_lines`：`line_no, sku, name, qty` | ✅（仅数量/配置） | ✅ | ✅（销售自有报价全量） |
| 报价行价格/金额：`unit_price_excl_tax`, `line_subtotal_excl_tax`, `net`, `tax`, `gross` | ❌ 不返回 | ✅ | ✅ |
| `budget_incl_tax`, `discount_rate`, `tax_rate`, `subtotal_excl_tax`, `net_total`, `tax_total`, `gross_total`, `over_budget_by` | ❌ 不返回 | ✅ | ✅ |
| `required_roles`, `approval_policy_version`, `required_roles`、阈值规则说明文本 | ✅（仅自己岗位/是否双审） | ✅（阈值 0–10%、>5% 加财务文案由服务端返回或前端静态） | ✅（进度） |
| 其他审批人的决定 `verdict`/`reason` | 仅轮次 `resolution`（outcome + 驳回理由/角色/时间）；无通过意见 | 同左 | 仅最终/有效驳回 `rejection{role,reason,decided_at}`；无通过意见 |
| `quote_id/revision/valid_until/price_version/release_id/requirement_rev/proposal_rev` | ✅（版本引用，不含金额） | ✅ | ✅ |
| `reason`（驳回理由全文） | 仅本轮 `resolution` 可见 | 仅本轮 `resolution` 可见 | 仅最终驳回原因可见（用于修订）；不用于模板交付文件 |
| 内部审批备注/通过意见/成本/记忆/令牌/原始客户原话 | ❌ 永不返回 | ❌ 永不返回 | ❌ 永不返回（销售原话在其本人 requirements 页可读） |

**技术视角 `snapshot` 精确结构**：
```json
{
  "role": "technical",
  "requirement": {
    "revision": 1, "site_readers": [80, 80, 80], "readers_total": 240,
    "needs_platform": true, "needs_install": true
  },
  "match": {
    "capacity_result": {"sites": 3, "readers_per_controller": 20, "site_readers": [80, 80, 80], "controllers_by_site": [4, 4, 4], "controllers_total": 12},
    "dependency_path": [["READER", "CTRL", "PLATFORM"]],
    "unknowns": []
  },
  "proposal": {
    "revision": 1,
    "lines": [
      {"line_no": 1, "sku": "READER", "name": "门禁读头", "qty": 240, "unit": "个", "basis": "sum(site_readers)", "source_refs": [{"document_id": "D1@2", "page": 4, "paragraph": 2}]},
      {"line_no": 2, "sku": "CTRL", "name": "控制器", "qty": 12, "unit": "台", "basis": "sum(ceil(site_readers/20))", "source_refs": [{"document_id": "D1@2", "page": 4, "paragraph": 2}]},
      {"line_no": 3, "sku": "PLATFORM", "name": "统一管理平台", "qty": 1, "unit": "套", "basis": "needs_platform", "source_refs": [{"document_id": "D2@1", "page": 2, "paragraph": 3}]},
      {"line_no": 4, "sku": "INSTALL", "name": "安装调试", "qty": 1, "unit": "项", "basis": "needs_install", "source_refs": [{"document_id": "D2@1", "page": 2, "paragraph": 3}]}
    ],
    "citations": [ "...D1@2,D2@1 完整白名单对象..." ]
  }
}
```
（技术视角不含任何价格/金额/折扣/税额/预算字段；即使模板或代码误取也由响应模型不接受额外字段。）

**财务视角 `snapshot` 精确结构**：
```json
{
  "role": "finance",
  "financial": {
    "currency": "CNY", "budget_incl_tax": "360000.00",
    "discount_rate": "0.080000", "tax_rate": "0.130000",
    "subtotal_excl_tax": "340000.00", "net_total": "312800.00",
    "tax_total": "40664.00", "gross_total": "353464.00",
    "over_budget_by": "0.00", "can_submit": true,
    "required_roles": ["technical", "finance"],
    "approval_policy_version": "P2-AP-1",
    "price_version": "PL-01", "release_id": "K1",
    "requirement_rev": 1, "proposal_rev": 1
  },
  "lines": [
    {"line_no": 1, "sku": "READER", "name": "门禁读头", "qty": 240, "unit_price_excl_tax": "800.00", "line_subtotal_excl_tax": "192000.00", "net": "176640.00", "tax": "22963.20", "gross": "199603.20"},
    {"line_no": 2, "sku": "CTRL", "name": "控制器", "qty": 12, "unit_price_excl_tax": "4600.00", "line_subtotal_excl_tax": "55200.00", "net": "50784.00", "tax": "6601.92", "gross": "57385.92"},
    {"line_no": 3, "sku": "PLATFORM", "name": "统一管理平台", "qty": 1, "unit_price_excl_tax": "68000.00", "line_subtotal_excl_tax": "68000.00", "net": "62560.00", "tax": "8132.80", "gross": "70692.80"},
    {"line_no": 4, "sku": "INSTALL", "name": "安装调试", "qty": 1, "unit_price_excl_tax": "24800.00", "line_subtotal_excl_tax": "24800.00", "net": "22816.00", "tax": "2966.08", "gross": "25782.08"}
  ]
}
```
（财务视角不含 `site_readers`/容量/依赖/引用证据/客户原话；仅价格依据与折扣/预算/税费，符合 `docs/00-ssot` 角色表“财务查看受派报价的价格依据和折扣”、`docs/02-roadmap.md` T38“财务看税费与折扣”。）

### 4.4 审批读取迁移边界（P1 → P2）

- P1 现有 `GET /v1/review-tasks/{id}` 仅 PENDING 可读、非技术/财务 404；P2 不改变 P1 旧行该行为（测试零回归）。
- P2 新行（`round_id IS NOT NULL`）扩展为：受派人可读已结束轮次（只读 200）；不再依赖 `/v1/opportunities/{id}` 的 PENDING 可见性来展示历史（`visible()` 保持 PENDING-only 不变）；`POST /decisions` 只对 PENDING 任务开放。
- 受派审批人不再能通过 `GET /v1/opportunities/{id}` 读取已关闭商机；如未来产品要求历史详情可读，需另行 CCR 修改 `visible()` 并同步更新 P1 测试 `test_review_approvers_are_scoped_to_their_own_task`（本包不修改该测试）。

---

## 模块 5 · CCR-P2-11 P2 对象状态机、并发竞态与 C06 口径统一

### 5.1 报价（`quotes`）状态迁移表

合法状态：`DRAFT`、`IN_REVIEW`、`APPROVED`、`DELIVERED`、`REJECTED`、`EXPIRED`、`SUPERSEDED`、`CANCELLED`（`CANCELLED` 在 P2 无主动 API，预留给未来撤销；本包不实现撤销端点）。

| 当前态 | 动作/触发 | 执行者 | 前置校验（全部满足） | 目标态 | 联动关闭/作废 | 失败码 |
|---|---|---|---|---|---|---|
| （无报价） | E06 创建 `POST /opportunities/{id}/quotes` | sales owner | 需求最新 CONFIRMED、proposal 最新匹配、0≤discount≤0.10、价表有效（`now()` 在窗口内）、商机无报价链 | `DRAFT`（rev=1） | 无 | 422 `discount_out_of_range`；409 `price_expired`/`quote_exists`/`requirement_not_confirmed`；412 `version_mismatch` |
| `DRAFT` | E07 修订 `POST /quotes/{id}/revisions` | sales owner | 最新 revision；`If-Match`+`base_rev` 匹配；可变更集合法；0≤discount≤0.10；价表有效 | 源→`SUPERSEDED`，新版本→`DRAFT`（rev+1） | 旧版不可提交；无旧活动轮次（DRAFT 无轮次）；写 `superseded_by_rev=新 rev` | 412 `version_mismatch`；422 `discount_out_of_range`/`invalid_request`；409 `price_expired`/`state_conflict` |
| `IN_REVIEW` | E07 修订 | sales owner | 同上 | 源→`SUPERSEDED`，新版本→`DRAFT` | 活动轮次→`CANCELLED`，PENDING 任务→`CANCELLED`；旧决定保留历史；旧版不可提交 | 同上 |
| `APPROVED` | E07 修订 | sales owner | 同上 | 源→`SUPERSEDED`，新版本→`DRAFT` | 旧批准失效（`approval_invalidated=true`）；旧版不可提交；旧交付件若有？P2 APPROVED 尚无包 | 同上 |
| `REJECTED` | E07 修订（重提需新版本） | sales owner | 最新 revision；`If-Match`+`base_rev`；可变更集；价表有效 | 源保持 `REJECTED`（置 `superseded_by_rev=新 rev`），新版本→`DRAFT` | 旧版不可提交；旧轮次保持 `REJECTED` 历史 | 412/422/409 同上（`state_conflict` 除外） |
| `EXPIRED` | E07 修订 | sales owner | 同上 | 源保持 `EXPIRED`（置 `superseded_by_rev=新 rev`），新版本→`DRAFT` | 新版本重新计算有效期 | 同上 |
| `DRAFT` | E08 送审 `POST /quotes/{id}/reviews` | sales owner | 最新 revision；`If-Match`、`revision`、`content_hash` 匹配；价表有效；报价未过 `valid_until`；`can_submit=true`/`blockers=[]`；每必审岗位恰 1 active 成员、审批人≠提交人/owner、技术≠财务 | `IN_REVIEW` | 创建 `review_rounds`（PENDING）+ 每岗位 `review_tasks`（PENDING）；`deadline_at=now()+48h`；写 `submitted_by/at` | 412 `version_mismatch`/`content_hash_mismatch`；409 `price_expired`/`quote_expired`/`quote_blocked`/`state_conflict`；422 `no_eligible_approver` |
| `IN_REVIEW` | 全部必审岗位 `APPROVE`（最后一项决定） | 受派审批人 | 任务 PENDING、round PENDING、actor=assignee、非提交人/owner、round_no+content_hash 匹配、未过 deadline/quote validity、价表有效 | `APPROVED` | round→`APPROVED`、`resolved_at=now()`；所有任务已 APPROVED；写 `quote.approved` 审计 | 412 `content_hash_mismatch`/`version_mismatch`；409 `round_expired`/`quote_expired`/`round_closed`/`already_decided`/`price_expired`；403 `self_approval_forbidden`/`forbidden` |
| `IN_REVIEW` | 任一岗位首个有效 `REJECT` | 受派审批人 | 同上；`reason` 必填 1–100 | `REJECTED`（终态） | round→`REJECTED`、`resolved_at=now()`；其余 PENDING 任务→`CANCELLED`；旧版关闭不可交付；修订需新版本（C04） | 同上 + 422 `invalid_request`（缺理由/超长） |
| `IN_REVIEW` | 轮次 `deadline_at <= now()`（同步懒过期） | 系统（任何读待办/决定/送审/详情触发） | round PENDING 且 db `now() >= deadline_at` | `EXPIRED`（终态） | round→`EXPIRED`、`resolved_at=now()`；PENDING 任务→`EXPIRED`；写 `review.round_expired`+`quote.expired(cause=round_timeout)` | 后续决定 409 `round_expired` |
| `DRAFT`/`IN_REVIEW`/`APPROVED`/`DELIVERED` | `valid_until <= now()`（同步懒过期） | 系统（读/决定/送审/生成/下载触发） | db `now() >= valid_until` | `EXPIRED`（终态；历史交付包保留私有目录，销售不可下载） | 若有 PENDING 轮次→`EXPIRED`、PENDING 任务→`EXPIRED`；写 `quote.expired(cause=quote_validity)`（有轮次再写 `review.round_expired(cause=quote_validity)`） | 后续操作 409 `quote_expired`；决定按 5.4 |
| `APPROVED` | E09 生成交付包 `POST /quotes/{id}/artifacts` | sales owner | 最新 revision；`revision`/`content_hash` 匹配；最新轮次 APPROVED 且全员决定；价表/报价有效；包不存在（或已存在返回 200） | `DELIVERED`（终态） | 创建 `delivery_packages` FORMAL + 4 `artifacts`；写 `artifact.generated` + `quote.delivered` | 412 `version_mismatch`/`content_hash_mismatch`；409 `quote_expired`/`price_expired`/`not_approved`/`quote_rejected`/`version_superseded`；503 存储/DB |
| `DELIVERED` | 下载 `GET /artifacts/{id}/download` | sales owner | 实时鉴权 R6 + 最新 version + quote/价表有效 | 保持 `DELIVERED`（若 `valid_until` 到期→懒过期 `EXPIRED`） | 无状态变化；写 `artifact.downloaded`（成功流） | 401/403/404/409（`version_superseded`/`quote_rejected`/`quote_expired`/`price_expired`）/503 |
| `DELIVERED` | E07 修订 | sales owner | — | 拒绝 | — | 409 `state_conflict`（P2 不支持交付后修订） |
| `SUPERSEDED` / `CANCELLED` | 任意写/提交/生成/下载 | — | — | 保持终态 | — | 409 `version_superseded` / `state_conflict` |

### 5.2 审批轮次（`review_rounds`）与任务（`review_tasks`）状态迁移表

轮次状态：`PENDING → APPROVED | REJECTED | EXPIRED | CANCELLED`（终态不可逆）；任务：`PENDING → APPROVED | REJECTED | EXPIRED | CANCELLED`。

| 对象/当前态 | 动作/触发 | 前置 | 目标态 | 同事务联动 | 失败码 |
|---|---|---|---|---|---|
| round `PENDING` | 第 1 个有效 `REJECT` 决定 | 任务 PENDING、摘要/轮次匹配、未过期 | `REJECTED` | 该任务→`REJECTED`；其余 PENDING 任务→`CANCELLED`；round `resolved_at=now()`；quote→`REJECTED` | 见 2.2.9 |
| round `PENDING` | 全部必审岗位有效 `APPROVE`（最后一个通过） | 所有 required_roles 各有 1 条 `APPROVE` 决定 | `APPROVED` | 所有任务已 `APPROVED`；round `resolved_at=now()`；quote→`APPROVED` | 见 2.2.9 |
| round `PENDING` | 部分 `APPROVE`，仍有岗位未决 | 当前决定合法、未否决 | 保持 `PENDING` | 仅该任务→`APPROVED`、写 decision；quote 保持 `IN_REVIEW` | 见 2.2.9 |
| round `PENDING` | 懒过期（deadline 到达） | db `now() >= deadline_at` | `EXPIRED` | PENDING 任务→`EXPIRED`；quote→`EXPIRED`；`resolved_at=now()` | 后续决定 409 `round_expired` |
| round `PENDING` | 报价 `valid_until` 到期懒过期 | db `now() >= quote.valid_until` | `EXPIRED` | PENDING 任务→`EXPIRED`；quote→`EXPIRED`；`resolved_at=now()` | 后续决定 409 `quote_expired`（若同时 `deadline_at <= now()` 则 `round_expired` 优先） |
| round `PENDING` | 修订替代（E07） | 源 quote 处于 `IN_REVIEW` 且修订成功 | `CANCELLED` | PENDING 任务→`CANCELLED`；`resolved_at=now()`；旧决定保留只读 | 后续决定 409 `version_superseded`（若 quote 已 `SUPERSEDED`） |
| round 终态 | 再次决定 | — | 保持 | — | 409：`already_decided`（同一 task 已有决定）/`round_expired`（EXPIRED 且 deadline 已到）/`quote_expired`（EXPIRED 因报价有效期）/`version_superseded`（CANCELLED 因替代）/`round_closed`（APPROVED/REJECTED 后其他任务决定） |

- **任务状态联动精确规则**：
  - reject 的 task → `REJECTED`；同轮其余 PENDING → `CANCELLED`；已 `APPROVED` 的任务保留 `APPROVED` 历史（不再可操作）。
  - 全员通过：所有任务 → `APPROVED`。
  - 懒过期：所有 PENDING 任务 → `EXPIRED`。
  - 修订替代：所有 PENDING 任务 → `CANCELLED`。
- **审批人配置/自审（R5）**：送审时校验每岗位恰 1 名 active 成员且非提交人/owner、技术≠财务；不满足返回 422 `no_eligible_approver` 且**不写入任何 round/task/quote 状态/审计**；决定时兜底校验 actor=assignee、role 匹配、非提交人/owner，否则 403/404。

### 5.3 事务、锁顺序与并发竞态处理（PostgreSQL READ COMMITTED）

- **统一锁顺序**（防死锁）：`opportunities`（仅在需要时）→ `quotes`（按 `(tenant_id, quote_id, rev)`，最新行）→ `review_rounds`（按 `(tenant_id, id)`）→ `review_tasks`（同轮按 `id` 升序）→ `review_decisions` 插入；任何多行操作保持同一顺序。
- **送审**：`SELECT * FROM quotes WHERE tenant_id=? AND id=? ORDER BY rev DESC LIMIT 1 FOR UPDATE`；校验 `If-Match/revision/content_hash`、状态、价格/有效期、blockers；查审批人（`FOR SHARE`/普通 SELECT；成员并发变更在提交时由角色实时检查与测试覆盖）；插入 round/task；更新 quote；写审计；更新幂等记录；同一事务提交。
- **决定**：先查 Idempotency 记录（若已有完整响应且请求摘要一致 → 重新 `member()`/受派校验后返回缓存，不重读状态、不再写审计）；否则 `SELECT quote FOR UPDATE` → `SELECT round FOR UPDATE` → `SELECT task FOR UPDATE`；执行懒过期检查（若过期先在同一事务提交或回滚？规则：在决定事务内检测到过期，则执行过期状态更新并**提交该过期状态**后再返回 409 `round_expired`/`quote_expired`——实现方式：事务内完成过期更新并正常 commit，但 HTTP 返回 409；不得为返回 409 而回滚过期状态；审计 `review.round_expired`/`quote.expired` 与过期状态同事务提交。若用户请求本身无需改变状态但已过期，必须持久化过期，否则每次重算；幂等键不缓存 409 错误响应？**错误响应不写入幂等成功缓存**；重复请求会再次得到 409，无副作用）。之后校验 task/round 状态、round_no/content_hash、自审、reason；插入 decision/更新 task/round/quote/审计/幂等缓存（成功 200）。审计失败回滚全部（含幂等缓存）→ 503，符合 P1 `test_audit_failure_rolls_back_resource_and_key` 模式。
- **并发场景验收断言**：
  1. 同轮两审批人同时 `approve`（互补岗位）：一个先提交成功，另一个后读取到 round `PENDING`（若未全员则）继续成功 → 最终 `APPROVED`；唯一决定各 1 条；quote 终态 `APPROVED`；审计事件完整。
  2. 同一任务同 key 并发重放：唯一幂等记录/决定约束保证只落 1 条决定、1 条审计；后到者等待/读取缓存返回同一 200 结果（`tests/integration/test_foundation.py` 并发创建模式）。
  3. 同一任务不同 key 并发：先提交者 200；后到者阻塞于 task 行锁/唯一约束 → 409 `already_decided`；仅 1 条决定。
  4. 相反决定并发（技术同意 vs 财务驳回）：按锁获得顺序第一个有效决定生效；若驳回先到 → round `REJECTED`、其余任务 `CANCELLED`，后到同意请求返回 409 `round_closed`/`already_decided`（若同任务）或 `round_closed`（其他任务）；若技术先通过且财务仍 PENDING，财务后驳回 → `REJECTED`；若双通过先完成 → 后续驳回 409 `round_closed`；绝不出现 `APPROVED` 与 `REJECTED` 并存。
  5. 决定 vs 修订并发：修订先获锁 → quote `SUPERSEDED`、round `CANCELLED`、旧任务 `CANCELLED`，决定后到 409 `version_superseded`；决定先获锁且使 round 终结 → 修订读取最新状态仍允许从 `APPROVED/REJECTED` 创建新版本，旧决定保留历史。
  6. 决定 vs 懒过期并发：先获锁者决定；若决定在 deadline 前提交则有效，即使后续时间越过 deadline；若过期先写入则决定 409 `round_expired`；使用数据库 `now()` 判断，只有一种终态。
  7. 同一报价并发修订：两请求同 `If-Match`/`base_rev`，行锁 + 唯一 `(tenant_id,opportunity_id,rev)` 只允许一个创建 rev+1，另一个 412 `version_mismatch` 或 409；旧行只 `SUPERSEDED` 一次。
  8. 同一商机并发首次创建报价：唯一 `(tenant_id,opportunity_id,rev=1)` + 部分唯一活动索引，一个 201，其余 409 `quote_exists`（不同幂等键）；同键重放返回同一 201。
  9. 同一版本并发生成交付包：唯一 `(tenant_id,quote_id,quote_rev)`/artifacts 唯一键，一个 201 其余 200 同一包（不同键）；不产生第二份正式文件；文件系统临时目录/原子 rename 保证不残留半成品（重试清理）。
  10. 下载 vs 撤权/改岗：下载请求开始后在鉴权时点检查当前 membership/role/owner；若鉴权通过但之后成员被停用，正在传输的本地文件流不中断（不可撤回已发出的字节），但后续请求 403；此风险与 `docs/03-verification.md §04` “短有效期/代理下载”说明一致；P2 本地演示接受此边界并在文档注明（不承诺已下载字节可撤回）。

### 5.4 超时/有效期同步懒过期精确算法（R3/R4）

在以下入口执行（均在同一请求事务内，使用数据库 `now()`）：
- 触发点：`GET /v1/review-tasks`、`GET /v1/review-tasks/{task_id}`、`POST /v1/review-tasks/{task_id}/decisions`、`GET /v1/quotes/{quote_id}`、`GET /v1/quotes/{quote_id}/compare`、`POST /v1/quotes/{quote_id}/reviews`、`POST /v1/quotes/{quote_id}/revisions`、`POST /v1/quotes/{quote_id}/artifacts`、`GET /v1/artifacts/{artifact_id}/download`（以及 web 对应页面）。`POST /opportunities/{id}/quotes` 无既有轮次/quote，仅校验价表窗口。
- 算法（对目标 quote 最新 revision；先 `FOR UPDATE` 锁 quote）：
  1. 取 `db_now = SELECT now()`。
  2. 若 `quote.status` 为终态（`REJECTED/EXPIRED/SUPERSEDED/CANCELLED`）或 `DRAFT`：只做第 4 步的 `valid_until` 检查（DRAFT 过期也置 `EXPIRED`）；无轮次。
  3. 若 `quote.status = 'IN_REVIEW'`：查 `review_rounds WHERE quote_id, quote_rev, status='PENDING'`：
     - 若存在且 `deadline_at <= db_now`：round→`EXPIRED`、`resolved_at=db_now`、`row_version+1`；该轮 PENDING tasks→`EXPIRED`、`decided_at=null`、`row_version+1`；quote→`EXPIRED`、`row_version+1`、`updated_at=db_now`；审计 `review.round_expired`（details：quote_id, quote_rev, round_no, cause=`deadline`）+ `quote.expired`（cause=`round_timeout`）。**后续决定返回 409 `round_expired`**（即使 quote 同时过了 valid_until；deadline 优先）。
     - 否则若 `quote.valid_until <= db_now`：round→`EXPIRED`、tasks PENDING→`EXPIRED`、quote→`EXPIRED`；审计 `review.round_expired`（cause=`quote_validity`）+ `quote.expired`（cause=`quote_validity`）；后续决定返回 409 `quote_expired`（`deadline_at` 尚未到）。
  4. 若 `quote.status IN ('APPROVED','DELIVERED')` 且 `valid_until <= db_now`：quote→`EXPIRED`、`row_version+1`、`updated_at=db_now`；审计 `quote.expired`（cause=`quote_validity`）；DELIVERED 包文件保留私有目录；后续生成/下载返回 409 `quote_expired`。
  5. `DRAFT` 且 `valid_until <= db_now`：quote→`EXPIRED`；审计 `quote.expired`（cause=`quote_validity`）。
  6. 价表窗口（`PL-01` 的 `effective_from/effective_to`）不改变 quote 状态；在定价/修订/送审/生成/下载动作前检查 `db_now < effective_from OR db_now >= effective_to` → 409 `price_expired`（懒过期检查可同时把已 IN_REVIEW 轮次置 EXPIRED？——**规则**：若价表过期，不再推进决定/新交付；对已存在的轮次，决定时若 `price_expired` 则返回 409 `price_expired` 并保持轮次 PENDING? 为避免审批在失效价表上通过，决定前检查价表有效期：过期则返回 409 `price_expired`（轮次不自动终结；可由修订/过期处理）；送审/生成/下载同样 409 `price_expired`）。文档更新 `docs/04-api` 需写明。
  7. 懒过期写审计仅当状态实际发生转移（幂等：下一次读取看到已 EXPIRED 不再写）。

### 5.5 `fixtures/park.json` C06 口径统一（解决 `can_submit`/`pending_roles` 与 T12/D05 冲突）

- **统一语义**：
  - `expected.can_submit`：表示最新报价版本在**政策与预算规则上是否允许提交**（等价 `quotes.can_submit` / `blockers == []`）。C06 V2（rev=2，10%，345,780.00 ≤ 360,000.00）为 `true`。
  - `expected.pending_roles`：表示最新版本**尚待给出有效决定的必审岗位集合**。当最新版本为 `DRAFT` 时，它等于按 `approval_policy` 计算出的应派 `required_roles`（提交后将生成的待办岗位）；当最新版本已 `IN_REVIEW` 且轮次 `PENDING` 时，它等于该轮尚未决定的 `required_roles`。C06 中为 `["technical","finance"]`，因为 V2（10%）按 >5% 规则需双审；**不表示 V2 已自动提交**。
  - `late_event`：`revision=1` 的旧技术批准不得作用于 V2；V1 已被 `SUPERSEDED`，旧轮次（如有）`CANCELLED`，旧决定保留历史；不产生交付。
  - `delivery_count=0`：双审未完成/无批准交付包。
- **T12 验收口径（CB-6：仅后端）**：E07 修订后断言：V1 `status='SUPERSEDED'` 且对其 `POST /reviews` → 409 `version_superseded`；V2 `revision=2, status='DRAFT', gross_total="345780.00", can_submit=true, required_roles=["technical","finance"]`；V1 旧任务（若已存在）全部 `CANCELLED`，旧决定不能使 V2 通过；V2 未提交前 `review_rounds` 对该 rev 为 0 行，提交后生成 2 条 PENDING 任务（technical+finance）。
- **文档更新要求**：门禁 #3 批准后同步澄清 `docs/07-testing/01-样例矩阵.md` C06 行与 `docs/03-verification.md` C06 行中 `pending_roles`/“两项任务仍待决定”的表述（明确“DRAFT 时应派岗位 / 提交后 PENDING 任务；T12 不要求 V2 自动送审”），并在 `docs/04-api` 固定上述字段定义；D05 页面按 CB-6 延后/单列，不纳入 P2 前端人日。

---

## 模块 6 · CCR-P2-12 幂等键、版本控制（`If-Match`/ETag）与领域唯一约束契约

### 6.1 `Idempotency-Key` 全端点矩阵

| 端点 | 是否必须 | `operation` 常量 | `route`（模板） | `resource_id` | 幂等范围/行为 |
|---|---|---|---|---|---|
| `POST /v1/opportunities` | 必须（P1 已有） | `opportunity.create` | `/v1/opportunities` | `'-'`（集合级） | scope `(tenant,actor,operation,route,resource_id,key)`；重放返回缓存 201；同键异参 409 `idempotency_conflict` |
| `POST /v1/opportunities/{opportunity_id}/requirements/drafts` | 必须 | `requirement.draft.create` | `/v1/opportunities/{opportunity_id}/requirements/drafts` | `opportunity_id` | 同键重放返回同一 draft 201；不新增 requirement 行/审计 |
| `PUT /v1/opportunities/{opportunity_id}/requirements` | 必须 | `requirement.confirm` | `/v1/opportunities/{opportunity_id}/requirements` | `opportunity_id` | 同键重放返回同一 200（含缺项 200）；不新增版本/审计 |
| `POST /v1/opportunities/{opportunity_id}/matches` | 必须 | `match.create` | `/v1/opportunities/{opportunity_id}/matches` | `opportunity_id` | 同键重放 201 缓存；不同键自然键已存在返回 200 同一 match（不新增审计） |
| `POST /v1/opportunities/{opportunity_id}/proposals` | 必须 | `proposal.create` | `/v1/opportunities/{opportunity_id}/proposals` | `opportunity_id` | 同上 |
| `POST /v1/opportunities/{opportunity_id}/quotes` | 必须 | `quote.create` | `/v1/opportunities/{opportunity_id}/quotes` | `opportunity_id` | 同键重放 201；不同键若已有报价链 409 `quote_exists` |
| `POST /v1/quotes/{quote_id}/revisions` | 必须 | `quote.revise` | `/v1/quotes/{quote_id}/revisions` | `quote_id` | 同键重放 201；不同键同一 base 已被替代 412 `version_mismatch`/409 |
| `POST /v1/quotes/{quote_id}/reviews` | 必须 | `quote.submit_review` | `/v1/quotes/{quote_id}/reviews` | `quote_id` | 同键重放 201 缓存；不同键重复送审 409 `state_conflict` |
| `POST /v1/review-tasks/{task_id}/decisions` | 必须 | `review.decide` | `/v1/review-tasks/{task_id}/decisions` | `task_id` | 同键重放 200 缓存（即使轮次已终结）；不同键重复决定 409 `already_decided`/`round_closed` |
| `POST /v1/quotes/{quote_id}/artifacts` | 必须 | `artifact.generate` | `/v1/quotes/{quote_id}/artifacts` | `quote_id` | 同键重放 201 缓存；不同键已存在正式包返回 200 同一 manifest（不新增文件/审计） |
| 所有 `GET`（含 download） | 不需要 | — | — | — | GET 幂等安全；下载每次成功写 `artifact.downloaded` 审计（不属于写幂等键范围） |

- 头校验：`Idempotency-Key` 缺失/不匹配 `^[!-~]{1,128}$` → 422 `invalid_request`（`field_errors:["idempotency-key"]`，同 P1；`tests/integration/test_foundation.py::test_invalid_input_never_echoes_the_original_text` 的 missing_key 断言沿用）。
- 请求摘要 `request_hash`：`sha256(json.dumps(normalized_request_body, sort_keys=True, separators=(",", ":"), ensure_ascii=False))`；含 body 实际字段（缺省默认归一化后写入）；不含路径参数（由 `resource_id` 隔离）、不含 `Idempotency-Key`/`If-Match`/`Authorization`；空 body 写 `{}`。P1 `opportunity.create` 继续规范化现有 4 字段（`account_id,title,budget_incl_tax,currency`）+ 可选 P2 字段（`raw_request`,`message_id`）——若请求体含 P2 字段纳入 hash；旧 P1 请求字段顺序无关。
- `idempotency_records` 隔离方案（采用 Schema 扩展，见模块 1）：PK `(tenant_id, actor_id, operation, route, resource_id, key)`；P1 的 `opportunity.create` 更新 `register()` 写入 `route='/v1/opportunities', resource_id='-'`；旧 P1 数据无（测试/开发库）或空串行按默认解释，不影响。
- 重放语义（唯一）：
  1. 收到请求先解析/规范化 body（Pydantic 校验失败不落幂等记录，直接 422）。
  2. 查询/插入 `idempotency_records` scope（`tenant_id`, `actor_id`, `operation`, `route`, `resource_id`, `key`）：利用唯一约束 + `ON CONFLICT DO NOTHING` + `RETURNING` 协调并发（沿用 `src/pilot/application/opportunities.py::register` 模式）。
  3. 若已存在：先执行 `member()`（成员停用/不存在 → 403）；再按端点重新执行资源可见性/owner/受派校验（不可见 → 404，角色越权 → 403）；摘要不同 → 409 `idempotency_conflict`；摘要相同 → 读取缓存 `status_code`/`response_json` 返回（响应体完全相同，`X-Trace-ID` 为本次新 trace；**不**重复业务副作用、**不**新增审计、**不**重新计算金额/状态；即使资源后来已审批/驳回/过期/被替代，仍返回首次成功结果，但此前的实时鉴权必须通过；若缓存不完整/`response_json` 非 dict → 503 `service_unavailable`）。
  4. 若不存在：`INSERT ... (request_hash)` 占位（同事务）；执行业务用例（含业务写+审计）；写回 `status_code`/`response_json`；提交。任何异常回滚占位/业务/审计（`tests/integration/test_foundation.py::test_audit_failure_rolls_back_resource_and_key` 模式）；若请求产生 4xx/5xx 业务错误，**不缓存错误响应**（回滚占位，允许修正后重试同一 key；同一 key 后续合法请求可成功；同键异参在成功记录后 409）。
- 幂等与领域唯一约束分工：幂等键保证“同一请求重试只生效一次”；领域唯一约束保证“不同请求也不能创建第二个业务事实”（如每任务一决定、每轮每岗位一任务、每版本同种类格式一正式件、一商机一报价链/一活动版本、每需求一匹配/方案）。两者都必须有 DB 约束 + 集成测试。

### 6.2 `If-Match` / `ETag` / `row_version` 规则

| 端点 | 响应 `ETag` | 请求 `If-Match` | 版本前提字段 | 不一致 |
|---|---|---|---|---|
| `POST /v1/opportunities`、`GET /v1/opportunities/{id}` | `"<opportunities.row_version>"`（POST 201 与 GET 均带） | 不要求（创建无） | — | — |
| `GET /v1/opportunities/{id}/requirements` | `"<requirements.rev>"`（最新/指定 rev） | — | — | — |
| `POST .../requirements/drafts`、`PUT .../requirements` | `"<new_rev>"`（201/200） | **必须**：`"<latest_rev>"`；无历史 `"0"` | 无 body base_rev（以 If-Match 为准） | 缺失/格式非法 422 `invalid_request` (`field_errors:["if-match"]`)；不匹配 412 `version_mismatch` |
| `GET /v1/quotes/{quote_id}?revision=` | `"<该 revision 行 quotes.row_version>"` | — | — | — |
| `POST /v1/quotes/{quote_id}/revisions` | 201 响应体含新 revision `row_version:1`；可带 `ETag: "1"` | **必须**：`"<latest_row_version>"` | body `base_rev` 必须 == latest rev | 缺失/非法 422；If-Match 或 base_rev 不匹配 412 `version_mismatch` |
| `POST /v1/quotes/{quote_id}/reviews` | 201 响应体 `quote_row_version` | **必须**：`"<latest_row_version>"` | body `revision` == latest rev；`content_hash` == latest hash | 缺失/非法 422；revision/If-Match 不符 412 `version_mismatch`；hash 不符 412 `content_hash_mismatch` |
| `POST /v1/review-tasks/{task_id}/decisions` | 200 响应体含最新 `row_version`（可选 ETag `"<task.row_version>"`） | **不要求**（版本前提由 body 承担） | body `round_no` == round.round_no；`content_hash` == round/quote hash | round_no 不符 412 `version_mismatch`；hash 不符 412 `content_hash_mismatch` |
| `POST /v1/quotes/{quote_id}/artifacts` | 响应包含 quote `row_version` 可选 | **不要求** | body `revision` == latest；`content_hash` == latest hash | 412 `version_mismatch` / `content_hash_mismatch` |
| `GET /v1/artifacts/{id}/download` | — | 不要求 | 实时鉴权+状态 | 409/403/404 |

- 格式：单一强 ETag，双引号包裹正十进制整数（`ETag: "3"`、`If-Match: "3"`）；不接受弱 ETag `W/"..."`、`*`、多值；畸形 422 `invalid_request` `field_errors:["if-match"]`。响应头统一带 `ETag` 于上述 GET/写响应；响应体同步返回 `row_version`（quotes/review_tasks）或 `revision`（requirements）便于前端。
- **`row_version` 自增规则**：
  - `quotes`: 任意 UPDATE（状态变化、修订时旧行 SUPERSEDED、送审、通过/驳回/过期、交付 `DELIVERED`）`row_version = row_version + 1`；新插入 revision 初始 `row_version=1`；`content_hash` 永不变更（除非新版本行）。
  - `review_rounds` / `review_tasks`: 状态变化/决定/懒过期时 `+1`；新插入为 1。
  - `opportunities`: 现有 P1 `row_version` 仍随既有语义；P2 创建/更新需求/报价链不要求用它作 E03 If-Match（requirements 用自身 revision），但更新 opportunity 时可递增（不影响 P1 测试，P1 测试断言新建为 1；后续需求确认递增可接受；不用于 P1 读响应断言——*实现注意：P1 `test_foundation` 只断言创建后 row_version 未直接断言；`test_seed` 断言初始 1；保持新建初始 1*）。
- `revision`（requirements/quotes）永不复用；历史版本行不可变字段只读；旧行状态变更仅允许由状态机驱动（如 DRAFT→SUPERSEDED/EXPIRED），金额/行项/摘要永不改。

### 6.3 领域唯一约束与异常映射（QA 必测）

| 业务不变量 | DB 约束（模块 1） | 应用层校验/异常映射 |
|---|---|---|
| 一商机仅一条报价链、版本不重复 | `uq_quotes_opportunity_rev (tenant_id,opportunity_id,rev)`；`uq_quotes_one_active_per_opportunity`（部分唯一） | `POST quotes` 若已有任意 quote → 409 `quote_exists`（先查再插入，唯一冲突兜底 409）；并发修订唯一冲突 → 412/409 |
| 每需求版本一匹配/一方案 | `uq_product_matches_requirement`、`uq_proposals_requirement` | 不同键重复 POST → 200 返回既有（不重复）；并发唯一冲突 → 查询返回既有 200 |
| 每轮每岗位一任务 | `uq_review_tasks_round_role` 部分唯一 | 送审前配置校验；唯一冲突回滚 → 409 `state_conflict` |
| 每版本仅一活动轮次 | `uq_review_rounds_one_pending` 部分唯一 | 并发送审 → 409 `state_conflict` |
| 每任务一条最终决定 | `uq_review_decisions_task` | 不同键重复决定 → 409 `already_decided`；并发唯一冲突 → 409 `already_decided` |
| 每轮每岗位一决定 | `uq_review_decisions_round_role` | 同上 + 角色唯一 |
| 每版本同种类/格式一份正式件 | `uq_artifacts_quote_kind_format` | 已有包不同键 → 200 既有 manifest；并发唯一冲突 → 读取既有返回 200 |
| 一版本一交付包 | `uq_delivery_packages_quote_rev` | 同上 |
| 每任务一最终决定且自审禁止 | 应用 + `review_decisions` check | 自审 403 `self_approval_forbidden`；送审配置 422 `no_eligible_approver` |

### 6.4 幂等/事务集成测试清单（QA 必须覆盖）

- 同键同参每端点重放：同响应体、新 `X-Trace-ID`、数据库业务行/审计行不增（`opportunity.create` 已有用例；P2 新增 requirement/quote/review decision/artifact）。
- 同键异参 409 `idempotency_conflict`。
- 重放前成员停用 → 403；改岗/失去 owner/受派 → 403/404；重放不绕过权限（沿用 `tests/integration/test_foundation.py::test_disabled_member_cannot_replay_a_stored_response` 模式）。
- 审计写入失败（mock/patch `record_audit` 抛 `SQLAlchemyError`）→ 业务行、幂等记录、审计全部回滚，返回 503；修正后同 key 可成功（沿用 P1 测试模式）。
- 并发同键、并发不同键、并发相反决定、并发修订、并发交付申请；断言唯一行数/终态/文件数。
- P1 回归：`opportunity.create` 旧请求体（无 raw_request/无 message_id）继续 201、重放/异参/跨租户/停用行为不变，`tests/integration/test_foundation.py` 全绿。

---

## 模块 7 · CCR-P2-13 不可变审计事件目录契约（Event 共享契约）

### 7.1 `audit_events` 结构与写入规则

- 现有列：`id bigint identity`, `tenant_id`, `actor_id`, `action varchar(128)`, `resource_id varchar(128)`, `trace_id varchar(128)`, `created_at timestamptz default now()`；P2 新增 `details jsonb NOT NULL DEFAULT '{}'::jsonb`（模块 1）。
- 写入规则：
  - 所有 P2 成功状态变更/业务写在同一数据库事务内写审计（`src/pilot/application/audit.py::record_audit` 唯一入口）；审批决定、驳回、修订、交付等缺审计记录则整个事务回滚并返回 503（`docs/01-design.md` C7、P1 `test_audit_failure_rolls_back_resource_and_key`）。
  - 同键幂等重放**不写**新审计；读取/GET/无状态变化的重放不写审计；懒过期只在状态实际发生转移的那一次写审计（幂等）。
  - 失败请求（4xx/5xx）、越权尝试、拒绝下载**不写**审计（P2 范围；P10 可另评估安全失败审计，不改变本目录）。
  - 审计只追加：不提供 UPDATE/DELETE 的应用路径；不记录凭据/令牌/原始输入/客户原话/文件路径/完整驳回理由/通过意见（见 7.3 禁止清单）。
- 每条事件 `resource_id` 为被操作对象主键（字符串），`details` 为 JSON object，仅允许 7.2 所列键与受限值类型（字符串/整数/布尔/null/字符串数组/对象数组仅在白名单明确允许时）；实现 helper 在执行 INSERT 前按目录验证 `action` 与 `details` 键集合，未知键/超长自由文本 → 抛出内部错误使事务回滚（fail-closed，避免脏审计落盘）。

### 7.2 P2 `action` 常量目录（全部 P2 事件）

| `action` | 触发时机（事务内成功路径） | `resource_id` | `details` 允许字段（白名单） |
|---|---|---|---|
| `opportunity.create`（P1 已有，保持） | E01 创建商机（含带原话创建；重放不写） | `opportunity.id` | `{}`（P1 保持空 object；不写原话） |
| `requirement.draft_saved` | E02 `POST requirements/drafts` 首次落库；E03 缺项/`confirm=false` 产生新 DRAFT 时 | `requirements.id`（新版本 ID） | `opportunity_id: str`, `rev: int` |
| `requirement.confirmed` | E03 首次落库 CONFIRMED 版本（相同内容复用不写） | `requirements.id` | `opportunity_id: str`, `rev: int` |
| `match.created` | E04 首次创建匹配（200 复用/重放不写） | `match.id` | `opportunity_id: str`, `requirement_rev: int`, `release_id: str` |
| `proposal.created` | E05 首次创建方案（200 复用/重放不写） | `proposal.id` | `opportunity_id: str`, `requirement_rev: int`, `match_id: str`, `release_id: str`, `rev: int` |
| `quote.created` | E06 创建 rev=1 报价 | `quote_id` | `opportunity_id: str`, `revision: int`, `content_hash: str`, `discount_rate: str`, `gross_total: str`, `required_roles: [str]`, `can_submit: bool` |
| `quote.revised` | E07 创建新 revision 成功 | `quote_id` | `opportunity_id: str`, `base_revision: int`, `revision: int`, `content_hash: str`, `discount_rate: str`, `gross_total: str`, `approval_invalidated: bool` |
| `review.submitted` | E08 送审创建 round+tasks 成功 | `round.id` | `quote_id: str`, `quote_rev: int`, `round_no: int`, `required_roles: [str]`, `deadline_at: str` |
| `review.decided` | E08 每次有效决定（approve/reject） | `task_id`（或 decision.id；本契约定 `task_id`） | `round_id: str`, `quote_id: str`, `quote_rev: int`, `round_no: int`, `required_role: str`, `verdict: str`, `content_hash: str`（**不写 reason**） |
| `review.round_resolved` | 轮次进入 APPROVED/REJECTED 终结时（与最后一项决定同事务） | `round.id` | `quote_id: str`, `quote_rev: int`, `round_no: int`, `outcome: str`（APPROVED/REJECTED）, `resolved_at: str` |
| `review.round_expired` | 懒过期使轮次 EXPIRED（deadline 或 quote validity） | `round.id` | `quote_id: str`, `quote_rev: int`, `round_no: int`, `cause: str`（`deadline`/`quote_validity`）, `expired_at: str` |
| `review.round_cancelled` | E07 修订取消 IN_REVIEW 轮次 | `round.id` | `quote_id: str`, `quote_rev: int`, `round_no: int`, `cause: str`（`superseded`）, `cancelled_at: str` |
| `quote.approved` | 全员通过使 quote→APPROVED | `quote_id` | `quote_id: str`（可省）, `revision: int`, `round_id: str`, `content_hash: str` |
| `quote.rejected` | 首个有效拒绝使 quote→REJECTED | `quote_id` | `quote_id: str`, `revision: int`, `round_id: str`, `content_hash: str`（不写 reason） |
| `quote.expired` | 懒过期使 quote EXPIRED（round timeout / quote validity / draft validity） | `quote_id` | `revision: int`, `cause: str`（`round_timeout`/`quote_validity`）, `expired_at: str` |
| `quote.delivered` | E09 生成正式包使 quote→DELIVERED | `quote_id` | `revision: int`, `package_id: str`, `content_hash: str`, `template_version: str` |
| `artifact.generated` | E09 正式包 4 文件落盘+DB 成功 | `package_id` | `quote_id: str`, `quote_rev: int`, `content_hash: str`, `template_version: str`, `artifact_ids: [str]`, `kinds: [str]`, `formats: [str]` |
| `artifact.downloaded` | `GET download` 成功开始流式响应 | `artifact_id` | `package_id: str`, `quote_id: str`, `quote_rev: int`, `kind: str`, `format: str`, `digest: str` |

- 字符串值限制：ID/枚举/时间戳/hex；`discount_rate`/`gross_total` 为固定小数位字符串；任何自由文本字段（含 `name`、`title`、`message`、`reason`、`span`、`quote`、`object_key`、`path`）**不在白名单内**。
- 一次业务动作可产生多条事件（如通过最后一人：`review.decided` + `review.round_resolved` + `quote.approved`；驳回：`review.decided` + `review.round_resolved` + `quote.rejected`；生成：`artifact.generated` + `quote.delivered`；修订取消轮次：`quote.revised` + `review.round_cancelled`）；每条事件独立 INSERT，全部同事务，任一失败全部回滚。

### 7.3 `details` 禁止落盘敏感内容清单（硬禁止 + QA 断言）

以下内容**永不**进入 `audit_events.details`（也不进入 `action`/`resource_id`/任何共列）：
- 客户原话/原始消息 `opportunity_messages.body`、`raw_request`、提取文本 `span`；
- 任何凭据/令牌/密钥：`Authorization`、JWT、cookie、`Idempotency-Key` 值、数据库口令、`.env` 内容；
- 审批理由全文/通过意见（`review_decisions.reason` 只存于决定表，且按模块 4 仅授权可见；审计只记录 `verdict` 枚举）；
- 文件绝对/相对路径 `object_key`、本机目录结构、文件字节内容；
- 请求/响应原文、SQL、堆栈、trace 以外的原始日志；
- 用户记忆/成本数据/模型提示词（P2 亦无）。
- 允许值类型白名单：`str`（仅 ID/枚举/时间戳/固定小数/64hex；单值 ≤256 字符，数组 ≤16 项，整个 `details` ≤4KB 序列化后；`str` 中不得含换行/控制字符）、`int`、`bool`、`str` 数组、上述标量数组。QA 测试对各端点成功响应后的 `audit_events.details::text` 断言不含原话文本、`"reason"` 文本、token、绝对路径与 `..`。

### 7.4 审计与回滚测试要求（QA）

- 每个 P2 写端点成功执行后核对对应 action 行存在、`actor_id`/`trace_id`/`resource_id` 正确、`details` 仅白名单键。
- 同键重放前后审计行数不变（同 P1 `test_foundation.py::test_idempotent_replay_conflict_and_audit`）。
- mock 审计写入抛 `SQLAlchemyError`：所有业务写（含 requirement/quote/review decision/package/artifact 行、状态变更、幂等记录）回滚、返回 503、无半成品文件（生成场景需清理临时目录）。
- 懒过期只写一次：重复 GET 已 EXPIRED 轮次不再新增 `review.round_expired`/`quote.expired`。

---

## 模块 8 · CCR-P2-14 交付包、模板渲染与授权下载契约 + T10/T13/T14 页面与 Jinja2 Context 契约

### 8.1 交付包最终口径（唯一推荐）：一版一包 4 文件

**最终采用**：每个已批准报价 revision 生成 **1 个 `delivery_packages`（FORMAL）**，包含 **4 个正式 `artifacts`**，固定种类/格式/文件名/内容类型：

| 顺序 | `kind` | `format` | `filename` | `content_type` | 模板文件（Backend/Frontend 共建于 `src/pilot/web/templates/artifacts/`） |
|---:|---|---|---|---|---|
| 1 | `QUOTE` | `html` | `quote.html` | `text/html; charset=utf-8` | `src/pilot/web/templates/artifacts/quote.html.j2` |
| 2 | `PROPOSAL` | `html` | `proposal.html` | `text/html; charset=utf-8` | `src/pilot/web/templates/artifacts/proposal.html.j2` |
| 3 | `CITATIONS` | `csv` | `citations.csv` | `text/csv; charset=utf-8` | `src/pilot/web/templates/artifacts/citations.csv.j2` |
| 4 | `MANIFEST` | `json` | `manifest.json` | `application/json; charset=utf-8` | `src/pilot/web/templates/artifacts/manifest.json.j2` |

**与 T14 / D07 对齐方式（唯一解释）**：
- T14 验收“按批准快照渲染 HTML 报价、引用和文件清单，提供授权下载”：契约中 `quote.html` 为 HTML 报价，`citations.csv` 为客户可见引用清单（machine-readable CSV），`manifest.json` 为客户可见文件清单（JSON），另加 `proposal.html`（HTML 实施方案）——依据 `docs/01-design.md §01` “生成交付包时同时冻结方案、报价、客户可见的引用清单和文件清单”与 `§03` `artifacts` 唯一键“(tenant_id,quote_id,rev,kind,format)”以及 D07 展示的 4 个文件（报价单 HTML、实施方案 HTML、引用清单 CSV、文件清单 JSON）。`docs/02-roadmap.md` T14 的“HTML”修饰报价页与方案页；引用/文件清单采用机器可读 CSV/JSON 不超出 SSOT 不变量 6（允许每种类/格式各一份、交付包含多文件），且不引入 PDF/S3/沙箱（P9）。门禁 #3 批准后同步更新 `docs/04-api/02-P2-sales-loop.md` 与 `docs/02-roadmap.md`/`planning/issues/P2.md` 的 T14 文案说明（主控/架构），并在 `docs/05-ui-design/README.md` 保持 D07 4 文件口径一致。
- 包文件与快照：所有 4 个文件严格从**已批准 quote revision 的快照**（`quotes`/`quote_lines`/`proposals`/白名单引用/`content_hash`/`template_version`）渲染；**不重新查当前价表/不重算**；不含内部审批备注/通过意见/驳回理由/记忆/成本/令牌/客户原话（D07 脚注）。
- 若门禁 #3 不批准 4 文件方案（不推荐），唯一备选是改为 3 个 HTML 文件，但必须同步修改 `design-system/admin-web/scenes.js` D07 documents、`docs/05-ui-design/README.md`、`planning/UI_ROUTES.csv` 与本契约；本包按 **4 文件**为最终推荐口径送审。

### 8.2 模板版本与快照绑定

- 常量 `TEMPLATE_VERSION = "P2-TPL-1"`（写入 `quotes.template_version`、`delivery_packages.manifest.template_version`、`Content`/`manifest`）；`APPROVAL_POLICY_VERSION = "P2-AP-1"`；`PRICE_VERSION` 从 `price_book_id`（`PL-01`）；`RELEASE_ID="K1"`。
- `P2-TPL-1` 对应上述 4 个模板文件；模板变更必须升 `TEMPLATE_VERSION` 并走契约/变更披露（旧报价快照仍记录旧版本号，禁止静默改版重渲染历史）；渲染时断言模板目录中的版本标识与 `quotes.template_version` 一致（如 `src/pilot/web/templates/artifacts/VERSION` 文件内容 `P2-TPL-1`，或渲染器常量校验），否则 500/503 fail-closed。

### 8.3 `manifest.json` 精确 Schema（由 `manifest.json.j2` 渲染；UTF-8 无 BOM）

```json
{
  "schema_version": "p2-manifest-v1",
  "package_id": "PKG-...",
  "tenant_id": "t_demo",
  "opportunity_id": "OP-001",
  "quote_id": "Q-...",
  "quote_revision": 1,
  "content_hash": "421cf87c889c5dd2d2159612d843ee430fb12ee16d76779cbe2eb532a80ea441",
  "status": "FORMAL",
  "template_version": "P2-TPL-1",
  "price_version": "PL-01",
  "release_id": "K1",
  "approval_policy_version": "P2-AP-1",
  "currency": "CNY",
  "gross_total": "353464.00",
  "generated_at": "2026-12-31T00:00:00Z",
  "files": [
    {"kind": "QUOTE", "format": "html", "filename": "quote.html", "sha256": "<64hex>", "size_bytes": 1234, "content_type": "text/html; charset=utf-8"},
    {"kind": "PROPOSAL", "format": "html", "filename": "proposal.html", "sha256": "<64hex>", "size_bytes": 2345, "content_type": "text/html; charset=utf-8"},
    {"kind": "CITATIONS", "format": "csv", "filename": "citations.csv", "sha256": "<64hex>", "size_bytes": 456, "content_type": "text/csv; charset=utf-8"}
  ],
  "manifest_file": {"kind": "MANIFEST", "format": "json", "filename": "manifest.json", "content_type": "application/json; charset=utf-8"}
}
```
- `files` 固定仅列 3 个先渲染文件（顺序 QUOTE、PROPOSAL、CITATIONS），每项 `sha256`/`size_bytes` 为实际渲染字节的 SHA-256（小写 hex）与字节数；`manifest_file` 标识清单自身（不写自身 digest，避免循环）；`artifacts` 表中仍登记 4 行（含 `MANIFEST` 行，其 `digest`/`size_bytes` 为最终 manifest 字节计算，`trace_id` 记录生成 trace）。
- manifest 序列化规范：`json.dumps(manifest_obj, sort_keys=True, ensure_ascii=False, indent=2) + "\n"`（UTF-8；键排序稳定；Jinja 模板需按同一序列化输出，建议模板仅输出 `manifest_json` 字符串或由 Python 生成后经模板包裹？为满足 `manifest.json.j2` 契约，渲染器向模板传入 `manifest` 对象并输出 `{{ manifest | tojson(indent=2, sort_keys=True) }}` + 换行；Backend 必须添加 `sort_keys` 后处理或统一 Python `json.dumps` 输出，测试断言固定字节）。

### 8.4 `PILOT_ARTIFACT_DIR`、路径与防穿越

- 配置项（`src/pilot/config.py`）：`PILOT_ARTIFACT_DIR`，默认 `tmp/artifacts`（相对进程工作目录/仓库根，启动时解析为绝对路径 `Path(...).resolve()`）；目录不在 `src/pilot/web/static`/任何静态挂载点；`.gitignore` 增加 `tmp/artifacts/`（或确保 `tmp/` 被忽略）。可配置其他目录用于测试隔离。
- 对象路径 `object_key` 规范（DB 仅存相对路径，API/响应/审计不返回绝对路径）：`{tenant_id}/{quote_id}/r{quote_rev}/{filename}`，例：`t_demo/Q-xxxx/r1/quote.html`。生成前校验四段均匹配 `^[A-Za-z0-9_.:-]+$`（防止 `..`/斜杠注入；`tenant_id/quote_id` 来自受控 DB）；`Path(root, object_key).resolve()` 必须位于 `root.resolve()` 内（`is_relative_to`），且不得是符号链接/目录；否则拒绝（500/503 fail-closed）。
- 写入流程（防半成品/重试幂等）：
  1. 同一请求内先生成到 `root/_staging/{package_uuid}/` 临时目录，逐文件写入并 `flush/fsync`（本地可选），计算 `sha256`/`size_bytes`。
  2. 校验 4 文件均成功且内容类型正确；将临时目录原子重命名为 `root/{tenant_id}/{quote_id}/r{rev}/`（若目标已存在且 DB 无包：视为异常/清理，返回 503/409，不覆盖已有正式件）；若 DB 事务失败，删除/隔离该目录（best-effort），确保不登记正式件。
  3. 先渲染三个文件 → 构造/渲染 manifest（含三文件 digest）→ 计算 manifest digest → DB 插入 package（含 manifest JSON）与 4 artifacts（同事务，FORMAL）→ quote→DELIVERED → 审计 → 提交。若 DB 提交失败，清理正式目录；若进程中断，DB 无 FORMAL 记录而目录残留 → Runbook/测试清理 `_staging` 与孤儿目录，后续同 revision 申请时若目录存在但无 DB 记录，按安全策略隔离重写（不登记未校验文件）。
- 读取/下载：`Path(root, artifact.object_key).resolve()` 必须在 root 内；文件不存在/不可读 → 503 `service_unavailable`（`retryable=true`）；流式分块读取（如 64 KiB），不加载到内存；不提供任何静态文件 URL/挂载；响应头见 2.2.10。

### 8.5 三个交付文件的模板 Context 与内容白名单（`src/pilot/web/templates/artifacts/`）

共享 Context（渲染器传入；仅含白名单字段；模板禁止访问 DB/请求上下文）：

```json
{
  "schema_version": "p2-artifact-v1",
  "template_version": "P2-TPL-1",
  "generated_at": "2026-12-31T00:00:00Z",
  "package_id": "PKG-...",
  "tenant_id": "t_demo",
  "opportunity": {"id": "OP-001", "title": "三园区门禁项目", "account_id": "ACME"},
  "requirement": {
    "revision": 1,
    "site_readers": [80, 80, 80],
    "readers_total": 240,
    "needs_platform": true,
    "needs_install": true,
    "currency": "CNY",
    "budget_incl_tax": "360000.00"
  },
  "proposal": {
    "revision": 1, "release_id": "K1",
    "lines": [
      {"line_no": 1, "sku": "READER", "name": "门禁读头", "qty": 240, "unit": "个", "basis": "sum(site_readers)"},
      {"line_no": 2, "sku": "CTRL", "name": "控制器", "qty": 12, "unit": "台", "basis": "sum(ceil(site_readers/20))"},
      {"line_no": 3, "sku": "PLATFORM", "name": "统一管理平台", "qty": 1, "unit": "套", "basis": "needs_platform"},
      {"line_no": 4, "sku": "INSTALL", "name": "安装调试", "qty": 1, "unit": "项", "basis": "needs_install"}
    ]
  },
  "quote": {
    "quote_id": "Q-...", "revision": 1, "status": "APPROVED",
    "currency": "CNY", "price_version": "PL-01", "release_id": "K1",
    "approval_policy_version": "P2-AP-1", "template_version": "P2-TPL-1",
    "budget_incl_tax": "360000.00", "discount_rate": "0.080000",
    "tax_rate": "0.130000", "subtotal_excl_tax": "340000.00",
    "net_total": "312800.00", "tax_total": "40664.00", "gross_total": "353464.00",
    "over_budget_by": "0.00", "required_roles": ["technical", "finance"],
    "content_hash": "421cf87c...",
    "valid_until": "2027-01-30T00:00:00Z",
    "lines": [
      {"line_no": 1, "sku": "READER", "name": "门禁读头", "qty": 240, "unit_price_excl_tax": "800.00", "line_subtotal_excl_tax": "192000.00", "net": "176640.00", "tax": "22963.20", "gross": "199603.20"}
    ]
  },
  "citations": [
    {"document_id": "D1@2", "release_id": "K1", "title": "门禁设备选型手册", "page": 4, "paragraph": 2, "quote": "每台控制器最多接入 20 台读头。各园区独立配置，控制器数量分别向上取整后相加。仅有读头总数时须追问各园区数量，不可假设平均分配。"},
    {"document_id": "D2@1", "release_id": "K1", "title": "多园区部署说明", "page": 2, "paragraph": 3, "quote": "统一管理项目按一套平台授权，安装调试按整个项目计一次。"}
  ]
}
```

- **客户可见引用白名单**：仅 `D1@2`、`D2@1`（K1 `active_documents`；来源 `fixtures/park.json`、`src/pilot/domain/reference_data.py` 常量并与 fixture 做单测一致性）；永不出现 `D1@1`；`citations.csv` 表头固定 `release_id,document_id,title,page,paragraph,quote`（UTF-8，RFC 4180 引号转义，行序按 `(release_id, document_id)` 升序），不包含内部备注/页码以外的元数据。
- 模板禁止出现的 Context 字段/数据（硬禁）：`opportunity_messages.body`/`raw_request`、`source_refs.span`、`review_decisions.reason`、审批人/审批意见、令牌/凭据、文件路径、成本/耗时/模型信息、`D1@1`。3 个渲染模板的变量引用仅限上述 Context 字段；Jinja2 `autoescape=True` 用于 HTML；CSV 逐字段转义；manifest 使用 JSON 序列化器，禁止裸字符串拼接。
- 内容断言（QA）：`quote.html`/`proposal.html` 含行项金额与批准快照一致、`citations.csv` 仅 D1@2/D2@1、`manifest.json` schema 字段准确且 3 文件 digest/size 与实际文件一致；任何文件不包含原始客户原话、审批理由、`D1@1`、`token`/`Bearer`、绝对路径。

### 8.6 T10 / T13 / T14 的 Jinja2 页面路由、模板文件名与 Context 契约

> 依据 CB-6（R7）：T11/T12 仅后端 API，**不提供**报价编辑/版本比较页面（D04/D05 延后或单列）；P2 仅 T10/T13/T14 包含 `src/pilot/web/**` 前端切片。页面与 API 共用**同一应用用例与权限/定价/审计逻辑**（`docs/02-architecture/01-TECH-BASELINE-DRAFT.md`“API 与工作流只通过应用用例执行交易”，禁止页面路由另写一套权限/金额）。所有模板位于 `src/pilot/web/templates/`；Jinja2 依赖与 `uv.lock` 由 **T10-BE** 一次性引入（`pyproject.toml` 增加 `jinja2` 并更新锁文件），T11–T14 不改锁文件。

#### 8.6.1 Web 认证与通用安全约定

- 页面路由 `/web/**` 使用与 API 相同的 JWT 校验（`verify_identity`，HS256/issuer/audience/claims 与 P1 一致）；凭证来源：① `Authorization: Bearer <token>`（测试/脚本），或② HttpOnly cookie `pilot_access_token`（浏览器本地演示；本地测试签发临时令牌后注入 cookie；**不新增登录/发令牌端点**，真实身份供应商仍待接入）。无有效令牌：返回 HTTP 401 并渲染 `errors/error.html`（`status=401, code="unauthorized"`）；成员停用/角色不符按模块 2 的 403/404 语义渲染 HTML 错误页（或 API JSON，取决于请求路径）。
- CSRF（cookie 认证场景）：所有 `/web/**` POST 表单要求隐藏字段 `csrf_token` 与 cookie `pilot_csrf` 双提交匹配（GET 页面由服务端生成随机 `pilot_csrf` cookie 并注入 Context `csrf_token`；缺失/不匹配 → 403 `forbidden` 错误页）；Bearer 头调用可豁免 CSRF。本地演示仍强制。
- 表单幂等：所有 `/web/**` POST 表单 Context 提供 `idempotency_key`（服务端生成 UUID4 hex，或校验客户端传入 `^[!-~]{1,128}$`）；表单隐藏字段 `idempotency_key`；后端 web handler 将其作为 `Idempotency-Key` 传入同一应用用例（复用模块 6 幂等/审计/权限/事务逻辑；禁止绕开幂等直接写库）。browser 刷新/重复提交不会重复落库。
- 错误渲染：4xx/5xx 使用 `src/pilot/web/templates/errors/error.html`，Context：`{"actor": actor_or_null, "csrf_token": str, "error": {"status": int, "code": str, "message": str, "field_errors": [str]}, "back_url": str}`；不显示堆栈/原始输入/令牌/SQL/路径；表单错误保留已填字段并高亮 `field_errors`（Context 的 `form`/`errors` 字段见各页）。

#### 8.6.2 页面路由与模板清单（精确）

| # | 方法与路径 | Task | 模板文件（`src/pilot/web/templates/`） | 主要用途 |
|---:|---|---|---|---|
| W01 | `GET /web/opportunities` | T10 | `opportunities/list.html` | 商机列表（可带 `?account_id=` 进入客户历史视图） |
| W02 | `GET /web/opportunities/new` | T10 | `opportunities/new.html` | E01 新建商机/录入原话表单 |
| W03 | `POST /web/opportunities` | T10 | （成功后 303 到 W04；失败渲染 `opportunities/new.html`） | 创建商机（调用 E01 用例） |
| W04 | `GET /web/opportunities/{opportunity_id}` | T10 | `opportunities/detail.html` | 商机详情/需求/报价状态入口 |
| W05 | `GET /web/accounts/{account_id}/opportunities` | T10 | `opportunities/history.html` | 客户历史页（仅本人可见商机） |
| W06 | `GET /web/opportunities/{opportunity_id}/requirements` | T10 | `requirements/edit.html` | E02/E03 需求草稿/确认/缺项提示/原话只读对照 |
| W07 | `POST /web/opportunities/{opportunity_id}/requirements` | T10 | （成功 303 到 W06；缺项 200 渲染 `requirements/edit.html`；错误渲染错误页/原模板） | 保存草稿/确认（表单 `intent=save_draft|confirm`，调用 E02/E03 用例并透传 `if_match` 版次） |
| W08 | `GET /web/review-tasks` | T13 | `reviews/list.html` | 受派本地待办列表（角色仅技术/财务；销售访问 404 错误页） |
| W09 | `GET /web/review-tasks/{task_id}` | T13 | `reviews/detail.html` | 待办详情（按岗位裁剪快照、只读历史、决定/驳回表单） |
| W10 | `POST /web/review-tasks/{task_id}/decisions` | T13 | （成功 303 到 W08；失败按状态码渲染 `reviews/detail.html` 或错误页） | 提交同意/驳回（调用 E08 决定用例） |
| W11 | `GET /web/quotes/{quote_id}/delivery` | T14 | `delivery/center.html` | 交付中心（批准金额、申请交付、文件清单/下载/错误态） |
| W12 | `POST /web/quotes/{quote_id}/artifacts` | T14 | （成功 303 到 W11；失败按状态码渲染 `delivery/center.html`/错误页） | 申请生成正式包（调用 E09 生成用例） |
| W13 | `GET /web/artifacts/{artifact_id}/download` | T14 | （无模板；文件流） | 页面侧授权下载（同 `/v1` 下载的 R6 鉴权与响应头，成功写 `artifact.downloaded`） |
| W14 | 全局错误/基础布局 | 共用 | `base.html`、`errors/error.html` | 外壳/导航/身份显示/错误页；`src/pilot/web/static/app.css`、`app.js`（最小原生 JS，无框架） |

> 模板文件完整清单（T10/T13/T14 + 交付件模板，共 14 个模板 + `VERSION` + 2 个静态资源，责任 Frontend；交付件模板与 Backend 共用 Context 契约）：`src/pilot/web/templates/base.html`、`errors/error.html`、`opportunities/list.html`、`opportunities/new.html`、`opportunities/detail.html`、`opportunities/history.html`、`requirements/edit.html`、`reviews/list.html`、`reviews/detail.html`、`delivery/center.html`、`artifacts/quote.html.j2`、`artifacts/proposal.html.j2`、`artifacts/citations.csv.j2`、`artifacts/manifest.json.j2`；`src/pilot/web/static/app.css`、`src/pilot/web/static/app.js`。页面路由实现 `src/pilot/web/routes.py`、`src/pilot/web/__init__.py`，由 Backend 在 `src/pilot/api/main.py` 挂载（Frontend 负责模板/静态/页面路由代码时，Backend 负责应用用例接口与挂载，按 `.ai/OWNERSHIP.md` `src/pilot/web/**` 归 Frontend 唯一编辑，`src/pilot/api/main.py` 归 Backend；协作时按共享文件交接规则登记）。

#### 8.6.3 Context 字段契约（前端模板只读以下字段）

通用 Context（所有渲染页面）：`actor` = `{"user_id": str, "role": str, "tenant_id": str}`；`csrf_token` = str；`flash` = `[{"level": "info"|"success"|"error", "message": str}]`（默认 `[]`）；`errors` = `null` 或 `{"code": str, "message": str, "field_errors": [str]}`；`nav` = `{"active": str}`（可选高亮）。所有日期时间为 ISO-8601 UTC `Z` 字符串；金额/比率为固定小数位字符串（同 API）。

| 页面模板 | 关键 Context 字段（除通用字段外） |
|---|---|
| `opportunities/list.html` | `opportunities`: `[{"id","tenant_id","account_id","owner_id","title","budget_incl_tax","currency","status","revision","message_id","created_at"}]`；`filters`: `{"account_id": str|null}`；`pagination`: `{"limit": int, "offset": int}`；`is_history`: bool（W05 为 true 时显示客户历史标题） |
| `opportunities/new.html` | `form`: `{"account_id": str, "title": str, "budget_incl_tax": str, "currency": "CNY", "raw_request": str, "message_id": str}`（初始为空/默认 `CNY`）；`idempotency_key`: str；`errors`: 见通用（`field_errors` 定位）；`flash` |
| `opportunities/detail.html` | `opportunity`: 同 list 项 + `raw_request`: str|null + `updated_at` + `latest_quote_id`: str|null + `latest_quote_rev`: int|null + `quote_status`: str|null；`latest_requirement`: requirement 对象|null（字段同 API 需求响应）；`quote_summary`: `{"quote_id","revision","status","gross_total","discount_rate","can_submit","valid_until"}`|null；`links`: `{"requirements": "/web/opportunities/{id}/requirements", "reviews": "/web/review-tasks", "delivery": "/web/quotes/{quote_id}/delivery"|null, "new_opportunity": "/web/opportunities/new"}` |
| `opportunities/history.html` | `account`: `{"id": str, "name": str}`；`opportunities`: 同 list 项（仅当前销售本人且当前租户）；`filters`/`pagination`；`is_history=true` |
| `requirements/edit.html` | `opportunity`: 最小商机对象（id,title,account_id,status）；`message`: `{"message_id": str, "body": str, "created_at": str}`|null（只读原话；仅销售 owner 可见）；`requirement`: 最新需求对象|null（字段同 API：`requirement_id,opportunity_id,revision,base_revision,status,confirmed,fields,missing,ask_for,source_refs,confirmed_by,confirmed_at,created_by,created_at`）；`form`: `{"fields": {同上 7 键}, "source_refs": [...], "intent": "confirm"}`；`etag`: str（最新 revision 带引号或 `"0"`）；`idempotency_key`: str；`errors`/`flash` |
| `reviews/list.html` | `tasks`: `[ReviewTaskSummary]`（同 API 模块 4.1，不含金额/证据）；`filters`: `{"status": str}`；`pagination`；`is_technical_or_finance`: true；`errors`/`flash` |
| `reviews/detail.html` | `task`: 模块 4.2 完整响应对象（含 `round`,`quote`,`snapshot`,`resolution`,`can_decide`）；`snapshot`: 即 `task.snapshot`（技术或财务裁剪对象）；`decision_form`: `{"idempotency_key": str, "round_no": int, "content_hash": str, "decision": "", "reason": ""}`；`can_decide`: bool；`errors`/`flash` |
| `delivery/center.html` | `quote`: `{"quote_id","opportunity_id","revision","status","currency","gross_total","discount_rate","content_hash","valid_until","row_version","can_request": bool}`；`package`: `PackageManifest`|null（模块 2.2.10 响应；含 `manifest`/`artifacts`）；`artifacts`: `[{"id","kind","format","filename","size_bytes","digest","content_type","download_url"}]`（无包时为 `[]`；`download_url="/web/artifacts/{artifact_id}/download"`）；`request_form`: `{"idempotency_key": str, "revision": int, "content_hash": str}`；`blockers`: `[str]`（如报价过期/未批准/超额的中文提示，服务端计算）；`errors`/`flash` |

#### 8.6.4 Web 表单处理契约

- W03 `POST /web/opportunities`：表单字段 `account_id,title,budget_incl_tax,currency,raw_request,message_id?,idempotency_key,csrf_token`；调用 E01 应用用例；成功 303 `Location: /web/opportunities/{id}` + flash；错误 422/403/404/409 按模块 2 错误映射渲染 `opportunities/new.html` 或 `errors/error.html`（不泄露输入原文以外的敏感值；保留表单字段）。
- W07 `POST /web/opportunities/{opportunity_id}/requirements`：表单字段 `intent=save_draft|confirm`、`if_match`、`fields.*`（7 键）、`source_refs.*`（可选）、`idempotency_key`、`csrf_token`；`intent=save_draft` 映射 E02；`intent=confirm` 映射 E03；**E03 缺项 200** 时重新渲染 `requirements/edit.html`（HTTP 200，展示 `missing`/`ask_for`，如 `ask_for=["site_readers"]` 提示“请补充园区 A/B/C 读头数量”，不显示报价入口）；确认成功 303 回 W06 并 flash；412/422 按错误页/原模板（保留字段）并显示对应错误码文案。
- W10 `POST /web/review-tasks/{task_id}/decisions`：表单字段 `decision=approve|reject`、`reason`、`round_no`（hidden）、`content_hash`（hidden）、`idempotency_key`、`csrf_token`；调用 E08 决定用例；成功 303 `Location: /web/review-tasks?status=PENDING` + flash；已关闭/已驳回/已过期/自审等 403/409/412/422 重新渲染 `reviews/detail.html`（HTTP 对应状态码，错误 Context 含 `code`；不显示堆栈）。
- W12 `POST /web/quotes/{quote_id}/artifacts`：表单字段 `revision`（hidden）、`content_hash`（hidden）、`idempotency_key`、`csrf_token`；调用 E09 生成用例；成功 303 `Location: /web/quotes/{quote_id}/delivery` + flash；失败按状态码渲染 `delivery/center.html`（`errors`/`blockers`）或错误页；旧版/驳回/过期提示对应 code 文案，不提供下载链接。
- W13 `/web/artifacts/{artifact_id}/download`：与 API 下载使用同一鉴权/状态检查/流式响应/头/审计；失败渲染 `errors/error.html`（或对应 HTML 错误页），不返回 JSON 错误体。

---

## 模块 9 · CCR-P2-15 固定目录、价表与 Seed 数据来源契约 + 门禁 #3 后落盘清单

### 9.1 数据来源唯一口径

- **真实 PostgreSQL 表 + 幂等 seed（推荐并定稿）**：
  - 固定目录 `products`（4 行）、冻结价表 `price_books`（1 行 `PL-01`）、`price_items`（4 行）落 PostgreSQL 表（模块 1），由新的 P2 seed 阶段幂等写入。
  - `requirements`、`opportunity_messages`、`quotes/quote_lines`、`product_matches`、`proposals`、`review_*`、`delivery_packages/artifacts` 等全部业务数据落同一 PostgreSQL（真实持久化，不用内存替身）。
  - **固定证据引用白名单（`D1@2`、`D2@1`、`K1` 依赖边、容量 20）不建 RAG/图谱表**：以受控常量模块 `src/pilot/domain/reference_data.py` 提供（SKU 基础属性/unit/capacity、`K1` citations 文本与 page/paragraph、依赖路径、`APPROVAL_POLICY_VERSION="P2-AP-1"`、`TEMPLATE_VERSION="P2-TPL-1"`），并写 `tests/unit/test_p2_reference_data.py` 断言其与 `fixtures/park.json`（`price_list.items`、`knowledge.releases.K1`、`knowledge.documents`、`capacity_examples`）逐字段一致；报价/方案/交付时把引用快照**复制进** `proposals.citations`/`quotes` 相关快照，确保 P5/P6 实接替换常量后历史快照不漂移；在文档与 UI 明确标记“合成替身证据，P5/P6 替换”。
- **不修改 `fixtures/park.json`**：保留合成基线原样（避免 `tests/unit/test_park_baseline.py` 既有断言破坏）；演示有效期与种子配置来自 `Settings`，不是 fixture 新字段。

### 9.2 Seed 方案（唯一推荐：独立 `--stage p2`，P1 零回归）

- **保留 P1 命令与测试不变**：`uv run --frozen pilot seed --fixture fixtures/park.json`（默认 `--stage p1`）继续写入 16 行（2 租户、6 用户、6 成员、1 客户、1 商机），`src/pilot/adapters/seed.py::seed_fixture` 行为/返回值 16 不变，`tests/integration/test_seed.py` 断言 `== 16` 与重复 `== 0` 不改。
- **新增 P2 阶段**：`uv run --frozen pilot seed --fixture fixtures/park.json --stage p2`（CLI `src/pilot/cli.py` 增加 `--stage` choices `p1|p2`，默认 `p1`；`src/pilot/adapters/seed.py` 增加 `seed_p2_fixture(conn, path, settings)`），幂等 `on_conflict_do_nothing`（不覆盖已有行；重复执行新增 0 行）；首次空库在 P1 seed 后新增 **9 行**：4 `products` + 1 `price_books` + 4 `price_items`；测试新增 `tests/integration/test_seed_p2.py` 断言 `== 9` 再跑 `== 0`、已有行编辑保留、跨租户外键拒绝；文档 `docs/03-database/README.md` 更新演示数据章节（P1 16 行 + P2 9 行、两阶段命令与幂等）。
- **P2 Seed 精确数据**（`tenant_id='t_demo'`；若需要多租户演练则按 fixture actors 出现的租户逐租户写入；P2 默认 `t_demo`）：

| 表 | 行数据 |
|---|---|
| `products` | `READER` 门禁读头/个/`capacity_per_controller=NULL`；`CTRL` 控制器/台/`20`；`PLATFORM` 统一管理平台/套/`NULL`；`INSTALL` 安装调试/项/`NULL` |
| `price_books` | `id='PL-01'`, `currency='CNY'`, `tax_rate=0.130000`, `rounding='ROUND_HALF_UP'`, `quantum=0.010000`, `effective_from=settings.demo_price_effective_from`, `effective_to=settings.demo_price_effective_to` |
| `price_items` | `PL-01`: `READER=800.00`, `CTRL=4600.00`, `PLATFORM=68000.00`, `INSTALL=24800.00` |

- **配置项（`src/pilot/config.py`，`PILOT_` 前缀；`.env.example` 同步）**：
  - `PILOT_DEMO_PRICE_EFFECTIVE_FROM`：默认 `2026-01-01T00:00:00Z`（可配置 ISO-8601 UTC/日期）；
  - `PILOT_DEMO_PRICE_EFFECTIVE_TO`：默认 `2028-12-31T23:59:59Z`；
  - `PILOT_QUOTE_VALID_DAYS`：默认 `30`（正整数；`quotes.valid_until = db now() + interval days`）；
  - `PILOT_REVIEW_DEADLINE_HOURS`：默认 `48`（正整数；`review_rounds/tasks.deadline_at = db now() + interval hours`）；
  - `PILOT_ARTIFACT_DIR`：默认 `tmp/artifacts`（模块 8.4）。
  - 以上均为**本地演示配置**；真实财务有效期/有效期时长仍留 `planning/OPEN_DECISIONS.md` **OD-02 OPEN**（“仅用于本地演练，真实试点前由财务和业务复核”）；文档与演示输出必须显式标注“演示有效期/合成规则，非真实财务政策”。
- **价表过期测试手段**：测试可通过 Settings 覆盖 `demo_price_effective_*` 或用 SQL 将 `PL-01` 的 `effective_to` 更新为过去时间（隔离事务/独立租户），验证定价/修订/送审/生成/下载均返回 409 `price_expired`；恢复行后重试成功。

### 9.3 门禁 #3 批准后需要落盘/更新的仓库文件清单（精确路径 + 责任岗位）

> 依据 `.ai/OWNERSHIP.md`：`docs/00-ssot/**`、`AGENTS.md`、核心共享契约（API/Schema/Event）为保护基线；`src/pilot/**`（不含 web）、`pyproject.toml`、`uv.lock`、`migrations/**`、`compose.yaml` 归 `Backend`；`src/pilot/web/**`、`design-system/admin-web/**` 归 `Frontend`；`tests/**`、集成测试、架构门禁脚本归 `QA`；台账/状态/裁决索引归主控。路径为门禁批准后按任务卡落盘的确切目标（实现可拆分提交，但公共路径与契约文件不并发抢写）。

| # | 类别 | 确切路径 | 变更内容 | 责任岗位 |
|---:|---|---|---|---|
| 1 | 裁决记录 | `docs/01-prd/10-P2范围与规则人工裁决补充-v1.0.md`（新增） | 记录 2026-12-31 已批准的 7 项门禁 #1/范围裁决原文（R1–R7）及影响范围/生效日期；遵循 `docs/01-prd/README.md` 命名规范（不覆盖原稿） | 主控（Orchestrator）记录，CTO 已签认 |
| 2 | 裁决索引 | `AGENTS.md` §6（末尾追加一行，不改历史） | 追加索引条目：`- 2026-12-31：人工 CTO 批准 P2 范围与 7 项规则裁决（CCR-P2-01~06、CB-6），见 [docs/01-prd/10-P2范围与规则人工裁决补充-v1.0.md](docs/01-prd/10-P2范围与规则人工裁决补充-v1.0.md)；P2 共享契约见 docs/03-database/02-P2-schema.md、docs/04-api/02-P2-sales-loop.md（门禁 #3 批准后生效）。` | 主控 |
| 3 | 待决台账 | `planning/OPEN_DECISIONS.md` | OD-02 保持 OPEN，备注引用本包“P2 演示有效期/合成价表仅本地演练”；如有新增未决项按格式追加 | 主控 |
| 4 | 共享契约-Schema | `docs/03-database/02-P2-schema.md`（新增）+ `docs/03-database/README.md`（更新索引/演示数据章节） | 落盘模块 1 全表定义/约束/迁移 0003/回滚/Seed 两阶段说明（`alembic check`、P1 16 行 + P2 9 行） | 架构（审核） / Backend（起草） |
| 5 | 共享契约-API | `docs/04-api/02-P2-sales-loop.md`（新增）+ `docs/04-api/README.md`（更新导航/现行接口边界） | 落盘模块 2–8 端点/Schema/错误码/权限/幂等/文档演进；修正 `docs/04-api/README.md` 中“报价、审批决定、文件下载仍未开放”等过时表述为 P2 生效说明 | 架构（审核） / Backend（起草） |
| 6 | 架构基线 | `docs/02-architecture/01-TECH-BASELINE-DRAFT.md` | 补充 P2 Jinja2 页面/交付模板、`PILOT_ARTIFACT_DIR` 本地私有目录、web cookie JWT/CSRF 本地约束、无 Worker 同步懒过期说明 | 架构 |
| 7 | 设计文档同步 | `docs/01-design.md`（§03/§07 相关段）、`docs/07-testing/01-样例矩阵.md`（C06 行）、`docs/03-verification.md`（C06 行）、`docs/05-ui-design/README.md`（D04/D07 说明）、`docs/02-roadmap.md` / `planning/issues/P2.md`（T14 4 文件与 CB-6 范围说明） | 同步稳定 quote_id+revision、4 文件交付口径、C06 `can_submit`/`pending_roles` 语义、CB-6（T11/T12 仅后端，D04/D05 延后/单列）；不反改 SSOT | 主控 / 架构（评审），CTO 已批准部分仅记录 |
| 8 | 依赖与配置 | `pyproject.toml`、`uv.lock` | **T10-BE 一次性**按技术基线引入 `jinja2` 并更新锁文件；T11–T14 不再修改锁文件（CB-6/R7） | Backend（T10-BE） |
| 9 | 配置模板/运行说明 | `.env.example`、`docs/09-deployment/README.md`、`docs/07-testing/README.md`、`.gitignore` | 增加 `PILOT_DEMO_PRICE_EFFECTIVE_FROM/TO`、`PILOT_QUOTE_VALID_DAYS`、`PILOT_REVIEW_DEADLINE_HOURS`、`PILOT_ARTIFACT_DIR` 说明；`--stage p2` seed 命令、P2 pytest 命令、`tmp/artifacts/` 忽略规则 | Backend / 工程（文档）；QA 复核测试命令 |
| 10 | 迁移 | `migrations/versions/0003_p2_sales_loop.py`（新增） | 模块 1 的 upgrade/downgrade 完整实现（不可改 `0001`/`0002`） | Backend |
| 11 | 模型定义 | `src/pilot/adapters/tables.py` | 与 0003 完全一致的新表/列/约束/索引（`alembic check` 通过） | Backend |
| 12 | Seed/CLI | `src/pilot/adapters/seed.py`、`src/pilot/cli.py` | 新增 `seed_p2_fixture` 与 `--stage p1|p2`（默认 p1）；保持 P1 `seed_fixture` 返回 16 行为不变 | Backend |
| 13 | 配置 | `src/pilot/config.py` | 新增模块 9.2 的 Settings 字段及校验（正整数/UTC 时间） | Backend |
| 14 | 领域层（纯 Python） | `src/pilot/domain/__init__.py`、`src/pilot/domain/pricing.py`、`src/pilot/domain/content_hash.py`、`src/pilot/domain/reference_data.py`、`src/pilot/domain/approval.py`、`src/pilot/domain/states.py` | Decimal 逐行定价/舍入/容量、规范 hash（含 3 个测试向量）、K1 固定引用常量（与 fixture 单测一致）、审批阈值/派单/自审规则、状态枚举与迁移判定；不得依赖 FastAPI/SQLAlchemy | Backend |
| 15 | 应用用例 | `src/pilot/application/opportunities.py`（扩展）、`src/pilot/application/requirements.py`、`src/pilot/application/catalog.py`、`src/pilot/application/quoting.py`、`src/pilot/application/reviews.py`、`src/pilot/application/artifacts.py`、`src/pilot/application/audit.py`、`src/pilot/application/idempotency.py` | 事务/权限/懒过期/幂等/审计用例；API 与 `/web` 共用同一用例；`record_audit` 校验事件目录与 details 白名单 | Backend |
| 16 | API 路由/错误包络 | `src/pilot/api/main.py`、`src/pilot/api/opportunities.py`、`src/pilot/api/requirements.py`、`src/pilot/api/catalog.py`、`src/pilot/api/quotes.py`、`src/pilot/api/reviews.py`、`src/pilot/api/artifacts.py`、`src/pilot/api/responses.py`、`src/pilot/api/identity.py`（如需抽公共依赖） | 实现模块 2 全部 18 个接口、P1 兼容扩展、错误码/白名单、`X-Trace-ID`/错误包络；挂载 web router | Backend |
| 17 | Web 路由/依赖 | `src/pilot/web/__init__.py`、`src/pilot/web/routes.py` | 实现 W01–W13 页面/表单/下载路由，复用应用用例；cookie JWT 校验 + CSRF 双提交 + 隐藏幂等键 | Frontend（`src/pilot/web/**` 唯一编辑）；Backend 在 `main.py` 挂载 |
| 18 | Jinja2 页面模板/静态 | `src/pilot/web/templates/base.html`、`src/pilot/web/templates/errors/error.html`、`src/pilot/web/templates/opportunities/list.html`、`opportunities/new.html`、`opportunities/detail.html`、`opportunities/history.html`、`src/pilot/web/templates/requirements/edit.html`、`src/pilot/web/templates/reviews/list.html`、`reviews/detail.html`、`src/pilot/web/templates/delivery/center.html`、`src/pilot/web/static/app.css`、`src/pilot/web/static/app.js` | 按模块 8.6 Context 契约实现 T10/T13/T14 页面（不含 D04/D05 报价/比较页面）；Jinja2 autoescape；CSRF/幂等隐藏字段；错误/空态/只读态 | Frontend |
| 19 | 交付包模板 | `src/pilot/web/templates/artifacts/quote.html.j2`、`proposal.html.j2`、`citations.csv.j2`、`manifest.json.j2`、`src/pilot/web/templates/artifacts/VERSION`（内容 `P2-TPL-1`） | 按模块 8.3/8.5 Context/白名单渲染 4 文件；不引入未授权字段/原始原话/审批理由 | Frontend（模板） + Backend（渲染器/序列化/digest 校验） |
| 20 | D04 原型修复（R2） | `design-system/admin-web/ui.js`、`design-system/admin-web/workbench.js`、`design-system/admin-web/scenes.js`（如需展示校验错误）及 `docs/05-ui-design/README.md` | D04 >10% 改为校验错误：不计算正式金额、不显示可预览正式报价；`price()`/`quotePreview`/`math`/`applyRate`/`assistant` 全部拒绝 >10%；保持 0–10% 8% 353,464 / 5% 超预算 4,990 / 10% 345,780 样例与双审阈值文案；更新 README 说明；D05 页面按 CB-6 保持原样/标注延后，不扩大前端人日 | Frontend（设计原型） |
| 21 | 状态/范围台账 | `planning/ISSUE_CATALOG.csv`、`WORK_STATE.md`、`planning/issues/P2.md`（及后续 T10–T14 任务卡） | 登记门禁 #3 批准、CB-6 范围注释（T11/T12 后端、D04/D05 延后/单列）、任务拆分/证据/状态更新（仅主控维护；Worker 不直接改台账） | 主控 |
| 22 | 测试（QA） | `tests/unit/test_p2_pricing.py`、`tests/unit/test_p2_content_hash.py`、`tests/unit/test_p2_reference_data.py`、`tests/unit/test_p2_states.py`、`tests/integration/test_p2_requirements.py`、`tests/integration/test_p2_quoting.py`、`tests/integration/test_p2_reviews.py`、`tests/integration/test_p2_artifacts.py`、`tests/integration/test_seed_p2.py` | 覆盖 3 个 hash 向量、20/21 与 79/80/81、5%/5.01%/10%/10.01%、C01–C04、C03 200 缺项、C06 语义、幂等/并发/审计回滚、C07 新端点、PDF?（无）、文件 4 件/下载/撤权/过期/路径穿越、P1 回归（`test_foundation.py`/`test_seed.py` 不改且绿）；更新 `scripts/verify_postgres.py` 覆盖 0003 回滚链（QA/工程） | QA |
| 23 | 证据归档 | `planning/progress/<YYYY-MM-DD>/p2/`（实现任务验收时） | 按 `AGENTS.md` §5 DoD 归档真实运行/测试/演示证据（区分实接/替身/待接入），不提前创建 | 各执行任务 + 主控审核 |

### 9.4 门禁 #3 批准后首步执行顺序（建议）

1. 主控落盘 #1–#3（裁决补充、`AGENTS.md` §6、`OPEN_DECISIONS`），确保门禁 #1 记录闭环。
2. Backend/架构落盘 #4–#5（`docs/03-database/02-P2-schema.md`、`docs/04-api/02-P2-sales-loop.md`）并经人工/契约审核确认，锁定公共契约。
3. **T10-BE** 一次性引入 Jinja2 + 锁文件（#8），Backend 落迁移 0003/表/Seed/配置/领域层/应用层/API（#10–#16）；QA 同步编写测试（#22）；Frontend 按模块 8.6 并行模板（#18）并在 D04 修复（#20，按 CB-6 不计扩大前端人日）。
4. 按依赖 T10 → T11（仅后端）→ T12（仅后端）→ T13（含前端切片）→ T14（含前端/交付模板）推进；每任务 PR 必须披露契约/开关/回滚并附证据；合并与发布另需人工门禁（`WORK_EXECUTION_PROTOCOL.md` §3）。

---

## 附录 A · 门禁 #3 审批核对清单（供主控/CTO 快速勾选）

- [ ] 模块 1：12 张新表 + 4 张 P1 表增量；`review_tasks` 新列 nullable/默认、旧行 PENDING-only 保留、P1 两项集成测试零改动；`idempotency_records` 主键含 `route`/`resource_id`；`0003` 逆序 downgrade 含幂等缓存清理说明。
- [ ] 模块 2：18 个端点路径/方法/请求/响应/权限矩阵；E03 缺项统一 **200 + DRAFT + missing/ask_for**；`discount_out_of_range` 422（>10% 不入库）；`no_eligible_approver` 422（每岗位恰 1 active、审批人≠提交人、技术≠财务）；错误码注册表与 `field_errors` 白名单。
- [ ] 模块 3：稳定 `quote_id` + 单调 `revision`、`base_rev` + `If-Match`、可变更集、逐行比较结构；`content_hash` 规范与 3 个 SHA-256 测试向量。
- [ ] 模块 4：`GET /review-tasks` 列表 + 扩展详情；技术/财务/销售三视角字段裁剪；旧行 PENDING-only 与 P2 行关闭只读迁移边界；销售不可见内部审批意见（仅驳回理由用于修订）。
- [ ] 模块 5：报价/轮次/任务状态迁移表；懒过期 48h 与 valid_until/价表失效；并发锁顺序与 10 个竞态验收；C06 `can_submit`/`pending_roles` 统一口径。
- [ ] 模块 6：全端点幂等键矩阵与重放/异参/实时验权语义；`If-Match`/ETag/`row_version` 规则；领域唯一约束与异常映射。
- [ ] 模块 7：不可变审计事件目录（18 个 action）、`details` 白名单与敏感内容禁止清单、同事务回滚/重放不重复规则。
- [ ] 模块 8：一版一包 4 文件最终口径（QUOTE/PROPOSAL/CITATIONS/MANIFEST）、manifest schema、`PILOT_ARTIFACT_DIR=tmp/artifacts` 与防穿越、代理流式下载头；T10/T13/T14 页面路由/模板/Context/表单幂等/CSRF 契约；Jinja2 由 T10-BE 一次性引入。
- [ ] 模块 9：`pilot seed --fixture fixtures/park.json --stage p2`（默认 p1 保持 16 行）、9 行 P2 种子数据、演示有效期配置、OD-02 仍 OPEN；批准后文件清单含 D04 原型修复与 `AGENTS.md` §6 索引追加。

## 附录 B · 契约包自检与验收向量速查

- OP-001 8%：`353,464.00`、hash `421cf87c889c5dd2d2159612d843ee430fb12ee16d76779cbe2eb532a80ea441`、双审 `["technical","finance"]`、`can_submit=true`。
- OP-001 5%：`364,990.00`、超预算 `4,990.00`、`can_submit=false`、`blockers=[over_budget]`、`required_roles=["technical"]`、hash `376f8a3e750c480beb54d3de268b0cc89b23543455e21322422787f77f90a163`。
- OP-001 10%：`345,780.00`、较 8% 差额 `−7,684.00`、`can_submit=true`、双审 `["technical","finance"]`、hash `de89fa899faa4ec2cd61c34ce19091d3ca74143efc84e464e1e5f6aed37fb186`。
- 10.01%（`0.1001`）：422 `discount_out_of_range`，不生成草稿/报价。
- 20/21 台边界：`ceil(20/20)=1`、`ceil(21/20)=2`；79/80/81 → `4/4/5=13`；80/80/80 → `4/4/4=12`。
- 舍入：两行未税 `0.50`、折扣 `0`、税率 13% → 每行税 `0.07`，合计 `0.14`。
- C03：`PUT requirements` 返回 200 `status="DRAFT"`、`missing=["site_readers"]`、`ask_for=["site_readers"]`；`quote_count=0`、`approval_task_count=0`。
- C04：技术同意后财务 `REJECT`（理由必填 1–100 字）→ round/quote `REJECTED`、无交付；重提需新 revision 且旧版不可提交。
- C07：跨租户访问所有新资源（requirements/matches/proposals/quotes/compare/review-tasks/decisions/artifacts/download）均 0 条可见/404，文件不可读。
- 交付包：一版一包 4 文件；`delivery_count` 申请前 0、生成后 1；`manifest.json` 含 3 文件实际 sha256/size；客户可见引用仅 `D1@2`、`D2@1`，永不出现 `D1@1`/原话/审批理由/令牌/绝对路径。

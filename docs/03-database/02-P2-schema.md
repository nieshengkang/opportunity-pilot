# P2 数据库 Schema 与迁移 0003 契约（CCR-P2-07）

> **状态**：P2 共享契约已由人工 CTO 于 2026-12-31 批准（门禁 #3，CCR-P2-07），本文件为落盘后的冻结契约；**待 Wave 03 代码任务（T10–T14）实现**。
>
> **当前落地事实（不得混淆）**：P1 的 8 张表（`tenants`、`users`、`memberships`、`accounts`、`opportunities`、`review_tasks`、`idempotency_records`、`audit_events`，见 `migrations/versions/0002_tenant_foundation.py`）已落地。本文件描述的 P2 新增表（契约摘要计 12 张新表，按 §1.2 逐表清单实为 13 张：`opportunity_messages`、`requirements`、`products`、`price_books`、`price_items`、`product_matches`、`proposals`、`quotes`、`quote_lines`、`review_rounds`、`review_decisions`、`delivery_packages`、`artifacts`）、4 张 P1 表增量修改（`opportunities`、`audit_events`、`idempotency_records`、`review_tasks`）与 `migrations/versions/0003_p2_sales_loop.py` 迁移均为**门禁 #3 已冻结契约，待 Wave 03 代码任务实现**；在对应代码任务合并验收前，不得把未实现表、索引、约束、Seed 或配置写成已上线事实。
>
> **依据**：人工门禁 #1 裁决 R1–R7（[10-P2范围与规则人工裁决补充-v1.0.md](../01-prd/10-P2范围与规则人工裁决补充-v1.0.md)）；P2 共享契约 CCR-P2-07（Schema）与 CCR-P2-15（Seed、配置）。
>
> **配套 API 契约**：[02-P2-sales-loop.md](../04-api/02-P2-sales-loop.md)；P1 既有数据库说明见 [README.md](README.md)。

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

## 9. 固定目录、价表与 Seed 数据来源契约（CCR-P2-15）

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

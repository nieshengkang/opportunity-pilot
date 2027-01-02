# P3 工作流与可靠恢复 · 数据库 Schema 与迁移 0004 契约

> **文档状态**：**人工门禁 #3 已冻结契约（2027-01-02 人工 CTO 批准，对应 `CCR-P3-05`、`CCR-P3-06` 及部分 `CCR-P3-12`），待 Wave 04（`T16-BE`）实现；当前尚未上线。**
> 仓库当前已落地 `migrations/versions/0001`–`0003` 共 **21 张 `public` 表**（P1 8 张 + P2 13 张）。下文定义的新增 6 张 `public` 表（完成后共 27 张 `public` 表）、独立检查点 Schema `langgraph_ckpt`、迁移 `0004_p3_workflow_reliability.py` 及 `langgraph` 依赖目前均尚未实现，**不得在代码验收前写成已上线事实**。

- **权威依据**：
  - [P3 范围与规则人工裁决补充 v1.0](../01-prd/12-P3范围与规则人工裁决补充-v1.0.md)（`P3-R1` ~ `P3-R4`）
  - [P3 工作流、API 与事件契约](../04-api/03-P3-workflow.md)（`SalesReviewState`、`jobs` 租约、`PostgresSaver` + advisory lock、`Send` 表单、入站 `inbox` / 发件箱 `outbox`）
  - [技术方案](../01-design.md) §02–§03、[P2 Schema 契约](02-P2-schema.md)

---

## 1. `CCR-P3-05` 依赖引入与迁移落盘唯一窗口

| 变更对象 | 唯一授权切片 | 约束与验收要求 |
|---|---|---|
| `pyproject.toml`、`uv.lock` | **`T16-BE`** | 1. 仅由 **`T16-BE`** 一次性引入 `langgraph>=1.0,<2` 与 `langgraph-checkpoint-postgres>=2.0,<4` 并刷新 `uv.lock`（验证 Windows 本机与 CI Linux 解析一致）；<br>2. `T15`、`T17`、`T18`、`T19`、`T20` 及所有 FE/QA 切片**禁止**再修改 `pyproject.toml` 与 `uv.lock`；<br>3. `src/pilot/domain/**` 全量模块 AST 保持纯 Python，严禁导入 `langgraph`、`sqlalchemy`、`psycopg`、`pydantic` 等外部框架 |
| `src/pilot/adapters/tables.py` 与 `migrations/versions/0004_p3_workflow_reliability.py` | **`T16-BE`** | 1. 单一迁移文件名固定为 `migrations/versions/0004_p3_workflow_reliability.py`（`revision = "0004_p3_workflow_reliability"`, `down_revision = "0003_p2_sales_loop"`）；<br>2. `0001`–`0003` 历史迁移严禁修改；`T15`、`T17`–`T20` 均不新增或修改迁移；<br>3. 必须支持隔离库可逆往返：`upgrade head → downgrade -1 → upgrade head` 通过且 `uv run --frozen alembic check` 零差异 |

---

## 2. `DB-P3-07` LangGraph Checkpointer 独立 Schema 隔离

- **问题预防**：`langgraph-checkpoint-postgres` 初始化时会在连接默认 Schema 自动建立 `checkpoints`、`checkpoint_blobs`、`checkpoint_writes`、`checkpoint_migrations` 4 张内部表；若落在 `public`，会导致 CI 必检门禁 `uv run --frozen alembic check` 因模型元数据与数据库不一致而失败。
- **契约方案**：
  1. `0004_p3_workflow_reliability.py` 的 `upgrade()` 执行：
     - `CREATE SCHEMA IF NOT EXISTS langgraph_ckpt;`
  2. `downgrade()` 在按逆序删除 6 张 `public` 新增表后执行：
     - `DROP SCHEMA IF EXISTS langgraph_ckpt CASCADE;`
  3. Checkpointer 适配器（`T17-BE`）使用专用 PostgreSQL 连接池，显式配置 `options="-c search_path=langgraph_ckpt"`，使 LangGraph 内部表完全隔离在 `langgraph_ckpt` 内（由 `PostgresSaver.setup()` 幂等初始化，业务代码不直接写这些内部表）。
  4. `public` Schema 继续 100% 由 `src/pilot/adapters/tables.py` 的 SQLAlchemy `metadata` 管辖，确保 `uv run --frozen alembic check` 零差异通过；审批事实账（决定、状态、审计、任务、表单）全部以 `public` 业务表为唯一权威。

---

## 3. 外键级联与 P2 回归零冲突原则

- **既有测试约束**：P2 集成测试（如 `tests/integration/test_p2_reviews.py`）在 `finally` 中按固定表元组显式物理 `DELETE FROM review_decisions, review_tasks, review_rounds, quotes, ... tenants`，且 P3 任务严禁修改既有 P2 测试文件。
- **契约决策**：应用生产路径永不物理删除业务表记录（撤回、过期、替代均为不可变追加或状态迁移）；为确保既有 P2 测试执行 E08 送审与决定后仍能原样清理测试库，P3 新增的 6 张运行时/队列表对父表（`tenants`、`quotes`、`review_rounds`、`review_tasks`、`workflow_runs`）的所有外键**统一定义为 `ON DELETE CASCADE`**。

---

## 4. `CCR-P3-06` 迁移 `0004` 新增 6 张业务运行与队列表（`public` Schema）

> 通用列约定：所有业务主键均含 `tenant_id varchar(128) NOT NULL`；时间列统一为 `timestamptz`（UTC）；非空 `jsonb` 对象列均带 `CHECK (jsonb_typeof(...) = 'object')`；除 `run_events`（事件流表沿用 `audit_events` 同风格 `id bigint GENERATED ALWAYS AS IDENTITY`）外，其余 5 表均以 `(tenant_id, ...)` 作复合主键。

### 4.1 `workflow_runs`（`DB-P3-01`，工作流运行实例表）

| 列 | 类型 | 可空 | 默认 | 约束 / 说明 |
|---|---|---|---|---|
| `tenant_id` | `varchar(128)` | NOT NULL | — | PK 第 1 列 |
| `id` | `varchar(128)` | NOT NULL | — | PK 第 2 列；格式 `"RUN-" + uuid4().hex` |
| `thread_id` | `varchar(128)` | NOT NULL | — | 绑定 LangGraph 检查点线程；格式 `"thr-" + uuid4().hex` |
| `attempt_no` | `integer` | NOT NULL | `1` | 执行切片次数计数；`CHECK (attempt_no >= 1)` |
| `graph_name` | `varchar(64)` | NOT NULL | `'sales_review'` | P3 固定 `'sales_review'` |
| `graph_version` | `varchar(32)` | NOT NULL | `'p3.v1'` | 图版本契约 `C3`；跨版本拒绝盲目恢复 |
| `subject_type` | `varchar(32)` | NOT NULL | `'QUOTE'` | `CHECK (subject_type = 'QUOTE')` |
| `quote_id` | `varchar(128)` | NOT NULL | — | 关联报价 ID |
| `quote_rev` | `integer` | NOT NULL | — | 关联报价 revision |
| `round_id` | `varchar(128)` | NOT NULL | — | 关联审批轮次 ID |
| `status` | `varchar(32)` | NOT NULL | `'QUEUED'` | `QUEUED \| RUNNING \| WAITING \| SUCCEEDED \| RETRYABLE \| FAILED \| CANCELLED` |
| `outcome` | `varchar(32)` | NULL | NULL | 终结业务结果：`NULL \| APPROVED \| REJECTED \| EXPIRED \| CANCELLED` |
| `checkpoint_ref` | `varchar(256)` | NULL | NULL | 最近一次已确认检查点 ID 引用 |
| `live_interrupt_id` | `varchar(128)` | NULL | NULL | 进入 `WAITING` 时写入当前中断 ID；离开/恢复/取消保留作只读留痕 |
| `last_seq` | `integer` | NOT NULL | `0` | 已写入 `run_events` 的最大序号；`CHECK (last_seq >= 0)` |
| `error_code` | `varchar(64)` | NULL | NULL | 最近一次错误短码（严格脱敏） |
| `started_at` | `timestamptz` | NULL | NULL | 首次进入 `RUNNING` 时间 |
| `waiting_since` | `timestamptz` | NULL | NULL | 进入 `WAITING` 时间 |
| `resolved_at` | `timestamptz` | NULL | NULL | 进入终态（`SUCCEEDED/FAILED/CANCELLED`）时间 |
| `created_at` | `timestamptz` | NOT NULL | `now()` | 创建时间 |
| `updated_at` | `timestamptz` | NOT NULL | `now()` | 更新时间 |
| `row_version` | `integer` | NOT NULL | `1` | 乐观并发版本号；`CHECK (row_version >= 1)` |

- **主键**：`pk_workflow_runs (tenant_id, id)`
- **唯一 / 部分唯一**：
  - `uq_workflow_runs_thread UNIQUE (tenant_id, thread_id)`
  - `uq_workflow_runs_active_round` 部分唯一索引 `(tenant_id, round_id) WHERE status IN ('QUEUED','RUNNING','WAITING','RETRYABLE')`（每轮次至多一个活动运行）
- **复合外键**：
  - `fk_workflow_runs_quote (tenant_id, quote_id, quote_rev) -> quotes(tenant_id, id, rev) ON DELETE CASCADE`
  - `fk_workflow_runs_round (tenant_id, round_id) -> review_rounds(tenant_id, id) ON DELETE CASCADE`
- **Check**：
  - `ck_workflow_runs_status`: `status IN ('QUEUED','RUNNING','WAITING','SUCCEEDED','RETRYABLE','FAILED','CANCELLED')`
  - `ck_workflow_runs_outcome`: `outcome IS NULL OR outcome IN ('APPROVED','REJECTED','EXPIRED','CANCELLED')`
  - `ck_workflow_runs_subject_type`: `subject_type = 'QUOTE'`
  - `ck_workflow_runs_counters`: `attempt_no >= 1 AND last_seq >= 0 AND row_version >= 1`
  - `ck_workflow_runs_resolved`: `(status IN ('SUCCEEDED','FAILED','CANCELLED') AND resolved_at IS NOT NULL) OR (status NOT IN ('SUCCEEDED','FAILED','CANCELLED') AND resolved_at IS NULL)`
- **索引**：`ix_workflow_runs_round (tenant_id, round_id, created_at)`、`ix_workflow_runs_status (tenant_id, status, updated_at)`。

### 4.2 `run_events`（`DB-P3-02`，有序过程事件流表）

| 列 | 类型 | 可空 | 默认 | 约束 / 说明 |
|---|---|---|---|---|
| `id` | `bigint` | NOT NULL | `GENERATED ALWAYS AS IDENTITY` | PK |
| `tenant_id` | `varchar(128)` | NOT NULL | — | 租户 ID |
| `run_id` | `varchar(128)` | NOT NULL | — | 运行 ID |
| `seq` | `integer` | NOT NULL | — | 运行内从 `1` 连续递增序号，同事务与 `workflow_runs.last_seq` 推进 |
| `event_type` | `varchar(64)` | NOT NULL | — | 白名单事件名（见 `03-P3-workflow.md` §6.3） |
| `node_name` | `varchar(64)` | NULL | NULL | 节点或阶段名 |
| `payload` | `jsonb` | NOT NULL | `'{}'::jsonb` | 严格白名单脱敏 JSON 对象 |
| `trace_id` | `varchar(128)` | NOT NULL | — | 链路追踪 ID |
| `created_at` | `timestamptz` | NOT NULL | `now()` | 落盘时间 |

- **主键 / 唯一 / 外键**：`pk_run_events (id)`；`uq_run_events_run_seq UNIQUE (tenant_id, run_id, seq)`；`fk_run_events_run (tenant_id, run_id) -> workflow_runs(tenant_id, id) ON DELETE CASCADE`
- **Check**：`ck_run_events_seq (seq >= 1)`、`ck_run_events_payload (jsonb_typeof(payload) = 'object')`
- **索引**：`ix_run_events_stream (tenant_id, run_id, seq)`

### 4.3 `jobs`（`DB-P3-03`，租约任务队列表）

| 列 | 类型 | 可空 | 默认 | 约束 / 说明 |
|---|---|---|---|---|
| `tenant_id` | `varchar(128)` | NOT NULL | — | PK 第 1 列 |
| `id` | `varchar(128)` | NOT NULL | — | PK 第 2 列；格式 `"JOB-" + uuid4().hex` |
| `kind` | `varchar(64)` | NOT NULL | — | `'WORKFLOW_START'` \| `'WORKFLOW_RESUME'` \| `'OUTBOX_DISPATCH'` |
| `run_id` | `varchar(128)` | NULL | NULL | 关联运行 ID |
| `round_id` | `varchar(128)` | NULL | NULL | 关联轮次 ID |
| `dedupe_key` | `varchar(256)` | NOT NULL | — | 活动任务防重复键（如 `start:{run_id}`、`resume:{tenant_id}:{round_id}`） |
| `payload_ref` | `jsonb` | NOT NULL | `'{}'::jsonb` | 仅存引用 ID 与版本号 |
| `status` | `varchar(32)` | NOT NULL | `'QUEUED'` | `QUEUED \| CLAIMED \| SUCCEEDED \| RETRYABLE \| DEAD_LETTER \| CANCELLED` |
| `attempt` | `integer` | NOT NULL | `0` | 已领取尝试次数 |
| `max_attempts` | `integer` | NOT NULL | `3` | 最大允许尝试次数（`>= 1`） |
| `claim_epoch` | `bigint` | NOT NULL | `0` | 每次领取时原子 `+1`，防脑裂栅栏令牌 |
| `claimed_by` | `varchar(128)` | NULL | NULL | 持有租约的 `worker_id` |
| `lease_until` | `timestamptz` | NULL | NULL | 租约截止时间（基于锁后 `clock_timestamp()` 计算） |
| `available_at` | `timestamptz` | NOT NULL | `now()` | 下次可领取时间 |
| `last_error_code` | `varchar(64)` | NULL | NULL | 最近一次失败短码 |
| `created_at` | `timestamptz` | NOT NULL | `now()` | 创建时间 |
| `updated_at` | `timestamptz` | NOT NULL | `now()` | 更新时间 |

- **主键 / 部分唯一**：`pk_jobs (tenant_id, id)`；`uq_jobs_active_dedupe (tenant_id, dedupe_key) WHERE status IN ('QUEUED','CLAIMED','RETRYABLE')`
- **外键**：`fk_jobs_tenant (tenant_id) -> tenants(id) ON DELETE CASCADE`；`fk_jobs_run (tenant_id, run_id) -> workflow_runs(tenant_id, id) ON DELETE CASCADE`；`fk_jobs_round (tenant_id, round_id) -> review_rounds(tenant_id, id) ON DELETE CASCADE`
- **Check**：
  - `ck_jobs_status`: `status IN ('QUEUED','CLAIMED','SUCCEEDED','RETRYABLE','DEAD_LETTER','CANCELLED')`
  - `ck_jobs_kind`: `kind IN ('WORKFLOW_START','WORKFLOW_RESUME','OUTBOX_DISPATCH')`
  - `ck_jobs_counters`: `attempt >= 0 AND max_attempts >= 1 AND claim_epoch >= 0`
  - `ck_jobs_claim_fields`: `(status = 'CLAIMED' AND claimed_by IS NOT NULL AND lease_until IS NOT NULL) OR (status <> 'CLAIMED')`
  - `ck_jobs_payload_ref`: `jsonb_typeof(payload_ref) = 'object'`
- **部分索引**：`ix_jobs_claimable (status, available_at) WHERE status IN ('QUEUED','RETRYABLE')`；`ix_jobs_expired_lease (lease_until) WHERE status = 'CLAIMED'`

### 4.4 `inbox`（`DB-P3-04`，入站事件幂等去重表）

| 列 | 类型 | 可空 | 默认 | 约束 / 说明 |
|---|---|---|---|---|
| `tenant_id` | `varchar(128)` | NOT NULL | — | PK 第 1 列 |
| `event_key` | `varchar(320)` | NOT NULL | — | PK 第 2 列（如回调 1–128 字符 `evt-01` 或最长可达 261 字符的 `api:{task_id}:{idempotency_key}`） |
| `source` | `varchar(32)` | NOT NULL | — | `'API'` \| `'WEB'` \| `'CALLBACK_SIM'` \| `'RECONCILER'` |
| `kind` | `varchar(64)` | NOT NULL | `'REVIEW_DECISION'` | 入站事件种类 |
| `target_type` | `varchar(32)` | NOT NULL | `'REVIEW_TASK'` | 目标对象类型 |
| `target_id` | `varchar(128)` | NOT NULL | — | 目标 `task_id` |
| `actor_id` | `varchar(128)` | NOT NULL | — | 发起人 `user_id` |
| `payload_hash` | `char(64)` | NOT NULL | — | 规范化请求体 SHA-256 hex |
| `status` | `varchar(32)` | NOT NULL | — | `'PROCESSED'` \| `'IGNORED'` |
| `ignore_reason` | `varchar(64)` | NULL | NULL | `IGNORED` 时原因短码（如 `version_superseded`、`round_closed`） |
| `duplicate_count` | `integer` | NOT NULL | `0` | 命中同键同参重复投递次数累加 |
| `cached_status` | `integer` | NULL | NULL | 首次处理返回的 HTTP 状态码 |
| `cached_response` | `jsonb` | NULL | NULL | 首次处理的可安全重放响应体 |
| `trace_id` | `varchar(128)` | NOT NULL | — | 首次处理 trace_id |
| `received_at` | `timestamptz` | NOT NULL | `now()` | 首次接收时间 |
| `processed_at` | `timestamptz` | NOT NULL | `now()` | 首次处理时间 |

- **主键 / 外键**：`pk_inbox (tenant_id, event_key)`；`fk_inbox_tenant (tenant_id) -> tenants(id) ON DELETE CASCADE`
- **Check**：`ck_inbox_source (source IN ('API','WEB','CALLBACK_SIM','RECONCILER'))`、`ck_inbox_status (status IN ('PROCESSED','IGNORED'))`、`ck_inbox_dup (duplicate_count >= 0)`、`ck_inbox_hash (payload_hash ~ '^[0-9a-f]{64}$')`、`ck_inbox_cached_response (cached_response IS NULL OR jsonb_typeof(cached_response) = 'object')`
- **索引**：`ix_inbox_target (tenant_id, target_id, received_at)`

### 4.5 `outbox`（`DB-P3-05`，事务发件箱与唯一恢复事件表）

| 列 | 类型 | 可空 | 默认 | 约束 / 说明 |
|---|---|---|---|---|
| `tenant_id` | `varchar(128)` | NOT NULL | — | PK 第 1 列 |
| `id` | `varchar(128)` | NOT NULL | — | PK 第 2 列；格式 `"OUT-" + uuid4().hex` |
| `event_key` | `varchar(256)` | NOT NULL | — | 业务幂等唯一键：`resume:{tenant_id}:{round_id}` 或 `card:{tenant_id}:{task_id}` |
| `kind` | `varchar(64)` | NOT NULL | — | `'WORKFLOW_RESUME'` \| `'CARD_DISPATCH_SIM'` |
| `run_id` | `varchar(128)` | NOT NULL | — | 关联运行 ID |
| `round_id` | `varchar(128)` | NOT NULL | — | 关联轮次 ID |
| `payload` | `jsonb` | NOT NULL | `'{}'::jsonb` | 仅存引用 ID 与终结结果摘要 |
| `status` | `varchar(32)` | NOT NULL | `'PENDING'` | `'PENDING'` \| `'DISPATCHED'` \| `'FAILED'` \| `'CANCELLED'` |
| `attempt` | `integer` | NOT NULL | `0` | 投递次数 |
| `available_at` | `timestamptz` | NOT NULL | `now()` | 下次可投递时间 |
| `dispatched_at` | `timestamptz` | NULL | NULL | 完成投递时间 |
| `last_error_code` | `varchar(64)` | NULL | NULL | 最近错误短码 |
| `trace_id` | `varchar(128)` | NOT NULL | — | 产生该事件的 trace_id |
| `created_at` | `timestamptz` | NOT NULL | `now()` | 创建时间 |
| `updated_at` | `timestamptz` | NOT NULL | `now()` | 更新时间 |

- **主键 / 唯一**：`pk_outbox (tenant_id, id)`；`uq_outbox_event_key UNIQUE (tenant_id, event_key)`（核心不变量：每轮至多 1 条 `WORKFLOW_RESUME`）
- **外键**：`fk_outbox_run (tenant_id, run_id) -> workflow_runs(tenant_id, id) ON DELETE CASCADE`；`fk_outbox_round (tenant_id, round_id) -> review_rounds(tenant_id, id) ON DELETE CASCADE`
- **Check**：`ck_outbox_status (status IN ('PENDING','DISPATCHED','FAILED','CANCELLED'))`、`ck_outbox_kind (kind IN ('WORKFLOW_RESUME','CARD_DISPATCH_SIM'))`、`ck_outbox_attempt (attempt >= 0)`、`ck_outbox_payload (jsonb_typeof(payload) = 'object')`
- **部分索引**：`ix_outbox_pending (status, available_at) WHERE status = 'PENDING'`

### 4.6 `review_task_forms`（`DB-P3-06`，`Send` 角色隔离表单表）

| 列 | 类型 | 可空 | 默认 | 约束 / 说明 |
|---|---|---|---|---|
| `tenant_id` | `varchar(128)` | NOT NULL | — | PK 第 1 列 |
| `task_id` | `varchar(128)` | NOT NULL | — | PK 第 2 列（按 `task_id` 幂等合并，重跑零重复） |
| `round_id` | `varchar(128)` | NOT NULL | — | 所属轮次 ID |
| `required_role` | `varchar(32)` | NOT NULL | — | `'technical'` \| `'finance'` |
| `form_schema_version` | `varchar(32)` | NOT NULL | `'p3.form.v1'` | 表单 schema 版本 |
| `form_payload` | `jsonb` | NOT NULL | — | 严格按角色裁剪的表单 JSON 对象 |
| `prepared_by_run_id` | `varchar(128)` | NOT NULL | — | 生成/更新该表单的 `run_id` |
| `created_at` | `timestamptz` | NOT NULL | `now()` | 首次生成时间 |
| `updated_at` | `timestamptz` | NOT NULL | `now()` | 幂等刷新时间 |

- **主键 / 外键**：`pk_review_task_forms (tenant_id, task_id)`；`fk_review_task_forms_task (tenant_id, task_id) -> review_tasks(tenant_id, id) ON DELETE CASCADE`；`fk_review_task_forms_round (tenant_id, round_id) -> review_rounds(tenant_id, id) ON DELETE CASCADE`；`fk_review_task_forms_run (tenant_id, prepared_by_run_id) -> workflow_runs(tenant_id, id) ON DELETE CASCADE`
- **Check**：`ck_review_task_forms_role (required_role IN ('technical','finance'))`、`ck_review_task_forms_payload (jsonb_typeof(form_payload) = 'object')`

---

## 5. `Settings` 本地配置项扩展（`src/pilot/config.py`，由 `T16-BE` 落地）

> 全部 5 项均带确定安全默认值，`PILOT_` 前缀；`.env.example` 保持不改。

| 字段 | 默认值 | 校验 | 说明 |
|---|---|---|---|
| `job_lease_seconds` | `30` | `ge=1` | Worker 租约时长（秒） |
| `job_max_attempts` | `3` | `ge=1` | 默认最大尝试次数 |
| `job_retry_base_seconds` | `2` | `ge=0` | 指数退避基数秒数（集成测试可设 `0`） |
| `sse_poll_interval_ms` | `500` | `ge=50` | SSE `follow=true` 增量轮询间隔（毫秒） |
| `sse_max_stream_seconds` | `15` | `ge=1` | SSE 单连接最大停留秒数 |

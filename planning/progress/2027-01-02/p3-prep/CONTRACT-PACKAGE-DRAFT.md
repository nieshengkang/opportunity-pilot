# Wave 04 / P3 共享契约包草案（人工门禁 #3 审批版）

> **草案状态**：`DRAFT FOR HUMAN GATE #3`（待人工 CTO 门禁 #3 审批）。在人工 CTO 批准门禁 #3 并通过独立文档 PR 正式落盘前，本草案仅作评审输入，**不构成本仓库已生效契约，亦不构成 P3 功能已开发或已交付证据**；严禁在门禁 #4 授权前修改 `src/**`、`tests/**`、`migrations/**`、`pyproject.toml` 或 `uv.lock`。

- **基线提交**：`feat/w1-p0-p1` @ `ecdd109`（PR #8 合并提交 / P0–P2 `14/60` DONE）/ 规划提交 `b34ba47`
- **关联上游文档**：
  - [GATE1-DECISIONS.md](GATE1-DECISIONS.md)（2027-01-02 已批准 `P3-R1` ~ `P3-R4`）
  - [CONTRACT-AUDIT.md](CONTRACT-AUDIT.md) · [TASK-BREAKDOWN.md](TASK-BREAKDOWN.md) · [SUMMARY.md](SUMMARY.md)
  - 权威基线：`AGENTS.md`、`docs/00-ssot/01-SSOT-DRAFT.md`、`docs/01-prd/01-PRD-DRAFT.md`、`docs/01-prd/10-P2范围与规则人工裁决补充-v1.0.md`、`docs/01-prd/11-P2数据库时间判定人工裁决补充-v1.0.md`、`docs/01-design.md` §03–§07、`docs/03-database/02-P2-schema.md`、`docs/04-api/02-P2-sales-loop.md`、`docs/03-verification.md`、`docs/07-testing/01-样例矩阵.md`、`fixtures/park.json`、`planning/OPEN_DECISIONS.md`
- **合成规则声明（`OD-02` 保持 `OPEN`）**：本文中示例报价金额（如 `C01` 8% 折扣含税 `353,464.00`、`C02` 5% 折扣含税 `364,990.00`、`C06` 10% 折扣含税 `345,780.00`、`360,000.00` 含税预算）、`13%` 税率、折扣审批阈值（`> 0.05`）、`48h` 轮次截止时限及 `30` 天报价有效期均为**演练合成规则**，非真实财务政策。

---

## 0. 已批准门禁 #1 约束（`P3-R1` ~ `P3-R4`）与通用约定

### 0.1 门禁 #1 强制约束落点

| 规则 | 门禁 #1 已批裁决（不得反推修改） | 本契约包落点 |
|---|---|---|
| `P3-R1`（`CCR-P3-01`） | P3 聚焦 **E08 审批等待、中断持久化、去重回调与可靠恢复主链**；E01–E07 与 E09 保持 P2 既有同步 `200/201` 不变；`POST /v1/quotes/{quote_id}/reviews` 保持 `201`，同事务建 `round/tasks/workflow_runs/jobs` 并增量返回 `run_id`、`thread_id`、`run_status` | 模块 1（0004 Schema）、模块 5（E08 送审向后兼容）、模块 7（零回归边界） |
| `P3-R2`（`CCR-P3-02`） | 允许 `sales owner` 主动撤回 `IN_REVIEW` 报价，退回 `DRAFT`，再提时 `round_no + 1` 并分配新 `thread_id`/`run_id`（旧恢复事件失效）；`EXPIRED` 保持 P2 R4 终态不可逆，必须经 E07 创建新修订版（`rev + 1`） | 模块 2（状态迁移表）、模块 5（`POST /v1/quotes/{quote_id}/reviews/cancel`） |
| `P3-R3`（`CCR-P3-03`） | P2 请求内同步懒过期与 P3 Worker 周期对账并存，共用锁序与锁后 PostgreSQL `clock_timestamp()`（`CCR-T12`），`outbox` 唯一键 `resume:{tenant_id}:{round_id}` 保证单一终态与至多一次恢复 | 模块 1（`outbox` 唯一约束）、模块 5（锁序、协同与故障演练矩阵） |
| `P3-R4`（`CCR-P3-04`） | `T20-FE` 仅新增只读 `W15 GET /web/runs/{run_id}` 并在 `W04` 挂载入口（`D04/D05` 继续延后）；死信回放仅开放本机 `pilot worker replay-dlq` CLI | 模块 3（Worker CLI 与 DLQ）、模块 6（SSE 与 `W15` 契约） |

### 0.2 请人工 CTO 在门禁 #3 重点审阅的 6 项契约核心结论

1. **`langgraph` 唯一引入窗口与检查点 Schema 隔离（`CCR-P3-05`/`06`）**：仅由 `T16-BE` 一次性修改 `pyproject.toml`/`uv.lock`；迁移 `0004` 新建 6 张业务运行/队列表（复合外键 `ON DELETE CASCADE` 以确保 P2 测试 `finally` 清理零回归）及独立 Schema `langgraph_ckpt`（`search_path=langgraph_ckpt`），彻底避免 LangGraph 检查点表破坏 `uv run --frozen alembic check`。
2. **双运行 ID 与严格脱敏 `SalesReviewState`（`CCR-P3-07`）**：`thread_id` 绑定一次审批轮次的 LangGraph 检查点，`run_id` 暴露运行态对外视图；图状态仅存 ID、版本、摘要与脱敏结论，不存客户原话、价格、理由原文、路径或凭据。
3. **分布式租约与防脑裂护栏（`CCR-P3-08`）**：`jobs` 领取使用 `FOR UPDATE SKIP LOCKED` 与单调递增 `claim_epoch`；续租与结单写回强制带 `WHERE status='CLAIMED' AND claim_epoch=:epoch`，丢失租约立即中止写操作，超限转 `DEAD_LETTER` 并提供命令行 `replay-dlq`。
4. **会话级 `pg_try_advisory_lock` + `Send` 多角色硬隔离表单（`CCR-P3-09`）**：仅在调用 `graph.invoke/Command(resume=...)` 短脉冲期间持会话级 advisory lock 并核验 `live_interrupt_id`，等待人工期间零持锁；`Send` 并行写入 `review_task_forms`，严格延续 P2 §4.3 技术/财务字段隔离。
5. **统一入站去重 `inbox` + 唯一恢复 `outbox` 支撑 `C05`/`C06`（`CCR-P3-10`）**：本地 `/v1/review-tasks/{id}/decisions` 保持 P2 409 错误口径零破坏，并写入 `inbox`/`outbox`；新增渠道回调模拟端点 `POST /v1/reviews/callbacks` 对同一 `event_key` 10 次重放幂等计入 `duplicate_count` 且仅生效 1 次（`C05`），对旧版/已关轮次迟到回调安全落盘 `inbox(status='IGNORED')` 且绝不污染新版报价（`C06`）。
6. **运行查询、SSE `Last-Event-ID` 断点续传与最小 `W15` 时间线页（`CCR-P3-11`）**：支持 `Last-Event-ID`（与 `?after_seq=`）精确增量补发，终态自动闭合或 `?follow=false` 供确定性测试；`W15` 复用 `base.html` 与原生 `EventSource`，首屏无 JS 亦可完整查看已持久化事件。

### 0.3 全局约定（沿用 P2 `02-P2-sales-loop.md` §0.2 与 `CCR-T12`）

- **时间判定与格式**：所有过期、租约、退避可领取时间及窗口校验一律以**持锁后采样 `SELECT clock_timestamp()`** 为准（禁止使用应用主机时间或 `now()` 作为超时门槛）；API 输出一律 ISO-8601 UTC 且以 `Z` 结尾（`iso_z(...)`）。
- **权限与可见性边界**：沿用 P1/P2 口径，401（Token 缺失/失效）、403（已认证但停用/角色不符/自审）、404（跨租户或无权读取该资源，隐藏存在性）、409（状态/幂等/过期冲突）、412（`If-Match` / `revision` / `content_hash` / `round_no` 版本前提失配）、422（格式或字段错误）。
- **错误包络与脱敏**：所有 HTTP 错误继续返回固定格式 `{"code","message","trace_id","retryable","field_errors"}` 并附 `X-Trace-ID`；绝不回显原始输入、理由文本、SQL、路径或凭据。

---

## 模块 1 · `CCR-P3-05` & `CCR-P3-06`：依赖窗口、独立检查点 Schema 与迁移 `0004`

> 落地文件预告：`pyproject.toml`、`uv.lock`（仅 `T16-BE`）；`src/pilot/adapters/tables.py` 与 `migrations/versions/0004_p3_workflow_reliability.py`（`revision = "0004_p3_workflow_reliability"`, `down_revision = "0003_p2_sales_loop"`，仅 `T15-BE`）。既有 `0001`–`0003` 迁移严禁修改。

### 1.1 `CCR-P3-05` 依赖与锁文件唯一引入窗口

| 窗口归属 | 允许新增依赖 | 约束与验收要求 |
|---|---|---|
| **`T16-BE`（唯一授权）** | `langgraph>=1.0,<2`、`langgraph-checkpoint-postgres>=2.0,<4` | 1. 仅在 `T16-BE` 一次执行 `uv add` / `uv lock`，同步验证 Windows 本机与 CI Linux 可解析；<br>2. `T15`、`T17`、`T18`、`T19`、`T20` 及所有 FE/QA 切片**禁止**修改 `pyproject.toml` 与 `uv.lock`；<br>3. `src/pilot/domain/**` 保持纯 Python（AST 校验禁止引入 `langgraph`、`sqlalchemy`、`psycopg`、`pydantic` 等外部包） |

### 1.2 `DB-P3-07` LangGraph Checkpointer 独立 Schema 隔离

- **问题预防**：`langgraph-checkpoint-postgres` 初始化会在连接默认 Schema 自动创建 `checkpoints`、`checkpoint_blobs`、`checkpoint_writes`、`checkpoint_migrations` 4 张内部表；若落在 `public`，会导致 CI 必检门禁 `uv run --frozen alembic check` 报出未纳管表差异失败。
- **契约方案**：
  1. 迁移 `0004_p3_workflow_reliability` 的 `upgrade()` 执行：
     - `CREATE SCHEMA IF NOT EXISTS langgraph_ckpt;`
  2. `downgrade()` 在删除 `public` 侧 6 张新表后执行：
     - `DROP SCHEMA IF EXISTS langgraph_ckpt CASCADE;`
  3. Checkpointer 适配器（`T17-BE`）构建独立 `psycopg` 连接/连接池，显式传入 `options="-c search_path=langgraph_ckpt"`（只在此 Schema 下建表和读写），初始化时调用幂等 `saver.setup()`；业务查询与 `alembic check` 均只作用域 `public`（业务 `metadata` 不包含检查点内部表，也不允许业务代码直接写 `langgraph_ckpt.*`）。
  4. 补充：应用仅读取检查点当前 `checkpoint_id` 与 `interrupts`（存引用至 `workflow_runs.checkpoint_ref` 与 `live_interrupt_id`），工作流事实账（决策、状态、审计、任务、表单）全部以 `public` 业务表为唯一权威。

### 1.3 外键级联与 P2 回归零冲突原则

- **现状约束**：既有 P2 集成测试（如 `tests/integration/test_p2_reviews.py:638-661`）在 `finally` 中按固定表清单物理 `DELETE FROM review_decisions, review_tasks, review_rounds, quotes, ... tenants`，且 P3 任务严禁修改 P2 测试文件。
- **契约决策**：业务生产代码从不物理删除业务表记录（撤回/过期/替代均为不可变或状态迁移）；为保证既有 P2 测试执行送审后仍能原样清理测试库，P3 新增的 6 张运行时/队列表对父表（`tenants`、`quotes`、`review_rounds`、`review_tasks`、`workflow_runs`）的所有外键**统一定义为 `ON DELETE CASCADE`**。

### 1.4 迁移 `0004` 新增 6 张业务与运行支撑表（均位于 `public` Schema）

> 通用列约定：所有业务主键均含 `tenant_id varchar(128) NOT NULL`；时间列统一为 `timestamptz`（UTC）；非空 `jsonb` 对象列均带 `CHECK (jsonb_typeof(...) = 'object')`。

#### (1) `workflow_runs`（`DB-P3-01`，工作流运行实例表）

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
| `live_interrupt_id` | `varchar(128)` | NULL | NULL | 当前活动等待点 `interrupt_id`；`WAITING` 时非空，恢复/取消后可保留作审计或置空（见约定） |
| `last_seq` | `integer` | NOT NULL | `0` | 已写入 `run_events` 的最大序号；`CHECK (last_seq >= 0)` |
| `error_code` | `varchar(64)` | NULL | NULL | 最近一次错误码（脱敏短枚举） |
| `started_at` | `timestamptz` | NULL | NULL | 首次进入 `RUNNING` 时间 |
| `waiting_since` | `timestamptz` | NULL | NULL | 进入 `WAITING` 时间 |
| `resolved_at` | `timestamptz` | NULL | NULL | 进入终态（`SUCCEEDED/FAILED/CANCELLED`）时间 |
| `created_at` | `timestamptz` | NOT NULL | `now()` | 创建时间 |
| `updated_at` | `timestamptz` | NOT NULL | `now()` | 更新时间 |
| `row_version` | `integer` | NOT NULL | `1` | 乐观并发版本号；`CHECK (row_version >= 1)` |

约束与索引：
- `pk_workflow_runs`: `PRIMARY KEY (tenant_id, id)`
- `uq_workflow_runs_thread`: `UNIQUE (tenant_id, thread_id)`
- `uq_workflow_runs_active_round`: 部分唯一索引 `(tenant_id, round_id) WHERE status IN ('QUEUED','RUNNING','WAITING','RETRYABLE')`（同一轮次至多一个活动运行）
- `fk_workflow_runs_quote`: `FOREIGN KEY (tenant_id, quote_id, quote_rev) REFERENCES quotes(tenant_id, id, rev) ON DELETE CASCADE`
- `fk_workflow_runs_round`: `FOREIGN KEY (tenant_id, round_id) REFERENCES review_rounds(tenant_id, id) ON DELETE CASCADE`
- `ck_workflow_runs_status`: `status IN ('QUEUED','RUNNING','WAITING','SUCCEEDED','RETRYABLE','FAILED','CANCELLED')`
- `ck_workflow_runs_outcome`: `outcome IS NULL OR outcome IN ('APPROVED','REJECTED','EXPIRED','CANCELLED')`
- `ck_workflow_runs_resolved`: `(status IN ('SUCCEEDED','FAILED','CANCELLED') AND resolved_at IS NOT NULL) OR (status NOT IN ('SUCCEEDED','FAILED','CANCELLED') AND resolved_at IS NULL)`
- `ix_workflow_runs_round`: `(tenant_id, round_id, created_at)`
- `ix_workflow_runs_status`: `(tenant_id, status, updated_at)`

> 约定：`live_interrupt_id` 进入 `WAITING` 时写入检查点返回的中断 ID；恢复消费完成后更新 `status='SUCCEEDED'` 并保留或清空策略固定为：**进入 `WAITING` 写 `live_interrupt_id`，一旦离开发生消费（`run.resumed` / `CANCELLED`）保留该值作只读留痕，而判断可否恢复的权威依据为 `status == 'WAITING'`（或由对账检测的 `RETRYABLE` 补投）与检查点当前 pending interrupt 一致**。

#### (2) `run_events`（`DB-P3-02`，有序过程事件流表）

| 列 | 类型 | 可空 | 默认 | 约束 / 说明 |
|---|---|---|---|---|
| `id` | `bigint` | NOT NULL | `GENERATED ALWAYS AS IDENTITY` | PK |
| `tenant_id` | `varchar(128)` | NOT NULL | — | 租户 ID |
| `run_id` | `varchar(128)` | NOT NULL | — | 运行 ID |
| `seq` | `integer` | NOT NULL | — | 运行内单调序号（从 `1` 起步，每次写事件同步递增 `workflow_runs.last_seq`） |
| `event_type` | `varchar(64)` | NOT NULL | — | 白名单事件名（见 §6.3） |
| `node_name` | `varchar(64)` | NULL | NULL | 节点或子系统阶段名 |
| `payload` | `jsonb` | NOT NULL | `'{}'::jsonb` | 严格白名单脱敏 JSON 对象 |
| `trace_id` | `varchar(128)` | NOT NULL | — | 链路追踪 ID |
| `created_at` | `timestamptz` | NOT NULL | `now()` | 落盘时间 |

约束与索引：
- `pk_run_events`: `PRIMARY KEY (id)`
- `uq_run_events_run_seq`: `UNIQUE (tenant_id, run_id, seq)`
- `fk_run_events_run`: `FOREIGN KEY (tenant_id, run_id) REFERENCES workflow_runs(tenant_id, id) ON DELETE CASCADE`
- `ck_run_events_seq`: `seq >= 1`
- `ck_run_events_payload`: `jsonb_typeof(payload) = 'object'`
- `ix_run_events_stream`: `(tenant_id, run_id, seq)`

#### (3) `jobs`（`DB-P3-03`，租约任务队列表）

| 列 | 类型 | 可空 | 默认 | 约束 / 说明 |
|---|---|---|---|---|
| `tenant_id` | `varchar(128)` | NOT NULL | — | PK 第 1 列 |
| `id` | `varchar(128)` | NOT NULL | — | PK 第 2 列；格式 `"JOB-" + uuid4().hex` |
| `kind` | `varchar(64)` | NOT NULL | — | `'WORKFLOW_START'` \| `'WORKFLOW_RESUME'` \| `'OUTBOX_DISPATCH'` |
| `run_id` | `varchar(128)` | NULL | NULL | 关联运行 ID |
| `round_id` | `varchar(128)` | NULL | NULL | 关联轮次 ID |
| `dedupe_key` | `varchar(256)` | NOT NULL | — | 活动任务防重复键（如 `start:{run_id}`、`resume:{round_id}`） |
| `payload_ref` | `jsonb` | NOT NULL | `'{}'::jsonb` | 仅存引用 ID/版本号 |
| `status` | `varchar(32)` | NOT NULL | `'QUEUED'` | `QUEUED \| CLAIMED \| SUCCEEDED \| RETRYABLE \| DEAD_LETTER \| CANCELLED` |
| `attempt` | `integer` | NOT NULL | `0` | 已领取尝试次数 |
| `max_attempts` | `integer` | NOT NULL | `3` | 最大允许尝试次数（`>= 1`） |
| `claim_epoch` | `bigint` | NOT NULL | `0` | 每次被任意 Worker 领取时原子 `+1`，防脑裂栅栏令牌 |
| `claimed_by` | `varchar(128)` | NULL | NULL | 持有租约的 `worker_id` |
| `lease_until` | `timestamptz` | NULL | NULL | 租约截止时间（基于 `clock_timestamp()`） |
| `available_at` | `timestamptz` | NOT NULL | `now()` | 下次可领取时间 |
| `last_error_code` | `varchar(64)` | NULL | NULL | 最近一次失败短码 |
| `created_at` | `timestamptz` | NOT NULL | `now()` | 创建时间 |
| `updated_at` | `timestamptz` | NOT NULL | `now()` | 更新时间 |

约束与索引：
- `pk_jobs`: `PRIMARY KEY (tenant_id, id)`
- `uq_jobs_active_dedupe`: 部分唯一索引 `(tenant_id, dedupe_key) WHERE status IN ('QUEUED','CLAIMED','RETRYABLE')`
- `ix_jobs_claimable`: 部分索引 `(status, available_at) WHERE status IN ('QUEUED','RETRYABLE')`
- `ix_jobs_expired_lease`: 部分索引 `(lease_until) WHERE status = 'CLAIMED'`
- `fk_jobs_tenant`: `FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE`
- `fk_jobs_run`: `FOREIGN KEY (tenant_id, run_id) REFERENCES workflow_runs(tenant_id, id) ON DELETE CASCADE`
- `fk_jobs_round`: `FOREIGN KEY (tenant_id, round_id) REFERENCES review_rounds(tenant_id, id) ON DELETE CASCADE`
- `ck_jobs_status`: `status IN ('QUEUED','CLAIMED','SUCCEEDED','RETRYABLE','DEAD_LETTER','CANCELLED')`
- `ck_jobs_kind`: `kind IN ('WORKFLOW_START','WORKFLOW_RESUME','OUTBOX_DISPATCH')`
- `ck_jobs_counters`: `attempt >= 0 AND max_attempts >= 1 AND claim_epoch >= 0`
- `ck_jobs_claim_fields`: `(status = 'CLAIMED' AND claimed_by IS NOT NULL AND lease_until IS NOT NULL) OR (status <> 'CLAIMED')`
- `ck_jobs_payload_ref`: `jsonb_typeof(payload_ref) = 'object'`

#### (4) `inbox`（`DB-P3-04`，入站事件幂等去重表）

| 列 | 类型 | 可空 | 默认 | 约束 / 说明 |
|---|---|---|---|---|
| `tenant_id` | `varchar(128)` | NOT NULL | — | PK 第 1 列 |
| `event_key` | `varchar(128)` | NOT NULL | — | PK 第 2 列（如回调 `evt-01` 或 `api:{task_id}:{idempotency_key}`） |
| `source` | `varchar(32)` | NOT NULL | — | `'API'` \| `'WEB'` \| `'CALLBACK_SIM'` \| `'RECONCILER'` |
| `kind` | `varchar(64)` | NOT NULL | `'REVIEW_DECISION'` | 入站事件种类 |
| `target_type` | `varchar(32)` | NOT NULL | `'REVIEW_TASK'` | 目标对象类型 |
| `target_id` | `varchar(128)` | NOT NULL | — | 目标 `task_id` |
| `actor_id` | `varchar(128)` | NOT NULL | — | 发起人 `user_id` |
| `payload_hash` | `char(64)` | NOT NULL | — | 规范化请求体 SHA-256 hex |
| `status` | `varchar(32)` | NOT NULL | — | `'PROCESSED'` \| `'IGNORED'` |
| `ignore_reason` | `varchar(64)` | NULL | NULL | `IGNORED` 时原因短码（如 `version_superseded`、`round_closed`） |
| `duplicate_count` | `integer` | NOT NULL | `0` | 命中同键同参重复投递次数累加 |
| `cached_status` | `integer` | NULL | NULL | 首次处理返回的 HTTP 状态码（`200`） |
| `cached_response` | `jsonb` | NULL | NULL | 首次处理的可安全重放响应体（不含 reason 明文外额外敏感信息，与 API 响应一致） |
| `trace_id` | `varchar(128)` | NOT NULL | — | 首次处理 trace_id |
| `received_at` | `timestamptz` | NOT NULL | `now()` | 首次接收时间 |
| `processed_at` | `timestamptz` | NOT NULL | `now()` | 首次处理时间 |

约束与索引：
- `pk_inbox`: `PRIMARY KEY (tenant_id, event_key)`
- `fk_inbox_tenant`: `FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE`
- `ck_inbox_source`: `source IN ('API','WEB','CALLBACK_SIM','RECONCILER')`
- `ck_inbox_status`: `status IN ('PROCESSED','IGNORED')`
- `ck_inbox_dup`: `duplicate_count >= 0`
- `ck_inbox_hash`: `payload_hash ~ '^[0-9a-f]{64}$'`
- `ix_inbox_target`: `(tenant_id, target_id, received_at)`

#### (5) `outbox`（`DB-P3-05`，事务发件箱与唯一恢复事件表）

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

约束与索引：
- `pk_outbox`: `PRIMARY KEY (tenant_id, id)`
- `uq_outbox_event_key`: `UNIQUE (tenant_id, event_key)`（核心不变量：每轮至多 1 条 `WORKFLOW_RESUME`）
- `ix_outbox_pending`: 部分索引 `(status, available_at) WHERE status = 'PENDING'`
- `fk_outbox_run`: `FOREIGN KEY (tenant_id, run_id) REFERENCES workflow_runs(tenant_id, id) ON DELETE CASCADE`
- `fk_outbox_round`: `FOREIGN KEY (tenant_id, round_id) REFERENCES review_rounds(tenant_id, id) ON DELETE CASCADE`
- `ck_outbox_status`: `status IN ('PENDING','DISPATCHED','FAILED','CANCELLED')`
- `ck_outbox_kind`: `kind IN ('WORKFLOW_RESUME','CARD_DISPATCH_SIM')`
- `ck_outbox_payload`: `jsonb_typeof(payload) = 'object'`

#### (6) `review_task_forms`（`DB-P3-06`，`Send` 角色隔离表单表）

| 列 | 类型 | 可空 | 默认 | 约束 / 说明 |
|---|---|---|---|---|
| `tenant_id` | `varchar(128)` | NOT NULL | — | PK 第 1 列 |
| `task_id` | `varchar(128)` | NOT NULL | — | PK 第 2 列（按 `task_id` 幂等合并，重跑零重复） |
| `round_id` | `varchar(128)` | NOT NULL | — | 所属轮次 ID |
| `required_role` | `varchar(32)` | NOT NULL | — | `'technical'` \| `'finance'` |
| `form_schema_version` | `varchar(32)` | NOT NULL | `'p3.form.v1'` | 表单 schema 版本 |
| `form_payload` | `jsonb` | NOT NULL | — | 严格按角色裁剪的表单 JSON 对象（规范见 §4.3） |
| `prepared_by_run_id` | `varchar(128)` | NOT NULL | — | 生成/更新该表单的 `run_id` |
| `created_at` | `timestamptz` | NOT NULL | `now()` | 首次生成时间 |
| `updated_at` | `timestamptz` | NOT NULL | `now()` | 幂等刷新时间 |

约束与索引：
- `pk_review_task_forms`: `PRIMARY KEY (tenant_id, task_id)`
- `fk_review_task_forms_task`: `FOREIGN KEY (tenant_id, task_id) REFERENCES review_tasks(tenant_id, id) ON DELETE CASCADE`
- `fk_review_task_forms_round`: `FOREIGN KEY (tenant_id, round_id) REFERENCES review_rounds(tenant_id, id) ON DELETE CASCADE`
- `fk_review_task_forms_run`: `FOREIGN KEY (tenant_id, prepared_by_run_id) REFERENCES workflow_runs(tenant_id, id) ON DELETE CASCADE`
- `ck_review_task_forms_role`: `required_role IN ('technical','finance')`
- `ck_review_task_forms_payload`: `jsonb_typeof(form_payload) = 'object'`

---

## 模块 2 · `CCR-P3-07`：双运行 ID、`SalesReviewState`、七项契约 `C1–C7` 与状态机

### 2.1 两类运行 ID 与执行实例语义

| 标识 | 作用域 | 生命周期 | 作用 |
|---|---|---|---|
| `thread_id` (`thr-<hex>`) | **一轮审批**（与 `review_rounds.id` 1:1） | 送审创建时分配；`WAITING` 暂停与恢复共用同一 `thread_id`；撤回后重审或 E07 修订重审必须生成新 `thread_id` | LangGraph `PostgresSaver` 检查点持久线程键；保证旧轮次中断不会错恢复到新轮次 |
| `run_id` (`RUN-<hex>`) | **一次业务运行聚合** | 与该轮次同步创建；供 `/v1/runs/{run_id}`、`/v1/runs/{run_id}/events`、`/web/runs/{run_id}` 追踪 | 对外展示的稳定时间线与诊断视图主键 |
| `attempt_no` + `jobs.claim_epoch` | **单次 Worker 执行切片** | 每次领取启动/恢复任务递增 | 区分崩溃重试、租约接管或死信重放，支持排障定位 |

### 2.2 `SalesReviewState` 结构（仅存引用与状态摘要）

在 `src/pilot/domain/workflow.py`（纯 Python `TypedDict` / `dataclass` 与不变量校验，无外部框架依赖）与 `src/pilot/workflows/sales_review.py` 中统一定义：

```python
# 严禁进入 SalesReviewState：客户原话 raw_request、价格/行项明细、审批理由 reason、文件路径、token/密钥
SalesReviewState = {
    "schema_version": "1",
    "tenant_id": str,
    "run_id": str,
    "thread_id": str,
    "graph_version": "p3.v1",
    "opportunity_id": str,
    "quote_id": str,
    "quote_rev": int,
    "round_id": str,
    "round_no": int,
    "content_hash": str,          # 64 位 SHA-256 hex
    "release_id": str | None,     # K1 等知识发布号引用（P2 quotes/proposals）
    "price_book_id": str,         # PL-01
    "required_roles": list[str],  # ["technical"] / ["finance"] / ["technical", "finance"]
    "task_ids": list[str],        # 确定性排序的本轮 review_tasks.id 列表
    "prepared_task_ids": list[str],  # 使用去重有序合并 reducer（重跑节点不重复追加）
    "resolved_round_id": str | None,
    "outcome": str | None,        # "APPROVED" | "REJECTED" | "EXPIRED" | "CANCELLED"
}
```

### 2.3 七项工作流契约 `C1–C7` 校验点与失败处理

| 契约 | 必要检查内容 | 检查位置 | 失败时处理 |
|---|---|---|---|
| **C1 身份与范围** | `tenant_id`、`actor_id`、`owner_id`、实时 `memberships.active=true` 与 `role` | ① API / Web 入口实时鉴权；② `pilot worker` 准备各角色表单与执行前重查受派人/提交人/owner 实时成员态 | API 越权返回 `403`/`404`；Worker 发现成员停用/角色冲突则拒绝推进并将 run 置 `FAILED(error_code='member_inactive_or_conflict')` 并记录审计 |
| **C2 输入与输出** | `schema_version`、严格字段模型（`extra="forbid"`）、`event_key`/`Idempotency-Key` 格式、表单载荷白名单 | API Pydantic 入口 + 节点边界 `validate_*` | API 返回 `422 invalid_request`；节点内部结构非法立即失败（不写入脏表单） |
| **C3 状态与并发** | `run_id`、`thread_id`、`graph_version == 'p3.v1'`、`quote.row_version`、`round_no`、`jobs.claim_epoch` | 状态迁移表校验 + `FOR UPDATE` 行锁 + `WHERE claim_epoch=:epoch` + `pg_try_advisory_lock` | 非法跳步返回 `409 state_conflict`；版本失配 `412`；旧部署 `graph_version` 不匹配或 `claim_epoch` 丢失立即中止并写 `FAILED/lease_lost` |
| **C4 证据与版本** | `content_hash`、`quote_rev`、`price_book` 窗口（`db_now`）、`valid_until`、`release_id`（关联 `proposals`/`matches`） | 送审、Worker 表单准备、决定/回调校验、恢复后终态复核 | `content_hash` 失配 `412`（回调记 `IGNORED`）；报价/价表过期先按 `CCR-T12` 处理过期再阻断；表单缺来源引用不通过校验 |
| **C5 外部操作** | `inbox(tenant_id, event_key)`、`outbox(tenant_id, event_key)`、`jobs.dedupe_key`、`attempt`、`lease_until` | 所有入站决定/回调、发卡模拟写 `outbox`、Worker 领取与恢复消费 | 唯一键防重；超时租约由 `claim_epoch+1` 接管；超 `max_attempts` 转 `DEAD_LETTER`；对账补偿缺口 |
| **C6 人工决议** | `round_id`、`task_id`、`assignee_id`、`deadline_at`、`live_interrupt_id`、自审禁止 | 统一入站处理器（轮次锁 + 验人验版本 + 懒过期）+ 恢复前核对 `live_interrupt_id` | 仅在所有必审通过/首拒/超时首次终结轮次时写唯一 `resume:{tenant}:{round}`；中断 ID 不匹配转 `FAILED(error_code='interrupt_mismatch')` |
| **C7 审计与评测** | `trace_id`、`action` 白名单、`details` 脱敏、`run_events(seq)` | 与所有写操作同数据库事务调用 `audit.record_audit` 与 `append_run_event` | 审计写入失败（或未知字段触发 fail-closed）**整事务回滚**并返回 `503`（或任务重试），绝不产生无审计的审批/取消/恢复 |

### 2.4 状态迁移表

#### (1) `workflow_runs.status` 状态迁移表

| 当前态 | 触发条件 | 前置校验 | 目标态 | 同事务联动 |
|---|---|---|---|---|
| （无） | E08 送审成功（`POST /quotes/{id}/reviews`） | 符合 P2 R5/定价/有效期校验 | `QUEUED` | 写 `workflow_runs`、`jobs(WORKFLOW_START)`、`run_events(seq=1, 'run.queued')` |
| `QUEUED` | Worker 领取 `WORKFLOW_START` | `round.status=='PENDING'`、`quote.status=='IN_REVIEW'`、`graph_version` 匹配 | `RUNNING` | `started_at=db_now`、写 `run_events('run.started')`、`audit('workflow.started')` |
| `RUNNING` | `Send` 表单全部生成并触及 `wait_for_review` `interrupt` | `PostgresSaver` 检查点已持久化且含 1 个 pending interrupt | `WAITING` | 记录 `checkpoint_ref`、`live_interrupt_id`、`waiting_since=db_now`；幂等写 `outbox(CARD_DISPATCH_SIM)`、`run_events('run.waiting')`、`audit('workflow.waiting')` |
| `RUNNING` | 遇到可重试依赖异常（DB 瞬断/锁竞争等）且 `attempt < max_attempts` | `claim_epoch` 有效 | `RETRYABLE` | `error_code` 记短码、写 `run_events('run.retry_scheduled')`；job 转 `RETRYABLE` 带指数退避 |
| `RETRYABLE` | Worker 再次领取执行，或对账修复 | `round.status=='PENDING'` 未取消未过期 | `RUNNING` | `attempt_no + 1`、执行图直至进入 `WAITING` 或终结 |
| `WAITING` | 轮次已进入终态（`APPROVED`/`REJECTED`/`EXPIRED`），Worker 执行 `WORKFLOW_RESUME` | 核验 `live_interrupt_id` 与检查点 pending interrupt 一致、`graph_version=='p3.v1'` | `RUNNING` → `SUCCEEDED` | 调用 `Command(resume=...)` 汇合，写 `outcome`（`APPROVED/REJECTED/EXPIRED`）、`resolved_at=db_now`、标记 `outbox` `DISPATCHED`、写 `run_events('run.resumed' + 'run.succeeded')`、`audit('workflow.resumed' + 'workflow.succeeded')` |
| `QUEUED` / `RUNNING` / `WAITING` / `RETRYABLE` | 销售主动撤回（`POST /reviews/cancel`）或 E07 修订替代 `IN_REVIEW` 报价 | 持 `quotes → review_rounds → review_tasks → workflow_runs` 锁 | `CANCELLED` | `outcome='CANCELLED'`、`resolved_at=db_now`；未完成 `jobs`/`outbox` 转 `CANCELLED`；写 `run_events('run.cancelled')`、`audit('workflow.cancelled')` |
| `QUEUED` / `RUNNING` / `RETRYABLE` / `WAITING` | 不可恢复错误、校验阻断（如 `interrupt_mismatch` / `graph_version_mismatch`）或任务转 `DEAD_LETTER` | 同事务写错误码 | `FAILED` | `resolved_at=db_now`、`error_code` 落盘、写 `run_events('run.failed')`、`audit('workflow.failed')` |
| `FAILED` | 本机 CLI 执行 `pilot worker replay-dlq` | 关联 dead-letter job 存在且轮次尚未被取消 | `RETRYABLE` | `resolved_at=NULL`、`error_code=NULL`、job 重回 `QUEUED` |

> 注：如果 `quote` / `round` 在处于 `WAITING` 时发生同步懒过期或后台对账过期，**懒过期/对账事务将 `round` 与 `quote` 置 `EXPIRED` 并写入 `outbox(WORKFLOW_RESUME)` + `jobs(WORKFLOW_RESUME)`**，保持 `workflow_runs.status = 'WAITING'`（等待 `WORKFLOW_RESUME` 任务恢复图收尾后，再由 `WAITING → RUNNING → SUCCEEDED(outcome='EXPIRED')`）。若送审后 Worker 尚未进入 `WAITING`（仍 `QUEUED`/`RETRYABLE`）即发生过期，对账将 `round/quote` 置 `EXPIRED`、直接将未跑起来的 `workflow_runs` 置 `SUCCEEDED(outcome='EXPIRED')` 并取消 `WORKFLOW_START` job，确保最终一致性。

#### (2) `jobs.status` 状态迁移表

- `QUEUED --(Worker claim)--> CLAIMED`（`attempt += 1`, `claim_epoch += 1`, `claimed_by`, `lease_until = db_now + lease_seconds`）
- `CLAIMED --(lease_until <= db_now, another Worker claim)--> CLAIMED`（`attempt += 1`, `claim_epoch += 1`，新 `claimed_by` 接管）
- `CLAIMED --(success & claim_epoch match)--> SUCCEEDED`
- `CLAIMED --(transient error & attempt < max_attempts & claim_epoch match)--> RETRYABLE`（`available_at = db_now + backoff`）
- `RETRYABLE --(available_at <= db_now, Worker claim)--> CLAIMED`（`attempt += 1`, `claim_epoch += 1`）
- `CLAIMED --(non-retryable error or attempt >= max_attempts)--> DEAD_LETTER`（联动 `workflow_runs -> FAILED`）
- `QUEUED | CLAIMED | RETRYABLE --(withdraw or supersede)--> CANCELLED`
- `DEAD_LETTER --(CLI replay-dlq)--> QUEUED`（`max_attempts = attempt + 1`, `available_at = db_now`）

#### (3) `quotes` / `review_rounds` 主动撤回与 E07 修订增量迁移（扩展 P2 §5.1–§5.2）

| 对象 | 当前态 | 触发动作 | 目标态 | 同事务联动（不改既有 P2 其他迁移） |
|---|---|---|---|---|
| `quotes` | `IN_REVIEW` | `POST /v1/quotes/{quote_id}/reviews/cancel`（`sales owner`） | `DRAFT`（同 `rev`，`row_version + 1`） | 当前 `PENDING` 轮次→`CANCELLED`、PENDING 任务→`CANCELLED`、活动 `workflow_runs`→`CANCELLED`、未完成 `jobs`/`outbox`→`CANCELLED`；写 `review.round_cancelled(cause="withdrawn")` + `workflow.cancelled(cause="withdrawn")` |
| `quotes` | `IN_REVIEW` | E07 `POST /v1/quotes/{quote_id}/revisions` | 源→`SUPERSEDED`，新版→`DRAFT`（`rev + 1`） | 在 P2 既有取消 round/tasks 基础上，**同步取消**关联活动 `workflow_runs`、`jobs`、`outbox`（`cause="superseded"`） |

---

## 模块 3 · `CCR-P3-08` & `CCR-P3-12`：`jobs` 租约、`claim_epoch` 防脑裂、退避死信与 `pilot worker` CLI

### 3.1 原子领取与 `claim_epoch` 栅栏校验

1. **领取 SQL 契约**（单条原子语句，PostgreSQL `READ COMMITTED` 下并发安全）：
   - 候选条件：`((status IN ('QUEUED','RETRYABLE') AND available_at <= clock_timestamp()) OR (status = 'CLAIMED' AND lease_until <= clock_timestamp())) AND attempt < max_attempts`
   - 排序：`ORDER BY available_at ASC, created_at ASC, id ASC FOR UPDATE SKIP LOCKED LIMIT 1`
   - 原子更新：`SET status = 'CLAIMED', attempt = attempt + 1, claim_epoch = claim_epoch + 1, claimed_by = :worker_id, lease_until = clock_timestamp() + make_interval(secs => :lease_seconds), updated_at = clock_timestamp() RETURNING *`
   - 注：若某次领取使 `attempt` 仍超出限制（边界情况）或执行期间失败后 `attempt >= max_attempts`，进入死信处理；正常当有 `CLAIMED` 租约到期且已达 `max_attempts` 时，由对账扫描直接转 `DEAD_LETTER` 并写 `job.dead_lettered` 与 `workflow.failed`。
2. **心跳续租与结单写保护（防脑裂）**：
   - 长节点或心跳续租：`UPDATE jobs SET lease_until = clock_timestamp() + make_interval(secs => :lease_seconds), updated_at = clock_timestamp() WHERE tenant_id = :t AND id = :job_id AND status = 'CLAIMED' AND claim_epoch = :expected_epoch`；若 `rowcount == 0`，**立即抛出 `LeaseLostError` 并回滚当前业务写**，停止后续任何修改。
   - 提交业务结果时（在同一事务末尾写回 `jobs.status = 'SUCCEEDED'`），再次附带 `WHERE tenant_id = :t AND id = :job_id AND status = 'CLAIMED' AND claim_epoch = :expected_epoch`；`rowcount != 1` 则强制回滚整笔事务，防止旧进程覆盖新 Worker 成果。

### 3.2 指数退避与 `DEAD_LETTER`

- 退避计算：`backoff_seconds = min(300, retry_base_seconds * (2 ** max(0, attempt - 1)))`（默认 `retry_base_seconds = 2`，`attempt=1 → 2s`，`attempt=2 → 4s`；测试可通过 `PILOT_JOB_RETRY_BASE_SECONDS=0` 实现零等待重试）。
- 当错误不可重试或 `attempt >= max_attempts`（默认 `PILOT_JOB_MAX_ATTEMPTS = 3`）：
  - `jobs.status = 'DEAD_LETTER'`, `last_error_code = code`, `lease_until = NULL`, `claimed_by = NULL`；
  - 若关联 `workflow_runs` 仍非终态，同步置为 `FAILED`（`error_code = code`, `resolved_at = db_now`），写 `run_events('run.failed')` 与 `audit('job.dead_lettered')`、`audit('workflow.failed')`。

### 3.3 `pilot worker` CLI 契约（扩展 `src/pilot/cli.py`）

| 命令 | 参数 | 行为与退出码 |
|---|---|---|
| `uv run --frozen pilot worker` | `--once`（可选）、`--reconcile`（可选）、`--poll-interval <float>`（默认 `1.0`）、`--worker-id <str>`（默认主机名+PID）、`--max-jobs <int>`（可选上限） | ① **常驻模式**（无 `--once`）：循环领取执行并在每轮休眠后（或按间隔）执行对账，响应 `SIGINT/SIGTERM` 优雅退出 `0`；<br>② **确定性单轮模式**（`--once`）：先执行一次对账（若传 `--reconcile` 或默认开启；对账参数可设 `--no-reconcile` 供单独测任务逻辑），再连续领取并排空当前所有 `available_at <= clock_timestamp()` 的可跑任务直至队列为空后退出 `0` |
| `uv run --frozen pilot worker replay-dlq` | `--tenant <tenant_id>`（必填）、`--job-id <job_id>`（必填）、`--actor <user_id>`（可选，默认取对应商机 `owner_id` 以便记账于合法租户成员） | 仅对 `status = 'DEAD_LETTER'` 生效：锁 `job`（及关联 `workflow_run`），将 `job.status -> 'QUEUED'`、`max_attempts = attempt + 1`、`available_at = clock_timestamp()`、`last_error_code = NULL`；若关联 `workflow_runs.status == 'FAILED'` 则置回 `'RETRYABLE'`（`resolved_at = NULL`, `error_code = NULL`）；写 `audit('job.replayed')`；提交后退出 `0`。<br>错误退出码：任务不存在返回 `2`；非 `DEAD_LETTER` 状态或关联轮次已终结/取消返回 `3` |

---

## 模块 4 · `CCR-P3-09`：LangGraph `PostgresSaver`、会话级 Advisory Lock 与 `Send` 多角色隔离表单

### 4.1 `sales_review` 图拓扑与节点职责

```text
START ──▶ load_round_context
              │  (条件边返回 [Send("prepare_role_form", task_ref) for task_ref in pending_tasks])
              ▼
       prepare_role_form (并发/多分支各跑 1 个 task_id)
              │  (按 task_id upsert review_task_forms + 去重追加 prepared_task_ids)
              ▼
       collect_forms_and_wait  ──▶ interrupt({"round_id": ..., "task_ids": ...})
              │  (恢复时从本节点开头重跑！绝不在 interrupt 前放非幂等副作用)
              ▼
       finalize_round_projection  ──▶ END
```

- **核心铁律（对齐 `docs/01-design.md:239`）**：
  1. `collect_forms_and_wait` 在 `interrupt(...)` 之前**严禁**执行发卡写入 `outbox` 或递增外部计数；`outbox(kind='CARD_DISPATCH_SIM', event_key=f"card:{tenant_id}:{task_id}")` 由 Worker 在 `graph.invoke` 返回 `__interrupt__` 后在业务库事务内幂等 `ON CONFLICT DO NOTHING` 写入。
  2. 恢复节点 `finalize_round_projection` 通过 `Command(resume={live_interrupt_id: {"round_id": round_id}})` 恢复后，必须重新从 PostgreSQL 读取 `review_rounds`（核验已达终态）与当前任务状态，只更新 `workflow_runs` 投影与 `run_events`，绝不反过来覆盖已落库的 `review_decisions` 或价格。

### 4.2 会话级 `pg_try_advisory_lock` 串行化协议

- **锁键算法**：`SELECT pg_try_advisory_lock(hashtextextended(:lock_key, 0))`，其中 `:lock_key = f"{tenant_id}:wf:{thread_id}"`。
- **专用会话生命周期**：
  1. Worker 使用**独立、短生命周期的 PostgreSQL 连接**持有会话级 advisory lock（绝不使用承载业务行锁的长连接，也绝不在 `WAITING` 期间持锁）。
  2. 尝试加锁失败（返回 `false`）时：表示同 `thread_id` 正在被另一 Worker 调用图节点，当前 Worker 回滚/不推进并把本次 job 延后 1 秒重新 `RETRYABLE`（且可选配置不扣减或单独记录锁退避），避免并发冲突踩踏检查点。
  3. 获锁成功后，在锁内依次执行：
     - 读取 `workflow_runs` 最新状态与 `graph_version`（非 `'p3.v1'` 立即报错 `graph_version_mismatch`）；
     - 若处于已终结/已取消态，跳过图调用并将当前冗余 job 标 `SUCCEEDED`；
     - 调用 `PostgresSaver.get_tuple({"configurable": {"thread_id": thread_id}})` 检查现有检查点；
     - 如果是恢复路径（`WORKFLOW_RESUME`），**强制校验**：检查点存在未处理中断且该中断 ID 等于 `workflow_runs.live_interrupt_id`，且 `review_rounds.status IN ('APPROVED','REJECTED','EXPIRED')`；若检查点已经越过该中断提前结束（例如崩溃在提交业务状态前），直接进入状态投影补齐而不重跑 `Command(resume=...)`；若检查点存在**不匹配的中断 ID**，置 `workflow_runs.status = 'FAILED'`, `error_code = 'interrupt_mismatch'` 并记录 `workflow.failed`；
     - 调用 `graph.invoke(...)`；
     - 完毕后无论成功或异常，在 `finally` 中对同一专用会话执行 `SELECT pg_advisory_unlock(hashtextextended(:lock_key, 0))` 并归还连接。

### 4.3 `Send` 多角色表单字段硬隔离规范（`review_task_forms.form_payload`）

沿用 P2 `02-P2-sales-loop.md` §4.3 与 `tests/integration/test_p2_reviews.py` 的隔离边界，由 `prepare_role_form` 对 `review_task_forms` 按 `(tenant_id, task_id)` 执行幂等 `INSERT ... ON CONFLICT (tenant_id, task_id) DO UPDATE`：

1. **`required_role == 'technical'`（技术表单白名单）**：
   - **允许字段**：`quote_id`, `quote_rev`, `round_id`, `round_no`, `content_hash`, `release_id`, `site_readers`, `readers_total`, `capacity_result`, `dependency_path`, `unknowns`, `bom_items`（仅 `[{"sku", "name", "qty", "unit"}]`）, `citations`。
   - **硬禁止字段**：`budget_incl_tax`, `discount_rate`, `tax_rate`, `unit_price_excl_tax`, `line_subtotal_excl_tax`, `net_total`, `tax_total`, `gross_total`, `net`, `tax`, `gross`, `over_budget_by`, `can_submit`, `financial`, `raw_request`。
2. **`required_role == 'finance'`（财务表单白名单）**：
   - **允许字段**：`quote_id`, `quote_rev`, `round_id`, `round_no`, `content_hash`, `price_book_id`, `currency`, `budget_incl_tax`, `discount_rate`, `tax_rate`, `subtotal_excl_tax`, `net_total`, `tax_total`, `gross_total`, `over_budget_by`, `lines`（含单价/折扣后净额/税额/含税小计）, `synthetic_rule_notice`（固定提示 `OD-02 待财务签认，演练合成规则`）。
   - **硬禁止字段**：`site_readers`, `readers_total`, `capacity_result`, `dependency_path`, `citations`, `unknowns`, `raw_request`。

---

## 模块 5 · `CCR-P3-10`：入站去重、主动撤回、轮次锁、唯一恢复与 `C05`/`C06` 验收口径

### 5.1 全局统一数据库加锁顺序（扩展 P2 §5.3，严防 AB-BA 死锁）

所有写事务（送审、撤回、E07 修订、本地决定、回调、同步懒过期、Worker 对账）涉及多表锁定时**必须严格遵守以下从上到下的单调锁序**：

```text
opportunities (按需 FOR UPDATE)
  ──▶ quotes (按 tenant_id, id, rev ORDER BY rev DESC FOR UPDATE)
        ──▶ review_rounds (按 tenant_id, id FOR UPDATE)
              ──▶ review_tasks (按 tenant_id, round_id ORDER BY id ASC FOR UPDATE)
                    ──▶ workflow_runs (按 tenant_id, id FOR UPDATE)
                          ──▶ inbox / review_decisions / outbox / jobs / run_events / audit_events
```

### 5.2 接口契约

#### (1) `POST /v1/quotes/{quote_id}/reviews`（E08 送审向后兼容扩展）

- 请求头、请求体、权鉴、P2 全部校验规则与 HTTP 状态码 `201` **保持不变**。
- 在同一数据库事务中，在创建 `review_rounds`（`PENDING`）与 `review_tasks`（`PENDING`）后追加：
  1. 插入 `workflow_runs`（`id = "RUN-..."`, `thread_id = "thr-..."`, `status = "QUEUED"`, `last_seq = 1`）；
  2. 插入 `run_events`（`seq = 1`, `event_type = "run.queued"`, `payload = {"quote_id", "quote_rev", "round_id", "round_no"}`）；
  3. 插入 `jobs`（`kind = "WORKFLOW_START"`, `dedupe_key = f"start:{run_id}"`, `run_id = run_id`, `round_id = round_id`, `payload_ref = {"round_id": round_id, "quote_id": quote_id, "quote_rev": quote_rev}`）。
- 响应 `201` JSON 在保留 P2 全部字段基础上**增量返回**：
  - `"run_id": "RUN-..."`
  - `"thread_id": "thr-..."`
  - `"run_status": "QUEUED"`

#### (2) `POST /v1/quotes/{quote_id}/reviews/cancel`（E08 销售主动撤回，`P3-R2`）

- **权限**：仅该商机 `sales owner`；该报价受派审批人（`technical`/`finance`）返回 `403 forbidden`；跨租户、非 `sales`、非 `owner` 返回 `404 not_found`。
- **请求头**：`Authorization: Bearer <jwt>`、`If-Match: "<quotes.row_version>"`（必填）、`Idempotency-Key`（必填，`operation="quote.cancel_review"`, `route="/v1/quotes/{quote_id}/reviews/cancel"`, `resource_id=quote_id`）。
- **请求体**（`extra="forbid"`）：
  ```json
  {
    "round_no": 1
  }
  ```
- **锁后执行序**：
  1. 实时鉴权与幂等保留（沿用 P2 `submit_review` 顺序）；
  2. 按 §5.1 顺序锁定最新 `quotes` 行；校验 `If-Match` 匹配（不符 `412 version_mismatch`）；
  3. 若当前 `quotes.status != 'IN_REVIEW'`：先查若为 `EXPIRED` 保持 `409 quote_expired`，`REJECTED`/`APPROVED`/`DELIVERED`/`DRAFT` 返回 `409 state_conflict`；
  4. 锁定当前 `PENDING` 的 `review_rounds`、关联 `review_tasks` 及活动 `workflow_runs`；
  5. **优先执行 `CCR-T12` 锁后 `clock_timestamp()` 懒过期检查**：若 `deadline_at <= db_now` 或 `quote.valid_until <= db_now`，回滚占位并在独立短事务提交 `EXPIRED`（同 P2 `commit_round_expiry`，并写出 `outbox(WORKFLOW_RESUME)`）后返回 `409 round_expired` 或 `409 quote_expired`（`P3-R2` 禁止将已过期报价撤回 `DRAFT`）；
  6. 校验 `round.round_no == body.round_no`（不符 `412 version_mismatch`）；
  7. 将 `round.status -> 'CANCELLED'`（`resolved_at = db_now`）、本轮所有 `PENDING` 任务 `status -> 'CANCELLED'`、报价 `quotes.status -> 'DRAFT'`（`row_version + 1`）、活动 `workflow_runs.status -> 'CANCELLED'`（`outcome='CANCELLED'`, `resolved_at=db_now`）、关联未决 `jobs` 与 `outbox` `status -> 'CANCELLED'`；
  8. 追加 `run_events(seq=last_seq+1, 'run.cancelled', {"cause": "withdrawn"})`；写审计 `review.round_cancelled(cause="withdrawn")` + `workflow.cancelled(cause="withdrawn")`。
- **成功响应 `200`**（带新 `ETag: "<quote_row_version>"`）：
  ```json
  {
    "quote_id": "...",
    "quote_rev": 1,
    "quote_status": "DRAFT",
    "quote_row_version": 3,
    "round_id": "RR-...",
    "round_no": 1,
    "round_status": "CANCELLED",
    "run_id": "RUN-...",
    "run_status": "CANCELLED",
    "cancelled_at": "2027-01-02T10:00:00Z"
  }
  ```

#### (3) `POST /v1/review-tasks/{task_id}/decisions`（既有本地决定端点向后兼容增强）

- 保持 P2 全部请求字段、HTTP 状态码（含 `200` 及各类 `403`/`404`/`409`/`412`/`422`）与响应体字段 100% 不变。
- 在 `_persist_decision` 同事务中增量接入 P3 入站/发件箱：
  1. 以 `event_key = f"api:{task_id}:{idempotency_key}"` 在 `inbox` 登记 `source='API'`, `status='PROCESSED'`（若并发冲突先查幂等缓存）；
  2. 记录该轮次关联的 `workflow_runs` 的 `run_events(seq, 'decision.recorded', {"task_id": task_id, "required_role": required_role, "verdict": verdict_value})`（仅当该轮次存在 P3 `workflow_runs` 时写入，兼容 P1/P2 无 run 测试行！）；
  3. 当且仅当本次决定使 `review_rounds` 从 `PENDING` 首次转为终态（`APPROVED` 或 `REJECTED`），且关联存在 `workflow_runs` 时：同事务插入 `outbox(event_key=f"resume:{tenant_id}:{round_id}", kind='WORKFLOW_RESUME', run_id=run_id, round_id=round_id, payload={"round_id": round_id, "outcome": round_status})` 与 `jobs(kind='WORKFLOW_RESUME', dedupe_key=f"resume:{tenant_id}:{round_id}", run_id=run_id, round_id=round_id)`。

#### (4) `POST /v1/reviews/callbacks`（渠道回调模拟端点 + `C05`/`C06` 验收语义）

- **定位**：模拟飞书等外部审批通道投递同一决定事件（`P7` 接飞书开放平台验签后，验签适配器只做身份解析与签名校验，随后直调同一应用层 `handle_review_callback(...)`）。
- **认证与鉴权**：`Authorization: Bearer <jwt>`（当前受派审批人）；跨租户、任务不存在或非该任务的受派人返回 `404 not_found`（C1）；成员停用、角色变更与 task 不符或触发自审返回 `403 forbidden` / `403 self_approval_forbidden`。
- **请求体**（`extra="forbid"`）：
  ```json
  {
    "event_key": "evt-01",
    "task_id": "RT-...",
    "quote_rev": 1,
    "round_no": 1,
    "content_hash": "421cf87c889c5dd2d2159612d843ee430fb12ee16d76779cbe2eb532a80ea441",
    "decision": "approve",
    "reason": null
  }
  ```
  - `event_key` 正则：`^[!-~]{1,128}$`（如 `"evt-01"`、`C05`）。
- **精确执行语义（覆盖 `C05` 10 次去重与 `C06` 迟到旧回调）**：
  1. 校验请求体格式（reject 时 `reason` 必填 `1..100` 非空白）；计算 `payload_hash = sha256(canonical_json(body))`；执行实时成员与 `task_id` 受派人归属校验。
  2. 在当前事务内按 `(tenant_id, event_key)` 原子探测/锁定 `inbox` 行：
     - **分支 A（`inbox` 已存在，`C05` 重复投递）**：
       - 若 `inbox.payload_hash != payload_hash` → 返回 `409 idempotency_conflict`；
       - 若一致 → `UPDATE inbox SET duplicate_count = duplicate_count + 1`，**不插入 `review_decisions`，不修改轮次/任务/报价，不写 `outbox` 新恢复事件，不写业务决策审计**；返回 `200`，JSON 为首次 `cached_response` 并置 `"applied": false, "duplicate": true, "duplicate_count": <new_count>`。
     - **分支 B（`inbox` 不存在）**：按 §5.1 锁序锁 `quotes (rev=target) → (latest quotes if newer) → review_rounds → review_tasks → workflow_runs`，执行锁后 `clock_timestamp()` 懒过期：
       - **B1（过期拦截）**：若本轮/报价已过期，先按 `commit_round_expiry` 持久化 `EXPIRED`（并写唯一 `outbox(WORKFLOW_RESUME)`），随后在新短事务登记 `inbox(status='IGNORED', ignore_reason='round_expired'|'quote_expired')` 并返回 `200`（`"applied": false, "duplicate": false, "ignored": true, "ignore_reason": ...`）；
       - **B2（迟到旧版本 / 已关闭轮次 / 已撤销 / 已决定，`C06` 核心场景）**：若目标 `quote.status == 'SUPERSEDED'`（或不是当前最新 revision）、`round.status != 'PENDING'`、`round.round_no != body.round_no`、`round.content_hash != body.content_hash` 或 `task.status != 'PENDING'`：
         - **绝不修改最新修订版 V2 的任何状态与待办**；
         - 在 `inbox` 插入 `status='IGNORED'`, `ignore_reason` 取 `'version_superseded'` / `'round_closed'` / `'round_cancelled'` / `'content_hash_mismatch'` / `'already_decided'`；
         - 记录审计 `review.callback_ignored`（不含自由文本与旧版敏感情报）；
         - 返回 `200`：`{"applied": false, "duplicate": false, "ignored": true, "ignore_reason": "version_superseded", "event_key": "evt-...", "task_id": "RT-...", "quote_id": "...", "quote_rev": 1}`。
       - **B3（正常首次生效）**：复用 `_persist_decision` 写 `review_decisions(event_key=body.event_key)`、`task/round/quote` 状态、审计、`run_events` 与（若终结）唯一 `outbox(resume:{tenant}:{round})` + `jobs(WORKFLOW_RESUME)`；写 `inbox(status='PROCESSED', duplicate_count=0, cached_status=200, cached_response=...)`；返回 `200`（`"applied": true, "duplicate": false, "ignored": false, ...`）。

### 5.3 P3 故障演练对账矩阵（对齐 `docs/03-verification.md:44-50` 前 5 项）

`pilot worker --reconcile`（使用锁后 `clock_timestamp()` 与固定锁序）按以下 5 条规则进行幂等对账：

| 故障点（`03-verification.md`） | 可观测异常状态 | 对账动作 | 最终不变量断言 |
|---|---|---|---|
| **1. 检查点已写，待办/等待态尚未可见** | `PostgresSaver` 存在待处理 `interrupt`，但 `workflow_runs.status IN ('RUNNING','RETRYABLE')` 或缺 `CARD_DISPATCH_SIM` | 在同一轮锁内回填 `workflow_runs.status='WAITING'`、`live_interrupt_id`、`checkpoint_ref`，`ON CONFLICT DO NOTHING` 补插 `outbox(CARD_DISPATCH_SIM)` 与 `run_events('run.waiting')` | 仅 1 个活动轮次、1 个等待点、不另开新 `run_id` |
| **2. 外部卡片已收/重复投递，本地不重复决定** | 同一 `event_key` 多次到达（或本地已决后再到回调） | `inbox(tenant_id, event_key)` + `uq_review_decisions_task` + `uq_review_decisions_round_role` 双重拦截 | 同一任务仅 1 条 `review_decisions`（`C05` 10 次回调 `unique_decision_count=1` / 双角色各一则 `2`） |
| **3. 决定已提交，恢复前进程退出** | `review_rounds.status IN ('APPROVED','REJECTED','EXPIRED')` 且 `workflow_runs.status IN ('WAITING','RETRYABLE')`，`outbox` 存在 `PENDING` 或尚未建 `WORKFLOW_RESUME` job | 补建或重排 `jobs(kind='WORKFLOW_RESUME', dedupe_key=f'resume:{tenant}:{round}')`，核验检查点仍处于同一 `live_interrupt_id` 后单次恢复推进 | `outbox` `UNIQUE (tenant_id, event_key)` 保证至多 1 条恢复事件，内容与终结轮次完全一致 |
| **4. 图已继续完成，业务运行投影未刷新** | 检查点已到达 `END`（无 pending interrupt）或已完成 `finalize_round_projection`，但 `workflow_runs.status` 仍为 `WAITING/RUNNING/RETRYABLE` | 直接依据检查点进度与 `review_rounds` 终态补齐 `workflow_runs.status='SUCCEEDED'`、`outcome`、`resolved_at` 与 `outbox.status='DISPATCHED'`，**绝不再次发起决定或回滚已批准轮次** | 审批表、运行表、正式交付状态完全一致 |
| **5. 审批与超时同时发生** | 到期 `PENDING` 轮次同时面对后台对账与决定请求 | 双方按统一锁序锁 `quotes → review_rounds → review_tasks → workflow_runs`，以锁后 `clock_timestamp()` 判定先到者胜出；超时先到→`EXPIRED` 并写唯一 `outbox(resume)`；决定先到且未超时→`APPROVED/REJECTED` | 只有一种终态；绝不出现已 `EXPIRED` 又通过或交付 |

---

## 模块 6 · `CCR-P3-11`：运行查询、SSE `Last-Event-ID` 事件流与 `W15` 时间线契约

### 6.1 `GET /v1/runs/{run_id}`

- **权限**：`sales owner`（该商机负责人）或该轮次关联任务的受派 `technical`/`finance`（且当前成员 `active=true` 且角色仍匹配）；跨租户及其他成员一律 `404 not_found`（C1）。
- **响应 `200`（严格脱敏：不含客户原话、不含任何价格/折扣/税率、不含审批理由原文）**：
  ```json
  {
    "run_id": "RUN-...",
    "thread_id": "thr-...",
    "graph_name": "sales_review",
    "graph_version": "p3.v1",
    "status": "WAITING",
    "outcome": null,
    "attempt_no": 1,
    "opportunity_id": "OP-...",
    "quote_id": "QT-...",
    "quote_rev": 1,
    "round_id": "RR-...",
    "round_no": 1,
    "round_status": "PENDING",
    "waiting_roles": ["technical", "finance"],
    "last_seq": 4,
    "error_code": null,
    "started_at": "2027-01-02T10:00:01Z",
    "waiting_since": "2027-01-02T10:00:02Z",
    "resolved_at": null,
    "created_at": "2027-01-02T10:00:00Z",
    "updated_at": "2027-01-02T10:00:02Z"
  }
  ```

### 6.2 `GET /v1/runs/{run_id}/events`（SSE 断点续传契约）

- **认证与权限**：同 `GET /v1/runs/{run_id}`（支持 Bearer JWT 或 `/web` cookie `pilot_access_token` 复用 `EventSource` 同源访问）；无权限返回 JSON `401/403/404`。
- **请求游标与参数**：
  - 请求头 `Last-Event-ID`（浏览器 `EventSource` 重连自动携带）：须为非负十进制整数；格式非法（如负数或非数字）返回 `422 invalid_request`（`field_errors: ["last-event-id"]`）。
  - 查询参数 `?after_seq=<int>`（当无 `Last-Event-ID` 请求头时作为兜底游标；两者同时存在时以 `Last-Event-ID` 优先）；默认 `0`。
  - 查询参数 `?follow=<bool>`（默认 `true`；设为 `false` 时仅一次性补发 `seq > cursor` 已持久化事件后立即结束流，避免集成测试阻塞在长连接上）。
- **响应头与 SSE 帧格式**：
  - `Content-Type: text/event-stream; charset=utf-8`、`Cache-Control: no-cache`、`X-Accel-Buffering: no`、`X-Trace-ID: <trace_id>`。
  - 首行：`retry: 2000\n\n`；随后每条 `run_events`（`WHERE tenant_id=:t AND run_id=:r AND seq > :cursor ORDER BY seq ASC`）输出：
    ```text
    id: 2
    event: run.started
    data: {"seq":2,"event_type":"run.started","node_name":"worker","payload":{"attempt_no":1},"trace_id":"...","created_at":"2027-01-02T10:00:01Z"}

    ```
  - **连接闭合策略（防长事务占池与测试挂起）**：
    - 每次短读后释放数据库连接，绝不跨流持有数据库事务/连接；
    - 若补发后发现 `workflow_runs.status IN ('SUCCEEDED','FAILED','CANCELLED')` 或 `follow=false`，立即优雅关闭响应流；
    - 若运行未终结且 `follow=true`，每 `PILOT_SSE_POLL_INTERVAL_MS`（默认 `500ms`）短查询新增 `seq > last_sent_seq` 事件并推送；单连接最长持续 `PILOT_SSE_MAX_STREAM_SECONDS`（默认 `15s`）后发送 `: keepalive\n\n` 并优雅结束，由前端原生 `EventSource` 带最新 `Last-Event-ID` 自动无损续传。

### 6.3 `run_events.event_type` 与 `payload` 白名单

| `event_type` | `node_name` | 允许 `payload` 键（白名单；严禁原文/理由/价格/路径/凭据） |
|---|---|---|
| `run.queued` | `api` | `quote_id: str`, `quote_rev: int`, `round_id: str`, `round_no: int` |
| `run.started` | `worker` | `attempt_no: int`, `graph_version: str` |
| `node.form_prepared` | `prepare_role_form` | `task_id: str`, `required_role: str`, `form_schema_version: str` |
| `run.waiting` | `collect_forms_and_wait` | `round_id: str`, `task_count: int`, `required_roles: str_list` |
| `decision.recorded` | `inbound` | `task_id: str`, `required_role: str`, `verdict: str`, `source: str` |
| `run.resumed` | `worker` | `round_id: str`, `outcome: str`, `attempt_no: int` |
| `run.succeeded` | `finalize_round_projection` | `round_id: str`, `outcome: str` |
| `run.retry_scheduled` | `worker` | `attempt: int`, `error_code: str`, `available_at: str` |
| `run.failed` | `worker` / `reconciler` | `error_code: str`, `attempt: int` |
| `run.cancelled` | `api` / `worker` | `cause: str`（`withdrawn` \| `superseded`） |

### 6.4 `W15 GET /web/runs/{run_id}` 与 `W04` 挂载契约（`T20-FE`，`P3-R4`）

- **路由**：`GET /web/runs/{run_id}`（cookie `pilot_access_token` 或 Bearer JWT 鉴权；权限校验复用 `read_run_detail(...)` 用例，越权 403/404 复用 `web/error.html`）。
- **模板**：新增 `src/pilot/web/templates/runs/detail.html`（继承 `base.html`，复用 `static/app.css` 与 `static/app.js`）。
- **Jinja2 Context 契约**：
  - `actor`: 当前登录成员；
  - `run`: 脱敏后的 `GET /v1/runs/{run_id}` 同结构字典；
  - `events`: 首屏从 `run_events` 直出的有序事件列表（使禁 JS/纯服务端渲染与 `TestClient` 均可直接验收时间线完整性）；
  - `links`: `{"opportunity": f"/web/opportunities/{run['opportunity_id']}", "sse_events": f"/v1/runs/{run_id}/events", "api_run": f"/v1/runs/{run_id}"}`。
- **前端渐进增强（`src/pilot/web/static/app.js`）**：
  - 当页面标记 `data-run-terminal="false"` 时，使用浏览器原生 `new EventSource(sseUrl)` 监听上述事件名并追加至时间线 DOM（`Last-Event-ID` 由浏览器内核原生重连机制自动携带），收到终态事件或断线重连完成后平滑更新顶部状态标签；不引入第三方前端构建链或框架。
- **`W04` 入口集成**：
  - 在 `GET /v1/quotes/{quote_id}` 的 `review_progress.current_round` 字典中增量提供 `run_id`（nullable）与 `run_status`（nullable）；
  - `src/pilot/web/templates/opportunities/detail.html` 当 `current_round.run_id` 存在时展示运行状态徽标与「查看工作流时间线」链接 `href="/web/runs/{{ current_round.run_id }}"`；若当前报价处于 `IN_REVIEW` 且为 `is_owner`，后续可在同一卡片支持撤回交互（或不越过 `P3-R4` 仅通过 API 验证，UI 是否加撤回按钮仅作为可选表单提交复用同一 POST 用例，严格不新增 D04/D05 页面）。

---

## 模块 7 · `CCR-P3-12`：幂等、错误码、审计目录、配置与门禁 #3 批准后落盘清单

### 7.1 `Idempotency-Key` 增量行

| 端点 | 是否必须 | `operation` | `route`（模板） | `resource_id` | 行为 |
|---|---|---|---|---|---|
| `POST /v1/quotes/{quote_id}/reviews/cancel` | 必须 | `quote.cancel_review` | `/v1/quotes/{quote_id}/reviews/cancel` | `quote_id` | 同键同参重放返回缓存 200；异参 `409 idempotency_conflict` |
| `POST /v1/reviews/callbacks` | 无需（用 body `event_key`） | — | — | — | 通过 `inbox(tenant_id, event_key)` 实现等价去重与重放计数 |

### 7.2 公共错误码增量扩展（`src/pilot/application/errors.py`）

- 既有错误码完全保持不变（`404 not_found`、`403 forbidden`、`403 self_approval_forbidden`、`409 state_conflict`、`409 idempotency_conflict`、`409 round_expired`、`409 quote_expired`、`409 price_expired`、`409 version_superseded`、`412 version_mismatch`、`412 content_hash_mismatch`、`422 invalid_request`）。
- 内部错误/任务失败短码（用于 `jobs.last_error_code` / `workflow_runs.error_code` / `run_events.payload.error_code`）：
  `graph_version_mismatch`、`interrupt_mismatch`、`lease_lost`、`member_inactive_or_conflict`、`checkpoint_missing`、`form_validation_failed`、`db_unavailable`。
- 明确说明：`GET /v1/runs/{run_id}/events` 中 `Last-Event-ID` 格式非法复用 `errors.invalid_request(("last-event-id",))`（`422`）。

### 7.3 `audit_events` 白名单扩展（`src/pilot/application/audit.py`）

严格遵循 P2 §7.3 禁止清单（永不写入客户原话、`reason` 明文、令牌、文件路径、`details` 序列化 `<= 4096B`）：

| `action` | 触发时机 | `resource_id` | `details` 允许字段与类型 |
|---|---|---|---|
| `workflow.started` | Worker 首次启动 `sales_review` 图 | `run_id` | `round_id: str`, `quote_id: str`, `quote_rev: int`, `attempt_no: int`, `graph_version: str` |
| `workflow.waiting` | 图在 `wait_for_review` 暂停并将 `workflow_runs` 置 `WAITING` | `run_id` | `round_id: str`, `quote_id: str`, `quote_rev: int`, `required_roles: str_list` |
| `workflow.resumed` | `WORKFLOW_RESUME` 通过 `interrupt_id` 核验并恢复图执行 | `run_id` | `round_id: str`, `outcome: str`, `attempt_no: int` |
| `workflow.succeeded` | 图恢复完成并汇合落账 | `run_id` | `round_id: str`, `outcome: str` |
| `workflow.cancelled` | 销售主动撤回或 E07 修订取消活动运行 | `run_id` | `round_id: str`, `quote_id: str`, `quote_rev: int`, `cause: str` |
| `workflow.failed` | 不可恢复阻断或死信导致运行 `FAILED` | `run_id` | `round_id: str`, `error_code: str`, `attempt: int` |
| `workflow.reconciled` | 对账循环实际修补了一处运行/发件箱/过期缺口 | `run_id` | `round_id: str`, `repair_kind: str` |
| `review.callback_ignored` | `POST /v1/reviews/callbacks` 拦截旧版本/已关轮次迟到回调并落 `inbox(IGNORED)` | `task_id` | `event_key: str`, `quote_rev: int`, `round_no: int`, `ignore_reason: str` |
| `job.dead_lettered` | 任务达 `max_attempts` 或不可重试进入 `DEAD_LETTER` | `job_id` | `kind: str`, `run_id: str`, `attempt: int`, `error_code: str` |
| `job.replayed` | `pilot worker replay-dlq` 人工回放死信任务 | `job_id` | `kind: str`, `run_id: str`, `previous_attempt: int` |

### 7.4 `Settings` 配置扩展（`src/pilot/config.py`，前缀 `PILOT_`）

| 字段 | 默认值 | 说明 |
|---|---|---|
| `job_lease_seconds` | `30` | Worker 租约时长（秒，`ge=1`） |
| `job_max_attempts` | `3` | 默认最大尝试次数（`ge=1`） |
| `job_retry_base_seconds` | `2` | 指数退避基数秒数（`ge=0`，测试可设 `0`） |
| `sse_poll_interval_ms` | `500` | SSE `follow=true` 增量轮询间隔毫秒（`ge=50`） |
| `sse_max_stream_seconds` | `15` | SSE 单连接最大停留秒数（`ge=1`） |

### 7.5 门禁 #3 批准后的正式落盘与任务拆解清单

一旦人工 CTO 批准 **门禁 #3**，将创建独立文档分支与 PR（例如 `chore/p3-contracts-and-cards`），仅更新文档与任务卡（不写业务代码），落盘以下文件：

1. `docs/01-prd/12-P3范围与规则人工裁决补充-v1.0.md`：写入已批准的 `P3-R1` ~ `P3-R4` 产品范围与业务规则补充。
2. `AGENTS.md`（§6 增量追加一行）：登记门禁 #1/#3 人工批准索引与文档链接。
3. `docs/03-database/03-P3-schema.md`：正式落盘模块 1 的迁移 `0004`、`langgraph_ckpt` Schema 隔离与 6 张表结构契约。
4. `docs/04-api/03-P3-workflow.md`：正式落盘模块 2–7 的状态机、`C1–C7`、`jobs`/`inbox`/`outbox`、`PostgresSaver` + advisory lock、`Send` 隔离表单、SSE/`W15` 与 CLI 契约。
5. `docs/02-architecture/01-TECH-BASELINE-DRAFT.md`：同步 P2 已引入 `Jinja2`/`src/pilot/web/` 现状与 P3 `LangGraph` + `langgraph_ckpt` 基线说明。
6. `planning/issues/P3.md` 与 `planning/issues/T15.md` ~ `planning/issues/T20.md`：将 `T15–T20` 单任务卡由草案正式落地（含切片文件路径白名单、`Forbidden Modules`、依赖关系与精确验收命令），随后提交人工 CTO **门禁 #4** 授权启动 `T15`。

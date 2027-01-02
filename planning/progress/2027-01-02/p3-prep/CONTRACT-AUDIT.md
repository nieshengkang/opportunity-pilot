# Wave 04 / P3 工作流与可靠恢复 · 契约与规则缺口核查报告（只读规划）

- **阶段**：`W4_NEXT_WAVE_PLANNING`（Wave 04 / P3 · 工作流与可靠恢复 · `T15–T20`，D19–D27 共 9 人日）
- **基线**：`feat/w1-p0-p1` @ `3f2225d`（已含 PR #8 `ecdd109` 合并代码与 P0–P2 `14/60` 核销台账）
- **红线声明**：本报告仅作只读契约审计与规划输出，未修改 `src/**`、`tests/**`、`migrations/**`、`pyproject.toml`、`uv.lock` 及受保护基线文档；在人工门禁 #1/#3/#4 逐级批准前，严禁编写任何 P3 业务代码。
- **合成规则声明**：文中引用之示例金额（如 `C06` 10% 折扣含税 `345,780.00` 元、`C01` 8% 折扣含税 `353,464.00` 元、`360,000.00` 元预算）、`13%` 税率、折扣阈值与 `48h` 审批时限均属演练合成规则（[OPEN_DECISIONS.md](../../../OPEN_DECISIONS.md) 中 `OD-02` 仍 `OPEN`）。

---

## 0. 结论摘要

| 维度 | 缺口/议题数 | 编号范围 | 核心要点 |
|---|---:|---|---|
| **数据库 Schema 缺口** | **7** | `DB-P3-01` ~ `DB-P3-07` | 缺 `workflow_runs`、`run_events`、`jobs`、`inbox`、`outbox`、`review_task_forms`（或 `review_tasks` 表单载荷扩展）及 LangGraph checkpointer 独立 Schema（`langgraph_ckpt`） |
| **API / 工作流 / CLI / SSE 缺口** | **8** | `API-P3-01` ~ `API-P3-08` | 七项契约 `C1–C7` 校验器、E08 启动兼容、撤回（Cancel）、本地/回调统一入站去重+轮次锁+唯一恢复、`GET /v1/runs/{id}`、SSE `Last-Event-ID`、`pilot worker` CLI、会话级 `pg_try_advisory_lock` |
| **需过人工门禁 #1（规则/范围裁决）** | **4** | `CCR-P3-01` ~ `CCR-P3-04` | P3 覆盖入口与 E08 启动语义；主动撤回 vs 超时重提；P2 同步懒过期（R4）与 P3 Worker 对账协同；`T20` 前端最小范围与死信回放边界 |
| **需过人工门禁 #3（P3 共享契约包）** | **8** | `CCR-P3-05` ~ `CCR-P3-12` | `langgraph` 锁文件唯一引入窗口；迁移 `0004` + `langgraph_ckpt`；七项契约与双 ID；租约 `claim_epoch` 与死信；`inbox` 去重与唯一恢复；运行与 SSE 契约；P3 审计目录；`pilot worker` CLI |

---

## 1. 现行 P2 基线现状核对（`feat/w1-p0-p1` @ `ecdd109`）

1. **数据库现状（[src/pilot/adapters/tables.py](../../../../src/pilot/adapters/tables.py)）**：已落地 P1/P2 共 **18 张表**（最新迁移 `0003_p2_sales_loop`），含 `quotes`、`quote_lines`、`review_rounds`、`review_tasks`、`review_decisions`、`delivery_packages`、`artifacts`、`idempotency_records`、`audit_events`。`review_decisions` 已预留 `event_key`（部分唯一索引 `uq_review_decisions_event_key`）与 `trace_id`，但库内尚无 `workflow_runs`、`run_events`、`jobs`、`inbox`、`outbox`，也无 LangGraph 检查点 Schema。
2. **应用用例现状（[src/pilot/application/reviews.py](../../../../src/pilot/application/reviews.py)、[expiry.py](../../../../src/pilot/application/expiry.py)、[delivery.py](../../../../src/pilot/application/delivery.py)）**：
   - `submit_review` 同步创建 `review_rounds`（`PENDING`）与 `review_tasks`（`PENDING`），统一持锁顺序为 `quotes (FOR UPDATE) → review_rounds (FOR UPDATE) → review_tasks (FOR UPDATE)`，以锁后数据库 `clock_timestamp()`（CCR-T12）执行同步懒过期；
   - 尚无后台 Worker、异步任务队列或 SSE 推送。
3. **依赖与 CLI 现状（[pyproject.toml](../../../../pyproject.toml)、[src/pilot/cli.py](../../../../src/pilot/cli.py)）**：
   - `pyproject.toml` 尚**未引入** `langgraph` 与 `langgraph-checkpoint-postgres`；
   - `pilot` CLI 目前仅支持 `pilot seed --fixture ... --stage p1|p2`，尚无 `pilot worker` 子命令。
4. **技术基线文档轻微滞后**：[docs/02-architecture/01-TECH-BASELINE-DRAFT.md](../../../../docs/02-architecture/01-TECH-BASELINE-DRAFT.md#L25) 仍保留 P2 开工前「当前仓库尚未引入 Jinja2，`src/pilot/web/` 尚不存在」过渡表述，建议在门禁 #3 契约落盘时一并同步修正。

---

## 2. 数据库 Schema 缺口（`DB-P3-01` ~ `DB-P3-07`，目标迁移 `0004_p3_workflow_reliability`）

依据：[docs/01-design.md](../../../../docs/01-design.md#L49,L114-L122,L218-L240) 与 [docs/03-verification.md](../../../../docs/03-verification.md#L42-L53)。所有业务表沿用 P1/P2 `(tenant_id, id)` 复合主键、复合外键与 UTC 时间戳规范。

| 编号 | 表 / 变更 | 核心列与约束 | 解决的不变量 / 故障场景 |
|---|---|---|---|
| **DB-P3-01** | `workflow_runs` | `tenant_id, id (run_id), thread_id, attempt_no int, graph_name, graph_version, subject_type ('QUOTE'), quote_id, quote_rev, round_id, checkpoint_ref, live_interrupt_id, status ('QUEUED'/'RUNNING'/'WAITING'/'SUCCEEDED'/'RETRYABLE'/'FAILED'/'CANCELLED'), error_code, row_version, started_at, resolved_at, created_at, updated_at`；`UNIQUE (tenant_id, thread_id)`；部分唯一 `UNIQUE (tenant_id, round_id) WHERE status IN ('QUEUED','RUNNING','WAITING','RETRYABLE')`；FK 指向 `quotes` 与 `review_rounds` | 两类运行 ID 分离：`thread_id` 绑定持久恢复会话，`run_id`（及 `attempt_no`）标识执行实例；旧部署 `graph_version` 校验；撤销后 `CANCELLED` 使旧恢复事件失效（`C3`/`C6`） |
| **DB-P3-02** | `run_events` | `id bigint IDENTITY, tenant_id, run_id, seq int, event_type, node_name, payload jsonb, trace_id, created_at`；`UNIQUE (tenant_id, run_id, seq)`；索引 `(tenant_id, run_id, id)`；`payload` 严格白名单脱敏（沿用 §7.3 禁入原话/理由/路径/凭据） | `GET /v1/runs/{run_id}/events` SSE 断线重连时按 `Last-Event-ID`（`seq`）精确补发（`T20`） |
| **DB-P3-03** | `jobs` | `tenant_id, id, kind, run_id, round_id, payload_ref jsonb, status ('QUEUED'/'CLAIMED'/'SUCCEEDED'/'RETRYABLE'/'DEAD_LETTER'/'CANCELLED'), attempt int, max_attempts int, claim_epoch bigint, claimed_by, lease_until timestamptz, available_at timestamptz, last_error_code, dedupe_key, created_at, updated_at`；部分索引 `ix_jobs_claimable (status, available_at)` 与 `ix_jobs_lease (lease_until) WHERE status='CLAIMED'`；部分唯一 `uq_jobs_active_dedupe (tenant_id, dedupe_key) WHERE status IN ('QUEUED','CLAIMED','RETRYABLE')` | 领取后进程退出、租约到期被其他 Worker 以递增 `claim_epoch` 重新领取；续租失败即停止，提交前校验 `claim_epoch` 防脑裂；超限转 `DEAD_LETTER` 并支持人工命令行回放（`T16`、`C5`） |
| **DB-P3-04** | `inbox` | `tenant_id, event_key`（PK）、`source ('WEB'/'API'/'TIMER'/'FEISHU_SIM')`、`kind`、`target_type`、`target_id`、`payload_hash`、`status ('RECEIVED'/'PROCESSED'/'DUPLICATE'/'IGNORED')`、`trace_id`、`received_at`、`processed_at` | `C05` 同一 `evt-01` 重复投递 10 次只入库处理 1 次；`C06` 迟到旧回调按唯一键及轮次状态安全拦截与留痕（`T19`） |
| **DB-P3-05** | `outbox` | `tenant_id, id, event_key, kind ('WORKFLOW_RESUME'/'CARD_DISPATCH_SIM'), run_id, round_id, payload jsonb, status ('PENDING'/'DISPATCHED'/'FAILED'/'CANCELLED'), attempt int, available_at, dispatched_at, trace_id, created_at`；`UNIQUE (tenant_id, event_key)` | **核心保障**：轮次进入终态（全通过/首拒/超时）与写唯一恢复事件 `resume:{tenant_id}:{round_id}` 同事务提交；决定已提交但恢复前崩溃时，由 Worker 从 `outbox` 重新投递且至多恢复 1 次（`docs/03-verification.md` 故障演练表） |
| **DB-P3-06** | `review_task_forms`（或扩展 `review_tasks.form_payload`） | `tenant_id, task_id`（PK/FK → `review_tasks`）、`round_id, role ('technical'/'finance'), form_schema_version, form_payload jsonb, prepared_by_run_id, created_at, updated_at` | `T18` 使用 LangGraph `Send` 并行准备技术与财务表单并按 `task_id` 幂等合并：重跑零重复任务，技术表单（容量/依赖/引用）与财务表单（价格/税额/折扣/预算）字段严格隔离 |
| **DB-P3-07** | **LangGraph Checkpointer Schema 隔离** | 在迁移 `0004` 中执行 `CREATE SCHEMA IF NOT EXISTS langgraph_ckpt`，或由独立部署/初始化脚本初始化 `AsyncPostgresSaver` / `PostgresSaver` 至 `langgraph_ckpt` Schema（`search_path=langgraph_ckpt`） | 防止 `langgraph-checkpoint-postgres` 的 `checkpoints` / `checkpoint_blobs` / `checkpoint_writes` 污染业务 `public` Schema 导致 `uv run --frozen alembic check` 误报差异（`docs/01-design.md:49,122`） |

---

## 3. API / 工作流 / CLI / SSE 契约缺口（`API-P3-01` ~ `API-P3-08`）

| 编号 | 议题 | 现行差距 | 契约需求与建议方案 |
|---|---|---|---|
| **API-P3-01** | **七项工作流契约 `C1–C7` 运行时校验** | 暂无 `src/pilot/domain/workflow.py` 或 `src/pilot/workflows/` 模块 | 定义强类型 `SalesReviewState`（仅存 ID/版本/摘要/结果引用，不存敏感原文或大快照）、`C1–C7` 校验器及合法状态迁移矩阵（覆盖 `QUEUED/RUNNING/WAITING/SUCCEEDED/RETRYABLE/FAILED/CANCELLED` 与超时/撤销/驳回/重试） |
| **API-P3-02** | **E08 送审与工作流启动衔接** | `POST /v1/quotes/{id}/reviews` 当前同步返回 201 轮次信息，不创建 `workflow_runs` 与 `jobs` | 同事务创建 `review_rounds`、`review_tasks`、`workflow_runs`（`QUEUED`）、`jobs`（`PREPARE_REVIEW`），返回含 `round_id`、`run_id`、`thread_id` 的响应（具体 201 vs 202 口径见 `CCR-P3-01`） |
| **API-P3-03** | **送审主动撤回（Cancel / Withdraw）** | P2 尚无销售主动撤回 `IN_REVIEW` 报价的端点 | 若支持撤回，需定义 `POST /v1/quotes/{id}/reviews/cancel`（或 `.../rounds/{round_no}/cancel`）：仅 `sales owner`，持 `quotes → review_rounds → review_tasks → workflow_runs` 锁，将轮次/任务/运行置 `CANCELLED`、报价退回 `DRAFT`，并使已入队或迟到的恢复事件无效（见 `CCR-P3-02`） |
| **API-P3-04** | **回调入站去重 + 轮次锁 + 唯一恢复** | `record_decision` 仅支持同步 API/Web 决定，尚无外部回调模拟入口与 `inbox`/`outbox` 对账 | 新增统一入站处理器（覆盖本地 `POST /v1/review-tasks/{id}/decisions` 与回调入口，如 `POST /v1/reviews/callbacks` 模拟通道）：先写 `inbox(tenant_id, event_key)` 去重，再按固定锁序锁报价/轮次，核验 `round_no`、`content_hash`、受派人、有效时间；仅当轮次由 `PENDING` 首次转为终态时写 1 条 `outbox` 唯一恢复事件 `resume:{tenant_id}:{round_id}` |
| **API-P3-05** | **图执行与 `pg_try_advisory_lock` 串行化** | 尚无 `sales_review_graph` 及恢复消费者 | Worker 对同一 `thread_id` 每次调用 `graph.invoke/ainvoke` 必须通过独立 PostgreSQL 连接持有会话级 advisory lock（`hashtextextended(tenant_id || ':' || thread_id, 0)`），锁内重读检查点并核验 `live_interrupt_id` 匹配，调用结束即释放；等待人工审批期间不持锁（`docs/01-design.md:239`） |
| **API-P3-06** | **运行详情与过程时间线 SSE** | 暂无 `/v1/runs/**` 路由 | 新增 `GET /v1/runs/{run_id}`（含状态、`thread_id`、`graph_version`、当前等待节点/轮次摘要、最新 `seq`）与 `GET /v1/runs/{run_id}/events`（`text/event-stream`，读取请求头 `Last-Event-ID` 按 `seq > last_id` 补发并流式推送）；遵循 C1 跨租户与非授权角色返回 404 |
| **API-P3-07** | **`pilot worker` CLI 与对账循环** | `src/pilot/cli.py` 仅含 `seed` | 扩展 `pilot worker` 支持常驻循环、`--once`（单次排空可跑任务，供集成测试与演示脚本确定性控制）、`--reconcile`（扫描超时租约、孤立中断、已终结未恢复轮次）及 `pilot worker replay-dlq --job-id ...` |
| **API-P3-08** | **P3 审计事件目录扩展** | `src/pilot/application/audit.py` 仅有 P1/P2 动作白名单 | 新增脱敏动作白名单（如 `workflow.started`、`workflow.interrupted`、`workflow.resumed`、`workflow.cancelled`、`workflow.reconciled`、`review.callback_duplicate`、`job.dead_lettered`、`job.replayed`），沿用 §7.3 禁止原话/理由/路径/密钥进入 `details` |

---

## 4. 需人工门禁裁决清单

### 4.1 人工门禁 #1（产品规则与范围边界，4 项）

| 编号 | 议题与冲突点 | 推荐裁决方案 | 影响范围 |
|---|---|---|---|
| **CCR-P3-01** | **P3 接入入口范围与 E08 送审返回码兼容**：`docs/01-design.md §07` 将 E01–E09 部分动作标为 202，但 P2 `T10–T14` 已有 419 个通过的同步 E01–E09 回归测试；若将所有端点一刀切改为 202，会打破既有测试与 P2 页面契约 | **P3 聚焦 E08 审批等待与恢复主链**：保持 E01–E07 及 E09 既有同步 200/201 契约不变（P4/P9 再接模型与沙箱异步）；`POST /v1/quotes/{id}/reviews` 在同步事务内完成规则校验并创建 `round/tasks/workflow_runs/jobs`，返回含 `run_id`、`thread_id` 的结果（支持保留 201 或约定 202，由门禁 #1 明确其一，推荐保留 P2 `201` 或显式版本兼容以避免破坏 T13 既有契约） | `T15–T20`、`02-P2-sales-loop.md` 衔接、`tests/integration/test_p2_reviews.py` |
| **CCR-P3-02** | **送审主动撤回（Cancel/Withdraw）与超时重提规则**：`T15` 要求状态迁移覆盖「超时、撤销、驳回、重试」，但 P2 尚未定义 `sales owner` 主动撤回 `IN_REVIEW` 轮次或超时后如何重提 | ① 允许 `sales owner` 主动撤回 `IN_REVIEW` 报价，使当前轮次、未决任务与 `workflow_runs` 转 `CANCELLED`，报价退回 `DRAFT`，再送审时递增 `round_no` 并开新 `thread_id`（旧恢复事件失效）；<br>② **保留 P2 已封板 R4 规则**：一旦报价或轮次 `EXPIRED`，仍须通过 E07 创建新版本（`rev + 1`）重审，不得把已 `EXPIRED` 报价直接改回 `DRAFT` | `T15` 状态迁移、`T19` 撤回接口与并发对账 |
| **CCR-P3-03** | **P2 同步懒过期（R4）与 P3 Worker 周期对账的协同**：P2 读/审/生成时在请求内同步懒过期（`clock_timestamp()`），P3 又引入 Worker 周期对账扫描超时轮次 | **双路径并存、单一终态胜出**：保留请求内同步懒过期（保证用户操作即时看到真实状态），同时 Worker 对账对到期 `PENDING` 轮次执行同一 `quotes → review_rounds → review_tasks` 锁序与 `clock_timestamp()` 过期逻辑，并由 `outbox` 唯一键 `resume:{tenant_id}:{round_id}` 保证至多产生 1 次恢复 | `expiry.py`、`lifecycle.py`、`T19` 对账任务 |
| **CCR-P3-04** | **`T20` 前端页面范围与死信回放边界**：`T20` 为全栈（1 人日），要求 SSE 断线续传与过程时间线，同时 `T16` 含死信回放；需防止扩出全套后台管理 UI | ① `T20-FE` 仅新增最小时间线页面 `W15 GET /web/runs/{run_id}`（复用 `base.html` 与 `static/app.js` 原生 `EventSource` + `Last-Event-ID` 展示），并在 `W04` 商机详情挂载入口；`D04/D05` 继续延后；<br>② 死信回放仅通过本机 `uv run --frozen pilot worker replay-dlq` CLI 执行，P3 不新增管理端网页或无 admin 角色的 HTTP 运维端点 | `T16` CLI、`T20-FE`、`src/pilot/web/**` |

### 4.2 人工门禁 #3（P3 共享契约包，8 项，待门禁 #1 通过后起草送审）

| 编号 | 契约文档落点（草案） | 内容摘要 |
|---|---|---|
| `CCR-P3-05` | `pyproject.toml` / `uv.lock` 依赖窗口 | 指定由 **`T16-BE`** 一次性引入 `langgraph` 与 `langgraph-checkpoint-postgres`（锁定版本并验证 Windows + Linux CI），`T15`/`T17–T20` 严禁再改锁文件 |
| `CCR-P3-06` | `docs/03-database/03-P3-schema.md` | 迁移 `0004_p3_workflow_reliability`（`DB-P3-01`~`DB-P3-06`）与 `langgraph_ckpt` 隔离 Schema（`DB-P3-07`） |
| `CCR-P3-07` | `docs/04-api/03-P3-workflow.md` §1–§2 | `SalesReviewState` 结构、两类运行 ID（`thread_id` / `run_id`）、七项契约 `C1–C7`、状态迁移表与撤回语义 |
| `CCR-P3-08` | `docs/04-api/03-P3-workflow.md` §3 | `jobs` 租约、`claim_epoch` 单调递增校验、退避重试上限、`DEAD_LETTER` 与 `pilot worker` CLI（`--once` / `--reconcile` / `replay-dlq`） |
| `CCR-P3-09` | `docs/04-api/03-P3-workflow.md` §4 | LangGraph `PostgresSaver` 接入、会话级 advisory lock 协议与 `Send` 多角色表单隔离规范 |
| `CCR-P3-10` | `docs/04-api/03-P3-workflow.md` §5 | 本地决定与模拟回调统一 `inbox` `event_key` 去重、轮次锁、`outbox` 唯一恢复事件与 `C05`/`C06` 验收口径 |
| `CCR-P3-11` | `docs/04-api/03-P3-workflow.md` §6 | `GET /v1/runs/{run_id}`、`GET /v1/runs/{run_id}/events`（SSE + `Last-Event-ID`）、`W15` `/web/runs/{run_id}` Context 契约 |
| `CCR-P3-12` | `docs/04-api/03-P3-workflow.md` §7 | P3 审计动作白名单、脱敏 `run_events` 载荷白名单、错误码扩展及 `01-TECH-BASELINE-DRAFT.md` 现状同步 |

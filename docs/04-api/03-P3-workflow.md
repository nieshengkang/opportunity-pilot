# P3 工作流与可靠恢复 · 工作流 / API / 事件 / CLI / SSE 共享契约

> **文档状态**：**人工门禁 #3 已冻结契约（2027-01-02 人工 CTO 批准，对应 `CCR-P3-07` ~ `CCR-P3-12`），待 Wave 04（`T15–T20`）实现；当前尚未上线。**
> 仓库当前已运行 P1 与 P2（[02-P2-sales-loop.md](02-P2-sales-loop.md)）接口与 `/web` 页面；本文新增的 `POST /v1/quotes/{quote_id}/reviews/cancel`、`POST /v1/reviews/callbacks`、`GET /v1/runs/{run_id}`、`GET /v1/runs/{run_id}/events`、`W15 GET /web/runs/{run_id}` 及 `pilot worker` CLI 均**尚未开放**，不得在代码验收前写成已上线事实。

- **权威依据**：
  - [P3 范围与规则人工裁决补充 v1.0](../01-prd/12-P3范围与规则人工裁决补充-v1.0.md)（`P3-R1` ~ `P3-R4`）
  - [P3 数据库 Schema 与迁移 0004 契约](../03-database/03-P3-schema.md)（`CCR-P3-05` / `CCR-P3-06`）
  - [技术方案](../01-design.md) §03–§05、[验收方案](../03-verification.md)、[样例矩阵](../07-testing/01-样例矩阵.md)、`fixtures/park.json`、[OPEN_DECISIONS.md](../../planning/OPEN_DECISIONS.md)
- **合成规则声明（`OD-02` 保持 `OPEN`）**：文中示例报价金额（如 `C01` 8% 折扣含税 `353,464.00`、`C02` 5% 折扣含税 `364,990.00`、`C06` 10% 折扣含税 `345,780.00`、`360,000.00` 含税预算）、`13%` 税率、折扣审批阈值（`> 0.05`）、`48h` 轮次截止时限及 `30` 天报价有效期均为**演练合成规则**，非真实财务政策。

---

## 0. 已批准门禁 #1 约束与通用约定

### 0.1 门禁 #1 强制约束（`P3-R1` ~ `P3-R4`）

| 规则 | 已批准裁决（不得反推修改） | 本契约落点 |
|---|---|---|
| `P3-R1`（`CCR-P3-01`） | P3 聚焦 **E08 审批等待、中断持久化、去重回调与可靠恢复主链**；E01–E07 与 E09 保持 P2 既有同步 `200/201` 不变；`POST /v1/quotes/{quote_id}/reviews` 保持 `201`，同事务建 `round/tasks/workflow_runs/jobs` 并增量返回 `run_id`、`thread_id`、`run_status` | 模块 4（送审向后兼容扩展）、模块 6（零回归边界） |
| `P3-R2`（`CCR-P3-02`） | 允许 `sales owner` 主动撤回 `IN_REVIEW` 报价，退回 `DRAFT`，再送审时 `round_no + 1` 并分配新 `thread_id`/`run_id`（旧恢复事件失效）；`EXPIRED` 保持 P2 R4 终态不可逆，必须经 E07 创建新修订版（`rev + 1`） | 模块 1（状态迁移表）、模块 4（`POST /v1/quotes/{quote_id}/reviews/cancel`） |
| `P3-R3`（`CCR-P3-03`） | P2 请求内同步懒过期与 P3 Worker 周期对账并存，共用统一锁序与锁后 PostgreSQL `clock_timestamp()`（`CCR-T12`），`outbox` 唯一键 `resume:{tenant_id}:{round_id}` 保证单一终态与至多一次恢复 | 模块 4（锁序、协同与故障演练矩阵） |
| `P3-R4`（`CCR-P3-04`） | `T20-FE` 仅新增只读 `W15 GET /web/runs/{run_id}` 并在 `W04` 挂载入口（`D04/D05` 继续延后）；死信回放仅开放本机 `pilot worker replay-dlq` CLI | 模块 2（CLI 与 DLQ）、模块 5（SSE 与 `W15` 契约） |

### 0.2 全局约定（沿用 `02-P2-sales-loop.md` §0.2 与 `CCR-T12`）

- **时间判定与格式**：所有过期、租约、退避可领取时间及窗口校验一律以**持锁后采样 `SELECT clock_timestamp()`** 为准（禁止使用应用主机时间或 `now()` 作为超时门槛）；API 输出一律 ISO-8601 UTC 且以 `Z` 结尾（`iso_z(...)`）。
- **权限与可见性边界**：401（Token 缺失/失效）、403（已认证但停用/角色不符/自审）、404（跨租户或无权读取该资源，隐藏存在性）、409（状态/幂等/过期冲突）、412（`If-Match` / `revision` / `content_hash` / `round_no` 版本前提失配）、422（格式或字段错误）。
- **错误包络与脱敏**：所有 HTTP 错误继续返回固定格式 `{"code","message","trace_id","retryable","field_errors"}` 并附 `X-Trace-ID`；绝不回显原始输入、理由文本、SQL、路径或凭据。

---

## 模块 1 · `CCR-P3-07` 双运行 ID、`SalesReviewState`、七项契约 `C1–C7` 与状态机

### 1.1 两类运行 ID 与执行实例语义

| 标识 | 作用域 | 生命周期 | 作用 |
|---|---|---|---|
| `thread_id` (`thr-<hex>`) | **一轮审批**（与 `review_rounds.id` 1:1） | 送审创建时分配；`WAITING` 暂停与恢复共用同一 `thread_id`；撤回后重审或 E07 修订重审必须生成新 `thread_id` | LangGraph `PostgresSaver` 检查点持久线程键；保证旧轮次中断不会错恢复到新轮次 |
| `run_id` (`RUN-<hex>`) | **一次业务运行聚合** | 与该轮次同步创建；供 `/v1/runs/{run_id}`、`/v1/runs/{run_id}/events`、`/web/runs/{run_id}` 追踪 | 对外展示的稳定时间线与诊断视图主键 |
| `attempt_no` + `jobs.claim_epoch` | **单次 Worker 执行切片** | 每次领取启动/恢复任务递增 | 区分崩溃重试、租约接管或死信重放，支持排障定位 |

### 1.2 `SalesReviewState` 结构（仅存引用与状态摘要）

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
    "release_id": str | None,     # 知识发布号引用（如 K1）
    "price_book_id": str,         # PL-01
    "required_roles": list[str],  # ["technical"] / ["finance"] / ["technical", "finance"]
    "task_ids": list[str],        # 确定性排序的本轮 review_tasks.id 列表
    "prepared_task_ids": list[str],  # 去重有序合并 reducer（重跑节点不重复追加）
    "resolved_round_id": str | None,
    "outcome": str | None,        # "APPROVED" | "REJECTED" | "EXPIRED" | "CANCELLED"
}
```

### 1.3 七项工作流契约 `C1–C7` 校验点与失败处理

| 契约 | 必要检查内容 | 检查位置 | 失败时处理 |
|---|---|---|---|
| **C1 身份与范围** | `tenant_id`、`actor_id`、`owner_id`、实时 `memberships.active=true` 与 `role` | ① API / Web 入口实时鉴权；② `pilot worker` 准备各角色表单与执行前重查受派人/提交人/owner 实时成员态 | API 越权返回 `403`/`404`；Worker 发现成员停用/角色冲突则拒绝推进并将 run 置 `FAILED(error_code='member_inactive_or_conflict')` 并记录审计 |
| **C2 输入与输出** | `schema_version`、严格字段模型（`extra="forbid"`）、`event_key`/`Idempotency-Key` 格式、表单载荷白名单 | API Pydantic 入口 + 节点边界 `validate_*` | API 返回 `422 invalid_request`；节点内部结构非法立即失败（不写入脏表单） |
| **C3 状态与并发** | `run_id`、`thread_id`、`graph_version == 'p3.v1'`、`quote.row_version`、`round_no`、`jobs.claim_epoch` | 状态迁移表校验 + `FOR UPDATE` 行锁 + `WHERE claim_epoch=:epoch` + `pg_try_advisory_lock` | 非法跳步返回 `409 state_conflict`；版本失配 `412`；旧部署 `graph_version` 不匹配或 `claim_epoch` 丢失立即中止并写 `FAILED` |
| **C4 证据与版本** | `content_hash`、`quote_rev`、`price_book` 窗口（`db_now`）、`valid_until`、`release_id`（关联 `proposals`/`matches`） | 送审、Worker 表单准备、决定/回调校验、恢复后终态复核 | `content_hash` 失配 `412`（回调记 `IGNORED`）；报价/价表过期先按 `CCR-T12` 处理过期再阻断；表单缺来源引用不通过校验 |
| **C5 外部操作** | `inbox(tenant_id, event_key)`、`outbox(tenant_id, event_key)`、`jobs.dedupe_key`、`attempt`、`lease_until` | 所有入站决定/回调、发卡模拟写 `outbox`、Worker 领取与恢复消费 | 唯一键防重；超时租约由 `claim_epoch+1` 接管；超 `max_attempts` 转 `DEAD_LETTER`；对账补偿缺口 |
| **C6 人工决议** | `round_id`、`task_id`、`assignee_id`、`deadline_at`、`live_interrupt_id`、自审禁止 | 统一入站处理器（轮次锁 + 验人验版本 + 懒过期）+ 恢复前核对 `live_interrupt_id` | 仅在所有必审通过/首拒/超时首次终结轮次时写唯一 `resume:{tenant}:{round}`；中断 ID 不匹配转 `FAILED(error_code='interrupt_mismatch')` |
| **C7 审计与评测** | `trace_id`、`action` 白名单、`details` 脱敏、`run_events(seq)` | 与所有写操作同数据库事务调用 `audit.record_audit` 与 `append_run_event` | 审计写入失败（或未知字段触发 fail-closed）**整事务回滚**并返回 `503`（或任务重试），绝不产生无审计的审批/取消/恢复 |

### 1.4 状态迁移表

#### (1) `workflow_runs.status` 状态迁移表

| 当前态 | 触发条件 | 前置校验 | 目标态 | 同事务联动 |
|---|---|---|---|---|
| （无） | E08 送审成功（`POST /quotes/{id}/reviews`） | 符合 P2 R5/定价/有效期校验 | `QUEUED` | 写 `workflow_runs`、`jobs(WORKFLOW_START)`、`run_events(seq=1, 'run.queued')` |
| `QUEUED` | Worker 领取 `WORKFLOW_START` | `round.status=='PENDING'`、`quote.status=='IN_REVIEW'`、`graph_version` 匹配 | `RUNNING` | `started_at=db_now`、写 `run_events('run.started')`、`audit('workflow.started')` |
| `RUNNING` | `Send` 表单全部生成并触及 `wait_for_review` `interrupt` | `PostgresSaver` 检查点已持久化且含 1 个 pending interrupt | `WAITING` | 记录 `checkpoint_ref`、`live_interrupt_id`、`waiting_since=db_now`；幂等写 `outbox(CARD_DISPATCH_SIM)`、`run_events('run.waiting')`、`audit('workflow.waiting')` |
| `RUNNING` | 遇到可重试依赖异常且 `attempt < max_attempts` | `claim_epoch` 有效 | `RETRYABLE` | `error_code` 记短码、写 `run_events('run.retry_scheduled')`；job 转 `RETRYABLE` 带指数退避 |
| `RETRYABLE` | Worker 再次领取执行，或对账修复 | `round.status=='PENDING'` 未取消未过期 | `RUNNING` | `attempt_no + 1`、执行图直至进入 `WAITING` 或终结 |
| `WAITING` | 轮次已进入终态（`APPROVED`/`REJECTED`/`EXPIRED`），Worker 执行 `WORKFLOW_RESUME` | 核验 `live_interrupt_id` 与检查点 pending interrupt 一致、`graph_version=='p3.v1'` | `RUNNING` → `SUCCEEDED` | 调用 `Command(resume=...)` 汇合，写 `outcome`（`APPROVED/REJECTED/EXPIRED`）、`resolved_at=db_now`、标记 `outbox` `DISPATCHED`、写 `run_events('run.resumed' + 'run.succeeded')`、`audit('workflow.resumed' + 'workflow.succeeded')` |
| `QUEUED` / `RUNNING` / `WAITING` / `RETRYABLE` | 销售主动撤回（`POST /reviews/cancel`）或 E07 修订替代 `IN_REVIEW` 报价 | 持 `quotes → review_rounds → review_tasks → workflow_runs` 锁 | `CANCELLED` | `outcome='CANCELLED'`、`resolved_at=db_now`；未完成 `jobs`/`outbox` 转 `CANCELLED`；写 `run_events('run.cancelled')`、`audit('workflow.cancelled')` |
| `QUEUED` / `RUNNING` / `RETRYABLE` / `WAITING` | 不可恢复错误、校验阻断（如 `interrupt_mismatch` / `graph_version_mismatch`）或任务转 `DEAD_LETTER` | 同事务写错误码 | `FAILED` | `resolved_at=db_now`、`error_code` 落盘、写 `run_events('run.failed')`、`audit('workflow.failed')` |
| `FAILED` | 本机 CLI 执行 `pilot worker replay-dlq` | 关联 dead-letter job 存在且轮次尚未被取消 | `RETRYABLE` | `resolved_at=NULL`、`error_code=NULL`、job 重回 `QUEUED` |

> 注：当 `quote`/`round` 在 `WAITING` 期间发生同步懒过期或后台对账过期时，过期事务将 `round`/`quote` 置 `EXPIRED` 并写 `outbox(WORKFLOW_RESUME)` + `jobs(WORKFLOW_RESUME)`，由 `WORKFLOW_RESUME` 恢复图收尾后进入 `SUCCEEDED(outcome='EXPIRED')`。若在 Worker 尚未进入 `WAITING`（仍 `QUEUED`/`RETRYABLE`）即发生过期，对账将 `round`/`quote` 置 `EXPIRED`、直接将未挂起的 `workflow_runs` 置 `SUCCEEDED(outcome='EXPIRED')` 并取消 `WORKFLOW_START` job。

#### (2) `jobs.status` 状态迁移表

- `QUEUED --(Worker claim)--> CLAIMED`（`attempt += 1`, `claim_epoch += 1`, `claimed_by`, `lease_until = db_now + lease_seconds`）
- `CLAIMED --(lease_until <= db_now, another Worker claim)--> CLAIMED`（`attempt += 1`, `claim_epoch += 1`，新 `claimed_by` 接管）
- `CLAIMED --(success & claim_epoch match)--> SUCCEEDED`
- `CLAIMED --(transient error & attempt < max_attempts & claim_epoch match)--> RETRYABLE`（`available_at = db_now + backoff`）
- `RETRYABLE --(available_at <= db_now, Worker claim)--> CLAIMED`（`attempt += 1`, `claim_epoch += 1`）
- `CLAIMED --(non-retryable error or attempt >= max_attempts)--> DEAD_LETTER`（联动 `workflow_runs -> FAILED`）
- `QUEUED | CLAIMED | RETRYABLE --(withdraw or supersede)--> CANCELLED`
- `DEAD_LETTER --(CLI replay-dlq)--> QUEUED`（`max_attempts = attempt + 1`, `available_at = db_now`）

#### (3) `quotes` / `review_rounds` 主动撤回与 E07 修订增量迁移（扩展 `02-P2-sales-loop.md` §5.1–§5.2）

| 对象 | 当前态 | 触发动作 | 目标态 | 同事务联动（不改既有 P2 其他迁移） |
|---|---|---|---|---|
| `quotes` | `IN_REVIEW` | `POST /v1/quotes/{quote_id}/reviews/cancel`（`sales owner`） | `DRAFT`（同 `rev`，`row_version + 1`） | 当前 `PENDING` 轮次→`CANCELLED`、PENDING 任务→`CANCELLED`、活动 `workflow_runs`→`CANCELLED`、未完成 `jobs`/`outbox`→`CANCELLED`；写 `review.round_cancelled(cause="withdrawn")` + `workflow.cancelled(cause="withdrawn")` |
| `quotes` | `IN_REVIEW` | E07 `POST /v1/quotes/{quote_id}/revisions` | 源→`SUPERSEDED`，新版→`DRAFT`（`rev + 1`） | 在 P2 既有取消 round/tasks 基础上，**同步取消**关联活动 `workflow_runs`、`jobs`、`outbox`（`cause="superseded"`） |

---

## 模块 2 · `CCR-P3-08` & `CCR-P3-12`：`jobs` 租约、`claim_epoch` 防脑裂、退避死信与 `pilot worker` CLI

### 2.1 原子领取与 `claim_epoch` 栅栏校验

1. **领取 SQL 契约**（PostgreSQL `READ COMMITTED` 并发安全）：
   - 候选条件：`((status IN ('QUEUED','RETRYABLE') AND available_at <= clock_timestamp()) OR (status = 'CLAIMED' AND lease_until <= clock_timestamp())) AND attempt < max_attempts`
   - 排序与加锁：`ORDER BY available_at ASC, created_at ASC, id ASC FOR UPDATE SKIP LOCKED LIMIT 1`
   - 原子更新：`SET status = 'CLAIMED', attempt = attempt + 1, claim_epoch = claim_epoch + 1, claimed_by = :worker_id, lease_until = clock_timestamp() + make_interval(secs => :lease_seconds), updated_at = clock_timestamp() RETURNING *`
   - 注：若有 `CLAIMED` 租约到期且 `attempt >= max_attempts`，由对账扫描直接转 `DEAD_LETTER` 并写 `job.dead_lettered` 与 `workflow.failed`。
2. **心跳续租与结单写保护（防脑裂）**：
   - 心跳续租：`UPDATE jobs SET lease_until = clock_timestamp() + make_interval(secs => :lease_seconds), updated_at = clock_timestamp() WHERE tenant_id = :t AND id = :job_id AND status = 'CLAIMED' AND claim_epoch = :expected_epoch`；若 `rowcount == 0`，**立即抛出 `LeaseLostError` 并回滚当前业务写**。
   - 提交业务结果时（同事务末尾置 `jobs.status = 'SUCCEEDED'`），同样必须附带 `WHERE tenant_id = :t AND id = :job_id AND status = 'CLAIMED' AND claim_epoch = :expected_epoch`；`rowcount != 1` 则强制回滚整笔事务。

### 2.2 指数退避与 `DEAD_LETTER`

- 退避计算：`backoff_seconds = min(300, retry_base_seconds * (2 ** max(0, attempt - 1)))`（默认 `retry_base_seconds = 2`，`attempt=1 → 2s`，`attempt=2 → 4s`；测试可通过 `PILOT_JOB_RETRY_BASE_SECONDS=0` 实现零等待重试）。
- 当错误不可重试或 `attempt >= max_attempts`（默认 `PILOT_JOB_MAX_ATTEMPTS = 3`）：
  - `jobs.status = 'DEAD_LETTER'`, `last_error_code = code`, `lease_until = NULL`, `claimed_by = NULL`；
  - 若关联 `workflow_runs` 仍非终态，同步置为 `FAILED`（`error_code = code`, `resolved_at = db_now`），写 `run_events('run.failed')` 与 `audit('job.dead_lettered')`、`audit('workflow.failed')`。

### 2.3 `pilot worker` CLI 契约（扩展 `src/pilot/cli.py`）

| 命令 | 参数 | 行为与退出码 |
|---|---|---|
| `uv run --frozen pilot worker` | `--once`、`--reconcile`、`--no-reconcile`、`--poll-interval <float>`（默认 `1.0`）、`--worker-id <str>`、`--max-jobs <int>` | ① **常驻模式**（无 `--once`）：循环领取执行并周期对账，响应 `SIGINT/SIGTERM` 优雅退出 `0`；<br>② **确定性单轮模式**（`--once`）：先执行一次对账（除非 `--no-reconcile`），再连续领取并排空当前所有 `available_at <= clock_timestamp()` 的可跑任务直至队列为空后退出 `0` |
| `uv run --frozen pilot worker replay-dlq` | `--tenant <tenant_id>`（必填）、`--job-id <job_id>`（必填）、`--actor <user_id>`（可选，默认取对应商机 `owner_id`） | 仅对 `status = 'DEAD_LETTER'` 生效：锁 `job` 与 `workflow_run`，将 `job.status -> 'QUEUED'`、`max_attempts = attempt + 1`、`available_at = clock_timestamp()`、`last_error_code = NULL`；若关联 `workflow_runs.status == 'FAILED'` 且轮次未关闭/取消，置回 `'RETRYABLE'`（`resolved_at = NULL`, `error_code = NULL`）；写 `audit('job.replayed')`；提交退出 `0`。<br>错误退出码：任务不存在返回 `2`；非 `DEAD_LETTER` 状态或关联轮次已终结/取消返回 `3` |

---

## 模块 3 · `CCR-P3-09` LangGraph `PostgresSaver`、会话级 Advisory Lock 与 `Send` 多角色隔离表单

### 3.1 `sales_review` 图拓扑与节点职责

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
  2. 恢复节点 `finalize_round_projection` 通过 `Command(resume={live_interrupt_id: {"round_id": round_id}})` 恢复后，必须重新从 PostgreSQL 读取 `review_rounds`（核验已达终态）与当前任务状态，只更新 `workflow_runs` 投影与 `run_events`，绝不覆盖已落库的 `review_decisions` 或价格。

### 3.2 会话级 `pg_try_advisory_lock` 串行化协议

- **锁键算法**：`SELECT pg_try_advisory_lock(hashtextextended(:lock_key, 0))`，其中 `:lock_key = f"{tenant_id}:wf:{thread_id}"`。
- **专用会话生命周期**：
  1. Worker 使用**独立、短生命周期的 PostgreSQL 连接**持有会话级 advisory lock，**等待人工审批（`WAITING`）期间绝不持锁**。
  2. 未获锁时：回滚/不推进当前调用，把本次 job 延后重试（不占用长连接）。
  3. 获锁后，在锁内依次执行：
     - 读取 `workflow_runs` 最新状态与 `graph_version`（非 `'p3.v1'` 立即报错 `graph_version_mismatch`）；
     - 若处于已终结/已取消态，跳过图调用并将当前冗余 job 标 `SUCCEEDED`；
     - 调用 `PostgresSaver.get_tuple({"configurable": {"thread_id": thread_id}})` 检查检查点；
     - 如果是恢复路径（`WORKFLOW_RESUME`），**强制校验**：检查点存在未处理中断且该中断 ID 等于 `workflow_runs.live_interrupt_id`，且 `review_rounds.status IN ('APPROVED','REJECTED','EXPIRED')`；若检查点已经越过该中断提前结束（崩溃发生在提交业务状态前），直接补齐投影而不重跑 `Command(resume=...)`；若检查点存在**不匹配的中断 ID**，置 `workflow_runs.status = 'FAILED'`, `error_code = 'interrupt_mismatch'` 并记录 `workflow.failed`；
     - 调用 `graph.invoke(...)`；
     - 完毕后在 `finally` 中对同一专用会话执行 `SELECT pg_advisory_unlock(hashtextextended(:lock_key, 0))` 并归还连接。

### 3.3 `Send` 多角色表单字段硬隔离规范（`review_task_forms.form_payload`）

沿用 `02-P2-sales-loop.md` §4.3 与 `tests/integration/test_p2_reviews.py` 的隔离边界，由 `prepare_role_form` 对 `review_task_forms` 按 `(tenant_id, task_id)` 执行幂等 `INSERT ... ON CONFLICT (tenant_id, task_id) DO UPDATE`：

1. **`required_role == 'technical'`（技术表单白名单）**：
   - **允许字段**：`quote_id`, `quote_rev`, `round_id`, `round_no`, `content_hash`, `release_id`, `site_readers`, `readers_total`, `capacity_result`, `dependency_path`, `unknowns`, `bom_items`（仅 `[{"sku", "name", "qty", "unit"}]`）, `citations`。
   - **硬禁止字段**：`budget_incl_tax`, `discount_rate`, `tax_rate`, `unit_price_excl_tax`, `line_subtotal_excl_tax`, `net_total`, `tax_total`, `gross_total`, `net`, `tax`, `gross`, `over_budget_by`, `can_submit`, `financial`, `raw_request`。
2. **`required_role == 'finance'`（财务表单白名单）**：
   - **允许字段**：`quote_id`, `quote_rev`, `round_id`, `round_no`, `content_hash`, `price_book_id`, `currency`, `budget_incl_tax`, `discount_rate`, `tax_rate`, `subtotal_excl_tax`, `net_total`, `tax_total`, `gross_total`, `over_budget_by`, `lines`（含单价/折扣后净额/税额/含税小计）, `synthetic_rule_notice`（固定提示 `OD-02 待财务签认，演练合成规则`）。
   - **硬禁止字段**：`site_readers`, `readers_total`, `capacity_result`, `dependency_path`, `citations`, `unknowns`, `raw_request`。

---

## 模块 4 · `CCR-P3-10` 入站去重、主动撤回、轮次锁、唯一恢复与 `C05`/`C06` 验收口径

### 4.1 全局统一数据库加锁顺序（扩展 `02-P2-sales-loop.md` §5.3，严防 AB-BA 死锁）

所有写事务涉及多表锁定时**必须严格遵守以下单调锁序**：

```text
opportunities (按需 FOR UPDATE)
  ──▶ quotes (按 tenant_id, id, rev ORDER BY rev DESC FOR UPDATE)
        ──▶ review_rounds (按 tenant_id, id FOR UPDATE)
              ──▶ review_tasks (按 tenant_id, round_id ORDER BY id ASC FOR UPDATE)
                    ──▶ workflow_runs (按 tenant_id, id FOR UPDATE)
                          ──▶ inbox / review_decisions / outbox / jobs / run_events / audit_events
```

### 4.2 接口契约

#### (1) `POST /v1/quotes/{quote_id}/reviews`（E08 送审向后兼容扩展）

- 请求头、请求体、权鉴、P2 全部校验规则与 HTTP 状态码 `201` **保持不变**。
- 在同一数据库事务中，在创建 `review_rounds`（`PENDING`）与 `review_tasks`（`PENDING`）后追加：
  1. 插入 `workflow_runs`（`id = "RUN-..."`, `thread_id = "thr-..."`, `status = "QUEUED"`, `last_seq = 1`）；
  2. 插入 `run_events`（`seq = 1`, `event_type = "run.queued"`, `payload = {"quote_id", "quote_rev", "round_id", "round_no"}`）；
  3. 插入 `jobs`（`kind = "WORKFLOW_START"`, `dedupe_key = f"start:{run_id}"`, `run_id = run_id`, `round_id = round_id`, `payload_ref = {"round_id": round_id, "quote_id": quote_id, "quote_rev": quote_rev}`）。
- 响应 `201` JSON 在保留 P2 全部字段基础上**增量返回**：`"run_id": "RUN-..."`, `"thread_id": "thr-..."`, `"run_status": "QUEUED"`。

#### (2) `POST /v1/quotes/{quote_id}/reviews/cancel`（E08 销售主动撤回，`P3-R2`）

- **权限**：仅该商机 `sales owner`；该报价受派审批人（`technical`/`finance`）返回 `403 forbidden`；跨租户、非 `sales`、非 `owner` 返回 `404 not_found`。
- **请求头**：`Authorization: Bearer <jwt>`、`If-Match: "<quotes.row_version>"`（必填）、`Idempotency-Key`（必填，`operation="quote.cancel_review"`, `route="/v1/quotes/{quote_id}/reviews/cancel"`, `resource_id=quote_id`）。
- **请求体**（`extra="forbid"`）：`{"round_no": 1}`。
- **锁后执行序**：
  1. 实时鉴权与幂等保留；
  2. 按 §4.1 顺序锁定最新 `quotes` 行，校验 `If-Match` 匹配（不符 `412 version_mismatch`）；
  3. 若当前 `quotes.status != 'IN_REVIEW'`：先查若为 `EXPIRED` 保持 `409 quote_expired`，其他状态返回 `409 state_conflict`；
  4. 锁定当前 `PENDING` 的 `review_rounds`、关联 `review_tasks` 及活动 `workflow_runs`；
  5. **优先执行 `CCR-T12` 锁后 `clock_timestamp()` 懒过期检查**：若 `deadline_at <= db_now` 或 `quote.valid_until <= db_now`，回滚占位并在独立短事务提交 `EXPIRED`（并写出 `outbox(WORKFLOW_RESUME)`）后返回 `409 round_expired` 或 `409 quote_expired`（`P3-R2` 禁止将已过期报价撤回 `DRAFT`）；
  6. 校验 `round.round_no == body.round_no`（不符 `412 version_mismatch`）；
  7. 将 `round.status -> 'CANCELLED'`（`resolved_at = db_now`）、本轮所有 `PENDING` 任务 `status -> 'CANCELLED'`、报价 `quotes.status -> 'DRAFT'`（`row_version + 1`）、活动 `workflow_runs.status -> 'CANCELLED'`（`outcome='CANCELLED'`, `resolved_at=db_now`）、关联未决 `jobs` 与 `outbox` `status -> 'CANCELLED'`；
  8. 追加 `run_events(seq=last_seq+1, 'run.cancelled', {"cause": "withdrawn"})`；写审计 `review.round_cancelled(cause="withdrawn")` + `workflow.cancelled(cause="withdrawn")`。
- **成功响应 `200`**（带新 `ETag: "<quote_row_version>"`）：返回 `quote_id`, `quote_rev`, `quote_status="DRAFT"`, `quote_row_version`, `round_id`, `round_no`, `round_status="CANCELLED"`, `run_id`, `run_status="CANCELLED"`, `cancelled_at`。

#### (3) `POST /v1/review-tasks/{task_id}/decisions`（既有本地决定端点向后兼容增强）

- 保持 P2 全部请求字段、HTTP 状态码与响应体字段 100% 不变。
- 在 `_persist_decision` 同事务中增量接入 P3 入站/发件箱：
  1. 以 `event_key = f"api:{task_id}:{idempotency_key}"` 写入 `inbox(source='API', status='PROCESSED')`（`inbox.event_key` 列宽 `varchar(320)` 足以容纳最长 128 字符的 `task_id` 与 `idempotency_key` 组合；`review_decisions.event_key` 对同步 API 决定仍保持 `NULL`）；
  2. 当该轮次关联存在 P3 `workflow_runs` 时：追加 `run_events(seq, 'decision.recorded', {"task_id": task_id, "required_role": required_role, "verdict": verdict_value, "source": "API"})`；
  3. 当且仅当本次决定使 `review_rounds` 从 `PENDING` 首次转为终态（`APPROVED` 或 `REJECTED`）且关联存在 `workflow_runs` 时：同事务写入 `outbox(event_key=f"resume:{tenant_id}:{round_id}", kind='WORKFLOW_RESUME', run_id=run_id, round_id=round_id, payload={"round_id": round_id, "outcome": round_status})` 与 `jobs(kind='WORKFLOW_RESUME', dedupe_key=f"resume:{tenant_id}:{round_id}", run_id=run_id, round_id=round_id)`。

#### (4) `POST /v1/reviews/callbacks`（渠道回调模拟端点 + `C05`/`C06` 验收语义）

- **认证与鉴权**：`Authorization: Bearer <jwt>`（当前受派审批人；P7 接飞书开放平台验签后直调同一应用层用例）；跨租户、任务不存在或非受派人返回 `404 not_found`；成员停用、角色变更或自审返回 `403 forbidden` / `403 self_approval_forbidden`。
- **请求体**（`extra="forbid"`）：
  `{"event_key": "evt-01", "task_id": "RT-...", "quote_rev": 1, "round_no": 1, "content_hash": "<64hex>", "decision": "approve"|"reject", "reason": null|"<1..100>"}`（`event_key` 匹配 `^[!-~]{1,128}$`）。
- **精确执行语义（覆盖 `C05` 重复投递与 `C06` 迟到旧回调）**：
  1. 校验请求体格式与受派权限；计算规范请求 `payload_hash`；
  2. 在当前事务内按 `(tenant_id, event_key)` 原子探测/锁定 `inbox` 行：
     - **分支 A（`inbox` 已存在，`C05` 重复投递）**：若 `payload_hash` 不同 → `409 idempotency_conflict`；若一致 → 递增 `inbox.duplicate_count += 1`（不新增 `review_decisions`、不修改业务状态、不写 `outbox` 新恢复事件、不写业务决策审计），返回 `200`（首次 `cached_response` 并置 `"applied": false, "duplicate": true, "duplicate_count": <new_count>`）。
     - **分支 B（`inbox` 不存在）**：按 §4.1 锁序锁 `quotes → review_rounds → review_tasks → workflow_runs`，执行锁后 `clock_timestamp()` 懒过期：
       - **B1（过期拦截）**：若本轮/报价已过期，先按 `commit_round_expiry` 持久化 `EXPIRED`（回滚当前事务后在独立短事务提交并写唯一 `outbox(WORKFLOW_RESUME)`），随后开启新短事务登记 `inbox(status='IGNORED', ignore_reason='round_expired'|'quote_expired')` 并写 `review.callback_ignored` 审计，提交后返回 `200`（`"applied": false, "duplicate": false, "ignored": true, "ignore_reason": ...`）；
       - **B2（迟到旧版本 / 已关闭轮次 / 已撤销 / 已决定，`C06` 核心场景）**：若目标 `quote.status == 'SUPERSEDED'`（或非当前最新 revision）、`round.status != 'PENDING'`、`round.round_no != body.round_no`、`round.content_hash != body.content_hash` 或 `task.status != 'PENDING'`：
         - **绝不修改最新修订版 V2 的任何状态与待办**；
         - 写 `inbox(status='IGNORED', ignore_reason='version_superseded'|'round_closed'|'round_cancelled'|'content_hash_mismatch'|'already_decided')` 与审计 `review.callback_ignored`；
         - 返回 `200`：`{"applied": false, "duplicate": false, "ignored": true, "ignore_reason": "...", "event_key": "...", "task_id": "...", "quote_id": "...", "quote_rev": 1}`；
       - **B3（正常首次生效）**：复用 `_persist_decision` 写 `review_decisions(event_key=body.event_key)`、`task/round/quote` 状态、审计、`run_events` 与唯一 `outbox(resume:{tenant}:{round})` + `jobs(WORKFLOW_RESUME)`；写 `inbox(status='PROCESSED', duplicate_count=0, cached_status=200, cached_response=...)`；返回 `200`（`"applied": true, "duplicate": false, "ignored": false, ...`）。

### 4.3 P3 故障演练对账矩阵（对齐 `docs/03-verification.md:44-50` 前 5 项）

`pilot worker --reconcile`（使用锁后 `clock_timestamp()` 与固定锁序）按以下 5 条规则进行幂等对账：

| 故障点（`03-verification.md`） | 可观测异常状态 | 对账动作 | 最终不变量断言 |
|---|---|---|---|
| **1. 检查点已写，待办/等待态尚未可见** | `PostgresSaver` 存在待处理 `interrupt`，但 `workflow_runs.status IN ('RUNNING','RETRYABLE')` 或缺 `CARD_DISPATCH_SIM` | 在同一轮锁内回填 `workflow_runs.status='WAITING'`、`live_interrupt_id`、`checkpoint_ref`，`ON CONFLICT DO NOTHING` 补插 `outbox(CARD_DISPATCH_SIM)` 与 `run_events('run.waiting')` | 仅 1 个活动轮次、1 个等待点、不另开新 `run_id` |
| **2. 外部卡片已收/重复投递，本地不重复决定** | 同一 `event_key` 多次到达（或本地已决后再到回调） | `inbox(tenant_id, event_key)` + `uq_review_decisions_task` + `uq_review_decisions_round_role` 双重拦截 | 同一任务仅 1 条 `review_decisions` |
| **3. 决定已提交，恢复前进程退出** | `review_rounds.status IN ('APPROVED','REJECTED','EXPIRED')` 且 `workflow_runs.status IN ('WAITING','RETRYABLE')`，`outbox` 存在 `PENDING` 或缺少 `WORKFLOW_RESUME` job | 补建或重排 `jobs(kind='WORKFLOW_RESUME', dedupe_key=f'resume:{tenant}:{round}')`，核验 `live_interrupt_id` 后单次恢复推进 | `outbox` `UNIQUE (tenant_id, event_key)` 保证至多 1 条恢复事件，内容与终结轮次一致 |
| **4. 图已继续完成，业务运行投影未刷新** | 检查点已到达 `END`（无 pending interrupt），但 `workflow_runs.status` 仍为 `WAITING/RUNNING/RETRYABLE` | 直接依据检查点进度与 `review_rounds` 终态补齐 `workflow_runs.status='SUCCEEDED'`、`outcome`、`resolved_at` 与 `outbox.status='DISPATCHED'`，**绝不再次发起决定或回滚已批准轮次** | 审批表、运行表、正式交付状态完全一致 |
| **5. 审批与超时同时发生** | 到期 `PENDING` 轮次同时面对后台对账与决定请求 | 双方按 §4.1 统一锁序加锁，以锁后 `clock_timestamp()` 判定先到者胜出；超时先到→`EXPIRED` 并写唯一 `outbox(resume)`；决定先到且未超时→`APPROVED/REJECTED` | 只有一种终态；绝不出现已 `EXPIRED` 又通过或交付 |

---

## 模块 5 · `CCR-P3-11` 运行查询、SSE `Last-Event-ID` 事件流与 `W15` 时间线契约

### 5.1 `GET /v1/runs/{run_id}`

- **权限**：`sales owner`（该商机负责人）或该轮次关联任务的受派 `technical`/`finance`（且当前成员 `active=true` 且角色仍匹配）；跨租户及其他成员一律 `404 not_found`（C1）。
- **响应 `200`（严格脱敏：不含客户原话、不含任何价格/折扣/税率、不含审批理由原文）**：
  `run_id`, `thread_id`, `graph_name`, `graph_version`, `status`, `outcome`, `attempt_no`, `opportunity_id`, `quote_id`, `quote_rev`, `round_id`, `round_no`, `round_status`, `waiting_roles`, `last_seq`, `error_code`, `started_at`, `waiting_since`, `resolved_at`, `created_at`, `updated_at`。

### 5.2 `GET /v1/runs/{run_id}/events`（SSE 断点续传契约）

- **认证与权限**：同 `GET /v1/runs/{run_id}`（支持 Bearer JWT，或在无 Bearer 头时由 `src/pilot/api/runs.py` 读取 `/web` cookie `pilot_access_token` 并直接调用 `pilot.api.identity` 验签与鉴权，不跨模块依赖 `pilot.web`）；无权限返回 JSON `401/403/404`。
- **请求游标与参数**：
  - 请求头 `Last-Event-ID`：非负十进制整数；格式非法返回 `422 invalid_request`（`field_errors: ["last-event-id"]`）。
  - 查询参数 `?after_seq=<int>`（无 `Last-Event-ID` 时兜底；同时存在以 `Last-Event-ID` 优先），默认 `0`。
  - 查询参数 `?follow=<bool>`（默认 `true`；`false` 仅补发 `seq > cursor` 已持久化事件后立即闭合，供集成测试确定性断言）。
- **响应头与 SSE 帧格式**：
  - `Content-Type: text/event-stream; charset=utf-8`、`Cache-Control: no-cache`、`X-Accel-Buffering: no`、`X-Trace-ID: <trace_id>`。
  - 首行 `retry: 2000\n\n`；按 `seq ASC` 输出：
    ```text
    id: <seq>
    event: <event_type>
    data: {"seq":<seq>,"event_type":"<event_type>","node_name":"...","payload":{...},"trace_id":"...","created_at":"...Z"}

    ```
  - **连接闭合策略**：每次短查询后立即释放数据库连接；若补发后运行已处终态（`SUCCEEDED`/`FAILED`/`CANCELLED`）或 `follow=false` 则立即关闭流；否则按 `PILOT_SSE_POLL_INTERVAL_MS`（默认 `500ms`）短轮询并最长在 `PILOT_SSE_MAX_STREAM_SECONDS`（默认 `15s`）发送 `: keepalive\n\n` 后优雅结束，由原生 `EventSource` 自动携带最新 `Last-Event-ID` 无损重连。

### 5.3 `run_events.event_type` 与 `payload` 白名单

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

### 5.4 `W15 GET /web/runs/{run_id}` 与 `W04` 挂载契约（`T20-FE`，`P3-R4`）

- **路由与模板**：`GET /web/runs/{run_id}`（cookie `pilot_access_token` 或 Bearer JWT 鉴权，复用 `read_run_detail(...)` 用例）；模板新增 `src/pilot/web/templates/runs/detail.html`（继承 `base.html`，复用 `static/app.css` 与 `static/app.js`）。
- **Jinja2 Context 契约**：`actor`、`run`（同 `GET /v1/runs/{run_id}`）、`events`（首屏直出全量有序 `run_events`，无 JS 亦可完整阅读）、`links`（`{"opportunity": ..., "sse_events": ..., "api_run": ...}`）。
- **前端渐进增强（`static/app.js`）**：非终态（`data-run-terminal="false"`）时挂载原生 `new EventSource(sseUrl)` 动态追加 `seq > lastSeq` 事件；不引入第三方构建链或前端框架。
- **`W04` 入口集成**：`GET /v1/quotes/{quote_id}` 的 `review_progress.current_round` 增量返回可选字段 `run_id` 与 `run_status`；`templates/opportunities/detail.html` 当 `current_round.run_id` 存在时展示运行状态徽标与「查看工作流时间线」跳转链接 `/web/runs/{{ current_round.run_id }}`；`D04/D05` 继续延后。

---

## 模块 6 · `CCR-P3-12` 幂等、错误码与 P3 审计白名单扩展

### 6.1 `Idempotency-Key` 增量行

| 端点 | 是否必须 | `operation` | `route`（模板） | `resource_id` | 行为 |
|---|---|---|---|---|---|
| `POST /v1/quotes/{quote_id}/reviews/cancel` | 必须 | `quote.cancel_review` | `/v1/quotes/{quote_id}/reviews/cancel` | `quote_id` | 同键同参重放返回缓存 200；异参 `409 idempotency_conflict` |
| `POST /v1/reviews/callbacks` | 无需（用 body `event_key`） | — | — | — | 通过 `inbox(tenant_id, event_key)` 实现等价去重与重放计数 |

### 6.2 公共错误码与内部失败短码

- 既有公共 HTTP 错误码完全保持不变；`GET /v1/runs/{run_id}/events` 中 `Last-Event-ID` 格式非法复用 `errors.invalid_request(("last-event-id",))`（`422`）。
- 内部错误/任务失败短码（仅写入 `jobs.last_error_code` / `workflow_runs.error_code` / `run_events.payload.error_code`）：
  `graph_version_mismatch`、`interrupt_mismatch`、`lease_lost`、`member_inactive_or_conflict`、`checkpoint_missing`、`form_validation_failed`、`db_unavailable`。

### 6.3 `audit_events` 白名单扩展（`src/pilot/application/audit.py`）

严格遵循 `02-P2-sales-loop.md` §7.3 禁止清单（永不写入客户原话、`reason` 明文、令牌、文件路径，`details` 序列化 `<= 4096B`）：

| `action` | 触发时机 | `resource_id` | `details` 允许字段与类型 |
|---|---|---|---|
| `workflow.started` | Worker 首次启动 `sales_review` 图 | `run_id` | `round_id: str`, `quote_id: str`, `quote_rev: int`, `attempt_no: int`, `graph_version: str` |
| `workflow.waiting` | 图在 `wait_for_review` 暂停并将 `workflow_runs` 置 `WAITING` | `run_id` | `round_id: str`, `quote_id: str`, `quote_rev: int`, `required_roles: str_list` |
| `workflow.resumed` | `WORKFLOW_RESUME` 通过 `interrupt_id` 核验并恢复图执行 | `run_id` | `round_id: str`, `outcome: str`, `attempt_no: int` |
| `workflow.succeeded` | 图恢复完成并汇合落账 | `run_id` | `round_id: str`, `outcome: str` |
| `workflow.cancelled` | 销售主动撤回或 E07 修订取消活动运行 | `run_id` | `round_id: str`, `quote_id: str`, `quote_rev: int`, `cause: str` |
| `workflow.failed` | 不可恢复阻断或死信导致运行 `FAILED` | `run_id` | `round_id: str`, `error_code: str`, `attempt: int` |
| `workflow.reconciled` | 对账循环实际修补了一处运行/发件箱/过期缺口 | `run_id` | `round_id: str`, `repair_kind: str` |
| `review.callback_ignored` | `POST /v1/reviews/callbacks` 拦截旧版本/已关轮次/过期迟到回调并落 `inbox(IGNORED)` | `task_id` | `event_key: str`, `quote_rev: int`, `round_no: int`, `ignore_reason: str` |
| `job.dead_lettered` | 任务达 `max_attempts` 或不可重试进入 `DEAD_LETTER` | `job_id` | `kind: str`, `run_id: str`, `attempt: int`, `error_code: str` |
| `job.replayed` | `pilot worker replay-dlq` 人工回放死信任务 | `job_id` | `kind: str`, `run_id: str`, `previous_attempt: int` |

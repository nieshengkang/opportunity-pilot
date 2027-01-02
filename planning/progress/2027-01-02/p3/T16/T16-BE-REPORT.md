# T16-BE 切片交付报告

- **任务 / 切片**：`T16` / `T16-BE`（P3 唯一依赖与 `0004` 迁移窗口、租约任务队列、`inbox`/`outbox` 与 Worker/DLQ CLI）
- **日期**：2027-01-02
- **工作树**：`C:\Users\Lenovo\orca\workspaces\opportunity-pilot\t16-be`
- **分支 / 提交**：`feat/p3-t16-be` @ `a8637b1`（基线 `origin/feat/w1-p0-p1` @ `d0ab7c5`）

## 1. 修改文件清单（严格 `T16-BE` 白名单，11 个文件）

1. `pyproject.toml`、`uv.lock`：P3 唯一依赖窗口，加入 `langgraph>=1.0,<2`（锁定 `1.3.6`）与 `langgraph-checkpoint-postgres>=2.0,<4`（锁定 `3.3.1`），共解析 70 个包且 `uv lock --check` 通过。
2. `src/pilot/config.py`：补齐 5 项 `PILOT_*` 默认配置（`job_lease_seconds=30`、`job_max_attempts=3`、`job_retry_base_seconds=2`、`sse_poll_interval_ms=500`、`sse_max_stream_seconds=15`）。
3. `src/pilot/application/audit.py`：补齐 P3 契约 10 项 `AUDIT_ACTIONS` 白名单（`workflow.started`、`workflow.waiting`、`workflow.resumed`、`workflow.succeeded`、`workflow.cancelled`、`workflow.failed`、`workflow.reconciled`、`review.callback_ignored`、`job.dead_lettered`、`job.replayed`），保持 fail-closed 校验。
4. `src/pilot/adapters/tables.py`、`migrations/versions/0004_p3_workflow_reliability.py`：`down_revision = "0003_p2_sales_loop"`；创建隔离 Schema `langgraph_ckpt`（`downgrade` 时 `DROP SCHEMA IF EXISTS langgraph_ckpt CASCADE`）及 `public` 下 6 张新表（`workflow_runs`、`run_events`、`jobs`、`inbox`、`outbox`、`review_task_forms`），`inbox.event_key` 为 `varchar(320)`，所有指向父表外键统一 `ON DELETE CASCADE`。
5. `src/pilot/adapters/workflow_store.py`：纯 SQLAlchemy Core 适配器，落地 `db_clock`（`SELECT clock_timestamp()`）、`workflow_runs`/`run_events`（递增 `seq` 与白名单校验）、`jobs` 原子领取（`FOR UPDATE SKIP LOCKED`）、`claim_epoch` 栅栏续租/结单/退避/死信、过期租约扫描与 DLQ 重置、`inbox`/`outbox` 与 `review_task_forms` upsert。
6. `src/pilot/application/jobs.py`：事务性应用用例（`claim_job`、`renew_lease`、`finish_job_succeeded`、`fail_claimed_job`、`reconcile_expired_leases`、`replay_dead_letter_job`、`record_inbox_event`、`enqueue_outbox_event`），遵循 §4.1 `review_rounds -> workflow_runs -> jobs` 单调锁序，遇过期 `claim_epoch` 抛 `LeaseLostError` 回滚；自动锚定 `memberships` 写入审计。
7. `src/pilot/worker/__init__.py`、`src/pilot/worker/runner.py`：`WorkerRunner`（`process_one`、`run_reconcile`、`run_once`、`run_forever` 优雅响应 `SIGINT`/`SIGTERM`），内置 `OUTBOX_DISPATCH` 处理器并对未挂载的图节点保持 fail-closed（留待 T17）。
8. `src/pilot/cli.py`：保留 `pilot seed`，新增 `pilot worker`（`--once`、`--reconcile`/`--no-reconcile`、`--poll-interval`、`--worker-id`、`--max-jobs`）与 `pilot worker replay-dlq --tenant --job-id [--actor]`（缺失退出码 `2`，非死信或轮次已终结/取消退出码 `3`）。

## 2. 红线与纯度验证

- `src/pilot/domain/**` 零改动，AST 纯度检查保持零外部框架导入。
- 未修改 `migrations/versions/0001*`–`0003*`、`src/pilot/web/**`、`.env.example`、`docs/**`、`WORK_STATE.md`、`planning/ISSUE_CATALOG.csv` 等禁止路径。

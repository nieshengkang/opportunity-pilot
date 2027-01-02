# PR #11 独立只读盲审报告（t16-blind-review）

- **审查对象**：[PR #11](https://github.com/nieshengkang/opportunity-pilot/pull/11)（`feat/p3-t16` @ `072477a2e57ea4090adbff9fcb07907291d943e7` → `origin/feat/w1-p0-p1`）
- **审查角色**：独立只读 Senior Code Reviewer（`research` 子智能体 `4290424c-c16c-4fbd-a097-f4a82d6a7d00`，隔离只读工作树 `C:\Users\Lenovo\orca\workspaces\opportunity-pilot\t16-blind-review`）

---

## 0. 结论总览与合并建议

| 分级 | 数量 | 摘要 |
|---|---:|---|
| **Blocking** | **0** | 无阻断合并缺陷 |
| **High** | **0** | 无高风险越界、契约冲突或安全/防脑裂缺口 |
| **Medium** | **3** | 非阻断细节：2 项留交 `T17`–`T19` 挂载 `OUTBOX_DISPATCH`/DLQ 重放并发时留意，1 项为既有存量适配器导入提醒 |
| **Passed** | **5 大项** | 白名单与 2 行批准范围、依赖与 `0004`/`tables.py` 契约、配置/审计白名单/边界、`FOR UPDATE SKIP LOCKED` 与 `claim_epoch` 防脑裂 + `clock_timestamp()` + CLI、测试真实性与离线全检/编码/链接 |

- **合并建议**：**`建议合并`** —— PR #11 严格遵守 `T16` 白名单与已批复范围，`pyproject.toml`/`uv.lock`、`0004_p3_workflow_reliability.py`、`tables.py`、`config.py`、`audit.py`、`workflow_store.py`、`jobs.py`、`worker/`、`cli.py` 与冻结契约逐项对齐，只读工作区离线门禁全绿、编码与链接完整无误。

---

## 1. 独立分级发现清单

### Blocking / High
- **无（0 项）**。

### Medium（非阻断，留交后续任务对齐/留意）

1. **`fail_claimed_job` / `_apply_dead_letter_run_and_audits` 对关联 `workflow_runs` 的状态联动未区分 `job.kind` 与 `WAITING` 态**（`src/pilot/application/jobs.py:250, 332-351`）：
   - `fail_claimed_job` 在 `job` 转入 `RETRYABLE` 时，仅当 `run_row.status == "RUNNING"` 才调用 `transition_workflow_run(..., "schedule_retry")`，但随后对**所有** `ACTIVE_WORKFLOW_RUN_STATUSES`（含 `QUEUED`、`WAITING`、`RETRYABLE`）均无条件调用 `workflow_store.mark_workflow_run_retryable(...)`。
   - 依 `03-P3-workflow.md` §1.4(1)，仅 `RUNNING -> RETRYABLE` 合法；若 `T17`–`T19` 中发卡 `OUTBOX_DISPATCH`（携带 `run_id`）在 `workflow_runs.status == 'WAITING'` 期间发生瞬态失败，当前逻辑会把 `WAITING` 覆写为 `RETRYABLE`（且若耗尽重试转 `DEAD_LETTER`，`jobs.py:250` 也会将 `WAITING` 置为 `FAILED`）。建议后续 `T17`/`T18` 在挂载真实业务 `OUTBOX_DISPATCH`（如 `CARD_DISPATCH_SIM`）时限制仅工作流执行类任务或 `RUNNING` 态联动切换 `workflow_runs` 状态。
2. **`replay_dead_letter_job` 遇同 `dedupe_key` 已有活动任务时未映射 `IntegrityError` 为拒绝退出码 `3`**（`src/pilot/application/jobs.py:511`、`src/pilot/adapters/workflow_store.py:863-892`、`src/pilot/cli.py:98-103`）：
   - 若旧任务处于 `DEAD_LETTER` 期间同 `(tenant_id, dedupe_key)` 已重新入队并处于 `QUEUED`/`CLAIMED`/`RETRYABLE`，`reset_dlq_job_to_queued` 将旧任务置回 `QUEUED` 会命中 `uq_jobs_active_dedupe` 唯一索引报错 `IntegrityError`，`cli.py` 当前会以未捕获异常（退出码 `1`）而非 `ReplayJobRejectedError`（退出码 `3`）退出。可后续在 `replay_dead_letter_job` 中预检或捕获唯一约束冲突转为 `ReplayJobRejectedError`。
3. **`adapters/` 既有存量跨层导入提醒**（`src/pilot/adapters/artifact_store.py:17`）：
   - 本 PR 新增的 `src/pilot/adapters/workflow_store.py` 严格只导入 `pilot.adapters.tables`、`pilot.domain.states` 与 `pilot.domain.workflow`，未导入任何 `application`/`api`/`web`/`worker`；仅既有非 T16 文件 `src/pilot/adapters/artifact_store.py:17` 仍存在 `from pilot.application.errors import unavailable`（本 PR 未触碰禁止范围，保持零改动）。

---

## 2. Passed 核验明细与命令实证

### 2.1 Scope & Whitelist Audit
- `git -C C:\Users\Lenovo\orca\workspaces\opportunity-pilot\t16-blind-review diff --name-status origin/feat/w1-p0-p1..HEAD`（基线 `072477a2e57ea4090adbff9fcb07907291d943e7`）：共 **17** 个文件：
  - `T16-BE`（11 个）：`pyproject.toml`、`uv.lock`、`migrations/versions/0004_p3_workflow_reliability.py`、`src/pilot/adapters/tables.py`、`src/pilot/adapters/workflow_store.py`、`src/pilot/application/audit.py`、`src/pilot/application/jobs.py`、`src/pilot/cli.py`、`src/pilot/config.py`、`src/pilot/worker/__init__.py`、`src/pilot/worker/runner.py`。
  - `QA-T16`（5 个）：`tests/unit/test_p3_jobs_unit.py`、`tests/integration/test_p3_jobs_outbox.py`、`planning/progress/2027-01-02/p3/T16/{QA-T16-REPORT.md,T16-BE-REPORT.md,VERIFICATION.md}`。
  - 人工 CTO 批复例外（1 个）：`tests/integration/test_p2_requirements.py` 经 `git diff origin/feat/w1-p0-p1..HEAD -- tests/integration/test_p2_requirements.py` 核验，**严格仅变更第 1748 与 1851 行**（`alembic upgrade head` → `alembic upgrade 0003_p2_sales_loop`）。
- 禁止目录/文件零提交变更：`WORK_STATE.md`、`README.md`、`planning/ISSUE_CATALOG.csv`、`migrations/versions/0001*`–`0003*`、`src/pilot/web/**`、`src/pilot/domain/**`、`docs/**`、`.env.example`、`.github/**`、`scripts/**` 均未修改（`git status --short` 所见 `scripts/*.ps1` 与 `scripts/*.bat` 为 Windows 检出 CRLF 工作区差异，`git diff --ignore-cr-at-eol --stat` 为空）。

### 2.2 Contract & Code Audit
- **`pyproject.toml` & `uv.lock`**：`pyproject.toml:10-11` 仅新增 `langgraph>=1.0,<2`（锁定 `1.3.6`）与 `langgraph-checkpoint-postgres>=2.0,<4`（锁定 `3.3.1`）；`pyproject.toml:49-51` `[tool.mypy]` `strict = true` 保持不变。
- **`0004_p3_workflow_reliability.py` & `tables.py`**：
  - `revision = "0004_p3_workflow_reliability"`、`down_revision = "0003_p2_sales_loop"`（`0004_p3_workflow_reliability.py:7-8`）。
  - `upgrade()` 执行 `CREATE SCHEMA IF NOT EXISTS langgraph_ckpt`（`:20`）；`downgrade()` 逆序删除 6 表及索引后执行 `DROP SCHEMA IF EXISTS langgraph_ckpt CASCADE`（`:347-370`）。
  - `workflow_runs`、`run_events`、`jobs`、`inbox`（`event_key` 为 `varchar(320)`）、`outbox`、`review_task_forms` 全部列、默认值、PK/UNIQUE/CHECK/部分索引与 `03-P3-schema.md` §4.1–4.6 一致；所有指向父表（`tenants`、`quotes`、`review_rounds`、`review_tasks`、`workflow_runs`）的外键均定义 `ON DELETE CASCADE`；`tables.py:779-1119` 与 `0004` 100% 一致。
- **`src/pilot/config.py:36-40`**：5 项 `PILOT_*` 默认配置（`job_lease_seconds=30`, `job_max_attempts=3`, `job_retry_base_seconds=2`, `sse_poll_interval_ms=500`, `sse_max_stream_seconds=15`）及下界校验与 `03-P3-schema.md` §5 完全一致。
- **`src/pilot/application/audit.py:121-174`**：10 项 P3 `AUDIT_ACTIONS`（`workflow.started` / `waiting` / `resumed` / `succeeded` / `cancelled` / `failed` / `reconciled`、`review.callback_ignored`、`job.dead_lettered`、`job.replayed`）键名与类型与 `03-P3-workflow.md` §6.3 一致，`validate_details` 保持 fail-closed。
- **`workflow_store.py`、`jobs.py`、`worker/runner.py`、`cli.py`**：
  - `claim_next_job`（`workflow_store.py:608-652`）使用 `FOR UPDATE SKIP LOCKED` 与 `clock_timestamp()`；`renew_job_lease` / `complete_job` / `schedule_job_retry` / `dead_letter_job` 均带 `status = 'CLAIMED' AND claim_epoch = :expected_claim_epoch` 栅栏并在 `rowcount == 0` 时由 `jobs.py` 抛 `LeaseLostError` 回滚事务；
  - 所有租约、退避、过期与更新时间戳均使用 PostgreSQL `clock_timestamp()`（`db_clock` / SQL 内联 `clock_timestamp()`）；
  - `fail_claimed_job`（`jobs.py:314-318`）、`reconcile_expired_leases`（`jobs.py:400-404`）与 `replay_dead_letter_job`（`jobs.py:463-485`）严格遵循 §4.1 `review_rounds -> workflow_runs -> jobs` 单调锁序；
  - `cli.py:18-24, 98-103` 限定连接本机 PostgreSQL 且设 `hide_parameters=True`（无凭据泄露），`replay-dlq` 返回退出码 `0`（成功）/ `2`（缺失）/ `3`（非 `DEAD_LETTER` 或关联轮次非 `PENDING`/运行终态）。

### 2.3 Tests, Offline Checks, Encoding & Links
- **测试真实性**：
  - `tests/unit/test_p3_jobs_unit.py`（5 项）：覆盖配置边界、10 项审计白名单正反向拦截、27 表元数据及 `ON DELETE CASCADE`/`varchar(320)`、CLI 参数解析与领域层 AST 纯度；
  - `tests/integration/test_p3_jobs_outbox.py`（5 项）：含真实隔离库 `0004` `upgrade head -> downgrade -1 -> upgrade head -> alembic check` 与 `PostgresSaver` 在 `langgraph_ckpt` 跨连接断点恢复、P2 清理模式级联删除、`Barrier(2)` 并发 `SKIP LOCKED` 领取与过期 `claim_epoch` 回滚、真实子进程 `pilot.cli worker replay-dlq`（`2`/`3`/`0`）与 `worker --once`、`inbox(320)`/`outbox` 唯一性及审计 fail-closed 事务回滚，无虚假 Mock 替代 Postgres，且均在 `finally` 清理测试数据/临时库。
- **只读盲审工作区实测命令与输出（退出码均 0）**：
  - `python -I -B -X utf8 scripts/check_project.py` → `校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 93 项`
  - `uv lock --check` → `Using CPython 3.12.14` / `Resolved 70 packages in 1ms`
  - `ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` → `All checks passed!`
  - `ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` → `89 files already formatted`
  - `mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` → `Success: no issues found in 89 source files`
  - `pytest -q -m "not postgres"` → `271 passed, 165 deselected in 10.31s`
- **编码与链接核验**：
  - 17/17 变更文件全部为 **UTF-8 无 BOM + 纯 LF + 0 冲突标记**；
  - `planning/progress/2027-01-02/p3/T16/{QA-T16-REPORT.md,T16-BE-REPORT.md,VERIFICATION.md}` 全部 **9/9** 本地 Markdown 链接均解析到存在文件。

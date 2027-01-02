# T16 合并与核销记录（PR #11 → `feat/w1-p0-p1`）

- **任务编号**：`T16`（Wave 04 / P3 第二项 · 实现 `jobs`/`inbox`/`outbox`、租约防脑裂、失败重试与死信回放、P3 唯一依赖与 `0004` 迁移窗口 · 后端 · 2 人日）
- **合并请求**：[PR #11](https://github.com/nieshengkang/opportunity-pilot/pull/11)（`feat/p3-t16` @ `111c3a5ca984498ea23bc3d4531c3deea098819b` → `feat/w1-p0-p1`）
- **人工审批**：
  - 人工 CTO 明确批准在 PR #11 中将 `tests/integration/test_p2_requirements.py` 第 1748 与 1851 行的 `alembic upgrade head` 适配为 `alembic upgrade 0003_p2_sales_loop`（保持其余 P1/P2 测试零修改）；
  - 人工 CTO 审阅 [BLIND-REVIEW-PR11-R1.md](BLIND-REVIEW-PR11-R1.md)（`建议合并`，`0 Blocking / 0 High / 3 Medium`）及全套验证证据后，明确批准合并 PR #11 入 `feat/w1-p0-p1` 并核销 `T16 DONE`（累计 **16/60**，26.7%），同时准备交接新对话开启 **`T17`**（暂不合入 `develop`，未发布 `main`，`OD-01`/`OD-02` 保持 `OPEN`）。
- **PR #11 合并提交（新基线 `VERIFIED_BASELINE`）**：`2982b9ea07c9792bb9d7b7a0bed25833256cadff`（简写 `2982b9e`）
- **分支清理**：远端 `feat/p3-t16` 已于合并后清理。
- **合入后远端 CI 核验**：
  - Workflow Run：[`53292670706`](https://github.com/nieshengkang/opportunity-pilot/actions/runs/53292670706)（`nieshengkang/opportunity-pilot`，`headSha = 2982b9ea07c9792bb9d7b7a0bed25833256cadff`，`event = push`）
  - 终态：`completed` / `success`
  - Jobs：`governance-check`（ID `165040438359`，`9s`，`completed / success`）、`backend`（ID `165040501786`，`completed / success`，含 `uv lock --check`、`ruff`/`mypy`、离线单测、`alembic upgrade head`/`check`、双次幂等播种与 `pytest -q -m postgres`）
- **全套证据索引**：
  - 后端切片报告：[T16-BE-REPORT.md](T16-BE-REPORT.md)（11 个白名单文件：`pyproject.toml`/`uv.lock`、`0004` 迁移、`tables.py`、`config.py`、`audit.py`、`workflow_store.py`、`jobs.py`、`worker/`、`cli.py`）
  - QA 与验收报告：[QA-T16-REPORT.md](QA-T16-REPORT.md)、[VERIFICATION.md](VERIFICATION.md)（离线 `271 passed` +5 单测、全量真库 `436 passed` +5 真库集成测试、`alembic check` 零差异、`verify_postgres.py` `165 passed`）
  - 异源独立盲审：[BLIND-REVIEW-PR11-R1.md](BLIND-REVIEW-PR11-R1.md)（`建议合并`，`0 Blocking / 0 High / 3 Medium`）
- **留交后续任务（`T17–T19`）对齐的 3 项非阻断观察（源自盲审 R1）**：
  1. `T17`/`T18` 挂载真实 `OUTBOX_DISPATCH`（如 `CARD_DISPATCH_SIM`）时，在 `fail_claimed_job` / `_apply_dead_letter_run_and_audits`（`src/pilot/application/jobs.py:250, 332-351`）中限制仅工作流执行类任务或 `RUNNING` 态才联动切换 `workflow_runs` 状态，避免 `WAITING` 态期间发卡失败误覆写 `workflow_runs.status` 为 `RETRYABLE`/`FAILED`；
  2. 后续可在 `replay_dead_letter_job`（`src/pilot/application/jobs.py:511`）预检或捕获 `uq_jobs_active_dedupe` 唯一约束冲突并映射为 `ReplayJobRejectedError`（CLI 退出码 `3`）；
  3. 既有非 T16 文件 `src/pilot/adapters/artifact_store.py:17` 仍存在跨层导入 `pilot.application.errors.unavailable`（本任务未越界修改，留待后续清理窗口顺带解耦）。
- **台账更新与下一步**：
  - `planning/ISSUE_CATALOG.csv`：`T16` 核销为 `DONE`（`pr_or_evidence = planning/progress/2027-01-02/p3/T16/VERIFICATION.md`），累计 **16/60**（26.7%）；`T17` 标记为 `READY`；`T18–T20` 保持 `BACKLOG`。
  - `README.md`：同步进度为 `16/60`（26.7%）。
  - `WORK_STATE.md`：`STATE_VERSION` 升至 `2.11`，`VERIFIED_BASELINE` 更新为 `2982b9e`。

**实接 / 替身 / 待接入声明**：PR #11 合并、`feat/w1-p0-p1` @ `2982b9e` 远端 CI `53292670706` 全绿、`langgraph==1.3.6` / `langgraph-checkpoint-postgres==3.3.1` 依赖锁仓、迁移 `0004`、`langgraph_ckpt` 隔离 Schema 与 `PostgresSaver` 跨连接断点恢复、6 张 `public` 表、`jobs`/`inbox`/`outbox`、`claim_epoch` 防脑裂、`pilot worker --once`/`replay-dlq` 真实子进程 CLI 与全量 436 项真库回归均为**实接**；P2 演示目录/合成价表（`OD-02` OPEN）与本地文件存储为**替身**；`WORKFLOW_START`/`WORKFLOW_RESUME` 图执行器、`Send` 多角色表单图、回调去重端点、`GET /v1/runs/{run_id}`、SSE 与 `W15`（`T17–T20`）仍为**待接入**（交接新对话首先推进 `T17`）。

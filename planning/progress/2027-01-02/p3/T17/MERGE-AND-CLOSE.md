# T17 合并与核销记录（PR #12 → `feat/w1-p0-p1`）

- **任务编号**：`T17`（Wave 04 / P3 第三项 · 接入持久化 `PostgresSaver`，封装运行启动、中断、恢复与运行详情查询 `GET /v1/runs/{run_id}` · 后端 · 2 人日）
- **合并请求**：[PR #12](https://github.com/nieshengkang/opportunity-pilot/pull/12)（`feat/p3-t17` @ `a21bc03b209956fcfad6105b1785ee4284820a65` → `feat/w1-p0-p1`）
- **人工审批**：
  - 人工 CTO 明确要求在 T17 对齐 `BLIND-REVIEW-PR11-R1.md` 两项 `jobs.py` 留交（`QUEUED`/`WAITING` 态非工作流发卡任务失败不覆写 `workflow_runs`、`replay_dead_letter_job` 活动键冲突映射退出码 `3`）；
  - 人工 CTO 审阅 [BLIND-REVIEW-PR12-R2.md](BLIND-REVIEW-PR12-R2.md)（**`建议合并`**，`0 Blocking / 0 High / 0 Medium / 0 Low`）及全套验证证据后，明确批准合并 PR #12 入 `feat/w1-p0-p1`（暂不合入 `develop`，未发布 `main`，`OD-01`/`OD-02` 保持 `OPEN`）。
- **PR #12 合并提交（新基线 `VERIFIED_BASELINE`）**：`e3c64086129ac3b18836bd1f06e059f40f43cf27`（简写 `e3c6408`）
- **分支清理**：远端 `feat/p3-t17` 已于合并后自动删除。
- **合入后远端 CI 核验**：
  - Workflow Run：[`53303896008`](https://github.com/nieshengkang/opportunity-pilot/actions/runs/53303896008)（`nieshengkang/opportunity-pilot`，`headSha = e3c64086129ac3b18836bd1f06e059f40f43cf27`，`event = push`）
  - 终态：`completed` / `success`
  - Jobs：`governance-check`（ID `165075680852`，`7s`，`completed / success`）、`backend`（ID `165075738843`，`completed / success`，含 `uv lock --check`、`ruff`/`mypy`、离线单测、`alembic upgrade head`/`check`、双次幂等播种与 `pytest -q -m postgres`）
- **全套证据索引**：
  - 后端切片报告：[T17-BE-REPORT.md](T17-BE-REPORT.md)（11 个文件：`checkpointer.py`、`workflow_store.py`、`workflows/`、`application/runs.py`、`application/reviews.py`、`application/jobs.py`、`api/runs.py`、`api/reviews.py`、`api/main.py`、`worker/runner.py`）
  - QA 与验收报告：[QA-T17-REPORT.md](QA-T17-REPORT.md)、[VERIFICATION.md](VERIFICATION.md)（离线 `276 passed` +5 单测、全量真库 `447 passed` +6 真库集成测试、`alembic check` 零差异、`verify_postgres.py` `171 passed`）
  - 独立只读盲审：[BLIND-REVIEW-PR12-R1.md](BLIND-REVIEW-PR12-R1.md)（R1 发现 2 Medium / 6 Low，均已在 `bb0f1d1` 与 `66d0bf8` 收口）、[BLIND-REVIEW-PR12-R2.md](BLIND-REVIEW-PR12-R2.md)（R2 **`建议合并`**，`0 Blocking / 0 High / 0 Medium / 0 Low`）
- **留交后续任务（`T18–T20`）的 2 项非阻断观察（源自盲审 R2）**：
  1. `src/pilot/web/routes.py:975-984`（`T17` 禁止目录）：`/web` 端调用 `submit_review` 暂未透传 `job_max_attempts=settings.job_max_attempts`（回落默认 `3`），留交 `T20` 或后续授权切片对齐；
  2. 若 `T18`/`T19` 后续拟将 `OUTBOX_DISPATCH` 与 `workflow_runs`（含 `RUNNING`/`RETRYABLE` 及 `jobs.py:546` DLQ 重放重开 `FAILED` 运行）彻底解耦，须经人工 CTO 批准同步调整 `tests/integration/test_p3_jobs_outbox.py:695-779`。
- **台账更新与下一步**：
  - `planning/ISSUE_CATALOG.csv`：`T17` 核销为 `DONE`（`pr_or_evidence = planning/progress/2027-01-02/p3/T17/VERIFICATION.md`），累计 **17/60**（28.3%）；`T18` 标记为 `READY`；`T19–T20` 保持 `BACKLOG`。
  - `README.md`：同步进度为 `17/60`（28.3%）。
  - `WORK_STATE.md`：`STATE_VERSION` 升至 `2.12`，`VERIFIED_BASELINE` 更新为 `e3c6408`。

**实接 / 替身 / 待接入声明**：PR #12 合并、`feat/w1-p0-p1` @ `e3c6408` 远端 CI `53303896008` 全绿、`PostgresSaver` 在 `langgraph_ckpt` 隔离持久化、`sales_review` 图骨架中断与双 OS 进程重启恢复、短脉冲会话级 `pg_try_advisory_lock` 与 `WAITING` 零持锁、E08 送审同事务协同、`GET /v1/runs/{run_id}` C1 权限与脱敏及全量 447 项真库回归均为**实接**；P2 演示目录/合成价表（`OD-02` OPEN）、本地文件存储与 `CARD_DISPATCH_SIM` 发卡事件为**替身**；`Send` 多角色隔离表单（`T18`）、销售撤回与 `POST /v1/reviews/callbacks` 回调去重及 `C05`/`C06` 对账循环（`T19`）、SSE 与 `W15` 时间线页（`T20`）仍为**待接入**（交接新对话首先推进 `T18`）。

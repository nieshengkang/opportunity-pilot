# T17 独立只读盲审报告（R2 · `t17-blind-review`）

- **审查对象**：`feat/p3-t17` @ `66d0bf8cb33738359ed7f1246cbafb5d3892c159`（已合入 `feat/p3-t17-be` @ `bb0f1d1`）vs `origin/feat/w1-p0-p1` @ `6558442`
- **审查角色**：独立只读 Senior Code Reviewer（`research` 子智能体 `88956031-a197-4759-a8dc-1a62471f7a29`，隔离只读工作树 `C:\Users\Lenovo\orca\workspaces\opportunity-pilot\t17-blind-review`）
- **增量复审范围**：`4a086af..66d0bf8`（10 个文件，`+325 / -58`）；全量变更 `origin/feat/w1-p0-p1..HEAD` 共 **17** 个文件（归档本报告后共 **18** 个文件）

---

## 0. R2 结论总览与合并建议

| 分级 | 数量 | 摘要 |
|---|---:|---|
| **Blocking** | **0** | 无阻断缺陷 |
| **High** | **0** | 无高风险越界、契约违背、安全/锁序或脑裂缺陷 |
| **Medium** | **0** | R1 的 M1、M2 均已按契约与既有测试边界准确收口，无回归 |
| **Low** | **0** | R1 的 L1–L6 均已收口；仅保留 2 项跨任务留交提醒（非本轮缺陷） |
| **Passed** | **R1 全项复核 + 6 项离线门禁实测全绿** | M1/M2/L1–L6 逐项验证通过、白名单与编码/链接全绿、`ruff`/`mypy`/`pytest -m "not postgres"` 实测通过 |

- **合并建议**：**`建议合并`**（`0 Blocking / 0 High / 0 Medium / 0 Low`）。

---

## 1. R1 发现项（M1、M2、L1–L6）逐项核销明细

| 编号 | 核销状态 | 精确代码与依据验证 |
|---|---|---|
| **M1** | **已修复（Passed）** | `src/pilot/application/runs.py:520-539`：在 `_validate_checkpoint_ownership` 通过后，若 `snap.next and not pending_ids`，调用 `graph.invoke(None, config=cfg)` 从预中断检查点续跑至 `collect_forms_and_wait` 的 `interrupt(...)`，校验 `len(interrupt_ids) == 1` 并刷新 `checkpoint_ref`；仅在 `not snap.next` 或 `len(pending_ids) > 1` 时抛 `interrupt_mismatch`。已由 `tests/integration/test_p3_persistence.py:1110-1169`（真实 PostgreSQL `interrupt_before=["collect_forms_and_wait"]`）覆盖。 |
| **M2** | **已对齐收口（Passed）** | 直接核验两份权威依据：① `planning/progress/2027-01-02/p3/T16/MERGE-AND-CLOSE.md:19` 明文写「限制仅工作流执行类任务或 `RUNNING` 态才联动切换 `workflow_runs` 状态，避免 `WAITING` 态期间发卡失败误覆写」；② 禁止修改的既有 T16 集成测试 `tests/integration/test_p3_jobs_outbox.py:695-779` 显式构造 `run_status="RUNNING"` + `kind="OUTBOX_DISPATCH"` 并断言第 1 次失败 `run1.status == "RETRYABLE"`、第 2 次死信 `run2.status == "FAILED"`。当前 `src/pilot/application/jobs.py:263-269` 在 `_apply_dead_letter_run_and_audits` 屏蔽了 `QUEUED` 与 `WAITING`（保留 `RUNNING`/`RETRYABLE` 兼容 T16），`fail_claimed_job` 仅允许 `RUNNING -> RETRYABLE`（不覆写 `QUEUED`/`WAITING`），且新增 `QUEUED` 态发卡死信不覆写 `workflow_runs` 的真库测试（`test_p3_persistence.py:1203-1234`）。 |
| **L1** | **已修复（Passed）** | `src/pilot/adapters/checkpointer.py:134-146, 161, 211`：新增 `_unlock_safely`，连接已关闭/损坏时直接跳过，并在 `except psycopg.Error:` 中仅在 `conn.closed or conn.broken` 时吞掉以免掩盖主异常，健康连接上的真实 SQL 错误仍正常上抛。 |
| **L2** | **已修复（Passed）** | `src/pilot/application/runs.py:272-288, 520, 725`：`_validate_checkpoint_ownership` 强制要求 `channel_values` 为 `Mapping` 且 `graph_version == SALES_REVIEW_GRAPH_VERSION`（否则 `graph_version_mismatch`），并交叉校验 `tenant_id`/`run_id`/`round_id` 与 `run_row` 一致（否则 `interrupt_mismatch`），覆盖 `execute_workflow_start` 与 `execute_workflow_resume` 两条路径。 |
| **L3** | **已修复（Passed）** | `src/pilot/application/runs.py:673-684`：仅 `WorkflowRunStatus.SUCCEEDED` 调用 `mark_outbox_dispatched_by_event_key`；`CANCELLED` 与 `FAILED` 直接返回，不再触碰 outbox。 |
| **L4** | **已修复（Passed）** | `src/pilot/application/jobs.py:539-544`：仅 `getattr(exc.orig, "sqlstate", None) == "23505"`（psycopg3 标准 SQLSTATE 属性）映射为 `ReplayJobRejectedError`，其余 `IntegrityError` 原样上抛。 |
| **L5** | **已修复（Passed）** | `src/pilot/workflows/sales_review.py:71` 移除冗余 `if/else` 与未使用 `Interrupt` 导入；`src/pilot/worker/runner.py:84-166` 将 `settings=self.settings` 透传至 `default_handlers` 与 start/resume 工厂函数。 |
| **L6** | **已补齐（Passed）** | `tests/integration/test_p3_persistence.py:1094-1272` 补齐：商机易主前任 `sales owner` `404` / 新 owner `200`、半程检查点续跑进入 `WAITING`、崩溃后已达 `END` 补投影 `SUCCEEDED`、`OUTBOX_DISPATCH` 于 `QUEUED` 态失败不覆写 `workflow_runs`、Worker C1 成员停用拦截转 `FAILED(member_inactive_or_conflict)` 且在 `finally` 恢复成员态。 |

### 留交后续任务（`T18–T20`）的非阻断观察
1. `src/pilot/web/routes.py:975-984`（`T17` 禁止目录）：`/web` 端调用 `submit_review` 暂未透传 `job_max_attempts=settings.job_max_attempts`（回落默认 `3`），留交 `T20` 或后续授权切片对齐。
2. 若 `T18`/`T19` 后续拟将 `OUTBOX_DISPATCH` 与 `workflow_runs`（含 `RUNNING`/`RETRYABLE` 及 `jobs.py:546` DLQ 重放重开 `FAILED` 运行）彻底解耦，须经人工 CTO 批准同步调整 `tests/integration/test_p3_jobs_outbox.py:695-779`。

---

## 2. 只读盲审复跑实证（`t17-blind-review` 全部退出码 `0`）

- `python -I -B -X utf8 scripts/check_project.py` → `校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 93 项`
- `uv lock --check` → `Resolved 70 packages in 1ms`
- `ruff check --no-cache ...` → `All checks passed!`
- `ruff format --check --no-cache ...` → `96 files already formatted`
- `mypy --no-incremental ...` → `Success: no issues found in 96 source files`
- `pytest -p no:cacheprovider -q -m "not postgres"` → `276 passed, 171 deselected in 9.72s`
- 编码与链接：`17/17` 变更文件 UTF-8 无 BOM + 纯 LF + 0 冲突标记；报告本地 Markdown 链接全部有效。
- 真库复验见 [VERIFICATION.md](VERIFICATION.md)（`447 passed`、`alembic check` 零差异、`verify_postgres.py` `171 passed, 276 deselected`）。

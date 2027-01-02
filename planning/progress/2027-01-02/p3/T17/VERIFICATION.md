# T17 验收记录 · 2027-01-02（Wave 04 / P3 T17-BE + QA-T17）

[任务卡](../../../../../planning/issues/T17.md) · [人工裁决补充 P3-R1](../../../../../docs/01-prd/12-P3范围与规则人工裁决补充-v1.0.md) · [P3 数据库契约](../../../../../docs/03-database/03-P3-schema.md) · [P3 工作流契约](../../../../../docs/04-api/03-P3-workflow.md) · [T17 单元测试](../../../../../tests/unit/test_p3_runs_unit.py) · [T17 真实库集成测试](../../../../../tests/integration/test_p3_persistence.py) · [BE 切片报告](T17-BE-REPORT.md) · [QA 切片报告](QA-T17-REPORT.md)

**范围**　`T17` 按 `planning/issues/T17.md` 完成持久化 `PostgresSaver` 检查点隔离适配器（`search_path=langgraph_ckpt` + `dict_row`）、基础可恢复 `sales_review` 图骨架、会话级 `pg_try_advisory_lock` 短脉冲串行化与零等待持锁、E08 `POST /v1/quotes/{quote_id}/reviews` 同事务协同启动、`GET /v1/runs/{run_id}` 权限与脱敏查询，以及 `BLIND-REVIEW-PR11-R1.md` 两项 `jobs.py` 留交对齐。

## 1. 执行环境与隔离边界

| 项 | 值 |
|---|---|
| 工作区 | `C:\Users\Lenovo\orca\workspaces\opportunity-pilot\qa-t17`（分支 `feat/p3-t17`，已合入 `feat/p3-t17-be` @ `9b396c6`） |
| 基线 | `origin/feat/w1-p0-p1` @ `6558442` |
| Python / uv | CPython 3.12.14，uv（70 包锁定） |
| 数据库 | 本机 PostgreSQL 16（`127.0.0.1:55432`），`alembic current = 0004_p3_workflow_reliability (head)` |
| 环境加载 | 进程内存中从 `F:\study\opportunity-pilot\.env` 读取 `PILOT_*` 变量，未复制、未打印任何凭据 |

## 2. 验收条件 AC1–AC4 逐项核对

| AC | 核对结果 | 实测依据（测试用例与真实断言） |
|---|---|---|
| **AC1（`langgraph_ckpt` 隔离与 `alembic check` 零差异）** | 通过 | `test_checkpointer_params_isolation_and_secret_redaction` 与 `test_ac1_checkpointer_langgraph_ckpt_isolation_and_alembic_zero_diff` 在独立临时库验证 `setup_checkpointer()` 仅在 `langgraph_ckpt` 建 4 张内部表、`public` 保持精确 27 业务表 + `alembic_version`，且 `alembic check` 零差异。 |
| **AC2（E08 送审向后兼容扩展）** | 通过 | `test_ac2_e08_submit_enqueues_workflow_atomically_and_preserves_p2_contract` 验证 `POST /v1/quotes/{quote_id}/reviews` 返回 `201`、全部 P2 字段 + `run_id`/`thread_id`/`run_status="QUEUED"`、同事务落 `workflow_runs(QUEUED)`/`run_events(seq=1,'run.queued')`/`jobs(WORKFLOW_START)`、同步仅写 `review.submitted` 审计；既有 `tests/integration/test_p2_reviews.py` 零修改 100% 通过。 |
| **AC3（跨进程/跨实例重启恢复与零等待持锁）** | 通过 | `test_ac3_cross_process_restart_recovery_and_zero_waiting_advisory_locks` 通过两次独立 OS 子进程 `python -m pilot.cli worker --once` 实测启动挂起至 `WAITING`、`pg_locks` 零 advisory lock 残留、发卡失败不覆写 `WAITING`、外部持锁时非阻塞重试，以及重启新进程后凭原 `thread_id` 与 `live_interrupt_id` 恢复至 `SUCCEEDED(APPROVED)`；`test_ac3_interrupt_and_graph_version_mismatch_fail_closed_and_dlq_dedupe_conflict` 实测 `interrupt_mismatch` / `graph_version_mismatch` 均拦截转 `FAILED` 且 `replay-dlq` 活动键冲突返回退出码 `3`。 |
| **AC4（`GET /v1/runs/{run_id}` 权限与脱敏）** | 通过 | `test_run_detail_out_and_review_submitted_out_schemas` 与 `test_ac4_get_run_detail_permissions_and_strict_sanitization` 验证 `sales owner` 与在岗匹配角色的 `technical`/`finance` 返回 `200`（精确 21 键，零客户原话/金额/审批理由/`checkpoint_ref` 泄露），未登录 `401`、跨租户与无关成员 `404`、停用或改岗成员 `403`。 |

## 3. 必测命令精确输出（9/9 全部退出码 0）

```text
python -I -B -X utf8 scripts/check_project.py
  校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 93 项

uv lock --check
  Resolved 70 packages in 2ms

uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  All checks passed!

uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  96 files already formatted

uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  Success: no issues found in 96 source files

uv run --frozen pytest -q -m "not postgres"
  276 passed, 170 deselected in 11.26s

$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q
  446 passed in 201.65s (0:03:21)

uv run --frozen alembic check
  No new upgrade operations detected.

uv run --frozen python -X utf8 scripts/verify_postgres.py
  No new upgrade operations detected.
  新增 16 行，已有记录保持不变。
  新增 0 行，已有记录保持不变。
  170 passed, 276 deselected in 206.31s (0:03:26)
  隔离验证完成，临时数据库已清理。
```

## 4. 实接 / 替身 / 待接入声明与回滚方案

- **实接 / 替身 / 待接入声明**：`PostgresSaver` 在 `langgraph_ckpt` 隔离持久化、`sales_review` 图骨架中断与跨 OS 进程重启恢复、短脉冲会话级 `pg_try_advisory_lock` 与 `WAITING` 零持锁、E08 送审同事务协同、`GET /v1/runs/{run_id}` C1 权限与脱敏投影及全量 446 项真库回归均为**实接**；本地演示数据、合成财务规则（`OD-02` 保持 `OPEN`）与发卡模拟 `outbox(CARD_DISPATCH_SIM)` 为**替身**；`Send` 多角色隔离表单并行扇出（`T18`）、销售撤回与 `POST /v1/reviews/callbacks` 回调去重及 `C05`/`C06` 对账循环（`T19`）、SSE `/v1/runs/{run_id}/events` 与 `W15` 时间线页（`T20`）仍为**待接入**。
- **回滚方案**：若合入前需撤回，关闭 PR 并删除分支 `feat/p3-t17` / `feat/p3-t17-be` 即可；本任务未修改锁文件或数据库迁移，无库表结构回滚风险。

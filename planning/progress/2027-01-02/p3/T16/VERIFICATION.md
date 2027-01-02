# T16 验收记录 · 2027-01-02（Wave 04 / P3 T16-BE + QA-T16）

[任务卡](../../../../../planning/issues/T16.md) · [人工裁决补充 P3-R4](../../../../../docs/01-prd/12-P3范围与规则人工裁决补充-v1.0.md) · [P3 数据库契约](../../../../../docs/03-database/03-P3-schema.md) · [P3 工作流契约](../../../../../docs/04-api/03-P3-workflow.md) · [T16 单元测试](../../../../../tests/unit/test_p3_jobs_unit.py) · [T16 真实库集成测试](../../../../../tests/integration/test_p3_jobs_outbox.py) · [BE 切片报告](T16-BE-REPORT.md) · [QA 切片报告](QA-T16-REPORT.md)

**范围**　`T16` 按 `planning/issues/T16.md` 完成 P3 唯一依赖窗口（`langgraph` + `langgraph-checkpoint-postgres`）、单一迁移 `0004_p3_workflow_reliability.py`（`langgraph_ckpt` + 6 张 `public` 表）、5 项 P3 默认配置、10 项 `AUDIT_ACTIONS` 白名单、`jobs` 租约与 `claim_epoch` 防脑裂、退避与死信、`inbox`/`outbox` 事务存储及 `pilot worker`（`--once`/`--reconcile`/`replay-dlq`）CLI；并经人工 CTO 批准最小修改 `tests/integration/test_p2_requirements.py` 第 1748/1851 两行以兼容 `0004` 迁移后的 `head`。

## 1. 执行环境与隔离边界

| 项 | 值 |
|---|---|
| 工作区 | `C:\Users\Lenovo\orca\workspaces\opportunity-pilot\qa-t16`（分支 `feat/p3-t16`，已合入 `feat/p3-t16-be` @ `a8637b1`） |
| 基线 | `origin/feat/w1-p0-p1` @ `d0ab7c5` |
| Python / uv | CPython 3.12.14，uv `0.12.18`（70 包锁定） |
| 数据库 | 本机 PostgreSQL 16（`127.0.0.1:55432`），`alembic current = 0004_p3_workflow_reliability (head)` |
| 环境加载 | 进程内存中从 `F:\study\opportunity-pilot\.env` 读取 `PILOT_*` 变量，未复制、未打印任何凭据 |

## 2. 验收条件 AC1–AC4 逐项核对

| AC | 核对结果 | 实测依据（测试用例与真实断言） |
|---|---|---|
| **AC1 依赖引入与单一迁移可逆验证** | 通过 | `pyproject.toml`/`uv.lock` 锁定 `langgraph==1.3.6` 与 `langgraph-checkpoint-postgres==3.3.1` 且 `uv lock --check` 通过；`test_p3_tables_metadata_cascade_and_widths` 验证 `metadata` 共 27 表、全 `ON DELETE CASCADE` 与 `inbox.event_key(320)`；`test_ac1_disposable_db_0004_roundtrip_and_langgraph_ckpt_isolation` 在独立临时库实测 `upgrade head -> downgrade -1 -> upgrade head`、`alembic check` 零差异及 `PostgresSaver` 在 `langgraph_ckpt` 隔离跨连接断点恢复；`test_ac1_cascade_delete_preserves_p2_cleanup_pattern` 与既有 P1/P2 全量测试 100% 通过。 |
| **AC2 原子领取、租约到期接管与 `claim_epoch` 防脑裂** | 通过 | `test_ac2_concurrent_claim_lease_expiry_and_epoch_split_brain` 验证双线程 `Barrier(2)` `FOR UPDATE SKIP LOCKED` 并发领取仅 1 胜出（`claim_epoch=1`）、租约到期后 Worker B 重新领取同一任务（`claim_epoch=2, attempt=2`），且旧 Worker A 携带过期 `claim_epoch=1` 尝试续租或回写 `SUCCEEDED` 均抛 `LeaseLostError` 并整事务回滚业务写入。 |
| **AC3 指数退避、死信转移与 `replay-dlq` CLI** | 通过 | `test_ac3_backoff_dlq_reconcile_and_cli_replay_subprocess` 实测指数退避延迟 `available_at`、达 `max_attempts` 转 `DEAD_LETTER` 并联动 `workflow_runs -> FAILED`（写 `job.dead_lettered` / `workflow.failed` 审计）、`reconcile_expired_leases` 对账修复过期租约，以及真实子进程 `pilot.cli worker replay-dlq`（缺失返回 `2`、非死信或已关轮次返回 `3`、成功重置 `QUEUED` 并写 `job.replayed` 返回 `0`）+ `pilot.cli worker --once` 排空并完成 `outbox` `DISPATCHED`。 |
| **AC4 `inbox` / `outbox` 唯一性约束与审计白名单** | 通过 | `test_p3_audit_actions_whitelist_and_fail_closed` 与 `test_ac4_inbox_outbox_uniqueness_task_forms_and_audit_rollback` 覆盖 320 字符 `inbox(tenant_id, event_key)` 去重与哈希冲突 `409`、`outbox(tenant_id, event_key)` 唯一约束拦截、`review_task_forms` 幂等合并及 10 项 `AUDIT_ACTIONS` 拦截非法字段并整事务回滚。 |

## 3. 必测命令精确输出（10/10 全部退出码 0）

```text
python -I -B -X utf8 scripts/check_project.py
  校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 93 项

uv lock --check
  Resolved 70 packages in 1ms

uv sync --frozen --group dev
  Checked 69 packages in 18ms

uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  All checks passed!

uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  89 files already formatted

uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  Success: no issues found in 89 source files

uv run --frozen pytest -q -m "not postgres"
  271 passed, 165 deselected in 6.35s

$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q
  436 passed in 195.13s (0:03:15)

uv run --frozen alembic check
  No new upgrade operations detected.

uv run --frozen python -X utf8 scripts/verify_postgres.py
  No new upgrade operations detected.
  新增 16 行，已有记录保持不变。
  新增 0 行，已有记录保持不变。
  165 passed, 271 deselected in 186.80s (0:03:06)
  隔离验证完成，临时数据库已清理。
```

## 4. 实接 / 替身 / 待接入声明与回滚方案

- **实接 / 替身 / 待接入声明**：依赖锁仓（`langgraph==1.3.6`、`langgraph-checkpoint-postgres==3.3.1`）、迁移 `0004`、`langgraph_ckpt` 隔离 Schema 与 `PostgresSaver` 跨连接断点恢复、6 张 `public` 表、`jobs`/`inbox`/`outbox` 事务存储、`claim_epoch` 防脑裂、死信回放与 `worker --once` 真实子进程 CLI 均为**实接**；`WORKFLOW_START` / `WORKFLOW_RESUME` 图节点执行器、`Send` 多角色表单图、回调去重端点、`GET /v1/runs/{run_id}`、SSE 与 `W15` 留待 **`T17–T20`** 接入，当前对未挂载图节点保持 fail-closed；本地演示数据与合成财务规则仍属**替身**（`OD-02` 保持 `OPEN`）。
- **回滚方案**：若合入前需撤回，关闭 PR 并删除分支 `feat/p3-t16` / `feat/p3-t16-be` 即可；对已执行过 `0004` 迁移的独立库可执行 `uv run --frozen alembic downgrade 0003_p2_sales_loop` 完整回退 6 张新增表与 `langgraph_ckpt` Schema（严禁对含业务数据开发库直接降级）。

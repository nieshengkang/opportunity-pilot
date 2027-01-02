# T15 验收记录 · 2027-01-02（Wave 04 / P3 T15-ARCH + QA-T15）

[任务卡](../../../../../planning/issues/T15.md) · [人工裁决补充 P3-R1/P3-R2](../../../../../docs/01-prd/12-P3范围与规则人工裁决补充-v1.0.md) · [P3 工作流契约](../../../../../docs/04-api/03-P3-workflow.md) · [P3 契约单元测试](../../../../../tests/unit/test_p3_workflow_contracts.py) · [架构切片报告](T15-ARCH-REPORT.md) · [QA 切片报告](QA-T15-REPORT.md)

**范围**　`T15` 按 `planning/issues/T15.md` 分两切片交付：① `T15-ARCH`（`feat/p3-t15-arch` @ `6875e9c`）在纯 Python 领域层 `src/pilot/domain/{workflow.py,states.py,__init__.py}` 定义 P3 状态枚举、双运行 ID（`thread_id`/`run_id` + `attempt_no`/`claim_epoch`）、`SalesReviewState`、七项契约 `C1–C7` 校验器、全对象状态迁移函数及 10 类 `run_events` 载荷白名单；② `QA-T15`（`feat/p3-t15`）新增纯单测 `tests/unit/test_p3_workflow_contracts.py` 与本目录验收档案，未引入外部依赖、未新增迁移、未修改既有 P1/P2 测试。

## 1. 执行环境与隔离边界

| 项 | 值 |
|---|---|
| 工作区 | `C:\Users\Lenovo\orca\workspaces\opportunity-pilot\qa-t15`（分支 `feat/p3-t15`，已合并 `feat/p3-t15-arch`） |
| 基线 | `origin/feat/w1-p0-p1` @ `207cd18` |
| Python | CPython 3.12.14（`uv` 锁定 `.venv`，未改 `pyproject.toml`/`uv.lock`） |
| 数据库 | 本机 PostgreSQL 16（`127.0.0.1:55432`），`alembic current = 0003_p2_sales_loop (head)` |
| 环境加载 | 进程内存中从 `F:\study\opportunity-pilot\.env` 读取 `PILOT_*` 变量，未复制、未打印任何凭据 |

## 2. 验收条件 AC1–AC5 逐项核对

| AC | 核对结果 | 实测依据（测试用例与真实断言） |
|---|---|---|
| **AC1 领域层零外部依赖** | 通过 | `test_ac1_domain_package_zero_framework_or_extra_imports`（及既有 `test_p2_pricing.py::test_domain_package_is_pure_python_without_framework_imports`）AST 扫描 `src/pilot/domain/*.py` 全部模块：零导入 `fastapi`/`pydantic`/`sqlalchemy`/`psycopg`/`langgraph`/`jinja2`/`starlette`，顶层导入严格落在 `{"collections", "dataclasses", "decimal", "enum", "hashlib", "json", "typing", "pilot"}` 内。 |
| **AC2 双运行 ID 与 `SalesReviewState` 脱敏** | 通过 | `test_ac2_dual_run_ids_confusion_and_epoch_validation` 验证 `thr-*` vs `RUN-*` 严格隔离（前缀互换抛 `run_thread_id_confused`）、`bool` 冒充 `attempt_no`/`claim_epoch` 拒绝、唯一派发键与 `api_inbox_key` 320 字符边界；`test_ac2_sales_review_state_sanitization_and_idempotent_reducer` 覆盖 18 项必需键、7 类典型敏感键（`raw_request`/`reason`/`gross_total`/`discount_rate`/`object_key`/`token`/`jwt_secret`）拦截与 `merge_prepared_task_ids` 重跑去重保序幂等性。 |
| **AC3 七项契约 `C1–C7`** | 通过 | `test_ac3_seven_contracts_c1_through_c7` 覆盖 `C1`（跨租户 `not_found`、Worker 复查成员/角色冲突 `member_inactive_or_conflict`）、`C2`（`extra="forbid"`、key 格式）、`C3`（`graph_version_mismatch`、`lease_lost` 脑裂防护）、`C4`（`content_hash`、`release_id`、价表/报价有效期）、`C5`（`duplicate_event`、`idempotency_conflict`、`max_attempts_exceeded`）、`C6`（`self_approval_forbidden`、`interrupt_mismatch`、`should_emit_workflow_resume` 仅首次 `PENDING -> APPROVED/REJECTED/EXPIRED` 放行而 `CANCELLED`/重复不发恢复）、`C7`（`audit_missing_trace` 与敏感键 fail-closed 拦截）。 |
| **AC4 状态迁移与 10 类事件白名单** | 通过 | `test_ac4_p3_state_enum_partitions`、`test_ac4_workflow_run_and_job_state_machines`、`test_ac4_withdraw_supersede_and_run_event_whitelist` 覆盖 `workflow_runs`/`jobs`/撤回/替代全部迁移（`QUEUED→RUNNING→WAITING→SUCCEEDED`、重试、超时收敛、撤回 `CANCELLED`、驳回终结、死信与 `replay-dlq`、已过期报价拒绝退回 `DRAFT`、撤回后拒绝迟到恢复事件 `stale_resume_invalidated`、租约接管递增 `claim_epoch` 拦截旧持有者）以及 10 类 `run_events` 正向和 4 类反向 fail-closed 拦截。 |
| **AC5 零回归边界** | 通过 | 全套 9 条必测命令退出码全为 `0`：`ruff`/`mypy` 0 错，离线单测从 `259` 增至 `266`（+7），全量真库 pytest `426 passed`，`alembic check` 零差异，`verify_postgres.py` 隔离库 `160 passed`。 |

## 3. 必测命令精确输出（全部退出码 0）

```text
python -I -B -X utf8 scripts/check_project.py
  校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 93 项

uv lock --check
  Resolved 42 packages in 2ms

uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  All checks passed!

uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  82 files already formatted

uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  Success: no issues found in 82 source files

uv run --frozen pytest -q -m "not postgres"
  266 passed, 160 deselected in 14.55s

$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q
  426 passed in 271.03s (0:04:31)

uv run --frozen alembic check
  No new upgrade operations detected.

uv run --frozen python -X utf8 scripts/verify_postgres.py
  No new upgrade operations detected. / 新增 16 行 / 新增 0 行
  160 passed, 266 deselected in 227.88s (0:03:47)
  隔离验证完成，临时数据库已清理。
```

## 4. 未验证项、回滚与实接声明

- **实接 / 替身 / 待接入声明**：`T15` 仅交付纯 Python 领域契约与纯单测（真库回归为既有 P1/P2 419 项真库基线验证，全部零回归通过）；P3 运行时数据库表（迁移 `0004`）、`pilot worker`、`PostgresSaver`（`langgraph_ckpt`）、`Send` 节点、回调去重端点、`GET /v1/runs/{run_id}`、SSE 与 `W15` 均尚未进入代码实现，留待 `T16–T20` 分阶段接入；文中引用的演练金额、税率、折扣与期限均属合成规则（`OD-02` 保持 `OPEN`）。
- **回滚方案**：本 PR 仅新增/扩展领域纯模块与单元测试，无迁移与依赖改动；关闭 PR 或 `git revert` 即可零副作用回滚。

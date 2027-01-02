# T15-ARCH 切片交付报告

- **任务 / 切片**：`T15` / `T15-ARCH`（架构纯 Python 领域层）
- **日期**：2027-01-02
- **工作树**：`C:\Users\Lenovo\orca\workspaces\opportunity-pilot\t15-arch`
- **分支 / 提交**：`feat/p3-t15-arch` @ `6875e9c5e1e85306fc10925f688c940751d214cb`（基线 `origin/feat/w1-p0-p1` @ `207cd18`）

## 1. 修改文件清单（严格 3 个白名单文件）

1. `src/pilot/domain/__init__.py`：同步模块说明涵盖 P2/P3 纯 Python 领域层。
2. `src/pilot/domain/states.py`：保留既有 P2 状态枚举与集合零改动；新增 P3 枚举（`WorkflowRunStatus`、`WorkflowOutcome`、`JobStatus`、`JobKind`、`InboxStatus`、`InboxSource`、`OutboxStatus`、`OutboxKind`）、完备不相交分区常量与 `quote_cancel_review_error`。
3. `src/pilot/domain/workflow.py`（新建）：落地两类运行 ID（`thread_id` `thr-*` / `run_id` `RUN-*` + `attempt_no` / `claim_epoch`）与唯一派发键构造、`SalesReviewState` 脱敏结构校验与幂等 `merge_prepared_task_ids` reducer、七项契约 `C1–C7` 独立校验器、`workflow_runs`/`jobs`/主动撤回与修订替代状态迁移函数，以及 10 类 `run_events` 载荷白名单 fail-closed 校验。

## 2. 红线与纯度验证

- 领域包全量导入严格保持在 `tests/unit/test_p2_pricing.py::ALLOWED_TOP_LEVEL` 内（零外部框架导入，零 `re`/`uuid`/`datetime` 越界导入）。
- 在 `t15-arch` 通过：`ruff check`、`ruff format --check`、`mypy`（81 files 0 errors）及 `pytest -q -m "not postgres"`（`259 passed, 160 deselected in 12.14s`）。
- 零触碰 `pyproject.toml`、`uv.lock`、`migrations/**`、`src/pilot/{api,application,adapters,web}/**`。

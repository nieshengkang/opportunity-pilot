# T17-BE 切片交付报告

- **任务 / 切片**：`T17` / `T17-BE`（持久化 `PostgresSaver` 检查点适配器、可恢复 `sales_review` 图骨架、会话级 `pg_try_advisory_lock` 短脉冲串行化、E08 送审同事务协同与 `GET /v1/runs/{run_id}`）
- **日期**：2027-01-02
- **工作树**：`C:\Users\Lenovo\orca\workspaces\opportunity-pilot\t17-be`
- **分支 / 提交**：`feat/p3-t17-be` @ `bb0f1d1`（含首提交 `5e17827`、真实 PostgreSQL `CREATE INDEX CONCURRENTLY` 自死锁修复 `9b396c6` 与 R1 盲审收口 `bb0f1d1`；基线 `origin/feat/w1-p0-p1` @ `6558442`）

## 1. 修改文件清单（共 11 个文件）

### 1.1 `T17.md` 后端白名单文件（10 个）
1. `src/pilot/adapters/checkpointer.py`（新建）：封装 `CheckpointerParams`（自定义 `__repr__` 严禁泄露口令，支持由 `Settings` 或 SQLAlchemy `Engine` 解析）、`setup_checkpointer` / `open_checkpointer`（专用短生命周期连接显式配置 `options="-c search_path=langgraph_ckpt"`、`row_factory=dict_row`、`autocommit=True`，并在 `setup()` 外加短脉冲初始化锁防并发冷启冲突）、以及 `thread_advisory_lock`（独立短生命周期连接执行 `pg_try_advisory_lock(hashtextextended(f"{tenant_id}:wf:{thread_id}", 0))`，`finally` 必解 `pg_advisory_unlock` 并关闭连接，确保 `WAITING` 零持锁）。
2. `src/pilot/adapters/workflow_store.py`：新增 `get_workflow_run_by_thread`、`mark_workflow_run_running`、`mark_workflow_run_waiting`、`mark_workflow_run_succeeded` 与 `has_active_job_for_dedupe_key`，保持纯 SQLAlchemy Core 适配器边界（零上层导入）。
3. `src/pilot/workflows/__init__.py`、`src/pilot/workflows/sales_review.py`（新建）：实现基础可恢复 `sales_review` LangGraph 状态图骨架（`START -> load_round_context -> collect_forms_and_wait (interrupt) -> finalize_round_projection -> END`），复用 `pilot.domain.workflow` 的 `SalesReviewState` 18 键校验与 `merge_prepared_task_ids` reducer；严守 `interrupt` 前零副作用铁律，恢复后由只读 `round_outcome_loader` 重读数据库 `review_rounds` 终态，不覆盖 `review_decisions` 或价格。
4. `src/pilot/application/runs.py`（新建）：落地 `enqueue_workflow_start`（同事务创建 `workflow_runs(QUEUED)`、`run_events(seq=1,'run.queued')`、`jobs(WORKFLOW_START)`）、`enqueue_workflow_resume`（幂等 `outbox(resume:{tenant}:{round})` + `jobs(WORKFLOW_RESUME)`）、`execute_workflow_start`（短脉冲 advisory lock、§4.1 单调锁序、C1 实时成员复核、挂起写 `live_interrupt_id`/`checkpoint_ref` 与 post-interrupt 幂等 `CARD_DISPATCH_SIM` outbox）、`execute_workflow_resume`（核验 `graph_version=='p3.v1'` 与 `live_interrupt_id == checkpoint_interrupt_id`、覆盖崩溃后已达 `END` 补投影路径、不匹配即阻断转 `FAILED`），以及 `read_run_detail`（`GET /v1/runs/{run_id}` C1 权限与严格 21 字段脱敏投影）。
5. `src/pilot/application/reviews.py`：在 `submit_review` 同事务中接入 `runs.enqueue_workflow_start(...)`，保持 HTTP `201`、全部既有 P2 字段、幂等缓存与仅写 `review.submitted` 审计不变，增量返回 `run_id`、`thread_id`、`run_status="QUEUED"`。
6. `src/pilot/api/runs.py`（新建）：提供 `GET /v1/runs/{run_id}`，通过 `RunDetailOut`（`ConfigDict(extra="forbid")`）强约束 §5.1 21 个脱敏字段。
7. `src/pilot/api/reviews.py`：`ReviewSubmittedOut` 增量暴露 `run_id`、`thread_id`、`run_status`，并透传 `settings.job_max_attempts`。
8. `src/pilot/api/main.py`：挂载 `runs_router`。
9. `src/pilot/worker/runner.py`：默认挂载真实 `WORKFLOW_START` / `WORKFLOW_RESUME` 处理器，捕获 `psycopg.Error` 映射 `db_unavailable`；并在**领取事务之外**执行一次 `setup_checkpointer()`，彻底消除 PostgreSQL `CREATE INDEX CONCURRENTLY` 与同线程未提交事务间的 `virtualxid` 自死锁。

### 1.2 人工指令明确要求对齐的 T16 盲审留交项（1 个）
10. `src/pilot/application/jobs.py`（按主控任务指令 §3.3 对齐 `BLIND-REVIEW-PR11-R1.md` 两项留交）：
    - 在 `fail_claimed_job` 中限制仅 `workflow_runs.status == 'RUNNING'` 才联动切换 `workflow_runs -> RETRYABLE`，并在 `_apply_dead_letter_run_and_audits` 中确保非工作流类任务（如 `OUTBOX_DISPATCH` 发卡）在 `WAITING` 态耗尽重试时不会误覆写 `workflow_runs.status` 为 `RETRYABLE`/`FAILED`；
    - 在 `replay_dead_letter_job` 中预检 `has_active_job_for_dedupe_key` 并在嵌套 savepoint 捕获 `IntegrityError` 统一映射为 `ReplayJobRejectedError`（CLI 退出码 `3`）。

## 2. 红线与边界核查

- `src/pilot/domain/**` 零改动，AST 纯度检查保持零外部框架导入。
- 未触碰 `pyproject.toml`、`uv.lock`、`migrations/**`、`src/pilot/config.py`、`src/pilot/web/**`、`src/pilot/cli.py`、既有 P1/P2 测试、`.env.example`、`docs/**`、`WORK_STATE.md`、`planning/ISSUE_CATALOG.csv`、`scripts/**` 等全部禁止路径。

# QA-T17 切片测试与证据报告

- **任务 / 切片**：`T17` / `QA-T17`（离线单测 + 真实 PostgreSQL 16 跨进程重启恢复集成测试 + 9 项必测门禁）
- **日期**：2027-01-02
- **工作树**：`C:\Users\Lenovo\orca\workspaces\opportunity-pilot\qa-t17`
- **分支**：`feat/p3-t17`（已合入 `feat/p3-t17-be` @ `bb0f1d1`，基线 `origin/feat/w1-p0-p1` @ `6558442`）

## 1. 修改文件清单（严格 `QA-T17` 白名单）

1. `tests/unit/test_p3_runs_unit.py`（新建，5 项离线单测）：
   - `test_checkpointer_params_isolation_and_secret_redaction`：验证 `langgraph_ckpt` Schema/Options、`{tenant}:wf:{thread}` 锁键算法、`Settings`/`Engine` 参数解析与 `repr()`/`str()` 零口令泄露；
   - `test_sales_review_graph_memory_saver_interrupt_and_resume_cycle`：离线 `MemorySaver` 验证 `load_round_context -> collect_forms_and_wait (interrupt) -> Command(resume) -> finalize_round_projection -> END`；
   - `test_sales_review_graph_rejects_bad_state_and_unresolved_round`：验证 `graph_version` 失配与未终结轮次 fail-closed 拦截；
   - `test_run_detail_out_and_review_submitted_out_schemas`：验证 `RunDetailOut` 精确 21 字段且 `extra="forbid"` 拒绝 `raw_request`/`gross_total`/`reason`/`checkpoint_ref` 等敏感与内部字段，以及 `ReviewSubmittedOut` 向后兼容扩展；
   - `test_extract_interrupt_ids_and_layer_purity`：验证中断 ID 提取、`src/pilot/domain/*.py` AST 纯度以及 `checkpointer.py`/`workflow_store.py` 零上层导入。
2. `tests/integration/test_p3_persistence.py`（新建，6 项真实 PostgreSQL 16 集成测试）：
   - `test_ac1_checkpointer_langgraph_ckpt_isolation_and_alembic_zero_diff`：独立临时库 `alembic upgrade head -> checkpointer.setup_checkpointer() -> alembic check` 零差异，验证 4 张检查点表仅落在 `langgraph_ckpt`、`public` 零污染；
   - `test_ac2_e08_submit_enqueues_workflow_atomically_and_preserves_p2_contract`：通过真实 FastAPI `TestClient` 校验 `POST /v1/quotes/{quote_id}/reviews` 返回 `201` 与全部 P2 字段 + `run_id`/`thread_id`/`run_status="QUEUED"`、同事务写 `workflow_runs`/`run_events(seq=1)`/`jobs(WORKFLOW_START)`、仅写 `review.submitted` 审计，以及 `Idempotency-Key` 重放一致；
   - `test_ac3_cross_process_restart_recovery_and_zero_waiting_advisory_locks`：真实双 OS 子进程（`python -m pilot.cli worker --once` 进程 #1 跑至 `WAITING` -> 实测 `pg_locks` 零 advisory lock 残留 -> 验证 `OUTBOX_DISPATCH` 失败与死信不覆写 `WAITING` -> 验证外部持锁时非阻塞 `thread_locked` 退避且不破坏 `WAITING` -> 经 HTTP 完成双人审批并入队 `WORKFLOW_RESUME` -> 全新 OS 子进程 #2 凭原 `thread_id`/`live_interrupt_id` 恢复至 `SUCCEEDED(APPROVED)`、`outbox` 转 `DISPATCHED`、5 条连续 `run_events` 与 4 项 `workflow.*` 审计齐备）；
   - `test_ac3_interrupt_and_graph_version_mismatch_fail_closed_and_dlq_dedupe_conflict`：实测数据库 `live_interrupt_id` 篡改阻断转 `FAILED(interrupt_mismatch)`、`graph_version` 失配阻断转 `FAILED(graph_version_mismatch)`（均无 `pg_locks` 残留），并实测 `replay-dlq` 命中活动同 `dedupe_key` 冲突返回 `ReplayJobRejectedError` / CLI 退出码 `3`；
   - `test_ac4_get_run_detail_permissions_and_strict_sanitization`：验证 `GET /v1/runs/{run_id}` 对 `sales owner`、在岗受派 `technical`/`finance` 返回 `200`（严格 21 键，零 `raw_request`/金额/`reason`/`checkpoint_ref` 泄露），未登录 `401`、跨租户/同租户无关成员/易主后前任 owner `404`、停用或改岗成员 `403`，以及 `waiting_roles` 随审批动态收敛与终态脱敏；
   - `test_ac3_r1_edge_cases_mid_superstep_crash_end_projection_c1_and_queued_outbox`（R1 盲审补强）：实测预中断半程检查点崩溃续跑进入 `WAITING`、图已达 `END` 后崩溃补投影 `SUCCEEDED`、`OUTBOX_DISPATCH` 在 `QUEUED` 态失败不覆写 `workflow_runs`，以及 Worker C1 实时成员停用拦截转 `FAILED(member_inactive_or_conflict)`。
3. `planning/progress/2027-01-02/p3/T17/{T17-BE-REPORT.md,QA-T17-REPORT.md,VERIFICATION.md,BLIND-REVIEW-PR12-R1.md}`：验收与盲审证据归档。

## 2. 既有测试与边界声明

- 既有 P1/P2/T15/T16 测试文件（含 `tests/integration/test_p2_reviews.py` 与 `tests/integration/test_p3_jobs_outbox.py`）**零修改 100% 通过**。
- 全套 9 条必测命令精确输出见 [VERIFICATION.md](VERIFICATION.md)。

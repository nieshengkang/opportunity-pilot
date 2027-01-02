# T17 独立只读盲审报告（R1 · `t17-blind-review`）

- **审查对象**：`feat/p3-t17` @ `4a086af972916ed0233168114cef94821e6e78df` vs `origin/feat/w1-p0-p1` @ `6558442ccec61e326b2a05ad9d669bcf20c1fbd7`
- **审查角色**：独立只读 Senior Code Reviewer（`research` 子智能体 `88956031-a197-4759-a8dc-1a62471f7a29`，隔离只读工作树 `C:\Users\Lenovo\orca\workspaces\opportunity-pilot\t17-blind-review`）
- **审查基准**：`planning/issues/T17.md`、`docs/01-prd/12-P3范围与规则人工裁决补充-v1.0.md`（P3-R1）、`docs/03-database/03-P3-schema.md`（§2、§4）、`docs/04-api/03-P3-workflow.md`（§1.1–1.4、§3.1–3.2、§4.1、§4.2(1)、§5.1、§5.3、§6.2–6.3）及 `BLIND-REVIEW-PR11-R1.md` 两项 CTO 明确要求对齐的 T16 留交项

---

## 0. 结论总览

| 分级 | 数量 | 摘要 |
|---|---:|---|
| **Blocking** | **0** | 无阻断性安全漏洞、跨租户泄露、白名单越界或主链不可用缺陷 |
| **High** | **0** | 无契约违背、AB-BA 死锁、等待期 advisory lock 残留或口令泄露 |
| **Medium** | **2** | M1：`execute_workflow_start` 遇预中断半程检查点误判 `interrupt_mismatch`；M2：`jobs.py` 非工作流任务故障隔离未守卫 `QUEUED`（且须兼顾既有 T16 回归测试 `test_p3_jobs_outbox.py`） |
| **Low** | **6** | 异常屏蔽、检查点元数据纵深校验、`CANCELLED` 态 outbox 更新语义、`IntegrityError` SQLSTATE 精确判别、代码整洁度小项、边缘集成测试覆盖补强 |
| **Passed** | **8 大项** | 白名单与禁止路径、Checkpointer 隔离与零等待持锁、`sales_review` 无副作用与 18 键脱敏、§4.1 锁序与 E08 同事务兼容、`GET /v1/runs/{run_id}` C1 权限与 21 键、层边界与 AST 纯度、测试真实性与清理、编码/换行/链接 |

- **R1 结论**：**`需修复后复审`** —— 全部 M1/M2 与 Low #1–#6 均在 R2 迭代前按实际契约与既有测试边界逐项收口。

---

## 1. 发现与收口追踪

| 编号 | 分级 | 位置 | 发现摘要 | R2 收口动作 |
|---|---|---|---|---|
| **M1** | Medium | `src/pilot/application/runs.py:500-515` | `execute_workflow_start` 遇已存预中断 superstep 检查点（`snap.next` 非空且 `snap.interrupts` 为空）时直接抛 `interrupt_mismatch` | 已修复（`bb0f1d1`）：`snap.next and not pending_ids` 分支调用 `graph.invoke(None, config=cfg)` 续跑至 `interrupt`；并新增真库集成测试覆盖 |
| **M2** | Medium | `src/pilot/application/jobs.py:263-268, 349-379` | 非工作流 `OUTBOX_DISPATCH` 在 `QUEUED` 态死信时仍会联动把运行置 `FAILED`（注：既有不可改的 `tests/integration/test_p3_jobs_outbox.py:695-779` 显式断言 `RUNNING -> RETRYABLE -> FAILED` 联动，与 `MERGE-AND-CLOSE.md:19`「仅工作流执行类任务或 `RUNNING` 态」一致） | 已修复（`bb0f1d1`）：`_apply_dead_letter_run_and_audits` 排除 `QUEUED` 与 `WAITING`（保留 `RUNNING`/`RETRYABLE` 兼容既有 T16 集成测试）；新增 `QUEUED` 态发卡失败真库断言 |
| **L1** | Low | `src/pilot/adapters/checkpointer.py:145-149, 197-202` | `finally` 无条件 `pg_advisory_unlock` 在连接断开时可能覆盖原始异常 | 已修复（`bb0f1d1`）：新增 `_unlock_safely`，连接已关闭/损坏时跳过并在断链 `psycopg.Error` 不覆盖主异常 |
| **L2** | Low | `src/pilot/application/runs.py:501-508, 701-705` | 检查点 `channel_values` 缺少 `graph_version` 或租户/运行归属交叉校验 | 已修复（`bb0f1d1`）：新增 `_validate_checkpoint_ownership` 强校验 `graph_version`、`tenant_id`、`run_id`、`round_id` |
| **L3** | Low | `src/pilot/application/runs.py:649-658` | `CANCELLED` 分支误调用 `mark_outbox_dispatched_by_event_key` | 已修复（`bb0f1d1`）：仅 `SUCCEEDED` 分支补标 `DISPATCHED`，`CANCELLED` 直接返回 |
| **L4** | Low | `src/pilot/application/jobs.py:533-541` | `IntegrityError` 捕获未判别 SQLSTATE `23505` | 已修复（`bb0f1d1`）：仅 `sqlstate == "23505"` 映射为 `ReplayJobRejectedError`，其余重新抛出 |
| **L5** | Low | `sales_review.py:71-74`、`runner.py:88, 104` | 冗余 `if/else` 与 `Settings()` 回落 | 已修复（`bb0f1d1`）：简化 `extract_interrupt_ids` 并透传 `self.settings`（`src/pilot/web/routes.py` 属禁止目录留交后续切片） |
| **L6** | Low | `tests/integration/test_p3_persistence.py` | 缺少半程崩溃恢复、崩溃后 `END` 补投影、`QUEUED` 发卡隔离、Worker C1 停用与前任 owner `404` 集成测试 | 已补齐：新增 `test_ac3_r1_edge_cases_mid_superstep_crash_end_projection_c1_and_queued_outbox` 并扩展 AC4 前任 owner 断言 |

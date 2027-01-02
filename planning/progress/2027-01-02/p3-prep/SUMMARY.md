# Wave 04 / P3 工作流与可靠恢复 · 规划汇总与门禁推进记录

- **日期**：2027-01-02
- **基线**：`feat/w1-p0-p1` @ `ecdd109` / `b34ba47`（P0–P2 已收官，**14/60 项 DONE**，23.3%）
- **门禁状态**：
  - **门禁 #1（规则与范围裁决 `CCR-P3-01`~`04`）**：**已批准**（2027-01-02 人工 CTO 确认 `P3-R1` ~ `P3-R4`，详见 [GATE1-DECISIONS.md](GATE1-DECISIONS.md)）
  - **门禁 #3（P3 共享契约包 `CCR-P3-05`~`12`）**：**已批准并提交 PR #9（建议合并）**（详见 [GATE3-DECISIONS.md](GATE3-DECISIONS.md) · [CONTRACTS-LAND-REPORT.md](CONTRACTS-LAND-REPORT.md) · [BLIND-REVIEW-PR9.md](BLIND-REVIEW-PR9.md)）
  - **门禁 #4（启动 `T15–T20` 代码开发）**：未授权（待 PR #9 合入 `feat/w1-p0-p1` 且获人工 CTO 批复后启动 `T15`）
- **归档文档**：
  - 契约与规则缺口审计：[CONTRACT-AUDIT.md](CONTRACT-AUDIT.md)
  - `T15–T20` 单任务卡草案与 READY 体检：[TASK-BREAKDOWN.md](TASK-BREAKDOWN.md)
  - 门禁 #1 批复记录：[GATE1-DECISIONS.md](GATE1-DECISIONS.md)
  - 门禁 #3 共享契约包草案：[CONTRACT-PACKAGE-DRAFT.md](CONTRACT-PACKAGE-DRAFT.md)
  - 门禁 #3 批复记录：[GATE3-DECISIONS.md](GATE3-DECISIONS.md)
  - 契约与任务卡落盘报告：[CONTRACTS-LAND-REPORT.md](CONTRACTS-LAND-REPORT.md)
  - PR #9 独立盲审报告：[BLIND-REVIEW-PR9.md](BLIND-REVIEW-PR9.md)

## 1. 一句话现状与规划边界

P0–P2 本地确定性销售闭环（`T01–T14`）已全部验收收官；**Wave 04（P3 · 工作流与可靠恢复，9 人日）的目标是在不破坏 P2 定价与审批规则的前提下，把 E08 审批等待接入 LangGraph 持久化工作流与 `jobs/inbox/outbox` 任务机制，实现进程重启恢复、十次回调去重（`C05`）、迟到旧回调拦截（`C06`）与 SSE 过程时间线（`T20`）**。

当前人工 CTO 已批准 **门禁 #3**，共享契约与 `T15–T20` 单任务卡已在独立分支 `chore/p3-contracts-and-cards`（PR [#9](https://github.com/nieshengkang/opportunity-pilot/pull/9)）落盘并通过本机全套真库测试与 R2 独立盲审（`0 Blocking / 0 High`，`建议合并`）；待人工 CTO 批准合并 PR #9 入 `feat/w1-p0-p1` 并下达 **门禁 #4** 后启动 `T15`。

## 2. 门禁 #1 已批准裁决摘要（`P3-R1` ~ `P3-R4`，不重复询问）

1. **`P3-R1`（`CCR-P3-01`）**：P3 聚焦 **E08 审批等待与恢复主链**；E01–E07/E09 保持 P2 同步 `200/201` 不变；`POST /v1/quotes/{id}/reviews` 保持 `201`，同事务建 `round/tasks/workflow_runs/jobs` 并增量返回 `run_id`、`thread_id`、`run_status`。
2. **`P3-R2`（`CCR-P3-02`）**：允许 `sales owner` 主动撤回 `IN_REVIEW` 报价退回 `DRAFT`，再送审递增 `round_no` 并开新 `thread_id`；**已过期（`EXPIRED`）报价维持 P2 R4 终态不可逆，须经 E07 建新版本重审**（演示时限为合成规则，`OD-02` 待财务签认）。
3. **`P3-R3`（`CCR-P3-03`）**：P2 同步懒过期与 P3 Worker 后台对账并存，共用统一锁序与锁后 `clock_timestamp()`（`CCR-T12`），通过 `outbox` 唯一键 `resume:{tenant_id}:{round_id}` 保证单一终态与至多一次恢复。
4. **`P3-R4`（`CCR-P3-04`）**：`T20-FE` 仅新增只读 `W15 GET /web/runs/{run_id}`（`D04/D05` 继续延后）；死信回放仅通过本机命令行 `pilot worker replay-dlq` 执行。

## 3. 请人工 CTO 拍板的门禁 #3 重点核对项（`CONTRACT-PACKAGE-DRAFT.md`）

1. **依赖引入与检查点 Schema 隔离（`CCR-P3-05` / `06`）**：仅由 `T16-BE` 一次引入 `langgraph` 与 `langgraph-checkpoint-postgres`；迁移 `0004` 建 6 张业务运行/队列表（对父表统一 `ON DELETE CASCADE` 保护既有 P2 测试零回归），并建独立 Schema `langgraph_ckpt` 隔离检查点内部表以保证 `alembic check` 零差异。
2. **双运行 ID 与脱敏状态（`CCR-P3-07`）**：`thread_id` 绑定轮次检查点、`run_id` 暴露工作流追踪视图；`SalesReviewState` 仅保存 ID/版本/摘要与脱敏结论，不存原话/价格/理由/路径/凭据。
3. **分布式租约与死信回放（`CCR-P3-08` / `12`）**：`jobs` 使用 `FOR UPDATE SKIP LOCKED` 与单调 `claim_epoch` 防脑裂，超限转 `DEAD_LETTER`，提供 `pilot worker --once/--reconcile` 与 `replay-dlq`。
4. **并发串行化与多角色隔离表单（`CCR-P3-09`）**：图执行短脉冲持有会话级 `pg_try_advisory_lock` 并核验 `live_interrupt_id`（等待人工期间不持锁）；`Send` 并行写入 `review_task_forms`，严格延续技术/财务字段隔离。
5. **去重、撤回与唯一恢复（`CCR-P3-10`）**：`POST /quotes/{id}/reviews/cancel` 支持销售撤回；`POST /reviews/callbacks` 复用统一入站处理器，按 `inbox(tenant_id, event_key)` 拦截重复投递（`C05`）与旧版迟到回调（`C06`），轮次首次终结时写唯一 `outbox(resume)`。
6. **运行查询、SSE 续传与 `W15`（`CCR-P3-11`）**：`GET /v1/runs/{run_id}/events` 支持 `Last-Event-ID` 断点补发，`W15 /web/runs/{run_id}` 提供无 JS 可读与 `EventSource` 自动续传。

## 4. 门禁 #3 通过后的下一步

1. 创建独立文档分支与 PR（`chore/p3-contracts-and-cards`），正式落盘 `docs/01-prd/12-...`、`AGENTS.md` §6、`docs/03-database/03-P3-schema.md`、`docs/04-api/03-P3-workflow.md`、`docs/02-architecture/01-TECH-BASELINE-DRAFT.md` 与 `planning/issues/T15.md`–`T20.md`；
2. 契约 PR 合入后，再请人工 CTO 下达 **人工门禁 #4** 批准正式启动 `T15` 开发（仍不提前动 `develop` 或 `main`）。

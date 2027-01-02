# QA-T16 切片测试与证据报告

- **任务 / 切片**：`T16` / `QA-T16`（单元测试 + 真实 PostgreSQL 集成测试 + 10 项必测门禁）
- **日期**：2027-01-02
- **工作树**：`C:\Users\Lenovo\orca\workspaces\opportunity-pilot\qa-t16`
- **分支**：`feat/p3-t16`（已合入 `feat/p3-t16-be` @ `a8637b1`，基线 `origin/feat/w1-p0-p1` @ `d0ab7c5`）

## 1. 修改文件清单

1. `tests/unit/test_p3_jobs_unit.py`（新建，5 项离线单测）：覆盖 5 项 P3 配置默认值与环境变量/边界校验、10 项 P3 `AUDIT_ACTIONS` 白名单正反向 fail-closed 拦截、SQLAlchemy 元数据 27 表与 `inbox.event_key(320)` 及全 `ON DELETE CASCADE` 外键检验、`pilot` CLI 参数解析，以及引入 `langgraph` 后领域包 AST 纯度复核。
2. `tests/integration/test_p3_jobs_outbox.py`（新建，5 项真实 PostgreSQL 集成测试）：
   - `test_ac1_disposable_db_0004_roundtrip_and_langgraph_ckpt_isolation`：隔离临时库 `0004` `upgrade head -> downgrade -1 -> upgrade head -> alembic check` 零差异、`PostgresSaver.setup()` 仅在 `langgraph_ckpt` 建表（`public` 零污染）、跨连接 `interrupt`/`Command(resume=...)` 检查点持久化恢复及恢复后 `alembic check` 零差异；
   - `test_ac1_cascade_delete_preserves_p2_cleanup_pattern`：验证父表按 P2 顺序删除时 6 张 P3 子表零冲突自动级联清理；
   - `test_ac2_concurrent_claim_lease_expiry_and_epoch_split_brain`：双线程 `Barrier(2)` 并发 `SKIP LOCKED` 领取唯一胜出、Worker A 崩溃租约到期后 Worker B 接管并递增 `claim_epoch`、旧 Worker A 携带过期 `claim_epoch` 续租与提交均抛 `LeaseLostError` 且业务写整事务回滚；
   - `test_ac3_backoff_dlq_reconcile_and_cli_replay_subprocess`：退避延迟 `available_at`、达 `max_attempts` 转 `DEAD_LETTER` 并联动 `workflow_runs -> FAILED`、`reconcile_expired_leases` 修复过期耗尽租约、真实子进程 `pilot.cli worker replay-dlq`（退出码 `2`/`3`/`0`）与 `pilot.cli worker --once` 排空并标记 `outbox` `DISPATCHED`；
   - `test_ac4_inbox_outbox_uniqueness_task_forms_and_audit_rollback`：320 字符 `inbox.event_key` 去重累加与哈希冲突 `409`、`outbox` 唯一约束、`review_task_forms` 幂等 upsert 及审计 fail-closed 整事务回滚。
3. `tests/integration/test_p2_requirements.py`（**经人工 CTO 明确批准的 2 行最小适配**，第 1748 与 1851 行）：将该 P2 专项迁移测试中原本写死断言版本号等于 `0003_p2_sales_loop` 的 `alembic upgrade head` 显式锚定为 `alembic upgrade 0003_p2_sales_loop`（保持全部 P1/P2 业务断言与其余 P1/P2 测试文件零修改）。
4. `planning/progress/2027-01-02/p3/T16/{T16-BE-REPORT.md,QA-T16-REPORT.md,VERIFICATION.md}`：验收证据归档。

## 2. 边界声明

- 未修改 `src/**` 任何业务逻辑或既有 `0001`–`0003` 迁移；`test_p2_requirements.py` 仅修改已获人工 CTO 批复的第 1748/1851 两行目标版本号。
- 全套 10 条必测命令精确输出见 [VERIFICATION.md](VERIFICATION.md)。

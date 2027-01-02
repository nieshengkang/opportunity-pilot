# 数据库与迁移说明

项目使用 PostgreSQL 16，Compose 服务名 db，默认只绑定 127.0.0.1:55432。本地密码从未纳管的 .env 读取。迁移与 API 使用一致的 SQLAlchemy 连接配置。

P1 与 P2 已落地的表与迁移如下（当前 `public` Schema 共 **21 张表**）；**P3 共享契约（2027-01-02 人工门禁 #3 已批准，待 Wave 04 `T16-BE` 实现）**见 [03-P3-schema.md](03-P3-schema.md)。

| 修订 | 内容 | 回退策略 |
| --- | --- | --- |
| [0001_enable_vector](../../migrations/versions/0001_enable_vector.py) | 创建尚不存在的 vector 扩展 | 保留可能已共享的扩展 |
| [0002_tenant_foundation](../../migrations/versions/0002_tenant_foundation.py) | P1 8 张核心表、租户复合外键、唯一键和索引 | 逆序移除新表，含数据的库必须先备份并在隔离库验证，禁止在业务库直接回退 |
| [0003_p2_sales_loop](../../migrations/versions/0003_p2_sales_loop.py) | P2 13 张新表（`opportunity_messages` 等至 `artifacts`）+ 4 张 P1 表增量，共 21 张表 | 先备份并于隔离库按 `02-P2-schema.md` 逆序回退，禁止在业务库直接回退 |

## 数据关系

- tenants 和 users 通过 memberships 关联，主键是租户与用户，角色和有效性每次请求重新读取。
- accounts、opportunities、review_tasks 用租户与对象 ID 联合标识。P2 已落地需求版本、固定产品目录/价表、匹配、方案、不可变报价版本、审批轮次/决定、正式交付包（4 文件）与受权下载。
- idempotency_records 在 P2 扩展为按 `(tenant_id, actor_id, operation, route, resource_id, key)` 唯一；audit_events 新增 `details` 白名单对象，同事务写入，任一步失败均回滚。
- P1–P2 依赖应用层范围过滤及表间复合外键。未启用数据库行级安全策略，不应给业务用户直连数据库的权限。

## P2 已落地与两阶段演示数据

- **P2 共享契约落地状态**：[02-P2-schema.md](02-P2-schema.md) 已于 Wave 03（`T10–T14`）全部落地并合入主线分支（`feat/w1-p0-p1`），`uv run --frozen alembic check` 与真实库 `verify_postgres.py` 均通过。
- **Seed 两阶段**：`uv run --frozen pilot seed --fixture fixtures/park.json`（默认 `--stage p1`）幂等写入 16 行（2 租户、6 用户、6 成员关系、1 客户、1 商机）；`--stage p2` 首次在 P1 后幂等新增 9 行（4 `products` + 1 `price_books` `PL-01` + 4 `price_items`），重复执行不覆盖已有行。仅在本机演示库执行，不虚构审批结果、审计和正式交付件；演示价表窗口、折扣阈值、`13%` 税率与 `48h`/`30` 天期限均属演练合成规则（`OD-02` 保持 `OPEN`）。

## P3 冻结契约（门禁 #3 已批准，待 Wave 04 代码任务实现）

- **状态**：2027-01-02 人工门禁 #3 已批准 [03-P3-schema.md](03-P3-schema.md)（`CCR-P3-05` 依赖锁文件唯一窗口、`CCR-P3-06` 迁移 `0004` 与 `langgraph_ckpt` 隔离 Schema、`CCR-P3-12` P3 Worker/SSE 配置默认值）。
- **待实现范围（由 `T16-BE` 唯一落地）**：拟新增 **6 张 `public` 表**（`workflow_runs`、`run_events`、`jobs`、`inbox`、`outbox`、`review_task_forms`，完成后共 27 张表）与独立 Schema `langgraph_ckpt`（供 `PostgresSaver` 存放内部检查点表，不污染 `public` 反射）；P3 新增外键对父表统一采用 `ON DELETE CASCADE` 以确保 P2 既有测试零回归。**上述 P3 表与迁移 `0004_p3_workflow_reliability.py` 目前尚未实现，验收前不得写成已上线事实。**

以 [Core 表定义](../../src/pilot/adapters/tables.py)为模型，`uv run --frozen alembic check` 检查模型与数据库差异；[技术方案](../01-design.md)中的文档索引、知识发布、记忆等表仍按后续批次迭代。

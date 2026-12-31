# P1 数据库与迁移

项目使用 PostgreSQL 16，Compose 服务名 db，默认只绑定 127.0.0.1:55432。本地密码从未纳管的 .env 读取。迁移与 API 使用一致的 SQLAlchemy 连接配置。

| 修订 | 内容 | 回退策略 |
| --- | --- | --- |
| [0001_enable_vector](../../migrations/versions/0001_enable_vector.py) | 创建尚不存在的 vector 扩展 | 保留可能已共享的扩展 |
| [0002_tenant_foundation](../../migrations/versions/0002_tenant_foundation.py) | 8 张核心表、租户复合外键、唯一键和索引 | 逆序移除新表，含数据的库必须先备份并在隔离库验证，禁止在业务库直接回退 |

## 数据关系

- tenants 和 users 通过 memberships 关联，主键是租户与用户，角色和有效性每次请求重新读取。
- accounts、opportunities、review_tasks 用租户与对象 ID 联合标识。商机同时引用本租户客户和所有者，待办同时引用本租户商机和受派人。任务只提供读取权限边界，尚无发起、决定或审批轮次。
- idempotency_records 按租户、操作者、操作、请求键唯一。请求摘要按规范化字段计算。并发插入利用 PostgreSQL 唯一约束协调，后到者校验摘要与当前权限，再读取已提交结果。
- audit_events 记录操作者、动作、对象和追踪编号，不保存请求原文。商机、幂等响应和成功审计共用一个事务，任一步失败均回滚。
- P1 依赖应用层范围过滤及表间复合外键。未启用数据库行级安全策略，不应给业务用户直连数据库的权限。

## 演示数据

使用 `uv run --frozen python -m pilot.adapters.seed --fixture fixtures/park.json`。首次空库写入 2 租户、6 用户、6 成员关系、1 客户、1 商机，共 16 行。重复执行不覆盖已有行，已有字段调整也会保留。仅在本机演示库执行。不会虚构审批结果、审计和正式交付件。

以 [Core 表定义](../../src/pilot/adapters/tables.py)为模型，`uv run --frozen alembic check` 检查模型与数据库差异。[技术方案](../01-design.md)中的报价、发布、记忆和文件表仍按后续批次迭代。

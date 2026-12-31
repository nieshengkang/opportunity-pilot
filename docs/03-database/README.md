# P1 数据库与迁移

项目使用 PostgreSQL 16，Compose 服务名 db，默认只绑定 127.0.0.1:55432。本地密码从未纳管的 .env 读取。迁移与 API 使用一致的 SQLAlchemy 连接配置。

P1 已落地的表与迁移如下；**P2 共享契约（人工门禁 #3 已批准，待 Wave 03 实现）**见 [02-P2-schema.md](02-P2-schema.md)。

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

## P2 冻结契约（门禁 #3 已批准，待 Wave 03 代码任务实现）

- **状态**：2026-12-31 人工门禁 #3 已批准 [02-P2-schema.md](02-P2-schema.md)（CCR-P2-07 数据库 Schema 与迁移 `0003`、CCR-P2-15 Seed/配置）。**P1 的 8 张表已落地**（`migrations/versions/0002_tenant_foundation.py`）；**P2 契约摘要所称 12 张新表（按逐表清单实为 13 张：`opportunity_messages`、`requirements`、`products`、`price_books`、`price_items`、`product_matches`、`proposals`、`quotes`、`quote_lines`、`review_rounds`、`review_decisions`、`delivery_packages`、`artifacts`）、4 张 P1 表增量（`opportunities`、`audit_events`、`idempotency_records`、`review_tasks`）与迁移 `0003_p2_sales_loop.py`** 均为已冻结契约，**待 T10–T14 实现**；当前尚未上线，不得在验收前写成已实现事实。
- **Seed 两阶段**：现有 `uv run --frozen pilot seed --fixture fixtures/park.json`（默认 `--stage p1`）保持写入 16 行不变；P2 阶段 `pilot seed --fixture fixtures/park.json --stage p2` 为冻结契约（待 T10-BE 实现），计划首次在 P1 后新增 9 行（4 `products` + 1 `price_books` + 4 `price_items`），重复执行新增 0 行、不覆盖已有行。
- **演示有效期与配置**：`PILOT_DEMO_PRICE_EFFECTIVE_FROM/TO`、`PILOT_QUOTE_VALID_DAYS`、`PILOT_REVIEW_DEADLINE_HOURS`、`PILOT_ARTIFACT_DIR` 均为本地演示配置（见 `02-P2-schema.md` §9）；`OD-02` 保持 OPEN，非真实财务政策。

## 演示数据

使用 `uv run --frozen pilot seed --fixture fixtures/park.json`。首次空库写入 2 租户、6 用户、6 成员关系、1 客户、1 商机，共 16 行。重复执行不覆盖已有行，已有字段调整也会保留。仅在本机演示库执行。不会虚构审批结果、审计和正式交付件。`--stage p2` 的 9 行种子为门禁 #3 冻结契约（待 T10 实现），当前命令尚不支持，不得把未实现阶段写成已运行。

以 [Core 表定义](../../src/pilot/adapters/tables.py)为模型，`uv run --frozen alembic check` 检查模型与数据库差异。P2 需求/报价/审批/交付等表契约已在 [02-P2-schema.md](02-P2-schema.md) 冻结、待实现后与 `tables.py` 保持一致；[技术方案](../01-design.md)中的发布、记忆等表仍按后续批次迭代。

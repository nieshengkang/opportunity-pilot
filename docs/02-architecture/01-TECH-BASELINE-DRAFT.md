# 商机智航技术基线草案

## 当前工程

| 位置 | 责任 |
| --- | --- |
| src/pilot/api/main.py | FastAPI 工厂、进程存活和数据库就绪探针 |
| src/pilot/config.py | 基于 Pydantic Settings 的本地配置 |
| src/pilot/adapters/database.py | SQLAlchemy 2 与 psycopg 3，连接超时和池回收 |
| compose.yaml、migrations/ | PostgreSQL 16 与 pgvector，Alembic 管理扩展和后续版本 |
| tests/ | 离线单测与显式启用的真实数据库测试 |
| planning/、scripts/canvas/ | 开发台账与本地研发全景，完全独立于服务运行时 |

Python 3.12，uv 固定环境与依赖。P1 增加租户、客户、商机、受派任务和审计表，API 提供 JWT 鉴权、按权限读取和幂等创建商机。后台业务进程和产品工作台尚未接入。[完整逻辑设计](../01-design.md)按 P0–P11 分批落地。

## 下一批技术边界

- 模块化单体。API 和后台 Worker 将共享应用用例。领域层不得依赖 FastAPI、SQLAlchemy、LangGraph、第三方模型或界面框架。适配器只实现端口，不反向依赖 API。
- P2 先用同步调用与 Jinja2 表单，P3 接持久化运行、事务发件箱及 SSE。平台接口和后台不得绕过租户、对象版本和重复请求校验。
- 业务事实由 PostgreSQL 持有。图谱、索引、记忆和检查点各自作用域明确。报价计算只读冻结价表。外部模型、飞书、沙箱、对象存储和正式文件发送未接入。
- 目前数据库只监听本机。配置与密钥不进入日志、仓库或全景。未验证的付费或外部能力默认关闭。

## 本地检查

[启动及恢复](../09-deployment/README.md) · [用例和检查命令](../07-testing/README.md) · [W0 证据](../../planning/progress/2026-12-31/w0/VERIFICATION.md)

[P1 数据库](../03-database/README.md) · [P1 API](../04-api/README.md) · [W1 首批记录](../../planning/progress/2026-12-31/w1/VERIFICATION.md)

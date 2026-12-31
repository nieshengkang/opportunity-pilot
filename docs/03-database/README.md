# 数据库基线

W0 使用 Compose 服务 db，镜像 pgvector/pgvector:pg16。默认绑定 127.0.0.1:55432，命名卷 pgdata。应用与迁移共用 Settings，连接口令仅从本机环境或未纳管的 .env 读取。

首个迁移 [0001_enable_vector](../../migrations/versions/0001_enable_vector.py) 启用 vector 扩展。使用 `uv run --frozen alembic upgrade head` 升级，`uv run --frozen alembic current` 检查版本。回退该版本只退修订记录，保留可能已被其他对象引用的扩展。

[技术方案第三节](../01-design.md)中的交易表属于后续设计。T06 将提供租户、成员、商机迁移及重复播种测试。变更需记录兼容性和恢复策略，不对已有数据卷直接清空重建。

# 已实现接口与规划边界

| 请求 | 成功 | 失败 |
| --- | --- | --- |
| GET /health/live | HTTP 200，`{"status":"ok"}`，不查数据库 | 进程未启动时无法连接 |
| GET /health/ready | 实际执行 SELECT 1 成功返回 HTTP 200 | 缺口令或无法查询时 HTTP 503，`{"detail":"database_unavailable"}` |

`/openapi.json` 是当前 FastAPI 契约，`/docs` 是本地 Swagger 入口。数据库探针仅检查连接和查询。迁移版本和 pgvector 可用性由集成测试另验。正式业务的 `/v1` 接口参见[方案第七节](../01-design.md)，均未开放。真实身份、授权和错误码在 T07–T08 评审并落地。

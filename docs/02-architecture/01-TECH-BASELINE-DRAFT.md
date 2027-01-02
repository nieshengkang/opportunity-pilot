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

Python 3.12，uv 固定环境与依赖。P1 增加租户、客户、商机、受派任务和审计表，API 提供 JWT 鉴权、按权限读取和幂等创建商机；P2 已实现本地销售闭环 `/v1` 与工作台页面（`W01–W14`），后台持久化工作流与 Worker 进程尚未接入。[完整逻辑设计](../01-design.md)按 P0–P11 分批落地。

## 下一批技术边界

- 模块化单体。API 和后台 Worker 将共享应用用例。领域层不得依赖 FastAPI、SQLAlchemy、LangGraph、第三方模型或界面框架。适配器只实现端口，不反向依赖 API。
- P2 先用同步调用与 Jinja2 表单，P3 接持久化运行、事务发件箱及 SSE。平台接口和后台不得绕过租户、对象版本和重复请求校验。
- 业务事实由 PostgreSQL 持有。图谱、索引、记忆和检查点各自作用域明确。报价计算只读冻结价表。外部模型、飞书、沙箱、对象存储和正式文件发送未接入。
- 目前数据库只监听本机。配置与密钥不进入日志、仓库或全景。未验证的付费或外部能力默认关闭。

**P2 基线说明（Wave 03 `T10–T14` 已实现并合入 `feat/w1-p0-p1`，`ecdd109`）**

- 仅 T10/T13/T14 落地了 Jinja2 页面与交付模板（`src/pilot/web/**`）；Jinja2 依赖与 `uv.lock` 由 `T10-BE` 一次性引入。
- 交付文件写入本地私有目录 `PILOT_ARTIFACT_DIR`（默认 `tmp/artifacts`），由应用代理流式下载，不静态挂载、不对外暴露路径；S3/MinIO、PDF 与 OpenSandbox 仍待 P9。
- `/web/**` 复用同一 JWT（Bearer 头或 HttpOnly cookie `pilot_access_token`），表单采用 `pilot_csrf`/`csrf_token` 双提交与隐藏幂等键；不新增登录或发令牌接口，真实身份供应商待接入。
- P2 已实现请求内同步懒过期，按 [CCR-T12](../01-prd/11-P2数据库时间判定人工裁决补充-v1.0.md) 在取得相关锁后以数据库 UTC `clock_timestamp()` 判定；创建时间默认值和新报价有效期起算仍用 `now()`。

**P3 契约补充（2027-01-02 门禁 #3 冻结，待 T15–T20 实现；当前尚未落地）**

- P3 严格聚焦 E08 审批等待与恢复主链（`P3-R1`–`P3-R4`，[补充裁决](../01-prd/12-P3范围与规则人工裁决补充-v1.0.md)）：E01–E07 与 E09 保持 P2 同步 `200/201` 契约不变，`POST /v1/quotes/{quote_id}/reviews` 保留 `201` 并增量返回 `run_id`、`thread_id`、`run_status`。
- `langgraph` 与 `langgraph-checkpoint-postgres` 依赖、`uv.lock` 更新及单一迁移 `0004_p3_workflow_reliability.py`（建 `workflow_runs`、`run_events`、`jobs`、`inbox`、`outbox`、`review_task_forms` 及隔离 Schema `langgraph_ckpt`）统一由 **`T16-BE`** 一次性落地；`src/pilot/domain/**` 保持纯 Python 零外部框架依赖。
- Checkpointer 使用独立 `search_path=langgraph_ckpt` 连接池，不污染 `public` Schema 反射；worker 对同一 `thread_id` 仅在执行 `graph.invoke/Command(resume=...)` 的短脉冲内通过专用会话持有 `pg_try_advisory_lock`，等待人工审批期间不持锁。
- 后台任务 `jobs` 使用 `FOR UPDATE SKIP LOCKED` 与单调递增 `claim_epoch` 防脑裂；请求内同步懒过期与 `pilot worker --reconcile` 共用同一锁序（`quotes → review_rounds → review_tasks → workflow_runs`）与锁后 `clock_timestamp()`，并通过 `outbox` 唯一键 `resume:{tenant_id}:{round_id}` 保证单一终态与至多一次恢复；`T20-FE` 仅新增只读 `W15 GET /web/runs/{run_id}`（`D04/D05` 继续延后），死信回放仅走本机 `pilot worker replay-dlq` CLI。

## 本地检查

[启动及恢复](../09-deployment/README.md) · [用例和检查命令](../07-testing/README.md) · [W0 证据](../../planning/progress/2026-12-31/w0/VERIFICATION.md)

[P1 数据库](../03-database/README.md) · [P1 API](../04-api/README.md) · [W1 首批记录](../../planning/progress/2026-12-31/w1/VERIFICATION.md)

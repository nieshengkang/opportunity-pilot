# 接口与权限说明

`/openapi.json` 为运行时定义，`/docs` 为本机交互文档。所有响应带服务端生成的 `X-Trace-ID`。

P1（6 组基础路由）与 P2（[02-P2-sales-loop.md](02-P2-sales-loop.md) 全部 `/v1` 接口与 W01–W14 `/web` 页面）已在 Wave 02–03 落地并通过验收；**P3 冻结契约（2027-01-02 人工门禁 #3 已批准，待 `T15–T20` 实现）**见 [03-P3-workflow.md](03-P3-workflow.md)。下文所列 P3 新增运行查询、审批主动撤回、模拟回调去重、`GET /v1/runs/{run_id}/events`（SSE + `Last-Event-ID`）、`W15 GET /web/runs/{run_id}` 及 `pilot worker` CLI 均尚未实现，不得宣称已开放或已联调。

| P1 基础请求（保持稳定） | 成功 | 拒绝或失败 |
| --- | --- | --- |
| GET /health/live | 200，进程存活 | 不访问数据库 |
| GET /health/ready | 200，实际查询 SELECT 1 | 未配置或数据库不可用时 503，保留原探针协议 |
| GET /v1/opportunities | 200，items、limit、offset | 默认每页 20，最多 100，只返回可见对象 |
| GET /v1/opportunities/{id} | 200，返回商机摘要 | 不存在、非本人且无指派、跨租户统一 404 |
| GET /v1/review-tasks/{id} | 200，本人技术或财务待办 | 非受派人或（P1 旧行）已结束返回 404 |
| POST /v1/opportunities | 201，创建或重放原结果 | 非销售 403，不可见客户 404，异参重放 409，无幂等键或字段非法 422 |

## 可信身份与三视角隔离

业务接口使用 `Authorization: Bearer <jwt>`（`/web/**` 同时支持 HttpOnly cookie `pilot_access_token`）。仅接受固定 HS256 算法，签发方为 `opportunity-pilot`，受众为 `pilot-api`。每次请求从 `memberships` 实时重查成员有效性、角色和资源归属，禁用、改岗或撤销受派后不能凭历史身份重放。真实身份供应商尚未接入。

## P2 已开放闭环与 P3 冻结契约边界

- **P2 已开放范围（`T10–T14` 已验收）**：E01–E09 全链路同步 `/v1` 与 `/web` 接口，含报价版本修订（`If-Match` + `base_rev`）、`content_hash` 绑定、按锁后 `clock_timestamp()` 执行的同步懒过期、双审与受权 4 文件正式交付包下载（[02-P2-sales-loop.md](02-P2-sales-loop.md)）。
- **P3 冻结契约（门禁 #3 已批准，待 `T15–T20` 实现）**：仅对 E08 审批等待与恢复主链增量扩展后台持久化工作流（[03-P3-workflow.md](03-P3-workflow.md)），包括：`POST /v1/quotes/{quote_id}/reviews` 保持 `201` 并增量返回 `run_id` / `thread_id` / `run_status`、新增 `POST /v1/quotes/{quote_id}/reviews/cancel` 主动撤回、新增 `POST /v1/reviews/callbacks` 模拟回调（`inbox` 去重支持 `C05`/`C06`）、`GET /v1/runs/{run_id}`、`GET /v1/runs/{run_id}/events`（SSE + `Last-Event-ID`）与只读 `W15 GET /web/runs/{run_id}`。其余 E01–E07 与 E09 保持 P2 同步契约不变。

## 统一失败格式

```json
{"code":"idempotency_conflict","message":"该请求编号已用于其他内容。","trace_id":"本次追踪编号","retryable":false,"field_errors":[]}
```

401 表示身份无效，403 表示成员停用或角色无权执行，404 隐藏范围外对象，409 表示状态/幂等/过期冲突，412 表示版本/内容摘要前提失配，422 表示字段或业务规则错误，503 表示依赖不可用。截至当前实现，P3 工作流运行接口、回调模拟接口、SSE 事件流、模型工具（P4）与真实飞书回调（P7）仍未开放；P3 契约待 `T15–T20` 实现并验收后方可视为已开放。

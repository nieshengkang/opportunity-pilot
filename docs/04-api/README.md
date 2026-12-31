# P1 接口与权限说明

`/openapi.json` 为运行时定义，`/docs` 为本机交互文档。所有响应带服务端生成的 X-Trace-ID。

**P2 冻结契约（人工门禁 #3 已批准，待 T10–T14 实现）**见 [02-P2-sales-loop.md](02-P2-sales-loop.md)。当前已运行路由仍为下表 P1 6 组接口；下文 P2 的 18 个 `/v1` 端点与 `/web/**` 页面路由尚未实现，不得宣称已开放或已联调。

| 请求 | 成功 | 拒绝或失败 |
| --- | --- | --- |
| GET /health/live | 200，进程存活 | 不访问数据库 |
| GET /health/ready | 200，实际查询 SELECT 1 | 未配置或数据库不可用时 503，保留原探针协议 |
| GET /v1/opportunities | 200，items、limit、offset | 默认每页 20，最多 100，只返回可见对象 |
| GET /v1/opportunities/{id} | 200，返回商机摘要 | 不存在、非本人且无指派、跨租户统一 404 |
| GET /v1/review-tasks/{id} | 200，本人技术或财务待办 | 非受派人或任务已结束返回 404 |
| POST /v1/opportunities | 201，创建或重放原结果 | 非销售 403，不可见客户 404，异参重放 409，无幂等键或字段非法 422 |

## 可信身份

业务接口使用 Authorization Bearer JWT。仅接受固定 HS256 算法，签发方为 opportunity-pilot，受众为 pilot-api。要求 sub、tenant_id、iss、aud、iat、exp，并校验有效时间。未配置足够长度的本地签名材料时拒绝受保护请求。没有登录或发令牌接口。测试身份使用独立临时签名配置，禁用、改岗或取消任务后不能凭历史身份重放。真实身份供应商尚未接入。

销售可读本人商机。技术或财务仅在与同一商机关联且受派给自己的 PENDING 任务有效期间可读。产品与知识岗位不会自动取得交易读取权限。角色、租户和归属字段不接收客户端自行指定。

## 最小录入示例

```http
POST /v1/opportunities
Authorization: Bearer <测试签发方提供的短期令牌>
Content-Type: application/json
Idempotency-Key: demo-request-001

{"account_id":"ACME","title":"三园区门禁需求","budget_incl_tax":"360000.00","currency":"CNY"}
```

金额使用非负十进制字符串，整数最多 16 位，小数最多两位。标题去除首尾空白后长度 1–200。拒绝额外字段。成功返回新 ID、归属、客户、标题、含税预算、币种、NEW 状态、row_version 与创建时间。请求编号在同租户、同操作者、同操作范围内唯一。重放会重新验权，返回同一业务对象和新的请求追踪编号，不新增审计记录。

## 统一失败格式

```json
{"code":"idempotency_conflict","message":"该请求编号已用于其他内容。","trace_id":"本次追踪编号","retryable":false,"field_errors":[]}
```

401 表示身份无效，403 表示成员停用或角色无权执行，404 隐藏范围外对象。503 表示依赖不可用，可在恢复后沿用同一请求键重试。未知异常返回 500 并记录追踪编号，响应不含原始输入、数据库信息或令牌。实际用例见 [HTTP 集成测试](../../tests/integration/test_foundation.py)。截至当前实现，报价、审批决定、文件下载及模型工具仍未开放；其 P2 冻结契约见 [02-P2-sales-loop.md](02-P2-sales-loop.md)，待 T10–T14 实现并验收后方可视为已开放。

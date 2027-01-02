# Wave 04 / P3 人工门禁 #1 与范围裁决记录

- **裁决日期**：2027-01-02
- **裁决人**：人工 CTO（针对 [SUMMARY.md](SUMMARY.md) 第 2 节 4 项议题批复「批准门禁 #1（按推荐方案通过 CCR-P3-01 至 CCR-P3-04），请起草 Wave 04（P3）共享契约包并提交门禁 #3 审阅，暂不启动 P3 代码开发」）
- **基线提交**：`feat/w1-p0-p1` @ `b34ba47`（代码基线 `ecdd109` / PR #8 已合并；P0–P2 `14/60` 已核销 `DONE`）
- **关联核查证据**：[SUMMARY.md](SUMMARY.md) · [CONTRACT-AUDIT.md](CONTRACT-AUDIT.md) · [TASK-BREAKDOWN.md](TASK-BREAKDOWN.md)
- **合成规则声明**：文中引用的示例折扣阈值（5% / 10%）、`13%` 税率、演示金额、`48h` 轮次期限与 `30` 天报价有效期均属演练合成规则（[OPEN_DECISIONS.md](../../../OPEN_DECISIONS.md) 中 `OD-02` 仍 `OPEN`，非正式财务政策）。

---

## 已批准裁决清单（`P3-R1` ~ `P3-R4`）

| 内部规则代号 | 对应 CCR | 议题 | 最终批准裁决 | 落地硬约束 |
|---|---|---|---|---|
| **`P3-R1`** | `CCR-P3-01` | P3 接入范围与 E08 送审返回码兼容 | **P3 严格聚焦 E08 审批等待、中断持久化、去重回调与可靠恢复主链**；E01–E07 及 E09 保持 P2 既有同步 `200/201` 契约不变（P4/P9 再接模型与沙箱异步）。`POST /v1/quotes/{quote_id}/reviews` 保持 HTTP `201` 与 P2 全部既有字段不变，在同一事务内创建 `review_rounds(PENDING)`、`review_tasks(PENDING)`、`workflow_runs(QUEUED)` 与 `jobs(QUEUED)`，并在响应中**增量扩展** `run_id`、`thread_id`、`run_status` | 1. 既有 419 项 P1/P2 测试零回归；<br>2. 送审同步事务只写既有 `review.submitted` 审计，后台 Worker 启动与中断时再写 `workflow.started` / `workflow.waiting` |
| **`P3-R2`** | `CCR-P3-02` | 销售主动撤回（Cancel/Withdraw）与超时重提边界 | ① 允许 `sales owner` 主动撤回 `IN_REVIEW` 报价（`POST /v1/quotes/{quote_id}/reviews/cancel`），同事务将当前轮次、未决任务、活动 `workflow_runs` 及未派发 `jobs`/`outbox` 置为 `CANCELLED`，报价退回 `DRAFT`；同一版本重提时递增 `round_no` 并生成全新 `thread_id` 与 `run_id`，旧中断/旧恢复事件失效；<br>② **保留 P2 已封板 R4 规则不变**：一旦轮次或报价已处于 `EXPIRED`，禁止退回 `DRAFT`，必须经 E07 创建新版本（`rev + 1`）后重审 | 1. 撤回前按 `quotes → review_rounds → review_tasks → workflow_runs` 加锁并先执行锁后 `clock_timestamp()` 懒过期检查，已到期则先提交 `EXPIRED` 并返回 `409`；<br>2. `EXPIRED` 保持终态不可逆 |
| **`P3-R3`** | `CCR-P3-03` | P2 同步懒过期（R4）与 P3 Worker 周期对账协同 | **双路径并存、单一终态胜出**：保留请求内同步懒过期，同时 `pilot worker --reconcile` 周期扫描到期 `PENDING` 轮次；两条路径复用同一把数据库锁序与锁后 `clock_timestamp()`（`CCR-T12`），并通过 `outbox` 唯一键 `resume:{tenant_id}:{round_id}` 保证同一轮次至多结算一次、至多投递一条恢复事件 | 1. 严禁两条路径各自使用不同锁序导致 AB-BA 死锁；<br>2. 仅当状态实际由 `PENDING` 首次转为终态时写过期审计与唯一 `outbox` 恢复事件 |
| **`P3-R4`** | `CCR-P3-04` | `T20` 前端页面范围与死信回放边界 | ① `T20-FE` 仅新增最小只读运行时间线页 `W15 GET /web/runs/{run_id}`（复用 `base.html` 与 `static/app.js` 原生 `EventSource` + `Last-Event-ID` 补发），并在 `W04` 商机详情页挂载跳转入口；`D04/D05` 继续延后；<br>② 死信（`DEAD_LETTER`）回放仅通过本机命令行 `uv run --frozen pilot worker replay-dlq` 执行，P3 不新增运维管理端网页或无鉴权/无 `admin` 角色的 HTTP 回放端点 | 1. `W15` 严格只读，技术与财务访问同一 `run_id` 时遵循只读脱敏（不泄露价格或客户原话）；<br>2. CLI 回放必须校验 `DEAD_LETTER` 状态并记录结构化审计 |

---

## 未授权事项与后续路径

1. **当前未授权事项**：
   - 未批准 **人工门禁 #3**（P3 共享契约包尚未正式落盘至 `docs/01-prd/`、`docs/03-database/`、`docs/04-api/`、`AGENTS.md` §6 与 `planning/issues/T15–T20`）；
   - 未批准 **人工门禁 #4**（严禁编写 `src/**`、`tests/**`、`migrations/**`、`pyproject.toml`、`uv.lock` 任何代码或依赖变更）；
   - 未批准合并 `develop`（门禁 #5 延后）或发布 `main`；`OD-01`（`CODEOWNERS`）与 `OD-02`（真实财务规则）继续保持 `OPEN`。
2. **下一步**：
   - 依据本裁决起草完整 **Wave 04 / P3 共享契约包草案（`CCR-P3-05` ~ `CCR-P3-12`）**，归档至 [CONTRACT-PACKAGE-DRAFT.md](CONTRACT-PACKAGE-DRAFT.md) 并提交人工 CTO **门禁 #3** 审阅。

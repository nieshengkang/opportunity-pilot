# Wave 04 / P3 工作流与可靠恢复 · `T15–T20` 单任务卡草案与 READY 准入体检

- **日期**：2027-01-02
- **基线**：`feat/w1-p0-p1` @ `3f2225d`（P0–P2 `14/60 DONE`）
- **阶段工期**：Wave 04 / P3（D19–D27 · 共 **9 人日**）
- **说明**：本文件为 `W4` 规划阶段单任务卡草案与编排评估；待人工门禁 #1 裁决与门禁 #3 P3 共享契约包落盘后，再正式归档至 `planning/issues/T15.md`–`T20.md` 并报请门禁 #4 授权开工。

---

## 0. READY 准入体检矩阵（当前状态：6 项全为 `NOT_READY`）

对照 [WORK_EXECUTION_PROTOCOL.md](../../../../WORK_EXECUTION_PROTOCOL.md#L47-L55) 第 4 节 6 项准入条件：

| 任务 | 岗位 | 人日 | 1. 规则无歧义 | 2. Owner/目录 | 3. 共享契约已批 | 4. 前置依赖完成 | 5. AC 与必测完整 | 6. 无 Blocking CCR | 准入状态 |
|---|---|---:|:---:|:---:|:---:|:---:|:---:|:---:|---|
| **T15** | 架构 | 1 | ⚠️（待 `CCR-P3-01/02`） | ✅ | ❌（缺 P3 契约包） | ✅（`T14` 已 `DONE`） | ✅（草案就绪） | ❌（待门禁 #1/#3） | **`NOT_READY`** |
| **T16** | 后端 | 2 | ⚠️（待 `CCR-P3-04`） | ✅ | ❌（缺 `0004` 与锁文件窗口） | ❌（依赖 `T15`） | ✅（草案就绪） | ❌（待门禁 #3） | **`NOT_READY`** |
| **T17** | 后端 | 2 | ✅ | ✅ | ❌（缺 `langgraph_ckpt` 契约） | ❌（依赖 `T16`） | ✅（草案就绪） | ❌（待门禁 #3） | **`NOT_READY`** |
| **T18** | 后端 | 1 | ✅ | ✅ | ❌（缺 `Send` 表单表契约） | ❌（依赖 `T17`） | ✅（草案就绪） | ❌（待门禁 #3） | **`NOT_READY`** |
| **T19** | 后端 | 2 | ⚠️（待 `CCR-P3-02/03`） | ✅ | ❌（缺 `inbox/outbox` 契约） | ❌（依赖 `T18`） | ✅（草案就绪） | ❌（待门禁 #1/#3） | **`NOT_READY`** |
| **T20** | 全栈 | 1 | ⚠️（待 `CCR-P3-04`） | ✅ | ❌（缺 SSE 与 `W15` 契约） | ❌（依赖 `T19`） | ✅（草案就绪） | ❌（待门禁 #1/#3） | **`NOT_READY`** |

---

## 1. 推荐执行编排与并发边界

- **任务间依赖**：`T15 → T16 → T17 → T18 → T19 → T20` 为严格串行主链（共享 `src/pilot/workflows/`、`src/pilot/application/reviews.py`、`src/pilot/worker/` 与 `tests/`）。
- **任务内并发切片**（≤ 3 Worker，严格遵守 [.ai/OWNERSHIP.md](../../../../.ai/OWNERSHIP.md)）：
  - `T15`：Architect（`src/pilot/domain/` 纯 Python 契约模型）→ QA（`tests/unit/` 契约单测）→ 异源盲审；
  - `T16–T19`：Backend（`src/pilot/adapters/`、`migrations/`、`src/pilot/application/`、`src/pilot/workflows/`、`src/pilot/worker/`、`src/pilot/api/`；锁文件与 `0004` 迁移仅由 **`T16-BE`** 唯一修改）→ QA（`tests/unit/` + `tests/integration/`）→ 异源盲审；
  - `T20`：Backend（SSE 端点 + `run_events`）与 Frontend（`src/pilot/web/**` `W15` 时间线页与原生 `EventSource`）并行不踩文件 → QA（集成测试 + P3 阶段断进程演示真机取证）→ 异源盲审。

---

## 2. `T15–T20` 单任务卡草案

### 草案 T15　定义 graph state、七项契约、两类运行 ID 及事件格式

Wave 04 · P3 · 架构 · 1 人日。

- **前置任务**：T14（已 `DONE`）
- **范围**：在纯 Python 领域层定义 P3 工作流状态模型（`WorkflowRunStatus`、`JobStatus`、`InboxStatus`、`OutboxStatus`）、两类运行 ID 规范（持久线程 `thread_id` 与运行实例 `run_id` + `attempt_no`）、`SalesReviewState` 强类型字段与序列化约束、七项工作流契约 `C1–C7` 校验器、状态迁移矩阵（覆盖正常流转、超时、主动撤回/撤销、驳回、重试、死信）及脱敏运行事件格式定义。
- **本任务不做**：不引入 `langgraph` 依赖与锁文件变更；不新增数据库迁移；不实现 Worker 进程、PostgresSaver、`Send` 图节点或 SSE 端点。
- **允许修改（按切片白名单）**：
  - 架构/领域切片（T15-ARCH）：`src/pilot/domain/workflow.py`（或 `src/pilot/domain/` 下工作流纯模块）、`src/pilot/domain/states.py`、`src/pilot/domain/__init__.py`
  - QA 切片（QA-T15）：`tests/unit/test_p3_workflow_contracts.py`、`planning/progress/<YYYY-MM-DD>/p3/T15/`
- **禁止修改**：`src/pilot/{api,application,adapters,web}/**`、`migrations/**`、`pyproject.toml`、`uv.lock`、`docs/**`、`AGENTS.md`、`.ai/**`、`WORK_STATE.md`、`planning/ISSUE_CATALOG.csv`。
- **契约前置**：门禁 #1（`CCR-P3-01`~`02`）与门禁 #3（`CCR-P3-07`）已批准。
- **验收条件**：
  - **AC1**：全量 `src/pilot/domain/*.py` AST 纯度扫描零框架导入（无 `fastapi`/`pydantic`/`sqlalchemy`/`psycopg`/`langgraph`/`jinja2`）。
  - **AC2**：状态迁移表显式覆盖正常运行、审批超时（`EXPIRED`）、主动撤回（`CANCELLED`）、驳回（`REJECTED`）、可重试失败（`RETRYABLE`）与终止失败（`FAILED`），非法跳步与撤销后恢复均被拒绝。
  - **AC3**：两类运行 ID（`thread_id` 与 `run_id`）、七项契约 `C1–C7`（身份范围、输入输出、状态并发、证据版本、外部操作、人工决议、审计观测）及事件载荷白名单脱敏校验器均有正向与反向单测。
- **必测命令**：`check_project.py`、`uv lock --check`、`ruff check`、`ruff format --check`、`mypy`、`pytest -q -m "not postgres"`。

---

### 草案 T16　实现 jobs、inbox、outbox、租约、失败重试和死信回放

Wave 04 · P3 · 后端 · 2 人日。

- **前置任务**：T15
- **范围**：**P3 唯一依赖与数据库迁移窗口**。引入 `langgraph` 与 `langgraph-checkpoint-postgres` 并锁定 `uv.lock`；新增迁移 `0004_p3_workflow_reliability.py`（建 `workflow_runs`、`run_events`、`jobs`、`inbox`、`outbox`、`review_task_forms` 及隔离 Schema `langgraph_ckpt`）；实现租约领取/续租（单调递增 `claim_epoch` + `lease_until`）、退避重试与 `DEAD_LETTER` 死信转移、`inbox` 幂等去重存储、`outbox` 事务发件箱存储，以及 `uv run --frozen pilot worker` 基础消费与 `replay-dlq` 命令。
- **本任务不做**：不接 `PostgresSaver` 检查点图运行（T17）；不实现 `Send` 多角色表单图节点（T18）；不改 E08 审批主流程与 `C05`/`C06` 回调对账（T19）；不实现 SSE 与 Web 页面（T20）。
- **允许修改（按切片白名单）**：
  - 后端切片（T16-BE）：`pyproject.toml`、`uv.lock`、`migrations/versions/0004_p3_workflow_reliability.py`、`src/pilot/adapters/tables.py`、`src/pilot/adapters/workflow_store.py`（或同类存储模块）、`src/pilot/application/jobs.py`、`src/pilot/worker/`、`src/pilot/cli.py`、`src/pilot/config.py`
  - QA 切片（QA-T16）：`tests/unit/`、`tests/integration/test_p3_jobs_outbox.py`、`planning/progress/<YYYY-MM-DD>/p3/T16/`
- **禁止修改**：`0001`–`0003` 历史迁移、`src/pilot/web/**`、既有 P1/P2 测试与保护文档。
- **契约前置**：门禁 #3（`CCR-P3-05`、`CCR-P3-06`、`CCR-P3-08`）。
- **验收条件**：
  - **AC1（迁移可逆与校验）**：`0004` 单 head 升级、`upgrade head → downgrade -1 → upgrade head` 在隔离库往返通过；`uv run --frozen alembic check` 无差异（`langgraph_ckpt` 不污染 `public` 反射）。
  - **AC2（租约与故障重领）**：模拟 Worker 领取任务后进程退出，租约到期后新 Worker 能以递增 `claim_epoch` 重新领取同一任务；过期持有者携旧 `claim_epoch` 提交写回被拒绝（防脑裂）。
  - **AC3（重试与死信回放）**：失败次数达 `max_attempts` 转 `DEAD_LETTER`，保留脱敏错误码；通过 `pilot worker replay-dlq` 可受控重置并完成一次重跑；`inbox`/`outbox` 唯一键防重复投递。
- **必测命令**：10 条必测命令全套（含 `PILOT_TEST_POSTGRES=1 pytest -q`、`alembic check`、`verify_postgres.py`）。

---

### 草案 T17　接入持久化 saver，封装运行启动、中断、恢复和运行详情查询

Wave 04 · P3 · 后端 · 2 人日。

- **前置任务**：T16
- **范围**：接入 `PostgresSaver`（写入 `langgraph_ckpt` 独立 Schema）与同一 `thread_id` 的 PostgreSQL 会话级 advisory lock；封装 `sales_review_graph` 运行启动（绑定 `POST /v1/quotes/{id}/reviews`）、`interrupt` 断点挂起（保存 `live_interrupt_id` 到 `workflow_runs`）、按 `live_interrupt_id` 核验的恢复入口，以及 `GET /v1/runs/{run_id}` 运行详情查询（跨租户与非授权角色 404）。
- **本任务不做**：不用 `Send` 并行准备表单（T18）；不完成 `C05`/`C06` 回调对账与撤回竞态（T19）；不实现 SSE 与 `W15` 页面（T20）。
- **允许修改（按切片白名单）**：
  - 后端切片（T17-BE）：`src/pilot/workflows/`、`src/pilot/adapters/checkpointer.py`、`src/pilot/application/runs.py`、`src/pilot/application/reviews.py`、`src/pilot/api/runs.py`、`src/pilot/api/reviews.py`、`src/pilot/api/main.py`、`src/pilot/worker/`
  - QA 切片（QA-T17）：`tests/unit/`、`tests/integration/test_p3_persistence.py`、`planning/progress/<YYYY-MM-DD>/p3/T17/`
- **禁止修改**：`pyproject.toml`、`uv.lock`、`migrations/**`、`src/pilot/web/**`、既有 P1/P2 行为红线。
- **契约前置**：门禁 #3（`CCR-P3-09`、`CCR-P3-11`）。
- **验收条件**：
  - **AC1（真实跨进程/跨实例重启恢复）**：运行至 `interrupt` 进入 `WAITING` 后销毁原应用/图引擎实例（或重启 Worker 子进程），新实例用原 `thread_id` 与 `live_interrupt_id` 恢复后待办仍可完成且状态推进至终态；等待期间不持有数据库事务或 advisory lock。
  - **AC2（冲突/过期检查点防护）**：错误的 `interrupt_id`、已终结/已撤回的 `run` 恢复请求均被拦截，不推进业务状态。
  - **AC3（运行详情与租户隔离）**：`GET /v1/runs/{run_id}` 返回状态、两类 ID、版本与等待摘要（无内部路径/原话）；跨租户或无权角色返回 `404`。
- **必测命令**：10 条必测命令全套 + 真实进程/引擎重启恢复集成测试。

---

### 草案 T18　用 Send 准备多角色表单，汇合后设置单一等待点

Wave 04 · P3 · 后端 · 1 人日。

- **前置任务**：T17
- **范围**：在 `sales_review_graph` 中用 LangGraph `Send` 按 `required_roles` 并行分发准备任务，生成相互隔离的技术表（容量/依赖/引用，无单价/税额/折扣）与财务表（单价/净额/税额/含税/折扣/预算，无技术配置原话）并按 `task_id` 幂等落库 `review_task_forms`，汇合后进入单一 `wait_for_review` `interrupt` 等待节点（待办仅在检查点保存后置为可处理）。
- **本任务不做**：不接飞书卡片发送（P7 T38）；不改 `C05`/`C06` 回调对账（T19）；不实现 SSE（T20）。
- **允许修改（按切片白名单）**：
  - 后端切片（T18-BE）：`src/pilot/workflows/`、`src/pilot/application/reviews.py`、`src/pilot/adapters/workflow_store.py`
  - QA 切片（QA-T18）：`tests/unit/`、`tests/integration/test_p3_send_forms.py`、`planning/progress/<YYYY-MM-DD>/p3/T18/`
- **禁止修改**：`pyproject.toml`、`uv.lock`、`migrations/**`、`src/pilot/web/**`。
- **契约前置**：门禁 #3（`CCR-P3-09`）。
- **验收条件**：
  - **AC1（`task_id` 幂等合并）**：模拟 `Send` 节点重试/重跑，相同 `task_id` 不产生重复任务或重复表单行。
  - **AC2（字段严格隔离）**：技术表单 JSON 不含单价/折扣/税额/预算金额字段；财务表单 JSON 不含客户原话或技术引用正文，与 P2 §4.3 裁剪规则一致。
  - **AC3（单一等待点）**：双审任务仅汇聚到 1 个 `wait_for_review` 中断节点，不会出现双中断或提前放行。
- **必测命令**：10 条必测命令全套。

---

### 草案 T19　完成回调去重、轮次锁、唯一恢复事件和状态对账

Wave 04 · P3 · 后端 · 2 人日。

- **前置任务**：T18
- **范围**：实现本地决定与模拟回调（含 `event_key`）的统一 `inbox` 去重、轮次锁校验、终态 `outbox` 唯一恢复事件（`resume:{tenant_id}:{round_id}`）、`sales owner` 主动撤回（`CANCELLED`）与 Worker 周期对账（`--reconcile`：处理超时租约、检查点已写待办未可见、决定已提交恢复前退出、图已继续业务未刷新、超时 vs 决定竞态）。
- **本任务不做**：不接真实飞书开放平台（P7）；不实现 SSE 与 Web 页面（T20）。
- **允许修改（按切片白名单）**：
  - 后端切片（T19-BE）：`src/pilot/application/reviews.py`、`src/pilot/application/runs.py`、`src/pilot/application/expiry.py`、`src/pilot/workflows/`、`src/pilot/worker/`、`src/pilot/api/reviews.py`
  - QA 切片（QA-T19）：`tests/integration/test_p3_recovery_c05_c06.py`、`planning/progress/<YYYY-MM-DD>/p3/T19/`
- **禁止修改**：`pyproject.toml`、`uv.lock`、`migrations/**`、`src/pilot/web/**`。
- **契约前置**：门禁 #1（`CCR-P3-02`、`CCR-P3-03`）与门禁 #3（`CCR-P3-10`）。
- **验收条件**：
  - **AC1（`C05` 用例完全通过）**：同一 `evt-01` 技术回调重复投递 10 次 + `evt-02` 财务回调 1 次，数据库仅 `2` 条有效决定、`1` 条 `outbox` 唯一恢复事件、申请交付前 `delivery_count == 0`、申请后 `1`。
  - **AC2（`C06` 用例完全通过）**：8% 报价修订为 10%（合成含税 `345,780.00` 元）后，旧轮次迟到回调被拦截（不产生新决定、不恢复新版），新版仍需两人审批且无交付。
  - **AC3（并发与故障演练矩阵）**：覆盖并发相反决定、审批与 `clock_timestamp()` 超时竞态（仅一种终态胜出，已超时绝不交付）、主动撤回后迟到恢复事件无效、`outbox` 崩溃重放只恢复一次。
- **必测命令**：10 条必测命令全套（含并发线程 Barrier 测试）。

---

### 草案 T20　SSE 断线续传、过程时间线、检查点兼容性回归

Wave 04 · P3 · 全栈 · 1 人日。

- **前置任务**：T19
- **范围**：实现 `GET /v1/runs/{run_id}/events` SSE 端点（按 `Last-Event-ID` / `seq` 补发脱敏 `run_events`）、`W15 GET /web/runs/{run_id}` 过程时间线页面（含 `W04` 入口与原生 JS `EventSource` 断线续传）、检查点反序列化兼容性回归测试（固定旧版检查点快照固件），以及 P3 阶段演示真机运行与证据归档。
- **本任务不做**：不接 LLM 模型与 A1–A5（P4）；不接真实飞书（P7）；不实现 `D04/D05` 页面。
- **允许修改（按切片白名单）**：
  - 后端切片（T20-BE）：`src/pilot/api/runs.py`、`src/pilot/application/runs.py`、`src/pilot/workflows/`
  - 前端切片（T20-FE）：`src/pilot/web/routes.py`、`src/pilot/web/static/app.js`、`src/pilot/web/static/app.css`、`src/pilot/web/templates/runs/detail.html`、`src/pilot/web/templates/opportunities/detail.html`
  - QA 切片（QA-T20）：`tests/unit/`、`tests/integration/test_p3_sse_web.py`、`planning/progress/<YYYY-MM-DD>/p3/T20/`
- **禁止修改**：`pyproject.toml`、`uv.lock`、`migrations/**`、`docs/**`、`WORK_STATE.md`、`planning/ISSUE_CATALOG.csv`。
- **契约前置**：门禁 #1（`CCR-P3-04`）与门禁 #3（`CCR-P3-11`、`CCR-P3-12`）。
- **验收条件**：
  - **AC1（SSE `Last-Event-ID` 补发）**：携带 `Last-Event-ID: <seq>` 请求 `/v1/runs/{run_id}/events` 精确补发 `seq + 1..latest` 脱敏事件，不遗漏、不重复、跨租户 404。
  - **AC2（检查点兼容性回归）**：使用固化 `graph_version` v1 检查点样本测试可成功读取或安全拒绝，无静默错位。
  - **AC3（P3 阶段演示真机留证）**：真实 `uvicorn` + 独立子进程 `pilot worker` + 真实 PostgreSQL 16 跑通「技术通过后停掉 Worker → 财务回调先入 `inbox` → 重启 Worker 仅恢复一次」与「同一回调重放十次仅两条有效决定」，截图与命令日志归档至 `planning/progress/<YYYY-MM-DD>/p3/T20/`。
- **必测命令**：10 条必测命令全套 + 真实双进程演示脚本。

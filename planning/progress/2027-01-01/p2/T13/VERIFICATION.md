# T13 真实运行验收记录 · 2027-01-01（Wave 03 / P2）

[任务卡](../../../../../planning/issues/T13.md) · [P2 API 与页面契约](../../../../../docs/04-api/02-P2-sales-loop.md) · [P2 数据库契约](../../../../../docs/03-database/02-P2-schema.md) · [API 集成测试](../../../../../tests/integration/test_p2_reviews.py) · [Web 集成测试](../../../../../tests/integration/test_p2_web_t13.py) · [单测](../../../../../tests/unit/test_p2_reviews_unit.py) · [T10 同类验收](../T10/VERIFICATION.md)

**范围**　T13 汇合分支 `feat/p2-t13`（`T13-BE` `c27776c` + M1 修复 `290d650` + 盲审 R1 返工 `cf3dc4d` + `T13-FE` `dc81436` + QA-T13 第一/二阶段/R1 返工；相对 `origin/feat/w1-p0-p1` 精确 **27 个白名单文件**：`T13-BE 8 + T13-FE 9 + QA-T13 10`，零越界）在真实 PostgreSQL 16、真实 FastAPI TestClient、真实 `uvicorn` 与真实无头 Microsoft Edge 上完成 E08 API 全矩阵验收与 W04/W08/W09/W10 双账号页面走查，并归档 6 张真实产品页面截图。所有页面均为 `src/pilot/web/**` 产品实现，未使用 `design-system/admin-web/D06.html` 原型截图。

## 1. 运行环境与真实服务

| 项 | 值 |
|---|---|
| 操作系统 | Windows 11 Home 10.0.26300 |
| Python / 虚拟环境 | Python 3.12.14（本 worktree `.venv`） |
| 数据库 | 本机 Docker PostgreSQL 16（`127.0.0.1:55432`，用户 `pilot`）；集成测试直接使用开发库 `pilot`（fixture 全量清理自身数据），真机走查使用独立临时库 `pilot_t13_ui_<hex>`（跑完立即 DROP） |
| API 集成测试 | 真实 FastAPI `TestClient` + 真实 PostgreSQL（`PILOT_TEST_POSTGRES=1` 进程内加载 `F:\study\opportunity-pilot\.env`，未复制 .env、未打印凭据） |
| Web 服务 | 真实 `uvicorn pilot.api.main:app` 子进程（本地随机空闲端口，`PILOT_DB_NAME=pilot_t13_ui_<hex>`、随机 64-hex `PILOT_JWT_SECRET` 覆盖） |
| 浏览器 | Microsoft Edge `--headless=new` 无头渲染，窗口 1440×1400，逐张独立临时 profile |
| 测试身份 | 临时签发的 HS256 JWT（`iss=opportunity-pilot`、`aud=pilot-api`、`tenant_id=t_demo`、`sub=sales_1/tech_1/fin_1`），与 P1 本地身份校验一致 |

**真机走查步骤（脚本不落仓，位于会话 scratch 目录）：**

1. 进程环境仅加载 `F:\study\opportunity-pilot\.env` 的 `PILOT_*` 变量（未复制入仓、未打印凭据）。
2. 管理连接 `CREATE DATABASE pilot_t13_ui_<hex>`；子进程环境覆盖 `PILOT_DB_NAME`/`PILOT_JWT_SECRET`/`PYTHONUTF8`。
3. 依次执行 `alembic upgrade head`、`pilot.adapters.seed --fixture fixtures/park.json`（p1 16 行）、`pilot.adapters.seed --stage p2`（p2 9 行）。
4. 启动真实 `uvicorn`，`GET /health/ready` 200 后用 `httpx2.Client`（真实 Bearer JWT）驱动完整 E08/C04 流程：
   - `PUT /v1/opportunities/OP-001/requirements`（E03 确认三园区需求）→ 200 `CONFIRMED`；
   - `POST matches`/`proposals` → 201；`POST /v1/opportunities/OP-001/quotes`（8% 折扣）→ 201，`gross_total=353464.00`、`required_roles=["technical","finance"]`；
   - `GET /web/opportunities/OP-001`（Cookie 认证）→ 200 渲染 DRAFT 送审表单（`csrf_token`/`idempotency_key`/`revision`/`content_hash`/`if_match` 齐全）；
   - `POST /web/quotes/{quote_id}/reviews`（Cookie+CSRF）→ **303** `Location: /web/opportunities/OP-001?flash=review_submitted`；`review_rounds` 1 行、`review_tasks` 2 行（tech_1/fin_1）；
   - `POST /web/review-tasks/{fin_task}/decisions`（空理由驳回）→ **422** HTML 回显（`reason` 字段校验、驳回单选回显、新幂等键）；
   - `POST /web/review-tasks/{tech_task}/decisions`（tech_1 同意）→ **303** `?flash=decision_approved`；
   - `POST /web/review-tasks/{fin_task}/decisions`（带理由「需调整折扣」驳回）→ **303** `?flash=decision_rejected`；轮次/报价 `REJECTED`。
5. 截图阶段在本机回环启动一次性代理（随机端口 → `uvicorn` 端口），按 URL 查询参数 `walkthrough_actor` 为每个请求注入对应角色的 `Authorization: Bearer <JWT>`（无头 CLI 无法预设 Cookie）；代理同时原样回放两段流程中真实捕获的 HTML（提交前 DRAFT W04 页与 422 校验回显页，均为 uvicorn 真实渲染字节，仅因浏览器无法回放 POST 而落盘重放）。产品代码零改动。
6. 每张截图使用独立临时 `--user-data-dir`：
   `msedge.exe --headless=new --disable-gpu --hide-scrollbars --no-first-run --no-default-browser-check --disable-extensions --user-data-dir=<临时> --window-size=1440,1400 --virtual-time-budget=4000 --screenshot=<png> <代理URL>`
7. 取证结束：关闭代理与 `uvicorn` 子进程；`DROP DATABASE pilot_t13_ui_<hex> WITH (FORCE)`；复查 `pg_database` 无 `pilot_t13_ui_*`/`pilot_check_*` 残留、无 uvicorn 后台进程。

## 2. AC1–AC10 逐条验收结论

| AC | 结论 | 依据（测试/代码/截图） |
|---|---|---|
| AC1 阈值派单 | **通过** | 单测 `test_required_roles_follow_the_frozen_finance_threshold`（0/5%/5.001%/8%/10% 精确派单，>10% 拒绝）；集成 `test_five_percent_sends_single_technical_task_and_edge_splits_roles`（预算 400000 下 5% 仅派 technical、一票通过即 APPROVED；5.01% 双岗）；阈值常量仅存在于 `src/pilot/domain/approval.py`（AST 断言）。 |
| AC2 审批逻辑独立成用例 | **通过** | 单测 18 条全部离线（零 HTTP/零 DB）覆盖 R5/决定状态机；AST 断言 `domain/review_rules.py` 零框架导入、`api/reviews.py` 无规则复制仅委托 `application/reviews.py`；`/web` 路由复用同一用例（`routes.py` 直接调用 `review_service.*`）。 |
| AC3 送审 E08（R1/R5） | **通过** | `test_submit_review_eight_percent_creates_dual_tasks_with_deadline_and_audit`（201+ETag"2"、48h deadline、`review.submitted` 审计 5 键、幂等重放/异参 409）；R5 全矩阵 `test_r5_*` 3 条（0 候选/2 候选/提交人与 owner 均阻断 422 且 0 行 0 审计 0 占位）；前置条件 `test_submission_preconditions_*`；Web 端 `test_web_w04_submit_errors_rerender_detail_html` 6 类错误全回显。 |
| AC4 待办可见性与 P1 兼容 | **通过** | `test_review_endpoint_role_scoping_and_cross_tenant_visibility`（sales/pm/ka/跨租户 404、停用 403、改岗 403、非受派 404）；M1 回归锁定 `test_p1_legacy_task_rows_keep_pending_only_semantics`（P1 旧行 PENDING-only：关闭后在 PENDING/ALL/APPROVED/REJECTED/EXPIRED/CANCELLED 全部筛选下均不出现，P2 行各状态正常返回）；Web `test_web_w08_list_roles_filters_and_zero_leakage` + W09/W10 权限用例。 |
| AC5 三视角字段裁剪 | **通过** | 集成 C01 用例断言技术快照零金额（12 个金额串 + `"financial"` 键）、财务快照零技术键（`site_readers`/`capacity_result`/`dependency_path`/`citations` 等）；Web 端 `test_web_w09_technical_view_*` HTML 全文断言 15 个金额串 + 7 个敏感词（预算/折扣/税/单价/净额/含税/金额/CNY）不存在、`test_web_w09_finance_view_*` 断言完整金额且零技术块；销售 `review_progress` 无通过意见。截图 `03-tech-task-detail.png` 逐项目检零金额。 |
| AC6 决定与驳回 | **通过** | `test_reject_requires_reason_*`（空/空白/超 100 字 422 `["reason"]`、approve 带理由 422、驳回保留已同意任务、审计无 reason）；`test_technical_reject_cancels_pending_finance_task_in_same_round`；自审 `test_self_approval_is_refused_even_when_task_was_misassigned`（403 即使任务被错派）；Web `test_web_w10_reject_validation_then_rejection_flow`（412 错轮次、422 空理由回显换新键、带理由 303、只读终态含驳回理由与修订提示）。 |
| AC7 同步懒过期（R4） | **通过** | `test_round_deadline_lazy_expiry_persists_expired_and_answers_409`（409 前同连接短事务提交 EXPIRED、审计 cause=deadline/round_timeout 各 1、幂等占位随回滚丢弃、重复读取零新审计）；`test_quote_validity_expiry_asks_quote_expired_and_audit_cause`（cause=quote_validity）；Web 送审 `quote_expired` 路径断言库内持久化 EXPIRED。 |
| AC8 版本/摘要绑定与 C04 | **通过** | **`test_previous_revision_cannot_approve_current`**（roadmap 指定命名）：V1 旧任务/旧轮次/旧摘要决定全部被拒（409 `version_superseded`/412），V2 保持 DRAFT→IN_REVIEW 且 `review_decisions` 0 行，V2 全员通过后决定仅绑 V2；C04 全流程 `test_reject_requires_reason_*`（旧版重送 409 `quote_rejected`、E07 新版本后方可重提、`delivery_packages` 全程 0）。真机截图 05/06 完整走查 C04。 |
| AC9 并发竞态 | **通过** | 5 条并发用例（不同键 [200,409]、同键 [200,200] 同体、互补 approve 收敛 APPROVED、相反决定恒 REJECTED 3 轮复跑、决定 vs 修订三结局串行化无死锁）+ 送审同键并发 [201,201]。 |
| AC10 本地待办 UI 真实运行 | **通过** | 真实 `uvicorn` + 真实无头 Edge 双账号（sales_1/tech_1/fin_1）E08/C04 全流程走查（步骤见 §1），6 张真实截图归档本目录（见 §4），逐张人工目检确认。 |
| AC11 权限/审计/迁移回归 | **通过** | `test_audit_failure_rolls_back_everything_and_key_is_reusable[submit|decide]`（503 全回滚、键可复用）；停用成员重放 403；`alembic check` 零差异；P1 全量回归（`test_foundation.py`）与 T10–T12 零回归（命令 8 全量通过）。 |

**M1 偏差收口**：第一阶段 QA 发现 `GET /v1/review-tasks?status=ALL` 泄露已关闭 P1 旧行（契约 §4.1 要求不出现）。`t13-be` 已提交修复 **`290d650`**（`_listed_rows` 统一加 `or_(round_id IS NOT NULL, status == 'PENDING')`），本阶段在汇合分支上以更新后的 `test_p1_legacy_task_rows_keep_pending_only_semantics` 回归断言（6 种筛选全隐藏 + PENDING 旧行正常返回 + P2 行全状态正常返回）验证通过。

**盲审 R1 收口（`BLIND-REVIEW-PR6-R1.md` 全部 7 项）**：

| 项 | 级别 | 收口方式与证据 |
|---|---|---|
| B1 锁序倒置 | Blocking | `t13-be` `cf3dc4d`：`record_decision` 无锁 probe 仅取坐标，随后严格按 `quotes → review_rounds → review_tasks` FOR UPDATE 加锁；QA 既有 6 条并发用例（相反决定 3 轮、决定 vs 修订、同键/异键并发）在合并分支全部通过，无死锁无 500。 |
| B2 决定缺失价表校验 | Blocking | `t13-be` `cf3dc4d`：决定在写入前以同一加锁 `db_now` 校验 `price_book_valid`；QA 新增 `test_decision_price_window_expired_blocks_before_write_and_retries`：过期 → 409 `price_expired`、round/quote/task 状态不变、decisions 0 行、幂等不缓存；恢复窗口后同键 200。 |
| H1 幂等重放绕过改岗/失权 | High | `t13-be` `cf3dc4d`：实时鉴权前置于 reserve（submit：非 sales/失主 403/404；decide：任务归属 + 角色匹配，自审 403 优先）；QA 新增 `test_h1_submit_replay_after_ownership_transfer_is_never_cached`（商机转给 colleague + sales_1 改岗 finance → 重放 404 不返回缓存 201）与 `test_h1_decision_replay_after_role_change_is_forbidden`（tech_1 改岗 finance/sales → 重放 403 不返回缓存 200）。 |
| H2 测试泄漏孤儿用户 | High | `test_p2_reviews.py` teardown 由 `list(roles)` 改为 `[*roles, *extra_users]`（两文件 insert/delete 逐一核对，净增孤儿 = 0）；一次性清理开发库历史孤儿 2,203 条（仅删无 membership 且非 6 种子用户）；命令 8 前后 `users_total=6 / orphans=0` 完全一致。 |
| M1 `valid_until` 过期二次决定错误码 | Medium | `t13-be` `cf3dc4d`：`closed_decision_code(..., round_deadline_passed)` 按 deadline 是否已过映射 `round_expired`/`quote_expired`；QA 新增集成 `test_validity_only_expiry_second_decision_stays_quote_expired`（首次与第二、三次决定均 409 `quote_expired`）与单测 `test_expired_round_code_follows_whether_the_deadline_really_passed`（两种取值精确断言）。 |
| M2 外连接租户条件 + 改岗读取 | Medium | `t13-be` `cf3dc4d`：外连接补 `rr.tenant_id == rt.tenant_id`；列表按 `required_role == actor.role` 过滤（P1 旧行 required_role IS NULL 兼容）；详情改岗 → 403；QA 新增 `test_m2_role_changed_reviewer_loses_read_access_to_old_role`（403 零快照泄露 + ALL 列表不再返回旧岗位任务 + 恢复岗位后 200）。 |
| M3 计数滞后/警告/覆盖细节 | Medium | `VERIFICATION.md` §5 计数更正为本报告最新实测；`test_p2_web_t13.py` 表单提交改经 `cookie_header()` 传输（Starlette `cookies=` 弃用清零，全量 0 warnings）；`test_r5_submitter_or_owner_as_sole_candidate_blocks_submission` 重写为真实「唯一候选人 == owner/提交人」覆盖（HTTP 端点记录 404 先于 R5 的优先级 + `assign_reviewers` 用例级断言 422）；`test_self_approval_is_refused_even_when_task_was_misassigned` 第二段真实使用 colleague 作为 `submitted_by` 与 `actor=colleague`（403 `self_approval_forbidden`）；新增 `test_concurrent_decision_versus_lazy_expiry_single_terminal_state`（决定 vs 懒过期并发：409 `round_expired`、0 决定、`review.round_expired`+`quote.expired` 审计各精确 1 条、无死锁）。 |

## 3. 自动化测试计数

| 文件 | 用例数 | 说明 |
|---|---:|---|
| `tests/unit/test_p2_reviews_unit.py` | 19 | 纯离线单测（AC1/AC2/AC4–AC7 纯函数层 + M1 `round_deadline_passed` 映射） |
| `tests/integration/test_p2_reviews.py` | 32 | 真实 PostgreSQL API 全矩阵（M1 回归 + R1 新增 B2/H1×2/M1/M2/并发懒过期 6 条） |
| `tests/integration/test_p2_web_t13.py` | 9 | 真实 PostgreSQL + Web 路由/表单/CSRF/裁剪/错误回显（0 弃用警告） |
| 合计（本切片新增） | **60** | 全部通过（含参数化） |

## 4. 真实页面截图（本目录 `.png`，均为真实 `uvicorn` 渲染）

| 文件 | 大小 | 页面与目检结论 |
|---|---:|---|
| [`01-sales-quote-submit.png`](01-sales-quote-submit.png) | 87,622 B | sales_1 W04 商机详情（提交前捕获的 DRAFT 状态）：报价卡片 8%、含税总额 `353464.00 CNY`、折扣率 `0.080000`、必审岗位 technical/finance、内容摘要、「提交审批」表单（隐藏域齐全）、需求 CONFIRMED。中文字体清晰、CSS 真实渲染、无错位。 |
| [`02-tech-todo-list.png`](02-tech-todo-list.png) | 60,939 B | tech_1 W08 我的待办：导航含「我的待办」高亮、状态筛选 6 键、本人 PENDING 任务 1 行（技术审核 · 第 1 轮 · 待处理）、零金额字段。 |
| [`03-tech-task-detail.png`](03-tech-task-detail.png) | 125,375 B | tech_1 W09 技术视角：需求分布（园区 1/2/3 各 80）、容量与匹配（12 台控制器、依赖路径）、方案配置 4 行（数量/单位/依据）、引用证据 D1@2/D2@1、决定表单（同意/驳回单选 + 理由框）。**逐项目检零金额/零预算/零折扣/零税率字段**。 |
| [`04-fin-task-reject-validation.png`](04-fin-task-reject-validation.png) | 139,031 B | fin_1 W09/W10 空理由驳回 422 回显：错误 alert「请检查请求字段」+ `invalid_request` + `reason` 字段提示、驳回单选回显选中、财务视角完整金额（360000.00/353464.00/0.080000/0.130000 与 4 行明细 800.00/4600.00/68000.00/24800.00）、零技术块（无园区/依赖/引用）。 |
| [`05-fin-task-readonly-rejected.png`](05-fin-task-readonly-rejected.png) | 141,403 B | fin_1 带理由驳回后只读终态：「只读」标签、无决定表单、「本轮已驳回」+ 处理时间 + 驳回岗位 财务审核 + 驳回理由 需调整折扣 +「销售需新建报价修订版本」提示、报价/轮次状态 已驳回。 |
| [`06-sales-rejected-resubmit-hint.png`](06-sales-rejected-resubmit-hint.png) | 100,069 B | sales_1 回看 W04：报价状态 REJECTED、审批进度表（technical APPROVED / finance REJECTED）、「报价已被驳回」+ 驳回理由 需调整折扣 +「需新建报价修订版本后方可重新送审」提示、无送审表单。 |

截图均为 1440×1400 PNG，已逐张人工目检确认渲染完整（真实 CSS/字体、无 500、无错位、无原型冒充）；`03-tech-task-detail.png` 视觉复核确认零金额字段。

## 5. 必测命令证据（最终提交上逐条执行，进程内加载 `F:\study\opportunity-pilot\.env`）

```text
python -I -B -X utf8 scripts/check_project.py
  → 校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项
uv lock --check
  → Resolved 42 packages（锁文件未改动）
uv sync --frozen --group dev
  → Checked 41 packages
uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  → All checks passed!
uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  → 72 files already formatted
uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  → Success: no issues found in 72 source files
uv run --frozen pytest -q -m "not postgres"
  → 202 passed, 128 deselected, 0 warnings
PILOT_TEST_POSTGRES=1 uv run --frozen pytest -q
  → 330 passed, 0 warnings（P1 全量 + T10–T13 零回归；命令 8 前后开发库 users_total=6 / 孤儿=0 完全一致）
uv run --frozen alembic check
  → No new upgrade operations detected.
uv run --frozen python -X utf8 scripts/verify_postgres.py
  → 128 passed, 202 deselected, 0 warnings；隔离验证完成，临时数据库已清理。
```

## 6. Anti-Fake 边界声明

- **实接**：全部 E08 `/v1` 端点、纯领域规则、应用用例、同步懒过期、审计、幂等、W04 送审入口与 W08–W10 页面、静态资源、JWT（Bearer/Cookie）、CSRF 双提交、真实 `uvicorn` + 真实 PostgreSQL 集成测试与真机双账号走查、6 张无头 Edge 截图。
- **替身（合成/演示数据，按契约标注）**：`PL-01` 合成价表、`fixtures/park.json` 合成目录与商机、演示有效期（`PILOT_DEMO_PRICE_*`）、`K1` 固定引用白名单、测试期临时签发的 HS256 JWT（无真实登录/身份供应商，`OD-02` 仍 OPEN）、真机截图代理注入的测试 JWT。
- **待接入**：T14 交付中心与授权下载（W11–W13，`进入交付中心` 按钮当前目标页 404 属 T14 范围）、P3 超时撤销/恢复与飞书回调（T15–T19、P7）、真实登录/身份供应商、其他浏览器内核与移动端渲染。

**实接 / 替身 / 待接入一行声明**：T13 E08 后端、纯审批用例、W04/W08–W10 页面、真实 uvicorn + 真实 PostgreSQL 双账号走查与 6 张截图均为**实接**；价表/目录/演示有效期/固定引用/测试 JWT 为契约允许的**合成替身**（OD-02 OPEN）；T14 交付下载、P3 撤销恢复/回调、真实身份供应商为**待接入**。

# T13-FE 执行报告（Wave 03 / P2 · 本地待办、双人决定、驳回与只读终态页面 W08–W10 · 前端切片）

- **分支**：`feat/p2-t13-fe`（基于 `origin/feat/p2-t13-be` @ `c27776c4d37d32b9a0cc543709d14a3dd95ac799`）
- **Commit**：`dc81436062d7243228d3023035cee4fe84ad59a7`
- **变更文件**：9 个（新增 2，修改 7），+1056 / −23 行，全部位于 `src/pilot/web/**`
- **推送**：已推送 `origin/feat/p2-t13-fe`；**未创建 PR**（待 QA-T13 汇合后统一创建 PR #5）
- **实接 / 替身 / 待接入**：**实接** —— W08/W09/W10 与销售送审入口全部直接调用 `pilot.application.reviews` 的 `submit_review` / `list_review_tasks` / `read_review_task` / `record_decision` 及 `quoting.get_quote` 真实用例并实接真实 PostgreSQL（零规则复制、零 Mock、零替身、零待接入项）。

---

## 1. 精确变更文件清单

| 文件 | 类型 | 内容 |
|---|---|---|
| `src/pilot/web/routes.py` | 修改 | 新增 4 条路由：`GET /web/review-tasks`（W08）、`GET /web/review-tasks/{task_id}`（W09）、`POST /web/review-tasks/{task_id}/decisions`（W10）、`POST /web/quotes/{quote_id}/reviews`（销售送审入口）；W04 上下文重构为 `_opportunity_page_data`（错误重渲染复用）+ `_extended_quote_summary`（经 `quoting.get_quote` 扩展 content_hash/blockers/row_version/required_roles/review_progress，触发 AC7 懒过期） |
| `src/pilot/web/forms.py` | 修改 | 新增 `parse_decision_form`（decision/reason/round_no/content_hash）、`parse_review_submit_form`（revision/content_hash/if_match）、`REVIEW_STATUS_FILTERS`、`DECISION_CHOICES`、`_positive_int_field`、`_content_hash_field`；仍为标准库 `urllib.parse.parse_qs`（未新增依赖） |
| `src/pilot/web/rendering.py` | 修改 | `_FLASH_MESSAGES` 追加 `review_submitted` / `decision_approved` / `decision_rejected` 三个白名单 token |
| `src/pilot/web/templates/reviews/list.html` | 新增 | W08 待办列表（状态筛选链接、任务表、分页、空态） |
| `src/pilot/web/templates/reviews/detail.html` | 新增 | W09/W10 详情页：按岗位裁剪快照（技术/财务双视角）、决定表单（can_decide）、只读终态（resolution/驳回理由/修订提示）、错误回显 |
| `src/pilot/web/templates/opportunities/detail.html` | 修改 | 报价面板升级为「报价与审批」：送审表单（DRAFT+can_submit 时）、blockers 警示、审批进度（任务×岗位状态表）、REJECTED 驳回理由与「需新建报价修订版本」提示、错误 alert（409/412/422 重渲染） |
| `src/pilot/web/templates/base.html` | 修改 | 导航按角色：`technical`/`finance` 增加「我的待办」（`/web/review-tasks`，active=`review_tasks`）；sales 保持 商机列表/新建商机（无待办入口） |
| `src/pilot/web/templates/errors/error.html` | 修改 | 返回按钮文案按 `back_url` 切换（`/web/review-tasks` → 「返回待办列表」） |
| `src/pilot/web/static/app.css` | 修改 | 复用既有设计令牌，追加 `.stack-main`、`.hash-code`、`.citation-list`、`.choice-row`/`.choice`（radio 卡片）、`.review-subhead`、`.review-submit-form`、`.field-legend` 等少量样式 |

**红线遵守**：未触碰 `src/pilot/domain/**`、`src/pilot/application/**`、`src/pilot/api/**`、`src/pilot/adapters/**`、`src/pilot/config.py`、`tests/**`、`migrations/**`、`pyproject.toml`、`uv.lock`、`docs/**`、`planning/**`、`scripts/**`、`design-system/**`、`compose.yaml`。工作区遗留的 docs/planning/scripts CRLF 噪音（17 个文件）与本切片无关，未纳入提交。所有提交文件 UTF-8 无 BOM，仓库内 LF。

## 2. 契约口径核对（以冻结文档为唯一事实源）

1. **W 编号按契约 §8.6.2 路由表落地**：`W08 = GET /web/review-tasks`（`reviews/list.html`）、`W09 = GET /web/review-tasks/{task_id}`（`reviews/detail.html`）、`W10 = POST /web/review-tasks/{task_id}/decisions`（成功 303 → `/web/review-tasks?status=PENDING`）。任务 spec 中的「W08 发起送审入口」对应本实现的销售送审表单（见下条），页面编号以契约为准。
2. **销售送审入口**：契约 §8.6.2 的 W 表未单列送审路由；按任务 spec 指定路径实现 `POST /web/quotes/{quote_id}/reviews`，表单渲染于 W04 `opportunities/detail.html` 报价面板。成功 `303 → /web/opportunities/{opportunity_id}?flash=review_submitted`（opportunity_id 由 `quoting.get_quote` 从库内解析，不信任表单回传）；409/412/422 且 actor 为 sales 时**重渲染 W04**（错误 alert + 新幂等键 + 最新报价数据），403/404 渲染 HTML 错误页。
3. **W04 `quote_summary` 上下文扩展**：冻结 7 字段（quote_id/revision/status/gross_total/discount_rate/can_submit/valid_until）原样保留（仍源自 `latest_quote_summary`），追加 `content_hash`/`blockers`/`row_version`/`required_roles`/`review_progress`（源自 `get_quote`，T13-BE 已交付）。`links.reviews` 值保持契约原文 `"/web/review-tasks"`（仅 technical/finance 在快捷入口渲染该链接，sales 点击会 404 故不渲染）。
4. **W10 成功目标**严格按 §8.6.4：`303 Location: /web/review-tasks?status=PENDING` + flash（`decision_approved`/`decision_rejected` 按结果 verdict 选择）。
5. **角色裁剪硬红线**：技术页仅渲染 `snapshot.requirement/match/proposal` + 任务/轮次/报价元数据（id/版本/状态/时间/content_hash/截止），**零金额字段、零 预算/折扣/税/单价/净额/含税/金额/CNY 字样**；财务页仅渲染 `snapshot.financial` + `snapshot.lines`，**零 园区分布/容量计算/依赖路径/引用证据块**（产品名如「门禁读头」属报价行契约字段，正常渲染）。销售侧仅 `review_progress`（进度 + `rejection{role,reason,decided_at}`），永不显示通过意见/内部备注。
6. **错误回显换发新幂等键**：W10 403/409/412/422 重渲染 `reviews/detail.html`（HTTP 状态码原样、错误 code/message/field_errors、保留用户 decision/reason 输入、`idempotency_key` 每次渲染 `uuid4().hex` 换新）；重载失败（如改岗 404）则渲染对应 HTML 错误页。

## 3. W08–W10 精确路由、表单字段与测试选择器（供 QA-T13）

### 3.1 路由与权限

| 路由 | 方法 | 成功 | 权限（应用层强校验，页面零复制） |
|---|---|---|---|
| `/web/review-tasks` | GET | 200 `reviews/list.html` | 仅 `technical`/`finance`；sales/product_manager/knowledge_admin → 404 HTML；停用 403 HTML；未认证 401 HTML |
| `/web/review-tasks/{task_id}` | GET | 200 `reviews/detail.html` | 仅本人受派任务；P1 旧行仅 PENDING 可读（关闭 404），P2 行任意状态只读 200 |
| `/web/review-tasks/{task_id}/decisions` | POST | 303 → `/web/review-tasks?status=PENDING&flash=decision_approved\|decision_rejected` | 仅受派人；自审 403 `self_approval_forbidden`；CSRF 缺失/不符（cookie 认证）→ 403 HTML |
| `/web/quotes/{quote_id}/reviews` | POST | 303 → `/web/opportunities/{opportunity_id}?flash=review_submitted` | 仅 sales owner（受派审批人 403、其他 404）；CSRF 同上 |

W08 查询参数：`status=PENDING|APPROVED|REJECTED|EXPIRED|CANCELLED|ALL`（默认 `PENDING`，非法值 → 422 HTML `invalid_request` `field_errors:["status"]`）；`limit` 1–100 默认 20、`offset` ≥0（同 W01 `_pagination`）。

### 3.2 表单字段（全部 `application/x-www-form-urlencoded`，无 python-multipart）

- **W10 决定表单**：`decision=approve|reject`（radio，无默认选中）、`reason`（textarea，maxlength=100）、隐藏域 `round_no`、`content_hash`、`idempotency_key`（32 hex）、`csrf_token`；`<form method="post" action="/web/review-tasks/{task_id}/decisions" data-single-submit>`。
- **送审表单**（W04 报价面板，仅 `status=DRAFT and can_submit` 且 sales owner 时渲染）：隐藏域 `revision`、`content_hash`、`if_match`（值为带引号的 `"<row_version>"`，如 `"1"`）、`idempotency_key`、`csrf_token`；提交按钮文案「提交审批」。

### 3.3 HTML 选择器速查

| 目标 | 选择器/断言文本 |
|---|---|
| W08 列表入口 | 导航「我的待办」（仅 technical/finance 渲染）；筛选链接 `href="/web/review-tasks?status=PENDING"` 等 |
| W08 任务行 | `href="/web/review-tasks/{RT-id}"`、按钮「查看详情」；空态「暂无待处理任务」（按当前筛选文案变化） |
| W09 技术视角 | 标题「审批材料 · 技术视角」；块「需求分布」「容量与匹配」「方案配置（vN）」「引用证据」 |
| W09 财务视角 | 标题「审批材料 · 财务视角」；块「报价行明细」；字段 含税预算/折扣率/税率/未税小计/折后净额/税额合计/含税总额/超预算金额 |
| W10 表单 | `action=".../decisions"`；`<input type="radio" name="decision" value="approve\|reject">`；`name="reason"` textarea；隐藏域 `round_no`/`content_hash`/`idempotency_key`/`csrf_token` |
| 错误回显 | `.alert-error` + `.code-pill`（错误码）、reason 字段 `.is-invalid` + `aria-invalid="true"`、驳回单选回显 `value="reject" checked` |
| 只读终态 | 页面无 `.../decisions` 表单；标签「只读」；resolution 块「本轮已驳回/通过」+「驳回岗位/驳回理由/驳回时间」；REJECTED 提示「新建报价修订版本」 |
| W04 送审 | `action="/web/quotes/{Q-id}/reviews"` + 按钮「提交审批」；blocked 时「暂不可送审」+「超出预算 N 元，禁止送审。」且无表单 |
| W04 进度 | 「审批进度（第 N 轮）」任务表（岗位/审批人/状态/决定时间）；REJECTED 时 alert「报价已被驳回」+「驳回理由：需调整折扣」 |
| Flash | `review_submitted`→「报价已提交审批，等待审批人处理。」；`decision_approved`→「已同意该报价，决定已记录。」；`decision_rejected`→「已驳回该报价，决定已记录。」 |
| 错误页 | 审批相关 4xx/5xx `back_url="/web/review-tasks"`，按钮文案「返回待办列表」 |
| 零泄露断言 | 技术页 HTML 不得出现：`353464.00/364990.00/360000.00/800.00/4600.00/68000.00/24800.00/192000.00/312800.00/40664.00/0.080000/0.130000/CNY` 及字样 预算/折扣/税/单价/净额/含税/金额；财务页不得出现 园区/依赖路径/引用证据/容量与匹配/需求分布/site_readers；W08 列表页无任何金额与驳回理由 |

复用 `tests/integration/test_p2_web_t10.py` 的 `hidden_value()` / `csrf_cookie_value()` / `cookie_header()` / `assert_html_error()` 辅助函数即可覆盖以上断言。

## 4. 10 条必测命令结果（最终提交 `dc81436` 上执行）

| # | 命令 | 结果 |
|---|---|---|
| 1 | `python -I -B -X utf8 scripts/check_project.py` | ✅ exit 0 —— 「校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项」 |
| 2 | `uv lock --check` | ✅ exit 0 —— Resolved 42 packages（锁文件未改动） |
| 3 | `uv sync --frozen --group dev` | ✅ exit 0 —— Checked 41 packages |
| 4 | `uv run --frozen ruff check src tests migrations scripts/…` | ✅ exit 0 —— All checks passed! |
| 5 | `uv run --frozen ruff format --check …` | ✅ exit 0 —— 69 files already formatted |
| 6 | `uv run --frozen mypy …` | ✅ exit 0 —— Success: no issues found in 69 source files（strict） |
| 7 | `uv run --frozen pytest -q -m "not postgres"` | ✅ exit 0 —— 183 passed |
| 8 | `$env:PILOT_TEST_POSTGRES='1'; uv run --frozen pytest -q`（进程内加载 `F:\study\opportunity-pilot\.env` 的 PILOT_*，未复制 .env、未打印凭据） | ✅ exit 0 —— **270 passed**（P1 全量 + T10–T13 回归零破坏） |
| 9 | `uv run --frozen alembic check` | ✅ exit 0 —— No new upgrade operations detected（零迁移） |
| 10 | `uv run --frozen python -X utf8 scripts/verify_postgres.py` | ✅ exit 0 —— 87 postgres 用例通过 + 「隔离验证完成，临时数据库已清理。」 |

## 5. 隔离冒烟（不落盘，`CREATE DATABASE pilot_t13fe_smoke_<hex>` → alembic → seed → TestClient E2E → DROP）

脚本保留在 worktree `smoke/t13_fe_smoke.py`（**未提交**，运行 `uv run --frozen pytest -q smoke/t13_fe_smoke.py`；测试归 QA-T13），单条 E2E 全流程实测通过（1 passed）：

- **销售送审（C01 8% 双审）**：sales_1 在 W04 见送审表单（csrf/idempotency_key/revision/content_hash/if_match='"1"' 隐藏域齐全）→ 缺 CSRF（cookie 认证）403 HTML 且 `review_rounds` 0 行 → 带 CSRF 303 → `/web/opportunities/{id}?flash=review_submitted` → 同键重放 303 且仅 1 个轮次 → W04 显示 IN_REVIEW + 审批进度（technical/finance 两任务）。
- **tech_1 W08/W09**：列表 1 条待办（零金额泄露）；详情「技术视角」含 需求分布/容量/引用证据，**HTML 全文断言零价格/折扣/预算数字与字样**（15 个金额字符串 + 预算/折扣/税/单价/净额/含税/金额 7 个词均不存在）；cookie+CSRF 提交同意 → 303 → 详情变只读（无 `/decisions` 表单、「已同意」「只读」）。
- **fin_1 W09/W10**：详情含完整金额（353464.00/360000.00/800.00/0.080000）且不含 园区/依赖路径/引用证据/容量与匹配/site_readers；旧轮次绑定（round_no=9）→ 412 HTML 重渲染详情；缺 CSRF → 403 HTML；空理由驳回 → 422 HTML（`is-invalid`、reject 单选回显 checked、**新幂等键 ≠ 旧键**、新 csrf cookie 与表单一致）；带理由「需调整折扣」驳回 → 303 → 只读终态页显示驳回理由 + 「新建报价修订版本」提示。
- **关闭后拦截**：tech_1 重复决定 → 409 `already_decided` HTML 详情重渲染；fin_1 的 ALL 列表页不含驳回理由文本。
- **sales_1 回看**：W04 显示 `REJECTED` + 「需调整折扣」+ 驳回理由块 + 修订提示，且不再渲染送审表单。
- **送审错误路径（C02 + 412/422/409 全集）**：C02（5% 超预算 4990）W04 显示 blockers「超出预算 4990.00 元，禁止送审。」且无表单；强行送审 → 409 `quote_blocked` 重渲染 W04（含错误码 pill）；`if_match='"999"'` → 412 `version_mismatch`；错误 content_hash → 412 `content_hash_mismatch`；停用 fin_1 → 422 `no_eligible_approver`（「需管理员配置审批成员」文案）；价表窗口置过期 → 409 `price_expired`；`valid_until` 置过期 → 409 `quote_expired` 且数据库断言报价已持久化 `EXPIRED`（懒过期提交生效）。
- **权限拦截**：sales_1 / pm_1 访问 W08 → 404 HTML；跨租户 technical 访问 W09/W10 → 404 HTML；同租户非受派 technical（提交后插入 tech_2）→ 404 HTML；停用成员 → 403 HTML；未认证 GET/POST（W08/W09/W10/送审）→ 401 HTML；非法 status=BOGUS → 422 HTML。
- **T10 W01–W07 回归**：W01 列表 200（sales 导航无「我的待办」、technical 有）；W02/W03 创建 303；W04/W05 200；W06/W07 草稿保存 303；未知 `/web/**` 路径 404 HTML。
- **本机开发库洁净**：跑完立即 DROP 临时库；核验 `pg_database` 无 `pilot_t13fe_*` 残留、开发库 `pilot` 仅 `t_demo`/`t_other` 租户且 `review_rounds/review_tasks/review_decisions/quotes/audit_events/idempotency_records` 全 0 行。

## 6. 遗留与交接提示

- **QA-T13**：`tests/**` 归 QA 唯一编辑，本切片未提交任何测试；`smoke/t13_fe_smoke.py` 可作为 `/web/**` 集成测试与浏览器截图脚本的直接参考（环境装载、JWT/CSRF/幂等流、零泄露断言清单见 §3.3/§5）。
- AC10（真实 uvicorn + 双账号浏览器走查 + 截图归档 `planning/progress/<YYYY-MM-DD>/p2/T13/`）归 QA-T13 执行；页面路由/表单/选择器已全部就绪。
- T14（W11–W13 交付中心）不在本切片范围：W04 的 `links.delivery` 与「进入交付中心」按钮按契约保留现有渲染条件（存在报价即显示，目标页面由 T14 落地，当前为 HTML 404）。
- 工作区遗留的 docs/planning/scripts CRLF 噪音（17 个文件）与本切片无关，未纳入提交。

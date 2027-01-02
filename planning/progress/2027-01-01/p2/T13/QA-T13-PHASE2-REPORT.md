# T13-QA 第二阶段报告（Wave 03 / P2 · 汇合 BE+FE、/web 集成测试、真机截图与 PR）

- **分支**：`feat/p2-t13`（从 `feat/p2-t13-qa` @ `7542d3f` 创建；`git merge --no-edit origin/feat/p2-t13-be` 合入 M1 修复 `290d650`、`git merge --no-edit origin/feat/p2-t13-fe` 合入 `dc81436`，两次合并零冲突）
- **QA 提交**：`67a7f15249a66c64754def69cd8afe5d059f0d86`（9 文件 +1248/−9：更新 `test_p2_reviews.py`、新增 `test_p2_web_t13.py`、`VERIFICATION.md` 与 6 张 PNG）
- **已推送**：✅ `origin/feat/p2-t13`
- **PR**：**https://github.com/nieshengkang/opportunity-pilot/pull/6**（OPEN，`feat/p2-t13` → `feat/w1-p0-p1`；任务指令中的「PR #5」按顺序编号实际为 **#6**，因 #5 已被 T12 时钟 CCR 修复 PR 占用；**未合并、未轮询 CI**）
- **实接 / 替身 / 待接入**：**实接** —— 9 条 `/web` 集成测试 + M1 回归锁 + 6 张截图全部经真实 FastAPI/真实 `uvicorn` + 真实 PostgreSQL 16（进程内加载 `F:\study\opportunity-pilot\.env`，未复制 .env、未打印凭据）执行；合成价表/演示有效期/K1 引用/测试 JWT 为契约允许替身（OD-02 OPEN）；T14 交付下载与 P3 撤销/回调为待接入。

---

## 1. 汇合核验（`git diff --name-status origin/feat/w1-p0-p1...HEAD` = 28 文件，零越界）

| 切片 | 文件 |
|---|---|
| T13-BE（8） | `src/pilot/api/reviews.py`、`src/pilot/application/reviews.py`、`src/pilot/domain/review_rules.py`（新增）；`src/pilot/api/main.py`、`src/pilot/api/opportunities.py`、`src/pilot/application/expiry.py`、`src/pilot/application/lifecycle.py`、`src/pilot/application/quoting.py`（修改） |
| T13-FE（9） | `src/pilot/web/templates/reviews/{list,detail}.html`（新增）；`src/pilot/web/{routes,forms,rendering}.py`、`src/pilot/web/static/app.css`、`src/pilot/web/templates/{base,errors/error,opportunities/detail}.html`（修改） |
| QA-T13（11） | `tests/unit/test_p2_reviews_unit.py`、`tests/integration/test_p2_reviews.py`、`tests/integration/test_p2_web_t13.py`、`planning/progress/2027-01-01/p2/T13/VERIFICATION.md` + 6 张 PNG（新增） |

## 2. M1 回归锁定（`tests/integration/test_p2_reviews.py`）

`test_p1_legacy_task_rows_keep_pending_only_semantics` 更新为：
- 已关闭（`round_id IS NULL, status='APPROVED'`）的 P1 旧行在 `status=PENDING/ALL/APPROVED/REJECTED/EXPIRED/CANCELLED` **六种筛选下均不返回**；
- PENDING 的 P1 旧行在 `status=PENDING`/`ALL` 正常返回（详情 200、P2 扩展字段全 `null`、`can_decide=false`）；
- P2 已决定任务在 `status=ALL`/`APPROVED` 正常返回且状态为 `APPROVED`；
- 第一阶段标注 M1 偏差的临时注释已移除。**结论：`t13-be` `290d650` 修复经回归验证通过，M1 收口。**

## 3. `/web` 集成测试（`tests/integration/test_p2_web_t13.py`，9 条，全部 `@pytest.mark.postgres`）

| # | 用例 | 覆盖 |
|---|---|---|
| 1 | `test_web_w04_renders_submit_form_and_review_flow` | DRAFT+can_submit 渲染送审表单（`csrf_token`/`idempotency_key`/`revision`/`content_hash`/`if_match='"1"'`）；Cookie 缺 CSRF → 403 HTML 且 0 轮次；带 CSRF → `303 /web/opportunities/{id}?flash=review_submitted`；同键重放 303 仍 1 轮次；IN_REVIEW 进度表无通过意见 |
| 2 | `test_web_w04_submit_errors_rerender_detail_html` | 6 类送审错误 HTML 回显（不 500）：C02 `409 quote_blocked`（页面无表单+显示「超出预算 4990.00 元，禁止送审。」）、`412 version_mismatch`、`412 content_hash_mismatch`、`422 no_eligible_approver`（需管理员文案）、`409 price_expired`、`409 quote_expired`（库内持久化 EXPIRED 懒过期提交生效） |
| 3 | `test_web_w04_submit_permissions` | 未认证 401 / 停用 403 / 未受派审批人 404 / 非 owner 销售 404，0 轮次 0 状态变化 |
| 4 | `test_web_w08_list_roles_filters_and_zero_leakage` | tech/fin 仅见本人 PENDING（列表零金额零驳回理由）；`status=ALL/APPROVED/PENDING/EXPIRED/CANCELLED` 筛选与空态；`status=BOGUS` → 422 HTML `["status"]`；导航角色隔离（sales 无「我的待办」、tech/fin 有）；sales/pm/ka/跨租户 404、停用 403、未认证 401 |
| 5 | `test_web_w09_technical_view_is_cropped_and_decision_form_renders` | 技术块（需求分布/容量与匹配/方案配置/引用证据 D1@2）+ 决定表单隐藏域齐全；**HTML 全文零 15 个金额串与 7 个敏感词（预算/折扣/税/单价/净额/含税/金额/CNY）** |
| 6 | `test_web_w09_finance_view_shows_money_without_technical_blocks` | 完整金额（353464.00/360000.00/0.080000/800.00）与报价行明细；**HTML 全文零技术块（园区/依赖路径/引用证据/容量与匹配/需求分布/site_readers）**（产品名「门禁读头」属契约报价行字段，正常渲染） |
| 7 | `test_web_w10_csrf_missing_then_approve_flow` | 缺 CSRF 403 HTML 0 决定；同意 → `303 ?flash=decision_approved`；详情变只读终态（无 `/decisions` 表单、「只读」） |
| 8 | `test_web_w10_reject_validation_then_rejection_flow` | 错 `round_no` → 412 HTML 重渲染；空理由驳回 → 422 HTML（`reject` checked 回显 + `aria-invalid` + **新幂等键 ≠ 旧键** + CSRF cookie 保持）；approve 带理由 422；带理由「需调整折扣」→ `303 ?flash=decision_rejected`；只读终态含驳回理由与「新建报价修订版本」；sales 回看 W04 见 REJECTED+理由+修订提示+无送审表单 |
| 9 | `test_web_w09_w10_access_control` | 非受派（owner/colleague/另一审批人/pm/ka）404、跨租户 technical 404、停用成员 403、未认证 GET/POST 401、0 决定 0 状态变化 |

## 4. AC10 真机走查与截图（6/6 目检通过）

隔离临时库 `pilot_t13_ui_<hex>`（alembic → p1+p2 seed → 真实 `/v1` API 准备 8% C01/C04 → 跑完立即停止 `uvicorn` 并 `DROP DATABASE`，复查 0 残留临时库、无 uvicorn 后台进程）。真实 `uvicorn` HTTP 走查实录：E03 确认 200 → E04/E05/E06 201（`gross_total=353464.00`）→ W04 DRAFT 表单 → W08 送审 303 → fin 空理由 422 回显 → tech 同意 303 → fin 驳回 303（C04 完整闭环）。

| 截图 | 大小 | 目检结论 |
|---|---:|---|
| `01-sales-quote-submit.png` | 87,622 B | sales_1 W04 DRAFT 报价卡片 + 送审表单（真实提交前捕获页）；中文清晰、CSS 真实渲染 |
| `02-tech-todo-list.png` | 60,939 B | tech_1 W08 本人 PENDING 任务 1 行、6 键状态筛选、导航「我的待办」、零金额 |
| `03-tech-task-detail.png` | 125,375 B | 技术视角 4 材料块 + 决定表单；**逐项目检零金额字段** |
| `04-fin-task-reject-validation.png` | 139,031 B | 财务视角完整金额明细 + 空理由驳回 422 校验回显（真实 POST 响应捕获页） |
| `05-fin-task-readonly-rejected.png` | 141,403 B | 只读终态：无表单、「只读」、「本轮已驳回」+ 驳回理由 需调整折扣 + 修订提示 |
| `06-sales-rejected-resubmit-hint.png` | 100,069 B | sales 回看 W04：REJECTED + 驳回理由 + 「需新建报价修订版本」提示、无送审表单 |

截图方法：无头 Edge `--headless=new`（1440×1400、独立临时 profile）经一次性本机回环代理注入测试 JWT（按 `walkthrough_actor` 查询参数选角色）；提交前 DRAFT 页与 422 回显页为 uvicorn 真实渲染字节的原样重放（浏览器无法回放 POST），全程产品代码零改动，VERIFICATION.md §1 已如实披露。

## 5. 10 条必测命令精确结果（最终提交 `67a7f15`）

| # | 命令 | 退出码 | 结果 |
|---|---|---|---|
| 1 | `python -I -B -X utf8 scripts/check_project.py` | **0** | 校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项 |
| 2 | `uv lock --check` | **0** | Resolved 42 packages in 1ms |
| 3 | `uv sync --frozen --group dev` | **0** | Checked 41 packages |
| 4 | `uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | **0** | All checks passed! |
| 5 | `uv run --frozen ruff format --check …` | **0** | 72 files already formatted |
| 6 | `uv run --frozen mypy src tests migrations …` | **0** | Success: no issues found in 72 source files（strict） |
| 7 | `uv run --frozen pytest -q -m "not postgres"` | **0** | 201 passed, 122 deselected |
| 8 | `PILOT_TEST_POSTGRES=1 uv run --frozen pytest -q` | **0** | **323 passed**, 15 warnings（P1 全量 + T10–T13 零回归） |
| 9 | `uv run --frozen alembic check` | **0** | No new upgrade operations detected. |
| 10 | `uv run --frozen python -X utf8 scripts/verify_postgres.py` | **0** | **122 passed**, 201 deselected +「隔离验证完成，临时数据库已清理。」 |

（`.env` 以 `source F:\study\opportunity-pilot\.env` 进程内加载 `PILOT_*`，未复制、未打印凭据。）

**洁净度核验**：开发库仅 `t_demo`/`t_other` 租户，`quotes/review_rounds/review_tasks/review_decisions/audit_events/idempotency_records/delivery_packages/artifacts/非种子商机` 全部 0 行；`pg_database` 无 `pilot_check_%`/`pilot_t13_%`/`pilot_ui_%` 残留；无 uvicorn 后台进程。

## 6. 0 断链校验

Python 脚本扫描 `VERIFICATION.md` 全部相对 Markdown 链接（剥离代码块后正则提取）：**checked=13, broken=0（ALL LINKS OK）** —— 含 7 个上级文档链接（`../../../../../` 五级 × 6 + `../T10/`）与 6 张截图相对链接，全部解析至真实文件。

## 7. PR

- **PR URL**：https://github.com/nieshengkang/opportunity-pilot/pull/6（任务指令序列号 #5 已被 T12 时钟 CCR PR 占用，实际创建为 **#6**；`feat/p2-t13` → `feat/w1-p0-p1`，OPEN）
- **HEAD SHA**：`67a7f15249a66c64754def69cd8afe5d059f0d86`
- **总变更文件数**（相对 `origin/feat/w1-p0-p1`）：**28**（BE 8 + FE 9 + QA 11）
- 按要求**未合并 PR、未轮询远端 CI**。

## 8. 实接 / 替身 / 待接入一行声明

T13 E08 后端与纯审批用例、W04/W08–W10 页面、53 条新增测试（TestClient + 真实 PostgreSQL）、真实 `uvicorn` + 无头 Edge 双账号 E08/C04 走查与 6 张截图、M1 修复回归均为**实接**；`PL-01` 合成价表/演示有效期/K1 固定引用/测试临时 JWT 为契约允许的**替身**（`OD-02` OPEN）；T14 交付下载（W11–W13）、P3 超时撤销/恢复与飞书回调、真实登录/身份供应商为**待接入**。

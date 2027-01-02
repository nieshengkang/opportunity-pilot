# T13-QA 盲审 R1 返工报告（Wave 03 / P2 · 合入 BE 修复 + H2/M3 修复 + B2/H1/M1/M2/并发回归）

- **分支**：`feat/p2-t13`（PR #6 的 head 分支；**未 force-push**，正常快进推送）
- **本阶段 QA 提交**：`24bee0b test(T13-QA): R1 blind-review rework — H2/M3 fixes, B2/H1/M1/M2 regressions`（4 文件 +331/−37）
- **合入**：`git merge --no-edit origin/feat/p2-t13-be`（零冲突合入盲审 R1 修复 `cf3dc4d`，合并提交 `9855c6f`）
- **新 HEAD SHA**：**`24bee0b8931a9d94ec7f25ff6cc042d61bc70482`**
- **已推送**：✅ `origin/feat/p2-t13`；PR #6 描述已用 `gh pr edit 6 --body-file` 刷新（**未合并、未轮询远端 CI**）
- **实接 / 替身 / 待接入**：**实接** —— 全部 R1 回归与修复验证在真实 FastAPI + 真实 PostgreSQL 16 上实测（进程内加载 `F:\study\opportunity-pilot\.env`，未复制 .env、未打印凭据）；价表/目录/演示有效期/测试 JWT 为契约允许替身（OD-02 OPEN）；T14 交付下载与 P3 撤销/回调为待接入。

---

## 1. 白名单核验（`git diff --name-status origin/feat/w1-p0-p1...HEAD` = **27 文件**，零越界）

`T13-BE 8 + T13-FE 9 + QA-T13 10`（QA 10 = 6 PNG + VERIFICATION.md + 3 测试文件）。`migrations/**`、`pyproject.toml`/`uv.lock`、`docs/**`、既有 P1/T10–T12 测试、6 张已目检 PNG 全部零改动；本阶段仅触碰 4 个白名单文件（3 测试 + VERIFICATION.md）。

## 2. 逐项收口（对齐返工指令）

### H2（High）孤儿用户泄漏 — **收口**
- `tests/integration/test_p2_reviews.py` teardown 删除列表由 `list(roles)` 改为 `[*roles, *extra_users]`；逐一核对两个 QA 测试文件的 `t.users.insert`（2 处，均 `[*roles, *extra_users]`）与 `t.users.delete`（2 处，均含 `extra_users`）——**每次运行净增孤儿用户 = 0**。
- 一次性清理开发库历史孤儿：`DELETE FROM users WHERE id NOT IN (SELECT user_id FROM memberships) AND id NOT IN ('sales_1','sales_2','tech_1','fin_1','pm_1','kb_1')` → **deleted=2203**，未触碰任何种子用户/租户。
- 命令 8 前后实测：**BEFORE users_total=6 / orphans=0 → AFTER users_total=6 / orphans=0**（完全一致，净增 0）。

### M3-1（Medium）15 条 Starlette 弃用警告 — **收口（0 warnings）**
- `tests/integration/test_p2_web_t13.py` 的 `form_post` 辅助函数将 `cookies=cookies` 改为经 `headers |= cookie_header(cookies)` 传输（全部 16 处调用经该辅助函数，单点修复）。
- 全量 pytest 与 `verify_postgres.py` 实测 **0 warnings**（此前 15 条 DeprecationWarning 全部消除）。

### M3-2（Medium）2 处既有测试细节 — **收口**
- `test_r5_submitter_or_owner_as_sole_candidate_blocks_submission` 重写为真实覆盖「唯一有效候选人 == 提交人/owner」：
  - 场景一：owner 用户持 technical membership（候选人集合非空）+ colleague 拥有商机 —— API 端点实测记录「H1 销售所有者 404 先于 R5」的优先级；`assign_reviewers` 用例（/web 表单复用同一函数）对真实租户 memberships 断言 422 `no_eligible_approver`、`field_errors=[]`、0 轮次/0 任务/报价保持 DRAFT；
  - 场景二：colleague 拥有商机并持唯一 finance membership（提交人即候选人）→ 用例级 422 断言同上；
  - 全程候选人集合非空（technician 转持 finance 保持每岗位 1 候选），非 0 候选人场景。
- `test_self_approval_is_refused_even_when_task_was_misassigned` 第二段真实使用 **colleague 作为 submitted_by**（colleague 自己的商机 + `actor=colleague` 送审，DB 断言 `round.submitted_by == colleague`）、任务错派给 colleague 后以 **`actor=colleague`** 提交决定 → `403 self_approval_forbidden`。

### M3-3 / R1 回归（B2 / H1 / M1 / M2 / M3 并发）— **收口**（6 条新集成用例 + 1 条单测）
| 用例 | 断言 |
|---|---|
| `test_decision_price_window_expired_blocks_before_write_and_retries`（B2） | PL-01 过期 → `POST /decisions` 409 `price_expired`；round=PENDING / quote=IN_REVIEW / task=PENDING、`review_decisions` 0 行、幂等不缓存；恢复窗口后**同一 Idempotency-Key** 重试 200 |
| `test_h1_submit_replay_after_ownership_transfer_is_never_cached`（H1） | 送审成功（键 K1）后商机转给 colleague + sales_1 改岗 finance → 重放 K1 返回 **404 `not_found`**（非缓存 201）；恢复角色仍 404（已失主） |
| `test_h1_decision_replay_after_role_change_is_forbidden`（H1） | 决定成功（键 K2）后 tech_1 改岗 finance → 重放 K2 **403 `forbidden`**（非缓存 200）；改岗 sales 仍 403 |
| `test_validity_only_expiry_second_decision_stays_quote_expired`（M1） | `valid_until <= now < deadline_at`：首次决定 409 `quote_expired` 且 EXPIRED 持久化；换新键**第二次**、**第三次**决定仍 **409 `quote_expired`**（绝非 `round_expired`） |
| 单测 `test_expired_round_code_follows_whether_the_deadline_really_passed`（M1） | `closed_decision_code("EXPIRED","EXPIRED",round_deadline_passed=False)=="quote_expired"`、`round_deadline_passed=True=="round_expired"`，及 `decide()` 两条完整路径断言 |
| `test_m2_role_changed_reviewer_loses_read_access_to_old_role`（M2） | tech_1 改岗 finance 后：`GET /v1/review-tasks/{tech_task_id}` → **403 `forbidden`**（响应零 `site_readers`/`capacity_result` 泄露）；`GET /v1/review-tasks?status=ALL` 不再返回旧 technical 任务；恢复岗位后详情 200 |
| `test_concurrent_decision_versus_lazy_expiry_single_terminal_state`（M3 并发） | deadline 过期时双线程并发 `POST /decisions` + `GET /v1/review-tasks` → 无死锁、决定 **409 `round_expired`**、`review_decisions` 0 行、`review.round_expired` 与 `quote.expired` 审计**各精确 1 条**、round/quote 收敛 EXPIRED |

## 3. 10 条必测命令（最终提交 `24bee0b`，全部退出码 0、**0 warnings**）

| # | 命令 | 退出码 | 精确结果 |
|---|---|---|---|
| 1 | `python -I -B -X utf8 scripts/check_project.py` | **0** | 校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项 |
| 2 | `uv lock --check` | **0** | Resolved 42 packages in 3ms |
| 3 | `uv sync --frozen --group dev` | **0** | Checked 41 packages |
| 4 | `ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | **0** | All checks passed! |
| 5 | `ruff format --check …` | **0** | 72 files already formatted |
| 6 | `mypy src tests migrations …`（strict） | **0** | Success: no issues found in 72 source files |
| 7 | `pytest -q -m "not postgres"` | **0** | **202 passed, 128 deselected**, 0 warnings |
| 8 | `PILOT_TEST_POSTGRES=1 pytest -q` | **0** | **330 passed**, 0 warnings（202+128=330；P1 全量 + T10–T13 零回归） |
| 9 | `alembic check` | **0** | No new upgrade operations detected. |
| 10 | `python -X utf8 scripts/verify_postgres.py` | **0** | **128 passed, 202 deselected**, 0 warnings +「隔离验证完成，临时数据库已清理。」 |

**命令 8 前后洁净度对账**：`users_total=6`（仅 sales_1/sales_2/tech_1/fin_1/pm_1/curator_1 种子）、孤儿用户 **0**（前后一致，净增 0）；业务表（quotes/review_rounds/review_tasks/review_decisions/audit_events/idempotency_records/非种子商机）全部 **0 行**；`pg_database` 无 `pilot_check_%`/`pilot_t13_%` 残留。

## 4. VERIFICATION.md 刷新与 0 断链

- 范围行更正为精确 **27 个文件**（T13-BE 8 + T13-FE 9 + QA-T13 10）；
- 新增「盲审 R1 收口」7 项对照表（B1/B2/H1/H2/M1/M2/M3 逐项修复来源与 QA 证据）；
- 测试计数表刷新（19 + 32 + 9 = **60 条**）；§5 命令计数全部实测刷新（202+128=330、0 warnings、verify_postgres 128 passed）；
- Python 脚本校验全部相对 Markdown 链接：**checked=13, broken=0（ALL LINKS OK）**（含 6 个 `../../../../../` 五级上级链接与 6 张截图链接）。

## 5. Git 与 PR

- `git add` 显式 4 个白名单文件（UTF-8 无 BOM + LF 字节级验证通过），**未使用 `git add -A`**；
- 推送 `67a7f15..24bee0b feat/p2-t13 -> origin/feat/p2-t13`（快进，未 force-push）；
- `gh pr edit 6` 已刷新 PR #6 描述（最新 HEAD SHA `24bee0b`、27 文件清单、最新测试计数与 0 warnings、R1 七项收口说明）；PR #6 保持 OPEN，**未合并、未轮询远端 CI**。

**一行声明**：T13 E08 后端（含盲审 R1 全部修复）、纯审批用例、W04/W08–W10 页面、60 条新增测试（真实 PostgreSQL）、真机走查与 6 张截图均为**实接**；`PL-01` 合成价表/演示有效期/K1 固定引用/测试临时 JWT 为契约允许的**替身**（`OD-02` OPEN）；T14 交付下载、P3 撤销恢复/飞书回调、真实身份供应商为**待接入**。

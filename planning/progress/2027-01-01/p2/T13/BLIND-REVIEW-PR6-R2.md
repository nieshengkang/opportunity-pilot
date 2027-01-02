# T13 / PR #6 返工第二轮异源独立盲审报告（R2 · 只读）

- **审查对象**：PR #6（分支 `feat/p2-t13`，基准 `origin/feat/w1-p0-p1`，HEAD `24bee0b8931a9d94ec7f25ff6cc042d61bc70482`）
- **审查方式**：异源独立盲审 R2（只读隔离 worktree `t13-blind-review-r2`，零仓库文件修改，未合并/approve PR，远端 CI 仅单次快照查询）
- **审查时间**：2027-01-01
- **合并建议**：**`Ready to Merge`**（**0 Blocking / 0 High / 0 Medium**；R1 全部 7 项缺陷 B1/B2/H1/H2/M1/M2/M3 均已逐条闭环验证通过，27 文件白名单零越界，10 条必测命令全绿且 **0 warnings**，命令 8 前后本机开发库 `users_total=6 / orphans=0` 零泄漏，远端 CI 双任务全绿）

---

## 1. 一句话结论与分级统计

PR #6 返工提交（`cf3dc4d` + `9855c6f` + `24bee0b`）已彻底关闭 R1 盲审提出的全部 7 项问题（2 Blocking / 2 High / 3 Medium），无新增回归；27 个白名单文件零越界且编码/截图合规，10 条必测命令（330 条测试 + 隔离库迁移回退演练）全部通过且清零全部警告，开发库洁净度完全保持，远端 CI 与 HEAD 一致全绿，建议 **`Ready to Merge`**。

| 级别 | 数量 | 条目摘要 |
|---|---:|---|
| **Blocking** | **0** | 无（R1 B1、B2 均已彻底关闭） |
| **High** | **0** | 无（R1 H1、H2 均已彻底关闭） |
| **Medium** | **0** | 无（R1 M1、M2、M3 均已彻底关闭） |
| **Passed** | **33** | 27 文件白名单零越界、全量文本 Blob UTF-8 无 BOM + LF、6 张已审 PNG 零改动、R1 全部 7 项（B1/B2/H1/H2/M1/M2/M3）逐行代码与实测闭环、领域纯度零框架导入、零交付物/零 `python-multipart`、`VERIFICATION.md` 精确计数与 13 条相对链接 0 断链、全套 10 条必测命令全绿（0 warnings）、命令 8 前后及命令 10 后开发库零孤儿零残留、远端 CI 双任务 `SUCCESS` |

> 另附 **3 项非阻塞 Low 观察**（见 §6），均不构成合入阻塞，留作后续顺手清理参考。

---

## 2. R1 全部 7 项（B1 / B2 / H1 / H2 / M1 / M2 / M3）逐条关闭核验表

对照 R1 报告（`F:\study\opportunity-pilot\planning\progress\2027-01-01\p2\T13\BLIND-REVIEW-PR6-R1.md`）与 R1→R2 增量 diff（`67a7f15..24bee0b`，仅改动 6 个白名单文件：`application/reviews.py`、`domain/review_rules.py`、`test_p2_reviews.py`、`test_p2_web_t13.py`、`test_p2_reviews_unit.py`、`VERIFICATION.md`）：

| R1 编号 | 原级别 | 核验状态 | 逐行代码与独立复跑闭环依据 |
|---|---|---|---|
| **B1** | Blocking | **已彻底关闭** | `src/pilot/application/reviews.py::record_decision`（L860, L911–944）：先以无锁 probe（`_assigned_task_row(..., lock=False)`）读取 `quote_id`/`quote_rev`/`round_id` 坐标，随后严格按 **`quotes (FOR UPDATE)` → `review_rounds (FOR UPDATE)` → `review_tasks (FOR UPDATE)`** 顺序加锁并重新读取权威行，与 `quoting.py::revise_quote` 及 `expiry.py::expire_quote_if_needed` 锁序完全一致；`_persist_decision` 驳回批量取消同轮任务在已持 `quotes`/`review_rounds` 排他锁下串行化，彻底消除 AB-BA 死锁风险。全部并发集成测试（相反决定 3 轮、决定 vs 修订、决定 vs 懒过期、互补通过、同键/异键决定）独立复跑全通过，0 死锁 0 500。 |
| **B2** | Blocking | **已彻底关闭** | `src/pilot/application/reviews.py::record_decision`（L956, L991–992）：在 `detect_round_expiry` 与 `review_rules.decide` 校验之后、`_persist_decision` 写入之前，使用同一加锁数据库 UTC 时间 `db_now` 执行 `if not lifecycle.price_book_valid(lifecycle.load_price_book(conn, actor.tenant_id), db_now): raise errors.price_expired()`。异常触发整事务回滚，轮次/任务/报价状态不变、无决定行、无审计行、不留幂等占位。新增集成测试 `test_decision_price_window_expired_blocks_before_write_and_retries`（`test_p2_reviews.py:1945–1971`）完整断言了过期 409 `price_expired`、各表原态/0 行/0 幂等缓存，以及恢复 `PL-01` 窗口后**同幂等键**重试返回 200。 |
| **H1** | High | **已彻底关闭** | `src/pilot/application/reviews.py`：① `submit_review`（L171–202）在 `idempotency.reserve` 之前实时校验非 `sales`（受派审批人 403、其余 404）及当前商机 `owner_id == actor.user_id`（失权 404）；② `record_decision`（L860–892）在 `idempotency.reserve` 之前实时校验任务受派归属（404）、P1 旧行（409）、角色与 `required_role` 一致（403，且保留自审 403 优先级）。新增集成测试 `test_h1_submit_replay_after_ownership_transfer_is_never_cached`（商机易主 + 销售改岗 finance → 重放 404、恢复 sales 仍非 owner → 404）与 `test_h1_decision_replay_after_role_change_is_forbidden`（`technical → finance` 与 `technical → sales` → 重放均 403）全部实测通过。 |
| **H2** | High | **已彻底关闭** | `tests/integration/test_p2_reviews.py:614` teardown 已修正为 `conn.execute(t.users.delete().where(t.users.c.id.in_([*roles, *extra_users])))`，与第 560 行插入列表完全对称（并与 `test_p2_web_t13.py:346` 一致）。本轮独立复跑命令 8 **前后**及命令 10 后实测本机开发库 `pilot`：`users_total=6, orphans=0` → `users_total=6, orphans=0`（**净增 = 0**，历史孤儿亦已清零）。 |
| **M1** | Medium | **已彻底关闭** | `src/pilot/domain/review_rules.py:101–122, 136, 168–186`：`closed_decision_code` 与 `DecisionInputs` 新增 `round_deadline_passed: bool = True`，`EXPIRED` 轮次按 `round_deadline_passed` 分别映射 `"round_expired"` / `"quote_expired"`；`application/reviews.py:981` 传入 `cast(datetime, round_row["deadline_at"]) <= db_now`。新增单测 `test_expired_round_code_follows_whether_the_deadline_really_passed`（`test_p2_reviews_unit.py:340–365`）与集成测试 `test_validity_only_expiry_second_decision_stays_quote_expired`（`test_p2_reviews.py:2022–2043`，连续 3 次决定均断言 409 `quote_expired`）全部通过。 |
| **M2** | Medium | **已彻底关闭** | `src/pilot/application/reviews.py`：① `_listed_rows`（L477–487）外连接补齐复合键 `and_(rr.tenant_id == rt.tenant_id, rr.id == rt.round_id)`，且追加 `or_(rt.required_role.is_(None), rt.required_role == actor.role)`（改岗后旧岗位任务不再出现，同时兼容 `required_role IS NULL` 的 P1 旧行）；② `read_review_task`（L564–565）新增 `if row["required_role"] is not None and actor.role != str(row["required_role"]): raise errors.forbidden()`。新增集成测试 `test_m2_role_changed_reviewer_loses_read_access_to_old_role`（`test_p2_reviews.py:2046–2075`）断言改岗后详情 403 且响应无 `site_readers` 泄露、`status=ALL` 列表不返回旧任务、恢复岗位后 200 恢复可读，全部通过。 |
| **M3** | Medium | **已彻底关闭** | ① `tests/integration/test_p2_web_t13.py:490–493` 改为 `headers |= cookie_header(cookies)`，独立复跑命令 7/8/10 确认全部 **0 warnings**（15 条 Starlette `DeprecationWarning` 彻底清零）；② `test_r5_submitter_or_owner_as_sole_candidate_blocks_submission`（`test_p2_reviews.py:1203–1267`）真正覆盖非空单候选人 `== owner` 与 `== colleague submitter` 的 `assign_reviewers` 422 阻断并记录 API 404 优先级；③ `test_self_approval_is_refused_even_when_task_was_misassigned`（`test_p2_reviews.py:1284–1301`）第二段真正以 `actor=case.colleague` 送审并验证 `submitted_by == case.colleague` 与错派后自审 403；④ 新增 `test_concurrent_decision_versus_lazy_expiry_single_terminal_state`（`test_p2_reviews.py:2078–2111`）验证决定 vs 懒过期并发无死锁、409 `round_expired`、0 决定、双审计各精确 1 条；⑤ `VERIFICATION.md` 计数与实测完全一致（27 文件、`202 passed, 128 deselected` / `330 passed` / `128 passed, 202 deselected`、均 0 warnings），Python 脚本校验全部 **13 条相对链接 0 断链**。 |

---

## 3. 27 文件白名单、编码与零越界核验

命令：`git diff --name-status origin/feat/w1-p0-p1...HEAD`
结果：精确 **27 个文件**（`T13-BE 8 + T13-FE 9 + QA-T13 10`），**0 越界、0 禁止文件触碰**。

| 切片 | # | 状态 | 文件路径 | Git Blob 编码/EOL（HEAD） | 白名单核验 |
|---|---:|---|---|---|---|
| T13-BE | 1 | M | `src/pilot/api/main.py` | UTF-8 无 BOM · LF | 通过 |
| T13-BE | 2 | M | `src/pilot/api/opportunities.py` | UTF-8 无 BOM · LF | 通过 |
| T13-BE | 3 | A | `src/pilot/api/reviews.py` | UTF-8 无 BOM · LF | 通过 |
| T13-BE | 4 | M | `src/pilot/application/expiry.py` | UTF-8 无 BOM · LF | 通过 |
| T13-BE | 5 | M | `src/pilot/application/lifecycle.py` | UTF-8 无 BOM · LF | 通过 |
| T13-BE | 6 | M | `src/pilot/application/quoting.py` | UTF-8 无 BOM · LF | 通过 |
| T13-BE | 7 | A | `src/pilot/application/reviews.py` | UTF-8 无 BOM · LF | 通过 |
| T13-BE | 8 | A | `src/pilot/domain/review_rules.py` | UTF-8 无 BOM · LF | 通过 |
| T13-FE | 9 | M | `src/pilot/web/forms.py` | UTF-8 无 BOM · LF | 通过 |
| T13-FE | 10 | M | `src/pilot/web/rendering.py` | UTF-8 无 BOM · LF | 通过 |
| T13-FE | 11 | M | `src/pilot/web/routes.py` | UTF-8 无 BOM · LF | 通过 |
| T13-FE | 12 | M | `src/pilot/web/static/app.css` | UTF-8 无 BOM · LF | 通过 |
| T13-FE | 13 | M | `src/pilot/web/templates/base.html` | UTF-8 无 BOM · LF | 通过 |
| T13-FE | 14 | M | `src/pilot/web/templates/errors/error.html` | UTF-8 无 BOM · LF | 通过 |
| T13-FE | 15 | M | `src/pilot/web/templates/opportunities/detail.html` | UTF-8 无 BOM · LF | 通过 |
| T13-FE | 16 | A | `src/pilot/web/templates/reviews/detail.html` | UTF-8 无 BOM · LF | 通过 |
| T13-FE | 17 | A | `src/pilot/web/templates/reviews/list.html` | UTF-8 无 BOM · LF | 通过 |
| QA-T13 | 18 | A | `tests/unit/test_p2_reviews_unit.py` | UTF-8 无 BOM · LF | 通过 |
| QA-T13 | 19 | A | `tests/integration/test_p2_reviews.py` | UTF-8 无 BOM · LF | 通过 |
| QA-T13 | 20 | A | `tests/integration/test_p2_web_t13.py` | UTF-8 无 BOM · LF | 通过 |
| QA-T13 | 21 | A | `planning/progress/2027-01-01/p2/T13/VERIFICATION.md` | UTF-8 无 BOM · LF | 通过 |
| QA-T13 | 22–27 | A | `planning/progress/2027-01-01/p2/T13/01..06-*.png`（6 张） | 合法 PNG 签名 `89504e470d0a1a0a`，相对 R1 `67a7f15` **零改动** | 通过 |

- **专项静态校验**：
  - 文本 Blob（21 个）：`bad_blobs=[]`（全部 UTF-8 无 BOM + 纯 LF）；
  - 6 张已审 PNG：`png_ok=6`，`git diff 67a7f15..HEAD -- planning/progress/2027-01-01/p2/T13/*.png` 为空（零改动）；
  - `VERIFICATION.md` 相对链接：`rel_links_count=13, broken=[]`（0 断链）；
  - `src/pilot/domain/*.py` 纯度：AST 扫描 `domain_purity_issues=[]`（零框架/ORM/Pydantic 导入）；
  - `src/` diff 禁项扫描：`delivery_packages=0`、`artifacts=0`、`python-multipart=0`；
  - 禁止路径零改动：`migrations/**`、`pyproject.toml`、`uv.lock`、`src/pilot/config.py`、既有测试、`docs/**`、`AGENTS.md`、`.ai/**`、`.github/**`、`WORK_STATE.md`、`planning/ISSUE_CATALOG.csv`、`planning/issues/**`、`planning/UI_ROUTES.csv`、`design-system/**`、`fixtures/**`、`scripts/**`、`compose.yaml` 全部 0 改动。

---

## 4. 全套 10 条必测命令独立复跑与开发库洁净度核验

执行方式：进程内加载 `F:\study\opportunity-pilot\.env`（严禁复制 `.env`、未打印任何凭据），在只读隔离 worktree `t13-blind-review-r2`（HEAD `24bee0b8931a9d94ec7f25ff6cc042d61bc70482`）上逐条独立复跑：

| # | 命令 | 退出码 | 精确输出摘要 |
|---:|---|---:|---|
| 1 | `python -I -B -X utf8 scripts/check_project.py` | `0` | `校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项` |
| 2 | `uv lock --check` | `0` | `Using CPython 3.12.14` / `Resolved 42 packages in 1ms` |
| 3 | `uv sync --frozen --group dev` | `0` | `Installed 41 packages in 2.80s`（零 `python-multipart`） |
| 4 | `uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `0` | `All checks passed!` |
| 5 | `uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `0` | `72 files already formatted` |
| 6 | `uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `0` | `Success: no issues found in 72 source files` |
| 7 | `uv run --frozen pytest -q -m "not postgres"` | `0` | `202 passed, 128 deselected in 13.67s`（**0 warnings**） |
| 8 | `$env:PILOT_TEST_POSTGRES='1'; uv run --frozen pytest -q` | `0` | `330 passed in 144.42s (0:02:24)`（**0 warnings**，P1 + T10–T13 全量零回归） |
| 9 | `uv run --frozen alembic check` | `0` | `No new upgrade operations detected.` |
| 10 | `uv run --frozen python -X utf8 scripts/verify_postgres.py` | `0` | `No new upgrade operations detected.` / `新增 16 行，已有记录保持不变。` / `新增 0 行，已有记录保持不变。` / `128 passed, 202 deselected in 138.04s (0:02:18)`（**0 warnings**） / `隔离验证完成，临时数据库已清理。` |

### 本机开发库洁净度实测（命令 8 前 / 命令 8 后 / 命令 10 后）

| 检查时点 | `tenants` | `users_total` | 孤儿用户数 (`orphans`) | `opportunities` | 其余 13 张业务/审计/幂等表 | 残留临时库 (`pilot_check_%` / `pilot_t13_%`) |
|---|---|---:|---:|---:|---|---|
| **命令 8 执行前** | `['t_demo', 't_other']` | `6` | `0` | `1`（种子 `OP-001`） | 全 `0` 行 | `[]` |
| **命令 8 执行后** | `['t_demo', 't_other']` | `6` | `0`（**净增 = 0**） | `1`（种子 `OP-001`） | 全 `0` 行 | `[]` |
| **命令 10 执行后** | `['t_demo', 't_other']` | `6` | `0`（**净增 = 0**） | `1`（种子 `OP-001`） | 全 `0` 行 | `[]` |

> 其余 13 张表逐项实测均为 `0`：`opportunity_messages=0, requirements=0, product_matches=0, proposals=0, quotes=0, quote_lines=0, review_rounds=0, review_tasks=0, review_decisions=0, delivery_packages=0, artifacts=0, audit_events=0, idempotency_records=0`。

---

## 5. 远端 CI 单次快照（`gh pr view 6`）

执行命令（仅单次，未轮询）：
`gh pr view 6 --repo nieshengkang/opportunity-pilot --json state,mergeStateStatus,headRefOid,statusCheckRollup`

- `state`: `OPEN`
- `mergeStateStatus`: `CLEAN`
- `headRefOid`: `24bee0b8931a9d94ec7f25ff6cc042d61bc70482`（与本地 HEAD 精确一致）
- `statusCheckRollup`:
  - `CI / governance-check`: `COMPLETED` / **`SUCCESS`**（`2027-01-01T13:56:56Z` → `13:57:01Z`）
  - `CI / backend`: `COMPLETED` / **`SUCCESS`**（`2027-01-01T13:57:04Z` → `13:58:21Z`）

---

## 6. 非阻塞 Low 观察（仅供参考，不阻塞合入）

1. **`src/pilot/application/reviews.py:219-229`**：`submit_review` 在 `if cached is not None: return ...` 之后保留了一段原 `if actor.role != "sales":` 不可达重复代码（H1 改动将鉴权前移至 `reserve` 之前后的遗留），无任何功能或安全影响，后续顺手删去即可。
2. **`src/pilot/application/reviews.py:424-463, 559-565`**：`read_review_task` 中 `_expire_actor_scopes` 位于 M2 角色匹配检查之前，且 `_pending_task_scopes` 未叠加 `rt.required_role == actor.role`；若改岗后的审批人查询已到期的旧岗位任务，会先触发数据库时钟懒过期再返回 403/空列表（不泄露任何快照数据，懒过期本身为时钟驱动的系统状态迁移；后续可将角色校验前置并同步过滤范围以更整洁）。
3. **`src/pilot/application/reviews.py:886-892`**：`record_decision` 在极端手工改库场景（审批人决定并缓存 200 后，被直接 `UPDATE opportunities SET owner_id=...` 改为商机 owner 且重放原幂等键）下，`self_gate=True` 会跳过 `reserve` 前的角色门禁直接返回缓存 200（正常 API 路径无所有权转给审批人的接口，且新键仍会被 L948 拦截 403 `self_approval_forbidden`；后续可将 `if self_gate: raise _for_domain("self_approval_forbidden")` 提前至 `reserve` 之前）。

---

## 7. 合并建议与实接 / 替身 / 待接入声明

- **合并建议**：**`Ready to Merge`**。PR #6（HEAD `24bee0b8931a9d94ec7f25ff6cc042d61bc70482`）已彻底闭环 R1 全部 7 项缺陷，无新增阻塞/高/中级问题，27 文件白名单零越界，10 条必测命令全通过且 0 warnings，开发库零孤儿零残留，远端 CI 双检查全绿，满足合入 `feat/w1-p0-p1` 条件。
- **实接 / 替身 / 待接入声明**：
  - **实接**：本轮 R2 独立盲审在真实 PostgreSQL 16 与真实 FastAPI `TestClient` 上完整独立复跑全部 10 条必测命令（330 条测试、0 warnings + 隔离库迁移回退演练），逐行审阅 R1→R2 全部 6 文件代码与测试变更，核验 27 个 PR 文件 Git Blob 编码与 6 张已审 PNG 零改动、13 条相对链接 0 断链，并在命令 8 前后及命令 10 后实测本机开发库洁净度（`users_total=6 / orphans=0`），以及单次拉取 GitHub PR #6 远端 CI 快照；
  - **替身**：集成测试与演示依赖契约允许的 `PL-01` 合成价表、`fixtures/park.json` 合成目录/商机、演示有效期（`PILOT_DEMO_PRICE_*`，`OD-02` 仍 OPEN）、`K1` 固定引用白名单及本地临时签发 HS256 JWT；
  - **待接入**：T14 交付中心与授权下载（W11–W13）、P3 超时撤销/恢复/迟到回调对账（T15–T19）、飞书卡片回调（P7）与真实身份供应商登录。

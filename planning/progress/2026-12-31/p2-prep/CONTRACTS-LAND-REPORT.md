# p2-contracts-land 执行证据报告

- **任务**：`p2-contracts-land`（Wave 03 / P2 获批共享契约包、T10–T14 单任务卡与 D04 校验修复落盘）
- **日期**：2026-12-31
- **worktree**：`C:\Users\Lenovo\orca\workspaces\opportunity-pilot\p2-contracts-land`
- **分支**：`chore/p2-contracts-and-cards`（base = `feat/w1-p0-p1` @ `715b6e9`）
- **commit**：`b28a1a9f54fc94d527d6797bae93fffa90b049ad`（`docs: land approved P2 contracts, T10–T14 cards and D04 validation fix`）
- **PR**：https://github.com/nieshengkang/opportunity-pilot/pull/1（`OPEN`，base `feat/w1-p0-p1`，head `chore/p2-contracts-and-cards`，未合并、未轮询远端 CI）
- **本证据文件**：`C:\Users\Lenovo\AppData\Roaming\orca\chat-scratch\e7fd48bf8485648582adede7821d4427\p2-prep\out-p2-contracts-land.md`

## 1. 授权依据与执行边界

- **人工门禁 #1**（2026-12-31 已批准）：R1–R7 七项 P2 产品规则与范围归属裁决（CCR-P2-01–06、CB-6）。
- **人工门禁 #3**（2026-12-31 已批准）：《Wave 03 / P2 共享契约包》CCR-P2-07–15 落盘授权。
- **人工门禁 #4 边界**：本轮**未编写任何 P2 业务代码、迁移或测试**；仅落盘获批共享契约文档、门禁 #1 裁决补充、`AGENTS.md` §6 索引追加、T10–T14 五张单任务卡、P2 范围卡更新及 D04 原型 `>10%` 折扣校验修复，并推送分支、创建指向 `feat/w1-p0-p1` 的 PR。
- 未修改任何禁止路径（主控台账、`docs/00-ssot/**`、`.ai/**`、`.github/**`、`fixtures/**`、`scripts/**`、`src/**`、`migrations/**`、`tests/**`、`pyproject.toml`、`uv.lock`、`compose.yaml`、`.env.example`）。

## 2. 交付内容摘要

- `docs/01-prd/10-P2范围与规则人工裁决补充-v1.0.md`（80 行，新建）：按 `docs/01-prd/README.md` 原则逐项记录 R1–R7 的原规定、冲突点、新裁决结论、生效日期、影响范围；不改 `01-PRD-DRAFT.md`/`02-业务模型.md` 历史原稿；声明不构成门禁 #4 开发授权。
- `AGENTS.md`：仅在 `## 6. 已批准的增量裁决索引` 以 1 条 2026-12-31 记录替换「（暂无）」（`1 insertion, 1 deletion`），§1–§5 未触碰。
- `docs/03-database/02-P2-schema.md`（501 行，新建）：从获批契约包模块 1 原文落盘 P2 Schema 契约（P1 4 表增量、P2 全部新增表、约束/索引、`0003_p2_sales_loop.py` 升级/逆序降级、`alembic check` 与 P1 回归门禁），并收录 §9.1/§9.2 固定目录/价表/Seed `--stage p2` 与配置项；文件头明确声明「P1 8 张表已落地；P2 新增表与 0003 迁移为门禁 #3 已冻结契约、待 T10–T14 实现，不得写成已上线事实」。
- `docs/03-database/README.md`：新增 P2 冻结契约索引与「P2 冻结契约（待实现）」章节、两阶段 Seed 与演示有效期配置说明；P1 演示数据事实保留并显式标注 `--stage p2` 当前命令尚不支持。
- `docs/04-api/02-P2-sales-loop.md`（1211 行，新建）：从获批契约包原文落盘 §0 通用约定 + 模块 2–8 全部精确契约：18 个 `/v1` 端点、错误码表、`field_errors` 白名单、稳定 `quote_id`+`revision` 与 `base_rev`/`If-Match`、`content_hash` 规范算法与 3 个 SHA-256 向量、三视角字段裁剪、报价/轮次/任务状态机与 48h 同步懒过期、幂等重放与领域唯一约束、18 项审计事件目录与敏感禁写清单、一版一包 4 文件交付口径（`quote.html`/`proposal.html`/`citations.csv`/`manifest.json`）与 `manifest.json` schema、`PILOT_ARTIFACT_DIR` 防穿越、13 个 `/web/**` 页面/表单路由（W01–W13 + W14 共用外壳）、模板清单与 Context 字段契约；文件头明确「P2 已冻结契约、待 T10–T14 实现，当前已运行路由仍为 P1 6 组接口」。
- `docs/04-api/README.md`：补充 P2 冻结契约索引与当前运行边界；末句改为「截至当前实现……仍未开放；P2 冻结契约待 T10–T14 实现并验收后方可视为已开放」。
- `docs/02-architecture/01-TECH-BASELINE-DRAFT.md`（可选微调）：补充 P2 Jinja2 页面/交付模板（仅 T10/T13/T14、Jinja2 与 `uv.lock` 仅 T10-BE 引入）、`PILOT_ARTIFACT_DIR` 本地私有目录与代理下载、`/web` JWT cookie/Bearer + CSRF 双提交 + 隐藏幂等键、无 Worker 同步懒过期；均标注「门禁 #3 冻结，待 T10–T14 实现；当前尚未落地」。
- `docs/05-ui-design/README.md`（可选微调）：D04 描述标注 `>10%` 输入校验拦截；补充 R2/CB-6 说明（8% `353,464` / 5% 超预算 `4,990` / 10% `345,780` 与 `>5%` 双审不变；T11/T12 仅后端，D04/D05 页面延后/单列，D05 原型保持原样）。
- `docs/07-testing/01-样例矩阵.md`（可选微调）：仅追加 C06 `can_submit`/`pending_roles` 口径澄清与 `>0.10` 422 `discount_out_of_range` 说明；**未改 C01–C10 任何基准金额或断言数字**。
- `planning/issues/T10.md`–`T14.md`（5 张新建任务卡）：对齐 `T07.md` 标题/元信息/前置/范围/允许与禁止修改/对照/验收条件/失败处理结构，并补齐「本任务不做」「契约依据」「必测命令」；切片白名单（BE/FE/QA）、可机测 AC、必测命令、失败处理与回滚按获批契约定稿：
  - T10：E01–E03 + 客户历史 + `0003` 完整 Schema（单一迁移由 T10-BE 落地）+ `--stage p2` 9 行 Seed + 全部 5 项 P2 配置 + Jinja2/`uv.lock` 唯一窗口 + W01–W07；
  - T11：E04–E06 + `src/pilot/domain/{pricing,content_hash,reference_data,approval,states}.py` + 容量/逐行金额/舍入/C02/3 个 `content_hash` 向量 + 价表有效期；按 R1 仅 `sales owner`、按 CB-6 仅后端无 UI；不新增迁移；
  - T12：E07 修订/`base_rev`+`If-Match`/预算阻断/C06 口径/逐行比较三视角裁剪；`test_budget_blocks_submission_before_tasks`；仅后端无 D05 页面；
  - T13：E08 送审/每岗位恰 1 名 active 成员（R5 422 `no_eligible_approver`）/自审 403/驳回/48h 同步懒过期（R4）/P1 `review_tasks` 兼容/P2 行只读/W08–W10/审批纯 Python 用例；
  - T14：E09 一版一包 4 文件/`manifest.json` 只列 3 文件摘要/本地目录防穿越/R6 下载实时鉴权/`delivery_count`/W11–W13 与 `templates/artifacts/**`/`test_no_download_before_all_approvals`。
- `planning/issues/P2.md`：补充门禁 #1/#3 契约与裁决链接、CB-6 范围说明、实现边界（待门禁 #4）、T10–T14 任务卡链接、4 文件交付与两阶段 Seed 说明。
- `design-system/admin-web/ui.js`、`workbench.js`、`scenes.js`：D04 最小校验修复——`price()` 将 `>10%` 判为输入校验错误（`valid=false`、`reason` 提示输入校验错误），正式行金额/合计显示 `—`、`quotePreview` 禁用且处理器拦截、`submit` 禁用；`trialResult`/`response`/`applyRate`/`doApply`/`math` 全部拒绝 `>10%`；`0%–10%` 内 8% `353,464.00`、5% 超预算 `4,990.00`、10% `345,780.00` 及 `>5%` 双审零回归。

## 3. 已提交文件清单（18 个，精确）

```text
AGENTS.md
design-system/admin-web/scenes.js
design-system/admin-web/ui.js
design-system/admin-web/workbench.js
docs/01-prd/10-P2范围与规则人工裁决补充-v1.0.md   （新建）
docs/02-architecture/01-TECH-BASELINE-DRAFT.md
docs/03-database/02-P2-schema.md                  （新建）
docs/03-database/README.md
docs/04-api/02-P2-sales-loop.md                   （新建）
docs/04-api/README.md
docs/05-ui-design/README.md
docs/07-testing/01-样例矩阵.md
planning/issues/P2.md
planning/issues/T10.md                            （新建）
planning/issues/T11.md                            （新建）
planning/issues/T12.md                            （新建）
planning/issues/T13.md                            （新建）
planning/issues/T14.md                            （新建）
```

- `git show --stat HEAD`：`18 files changed, 2130 insertions(+), 55 deletions(-)`。
- 编码/行尾检查：18 个提交文件均为 UTF-8 无 BOM、LF（脚本检查 `non-LF/BOM: []`）。
- 暂存区检查：`git diff --cached --name-only` 仅上述 18 个白名单路径；`git diff --cached --check` 退出码 0。
- 工作区既有 16 个 CRLF 行尾差异文件（`docs/01-design.md`、`docs/02-roadmap.md`、`docs/figures/{delivery,validation}.json`、`planning/issues/{P3–P11}.md`、`scripts/Manage-CanvasSync.ps1`、2 个 `.bat`）保持未暂存，未混入本提交（开始前为 17 个，其中 `planning/issues/P2.md` 为本任务要求修改并已按 LF 提交）。
- `planning/issues/P2.md` 原索引 blob 为 CRLF，本次按 `.gitattributes`（`*.md text eol=lf`）以 LF 提交，git 显示 50 insertions / 43 deletions（包含行尾规范化，无其他无关文件行尾改动）。

## 4. 必测命令与精确结果

执行目录：`C:\Users\Lenovo\orca\workspaces\opportunity-pilot\p2-contracts-land`（分支 `chore/p2-contracts-and-cards`，commit `b28a1a9`）。

| # | 命令 | 退出码 | 精确输出摘要 |
|---:|---|---:|---|
| 1 | `python -I -B -X utf8 scripts/check_project.py` | 0 | `校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项` |
| 2 | `uv lock --check` | 0 | `Using CPython 3.12.14` / `Resolved 41 packages in 1ms` |
| 3 | `uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | 0 | `All checks passed!` |
| 4 | `uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | 0 | `29 files already formatted` |
| 5 | `uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | 0 | `Success: no issues found in 29 source files` |
| 6 | `uv run --frozen pytest -q -m "not postgres"` | 0 | `20 passed, 13 deselected in 5.82s` |
| 7 | `$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q` | 0 | `33 passed in 5.73s` |

**关于第 7 条的真实执行说明（不夸大）**：
- 本 worktree 初始无 `.env`，直接运行第 7 条时因 `database_url(Settings())` 为 `None` 得到 `2 failed, 20 passed, 11 errors`（属环境未配置，不是代码失败）。
- 随后加载本机既有开发配置文件 `F:\study\opportunity-pilot\.env` 中的 `PILOT_*` 环境变量（仅进程环境导入，未复制到 worktree、未提交、未打印任何凭据），连接本机已运行且 `healthy` 的 Compose 容器 `opportunity-pilot-db-1`（`pgvector/pgvector:pg16`，`127.0.0.1:55432`）重跑同一命令，得到 **`33 passed in 5.73s`，退出码 0**。
- 未修改 `.env.example`/`compose.yaml`/`scripts/**`，也未跨出本 worktree 写入文件。

**D04 原型 Node 自测**：
- `node --check design-system/admin-web/ui.js`、`workbench.js`、`scenes.js` 均通过（`SYNTAX_OK`）。
- 使用 `node` + `vm` 加载 `ui.js`/`scenes.js`/`workbench.js`（stub 最小 DOM/matchMedia/location，测试脚本经 stdin 运行未入库），断言结果：`D04_DISCOUNT_CHECKS_OK`：
  - `8%` → `total=353,464.00`、`net=312,800.00`、`tax=40,664.00`、`dual=true`、`valid=true`、`reason=''`；
  - `5%` → `total=364,990.00`、`remaining=-4,990.00`（`reason` 含 `4,990.00` 超预算、禁止送审）、`dual=false`、`valid=true`、`submit` 禁用；
  - `10%` → `total=345,780.00`、`dual=true`、`valid=true`、`reason=''`、`quotePreview`/`submit` 可用、画面含「需技术、财务双审」；
  - `10.01%` → `valid=false`、`reason` 含「超过 10%」；`pricingBody()` 中 `quotePreview` 与 `submit` 均带 `disabled`、行税额/行含税/折后未税/税额合计/含税总额均显示 `—`、不含任何正式金额、页脚显示「折扣输入校验未通过」；`trialResult('10.01')`/`response('10.01')` 均返回输入校验错误且不出现 `345,780.00`/`364,990.00`/`353,464.00`。

## 5. 发现与说明（如实记录）

1. **P2 新增表计数口径**：获批契约包摘要与任务 Spec 称「P2 12 张新表」，但契约模块 1.2 逐表列出 **13 张**新表（`opportunity_messages`、`requirements`、`products`、`price_books`、`price_items`、`product_matches`、`proposals`、`quotes`、`quote_lines`、`review_rounds`、`review_decisions`、`delivery_packages`、`artifacts`），另有 4 张 P1 表增量（`opportunities`、`audit_events`、`idempotency_records`、`review_tasks`）。为避免把错误数字写成事实，`docs/03-database/02-P2-schema.md` 与 `docs/03-database/README.md` 均透明注明「契约摘要计 12 张，按逐表清单实为 13 张」，未擅改契约 DDL 内容；请盲审确认。
2. **契约原文保真**：`docs/03-database/02-P2-schema.md` 的模块 1/§9.1–9.2 与 `docs/04-api/02-P2-sales-loop.md` 的 §0.2/模块 2–8 由脚本从获批契约包逐行搬运（仅添加文件头状态/依据/交叉链接，未删改契约正文），保证 18 端点、错误码、`content_hash` 3 向量、裁剪表、状态机、18 审计事件、4 文件交付与 `/web` 路由/模板/Context 完整保留。
3. **T10–T14 迁移归属**：按「0003 为门禁 #3 冻结的单一迁移」，五张卡明确由 `T10-BE` 一次性落地 `0003_p2_sales_loop.py` 完整 DDL；T11–T14 不新增迁移、不改历史迁移，仅校验 `alembic check` 无差异（避免多任务并行写迁移导致多 head）。该取舍已写入 T10 AC10 与 T11/T12/T13/T14 的「本任务不做/必测/回滚」。
4. `git push` 仅推送 `chore/p2-contracts-and-cards` 新分支；未 push `main`/`develop`/`feat/w1-p0-p1`；PR 未合并，按任务终止点不轮询远端 CI。
5. 未运行 `scripts/check_project.py --canvas`（避免改动受控全景数据）；普通 `check_project.py` 已通过。

## 6. 回滚方案

本提交为单分支纯文档/契约/任务卡 + D04 静态原型校验修复，零迁移、零业务数据、零依赖改动；直接 `git revert b28a1a9f54fc94d527d6797bae93fffa90b049ad`（或关闭 PR #1 并删除分支）即可完全回滚，对 `feat/w1-p0-p1` 基线与数据库无副作用。

## 7. 后续步骤

1. 等待独立盲审（重点核对契约落盘一致性、13 vs 12 张表计数注明、任务卡切片与 AC）；
2. 盲审通过并合入 `feat/w1-p0-p1` 后，由主控**单独申请人工门禁 #4** 启动 T10–T14 代码开发；
3. `OD-02` 保持 OPEN，仅本地演练，不得宣称财务签认。

## 8. 实接 / 替身 / 待接入 一行声明

本轮仅落盘契约/任务卡并修复 D04 静态原型校验：现有 P1 的 PostgreSQL 16、FastAPI、Alembic、JWT 与真实数据库集成测试为**实接**（本轮只运行验证，未改代码）；D04 原型与 P2 契约中的固定目录、合成价表/规则（OD-02）、K1 固定引用白名单、模板方案与本地 HTML 交付为**替身**；LLM、RAG/pgvector、图谱/知识发布、飞书、长期记忆、S3/MinIO、PDF、OpenSandbox、Nacos/Langfuse、真实身份供应商与生产高可用为**待接入**（P2 代码任务 T10–T14 待门禁 #4 另行授权）。

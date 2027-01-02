# PR #1 独立盲审与本机实测复核报告（p2-contracts-blind-review）

- **审查对象**：PR [#1](https://github.com/nieshengkang/opportunity-pilot/pull/1)（`chore/p2-contracts-and-cards -> feat/w1-p0-p1`）
- **审查提交**：`b28a1a9f54fc94d527d6797bae93fffa90b049ad`（基线 `715b6e97bbc44a4bad1b37d80be3e4ad951194b3`）
- **审查角色**：独立只读 QA / Senior Code Reviewer（按 `.ai/roles/qa.md` 与 `.ai/templates/reviewer-prompt.md`，与实现者完全隔离）
- **审查工作区**：`C:\Users\Lenovo\orca\workspaces\opportunity-pilot\p2-contracts-blind-review`（只读，零文件写入、零 commit/push、零 PR 状态变更）
- **审查时间**：2026-12-31（UTC+8）

---

## 0. 结论总览与合并建议

| 分级 | 数量 | 摘要 |
|---|---:|---|
| **Blocking** | **0** | 无阻断合并缺陷 |
| **High** | **0** | 无高风险缺陷或越权/契约漂移 |
| **Medium** | **4** | `M-01` `chore/* -> feat/*` 未命中 `ci.yml` 触发条件（合入 `feat/w1-p0-p1` 后由 `push: feat/**` 触发）；`M-02` `.env.example` 在 T10/T14 均列为禁止修改；`M-03` 契约原稿保留两处内部小节号/行内审计键简写（以 §7.2 权威表为准）；`M-04` `.gitattributes` 未固定 `*.js` 的 `eol=lf` |
| **Passed** | **5 大项（全子项）** | 白名单边界与 UTF-8/LF、契约逐字保真度与 3 个 `content_hash` SHA-256 向量、T10–T14 任务卡与 `.ai/OWNERSHIP.md` / CB-6、D04 `>10%` 折扣校验独立 Node 内存实测、本地全套静态检查 + 真实 PostgreSQL 33 项测试全绿 |

- **合并建议**：**`建议合并`** —— PR #1 严格遵守人工门禁 #1（R1–R7）与门禁 #3（CCR-P2-07~15）授权范围，零业务代码越界，契约正文与获批草案逐字一致，3 个 `content_hash` 测试向量算术 100% 精确，D04 原型修复与本机真实 PostgreSQL 全套检查链全部通过；可提请人工 CTO 批准合并至 `feat/w1-p0-p1`（合并后核验 `feat/**` push 触发的远端 GitHub Actions CI run，并须待门禁 #4 另行授权后方可启动 T10–T14 代码开发）。

---

## 1. 分级发现清单（按 `.ai/templates/reviewer-prompt.md` 结构）

### Blocking（必须修复才能合并）

- **无（0 项）**。

### High（高风险，强烈建议修复或明确豁免）

- **无（0 项）**。

### Medium（可记录后续优化，不阻断本 PR 合并）

1. **`[M-01]` 远端 GitHub Actions CI 在 `chore/* -> feat/*` PR 上未触发（合并至 `feat/w1-p0-p1` 后自动触发）**
   - **核验事实**：执行 `gh pr checks 1 --repo nieshengkang/opportunity-pilot` 返回 `no checks reported on the 'chore/p2-contracts-and-cards' branch`（exit 1）；`gh run list --repo nieshengkang/opportunity-pilot --branch chore/p2-contracts-and-cards` 返回 `[]`。核查 `.github/workflows/ci.yml` 第 3–8 行确认触发条件为 `pull_request.branches: [develop, main]` 与 `push.branches: [develop, main, 'feat/**']`。因 PR #1 的 head 为 `chore/p2-contracts-and-cards`、base 为 `feat/w1-p0-p1`，两边均不命中触发器；而 base 提交 `715b6e9` 在 `feat/w1-p0-p1` 上的远端 CI（run `52942625218`）已为 `success`。
   - **建议**：严格遵循 Anti-Fake 铁律，不将本地全绿冒充远端 PR CI 已跑；人工 CTO 批准将 PR #1 合入 `feat/w1-p0-p1` 后，会命中 `push: 'feat/**'` 自动触发远端 `CI` workflow（含 `canvas_panel.py build`、`check_project.py --canvas` 与 `pgvector:pg16` 集成测试），主控在合并后跟进确认该 run 全绿即可。后续工程治理切片可评估是否将 `'feat/**'` 纳入 `pull_request.branches`。
2. **`[M-02]` `.env.example` 同步说明与 T10–T14 卡片 `禁止修改` 列表的衔接**
   - **核验事实**：`docs/03-database/02-P2-schema.md` §9.2（源自获批草案 §9.2）写明“配置项（`src/pilot/config.py`，`PILOT_` 前缀；`.env.example` 同步）”，但 `planning/issues/T10.md` 与 `T14.md` 均将 `.env.example` 列入全员 `禁止修改`（`T11`–`T13` 白名单亦不含 `.env.example`）。
   - **建议**：5 个新增 `PILOT_*` 演示配置项在 `Settings` 中均有确定默认值，不改 `.env.example` 不影响任何运行或测试；若门禁 #4 希望同步在 `.env.example` 补充注释示例，建议主控在门禁 #4 派发 `T10-BE` 时显式放行 `.env.example` 或单列文档收口。
3. **`[M-03]` 契约正文继承自获批草案的两处微小文本引用/简写（不影响机测规范）**
   - **核验事实**：由于 `docs/04-api/02-P2-sales-loop.md` 100% 忠实落盘自 `CONTRACT-PACKAGE-DRAFT.md`，保留了原草案两处细节：① §0 第 21 行“`/web/**` 使用同一 JWT……（详见模块 8.4）”实际指向 `模块 8.6.1`（8.4 为 `PILOT_ARTIFACT_DIR`）；② §2.2.5/§2.2.8/§2.2.9 端点段落行内简写 `proposal.created`、`quote.revised`、`review.submitted` 的 `details` 时分别少写了 `rev`、`approval_invalidated`、`deadline_at`，而模块 7 §7.1–§7.2 明确规定“仅允许 7.2 所列键”，且 §7.2 权威表与 `T12.md` AC10、`T13.md` AC3 均已包含完整字段。
   - **建议**：门禁 #4 派发 `T11-BE`/`T12-BE`/`T13-BE` 时提示实现者统一以 `02-P2-sales-loop.md` §7.2 常量目录作为 `record_audit` 白名单的唯一真源。
4. **`[M-04]` `.gitattributes` 未固定 `*.js` 的 `eol=lf`**
   - **核验事实**：Git 树对象 `b28a1a9` 中全部 18 个文件（含 3 个 `.js` 文件）均为 `BOM=False, CR=False`（纯 LF）；但因 `.gitattributes` 仅固定了 `*.py/*.md/*.json/*.csv/*.yml/*.toml/*.lock` 为 `eol=lf`，Windows `core.autocrlf=true` 检出工作树时 `.js` 会被转换为 CRLF（同时仓库存在 16 个历史遗留 CRLF 工作区告警文件，PR #1 完全未混入）。
   - **建议**：后续工程治理切片可将 `*.js`、`*.css`、`*.html`、`*.j2` 增补进 `.gitattributes` `eol=lf`。

### Passed（核验通过的关键点）

- **`[P-01]` 越权与白名单边界、UTF-8 无 BOM + LF 规范**：18 个变更文件 100% 落在门禁 #3 授权范围内；零触碰主控台账、封板 SSOT 与业务代码/迁移/测试/锁文件；`AGENTS.md` 仅 §6 改动 1 行；Git 对象库内 18 个文件全部 UTF-8 无 BOM + LF，146 处 Markdown 相对链接 0 断链。
- **`[P-02]` 契约保真度、表计数说明与 `content_hash` 三向量独立验算**：落盘契约与 `GATE1-DECISIONS.md`（R1–R7）及 `CONTRACT-PACKAGE-DRAFT.md` 逐模块比对零语义差异；所有契约及 README 均醒目标注“门禁 #3 冻结契约、待 T10–T14 实现”；“摘要 12 张 vs 逐表清单 13 张新表”透明准确；Python Decimal + `json.dumps` 独立重算 8% / 10% / 5% 三个 SHA-256 向量 100% 逐字符吻合。
- **`[P-03]` T10–T14 单任务卡与 `.ai/OWNERSHIP.md` / CB-6 对齐**：5 张任务卡及 `P2.md` 切片白名单/黑名单严格遵循 `.ai/OWNERSHIP.md` 与 CB-6（T11/T12 仅后端无前端切片；`0003` 单一迁移、两阶段 Seed、Jinja2 与 `uv.lock` 唯一修改窗口均收敛于 `T10-BE`；T11–T14 不新增迁移、不改锁文件）；AC 全部可机测，必测命令与失败回滚说明完整。
- **`[P-04]` D04 原型 `>10%` 折扣校验修复独立 Node 实测**：`node --check` 与独立内存 VM 测试验证 `0%`、`5%`、`5.01%`、`8%`、`10%` 金额及单/双审、超预算阻断零回归；`10.01%`、`15%`、`99.99%`、`100%`、负数、非数字、三位小数、空串全部 `price().valid === false`，正式行税额/小计与汇总均显示 `—`，`quotePreview` 与 `submit` 按钮禁用且动作守卫拦截，试算/右侧助手/计算依据/应用草稿全部拒绝 `>10%`。
- **`[P-05]` 本机全套必测命令（含真实 PostgreSQL 集成测试）全绿**：`check_project.py`、`uv lock --check`、`ruff check`、`ruff format --check`、`mypy`（29 源文件 0 问题）、`pytest -m "not postgres"`（`20 passed`）及加载本机 `F:\study\opportunity-pilot\.env` 后的真实库 `PILOT_TEST_POSTGRES=1 pytest -q`（`33 passed`）全部 `EXIT=0`。

---

## 2. 盲审逐项核验详单（对照任务 Spec §4）

### 2.1 核验项 1：越权与白名单边界核查 — **Passed**

1. **提交范围与门禁 #3 白名单核对**
   - 执行 `git diff --name-status 715b6e9..b28a1a9` 与 `git show --stat b28a1a9f54fc94d527d6797bae93fffa90b049ad`，确认 PR #1 仅含 **1 个 commit**（`b28a1a9f54fc94d527d6797bae93fffa90b049ad`）、**18 个文件**（新增 8 个、修改 10 个，`+2130 / -55`）：
     - 新增（8）：`docs/01-prd/10-P2范围与规则人工裁决补充-v1.0.md`、`docs/03-database/02-P2-schema.md`、`docs/04-api/02-P2-sales-loop.md`、`planning/issues/T10.md`、`planning/issues/T11.md`、`planning/issues/T12.md`、`planning/issues/T13.md`、`planning/issues/T14.md`。
     - 修改（10）：`AGENTS.md`、`docs/02-architecture/01-TECH-BASELINE-DRAFT.md`、`docs/03-database/README.md`、`docs/04-api/README.md`、`docs/05-ui-design/README.md`、`docs/07-testing/01-样例矩阵.md`、`planning/issues/P2.md`、`design-system/admin-web/ui.js`、`design-system/admin-web/scenes.js`、`design-system/admin-web/workbench.js`。
   - 对照 `GATE3-DECISIONS.md` 与 `CONTRACT-PACKAGE-DRAFT.md` §9.3（非代码落盘项 #1、#2、#4、#5、#6、#7、#20 及 T10–T14 任务卡），18 个文件 **100% 落在门禁 #3 授权白名单内**。
2. **禁止触碰路径零改动核验**
   - **主控台账零触碰**：`WORK_STATE.md`、`planning/ISSUE_CATALOG.csv`、`planning/OPEN_DECISIONS.md`、`planning/BLOCKED_QUEUE.md`、`planning/progress/**`、`planning/UI_ROUTES.csv` 全部 **0 改动**（同时 `OD-02` 在 `planning/OPEN_DECISIONS.md` 保持 `OPEN`）。
   - **封板 SSOT 与治理配置零触碰**：`docs/00-ssot/**`、`.ai/**`、`.github/**`、`fixtures/park.json`、`scripts/**` 全部 **0 改动**。
   - **业务代码/迁移/测试/依赖零触碰（严守门禁 #4 暂缓边界）**：`src/**`、`migrations/**`、`tests/**`、`pyproject.toml`、`uv.lock`、`compose.yaml` 全部 **0 改动**。
3. **`AGENTS.md` 精确差异与编码/行尾检查**
   - `git diff 715b6e9..b28a1a9 -- AGENTS.md` 显示仅第 62 行（`## 6. 已批准的增量裁决索引` 末尾）将 `- （暂无）` 替换为 1 条 `2026-12-31` 增量裁决索引，`§1–§5` 只字未改。
   - 使用 Python 直接读取 `git show b28a1a9:<path>` 原始字节流逐一校验 18 个文件：**18/18 文件均为合法 UTF-8、`BOM=False`（无 `\xef\xbb\xbf`）、`CR=False`（纯 LF 行尾，无 `\r\n`）**，未把工作区既有的 16 个历史 CRLF 差异文件混入提交。全部 15 个 Markdown 文件共 146 个相对路径链接经脚本逐一解析核验 **0 断链**。

---

### 2.2 核验项 2：契约保真度与一致性核查 — **Passed**

1. **与 `GATE1-DECISIONS.md`（R1–R7）及 `CONTRACT-PACKAGE-DRAFT.md` 逐字一致性**
   - 使用 Python `difflib.unified_diff` 将 `CONTRACT-PACKAGE-DRAFT.md` 的各模块正文与落盘后的 `docs/03-database/02-P2-schema.md`（模块 1 + §9.1–9.2）及 `docs/04-api/02-P2-sales-loop.md`（§0 + 模块 2–8）做逐行比对：
     - `02-P2-schema.md` 模块 1：**0 行差异（100% 逐字一致）**；§9.1–9.2：仅标题去掉 `+ 门禁 #3 后落盘清单`，正文 **0 行差异**。
     - `02-P2-sales-loop.md` §0 与模块 2–8（共 1,211 行）：仅 `### 0.2` 升级为 `## 0.` 及末尾去掉分隔线 `---`，正文 **0 行差异（100% 逐字一致）**。
   - `docs/01-prd/10-P2范围与规则人工裁决补充-v1.0.md` 完整记录 R1–R7（对应 `CCR-P2-01`~`06` 与 `CB-6`）的原规定、冲突点、新裁决结论、生效日期（2026-12-31）与影响范围，未覆盖任何历史 PRD/SSOT 原稿。
2. **未实现边界声明（严防把契约写成已上线事实）**
   - `02-P2-schema.md` 顶部、`02-P2-sales-loop.md` 顶部、`docs/03-database/README.md`、`docs/04-api/README.md`、`docs/02-architecture/01-TECH-BASELINE-DRAFT.md`、`10-P2范围与规则人工裁决补充-v1.0.md` §3 及 `planning/issues/P2.md` 均显式标注 **“门禁 #3 已冻结契约，待 T10–T14 实现；当前已落地仍为 P1 8 张表与 6 组接口，不得写成已上线/已开放事实，门禁 #4 另行授权”**。
3. **“12 张 vs 13 张新增表”计数核对**
   - 逐一清点 `02-P2-schema.md` §1.2.1–§1.2.9 定义的新表：
     1. `opportunity_messages`（1.2.1）
     2. `requirements`（1.2.2）
     3. `products`（1.2.3）
     4. `price_books`（1.2.4）
     5. `price_items`（1.2.4）
     6. `product_matches`（1.2.5）
     7. `proposals`（1.2.5）
     8. `quotes`（1.2.6）
     9. `quote_lines`（1.2.6）
     10. `review_rounds`（1.2.7）
     11. `review_decisions`（1.2.8）
     12. `delivery_packages`（1.2.9）
     13. `artifacts`（1.2.9）
   - 实际逐表清单确为 **13 张新表** + **4 张 P1 表增量修改**（`opportunities`、`audit_events`、`idempotency_records`、`review_tasks`）。`02-P2-schema.md` 顶部与 `docs/03-database/README.md` 的透明附注（“契约摘要所称 12 张新表，按逐表清单实为 13 张……”）完全准确。
4. **`content_hash` 规范 JSON 与 3 个 SHA-256 测试向量独立重算验证**
   - 在本机独立编写 Python `Decimal`（`ROUND_HALF_UP`、`0.01` 逐行量化）+ `json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)` + `hashlib.sha256` 脚本从零重算 PL-01 四行 SKU（`READER 240×800.00`、`CTRL 12×4600.00`、`PLATFORM 1×68000.00`、`INSTALL 1×24800.00`，税率 `0.130000`，引用 `D1@2 p4¶2`、`D2@1 p2¶3`）：

| 向量场景 | 独立重算含税总额 | 独立重算 `required_roles` | 契约 SHA-256 vs 独立重算 SHA-256 | 核验结论 |
|---|---:|---|---|---|
| 向量 1（OP-001 `8%` C01） | `353464.00` | `["technical", "finance"]` | 契约：`421cf87c889c5dd2d2159612d843ee430fb12ee16d76779cbe2eb532a80ea441`<br>重算：`421cf87c889c5dd2d2159612d843ee430fb12ee16d76779cbe2eb532a80ea441` | **100% 一致**（规范 JSON 字符串亦逐字节一致） |
| 向量 2（OP-001 `10%` C06 V2） | `345780.00` | `["technical", "finance"]` | 契约：`de89fa899faa4ec2cd61c34ce19091d3ca74143efc84e464e1e5f6aed37fb186`<br>重算：`de89fa899faa4ec2cd61c34ce19091d3ca74143efc84e464e1e5f6aed37fb186` | **100% 一致** |
| 向量 3（OP-001 `5%` C02） | `364990.00` | `["technical"]` | 契约：`376f8a3e750c480beb54d3de268b0cc89b23543455e21322422787f77f90a163`<br>重算：`376f8a3e750c480beb54d3de268b0cc89b23543455e21322422787f77f90a163` | **100% 一致** |

5. **关键业务规则与兼容边界逐项核对**
   - **P1 `review_tasks` 兼容边界**：新增列全部可空（或 `created_at`/`row_version` 带默认值）；`round_id IS NULL` 旧行保持 `PENDING`-only 可读、关闭返回 `404`，`GET /v1/opportunities/{id}` 的 `visible()` 不变，确保 `test_review_approvers_are_scoped_to_their_own_task` 零回归；`round_id IS NOT NULL` P2 新行支持受派人轮次结束后只读 `200`。
   - **两阶段 Seed**：默认 `--stage p1` 保持 16 行（`test_seed.py == 16` 零回归）；`--stage p2` 幂等新增 9 行（4 `products` + 1 `price_books` `PL-01` + 4 `price_items`）。
   - **4 文件交付口径**：一版一包 `[QUOTE: quote.html, PROPOSAL: proposal.html, CITATIONS: citations.csv, MANIFEST: manifest.json]`，仅允许 K1 白名单 `D1@2`/`D2@1`（严禁 `D1@1`、原话、审批理由、令牌、路径）。
   - **E03 缺项与错误码**：E03 缺项统一为 **HTTP 200 + `status="DRAFT"` + `missing`/`ask_for`**（C03 `ask_for=["site_readers"]`，`quote_count=0, approval_task_count=0`）；`discount_requested > 0.10` 在 E02/E03/E06/E07 统一返回 **422 `discount_out_of_range`** 拒绝入库；审批人缺失/冲突/自审返回 **422 `no_eligible_approver`**（决定接口兜底 **403 `self_approval_forbidden`**）。
   - **48h 同步懒过期与 C06 澄清**：请求内以 PostgreSQL `now()`（UTC）同步懒过期，不引入后台 Worker；`docs/07-testing/01-样例矩阵.md` 仅在文末追加 1 段 C06 `can_submit`/`pending_roles` 澄清，**C01–C10 原表任何数字、金额与断言一字未改**。

---

### 2.3 核验项 3：T10–T14 单任务卡完备性核查 — **Passed**

逐卡审查 `planning/issues/T10.md`–`T14.md` 与范围卡 `planning/issues/P2.md`：

| 任务卡 | 岗位/工期 | 切片白名单与 `.ai/OWNERSHIP.md` 对齐 | CB-6 / 迁移 / 锁文件约束 | AC 可机测性与必测/回滚 | 结论 |
|---|---|---|---|---|---|
| `T10.md` | 全栈 · 2d | `T10-BE`（`src/pilot/{api,application,adapters,config.py,cli.py}`、`migrations/versions/0003*`、`pyproject.toml`、`uv.lock`）；`T10-FE`（`src/pilot/web/`）；`QA-T10`（`tests/{unit,integration}/`、`planning/progress/.../T10/`） | 唯一落地 `0003_p2_sales_loop.py`、`--stage p2` Seed、Jinja2 与 `uv.lock` 唯一修改窗口；含 W01–W07 页面 | AC1–AC12 含精确状态码/字段/行数（16 行+9 行）、必测 10 条命令、隔离库回滚说明 | **Passed** |
| `T11.md` | 后端 · 2d | `T11-BE`（`src/pilot/{api,application,adapters,domain}/`）；`QA-T11`（`tests/`、证据目录）；**无前端切片** | 严格遵循 CB-6：禁改 `src/pilot/web/**`、`migrations/**`、`pyproject.toml`、`uv.lock`；不含 D04 页面 | AC1–AC12 含命名测试 `test_site_capacity_uses_independent_ceiling`、`test_quote_8_percent_matches_every_line` 与 3 个 hash 向量 | **Passed** |
| `T12.md` | 后端 · 1d | `T12-BE`（`src/pilot/{api,application,adapters,domain}/`）；`QA-T12`（`tests/`、证据目录）；**无前端切片** | 严格遵循 CB-6：禁改 `src/pilot/web/**`、`migrations/**`、`pyproject.toml`、`uv.lock`；不含 D05 页面 | AC1–AC11 含命名测试 `test_budget_blocks_submission_before_tasks`、C06 P2 边界、三视角裁剪与并发锁 | **Passed** |
| `T13.md` | 全栈 · 2d | `T13-BE`（后端目录，禁改 web）；`T13-FE`（`src/pilot/web/`，禁改后端）；`QA-T13`（测试与证据） | 禁新增迁移、禁改 `pyproject.toml`/`uv.lock`；审批逻辑独立纯 Python 用例 + W08–W10 待办页 | AC1–AC11 含命名测试 `test_previous_revision_cannot_approve_current`、48h 同步懒过期、并发竞态与真机双账号走查 | **Passed** |
| `T14.md` | 全栈 · 1d | `T14-BE`（后端目录）；`T14-FE`（`src/pilot/web/` 含交付中心与 4 个 `.j2` 交付模板 + `VERSION`）；`QA-T14`（测试与证据） | 禁新增迁移、禁改 `pyproject.toml`/`uv.lock`；一版一包 4 文件 + R6 下载实时鉴权 + W11–W13 | AC1–AC10 含命名测试 `test_no_download_before_all_approvals`、防路径穿越、SHA-256 校验与 C01–C04 真机回放 | **Passed** |

- 5 张卡与 `P2.md` 均严禁全员触碰 `docs/00-ssot/**`、`docs/01-prd/**`、`docs/02-architecture/**`、`docs/03-database/**`、`docs/04-api/**`、`AGENTS.md`、`.ai/**`、`.github/**`、`WORK_STATE.md`、`planning/ISSUE_CATALOG.csv`、`planning/issues/**`、`planning/UI_ROUTES.csv`、`design-system/admin-web/**`、`fixtures/**`、`scripts/**`、`compose.yaml`，与 `.ai/OWNERSHIP.md` 完全闭环。

---

### 2.4 核验项 4：D04 原型 `>10%` 折扣校验修复独立实测 — **Passed**

1. **代码差异审查（`design-system/admin-web/{ui,scenes,workbench}.js`）**
   - `ui.js`：将原 `valid` 拆分为格式校验 `formatted = /^\d{1,2}(\.\d{1,2})?$/.test(rate)` 与范围校验 `valid = formatted && bp <= 1000`；`bp > 1000` 时 `valid === false` 且 `reason = '折扣超过 10%，属于输入校验错误，禁止送审。'`。
   - `scenes.js`：`pricingBody()` 在 `!p.valid` 时行项税额、行项含税小计及 `totals(p)` 折后未税、税额合计、含税总额均渲染 `'—'`；页脚左栏显示 `'折扣输入校验未通过'`；`quotePreview`（`!p.valid`）与 `submit`（`Boolean(p.reason)`）双按钮均渲染 `disabled`；配合 `workbench.js` / `events.js` 原有动作守卫（`if(!ready()||!price().valid)return;` 与 `if(!ready()||p.reason||state.sent)return;`）实现 UI + 逻辑双重拦截。
   - `workbench.js`：`trialResult(rate)` 与右侧助手 `response(rate)` 在 `!p.valid` 时均拦截并给出 `超过 10%，属于输入校验错误，不能试算/禁止试算` 警告提示，不渲染试算金额卡片、`math` 计算依据弹窗或 `applyRate` 应用草稿动作。
2. **独立 Node 内存 VM 实测（不写仓库任何文件）**
   - 执行 `node --check` 校验 `ui.js`、`scenes.js`、`workbench.js` 语法全部通过（exit 0）。
   - 通过 Node `vm` 模块在内存中直接加载仓库内未修改的 `ui.js`、`scenes.js`、`workbench.js`、`analysis.js`、`ops.js`、`events.js` 六份脚本，逐一断言 **5 组合法输入** 与 **10 组非法输入**：
     - **合法区间零回归**：
       - `0%`：`valid=true`，含税 `384,200.00`，超预算 `24,200.00`，单审（`dual=false`），`submit` 禁用且事件拦截，`quotePreview` 可用；
       - `5%`：`valid=true`，含税 `364,990.00`，超预算 `4,990.00`，单审（`dual=false`），`submit` 禁用且事件拦截，`quotePreview` 可用；
       - `5.01%`：`valid=true`，含税 `364,951.58`，超预算 `4,951.58`，**双审（`dual=true`）**，`submit` 禁用且事件拦截；
       - `8%`：`valid=true`，含税 `353,464.00`，余 `6,536.00`，**双审（`dual=true`）**，`quotePreview` 与 `submit` 均可用；
       - `10%`：`valid=true`，含税 `345,780.00`，余 `14,220.00`，**双审（`dual=true`）**，`quotePreview` 与 `submit` 均可用。
     - **非法区间全面拦截（`"10.01"`, `"15"`, `"99.99"`, `"100"`, `"-1"`, `"-0.01"`, `"abc"`, `""`, `"8.123"`, `"NaN"`）**：
       - 全部 `price().valid === false`；
       - `pricingBody()` 全部 4 行正式税额与含税小计均为 `'—'`，汇总区折后未税/税额合计/含税总额均为 `'—'`，不输出任何计算后的正式金额数字；
       - `quotePreview` 与 `submit` 按钮均带 `disabled`，且直接调用 `deskAction('quotePreview')`、`transition('submit')`、`transition('send')` 均不打开弹窗、`state.sent` 保持 `false`；
       - D13 `trialResult(bad)`、右侧助手 `response(bad)`、右侧对话输入 `"折扣改成 10.01% 呢？"`（`askQuote()`）、`deskAction('math', bad)`、`deskAction('applyRate')` / `doApply` 全部拒绝试算与应用，`state.rate` 保持原值 `'8'` 不被污染。

---

### 2.5 核验项 5：全套必测命令与远端 CI 独立复跑 — **Passed（附 `M-01` 远端触发说明）**

在当前审查 worktree（`HEAD = b28a1a9f54fc94d527d6797bae93fffa90b049ad`）独立复跑结果：

| # | 执行命令 | 退出码 | 精确输出 |
|---:|---|---:|---|
| 1 | `python -I -B -X utf8 scripts/check_project.py` | `0` | `校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项` |
| 2 | `uv lock --check` | `0` | `Resolved 41 packages in 2ms` |
| 3 | `uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `0` | `All checks passed!` |
| 3b | `uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `0` | `29 files already formatted` |
| 4 | `uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | `0` | `Success: no issues found in 29 source files` |
| 5 | `uv run --frozen pytest -q -m "not postgres"` | `0` | `20 passed, 13 deselected in 5.10s` |
| 6 | 进程内加载 `F:\study\opportunity-pilot\.env`（不复制文件、不打印凭据）后执行 `$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q` | `0` | `33 passed in 10.62s` |
| 7 | `gh pr checks 1 --repo nieshengkang/opportunity-pilot` / `gh run list --repo nieshengkang/opportunity-pilot --branch chore/p2-contracts-and-cards` | `1` / `0` | `no checks reported on the 'chore/p2-contracts-and-cards' branch` / `[]`（原因见 `[M-01]`：`ci.yml` 仅对 `pull_request -> develop/main` 与 `push -> develop/main/feat/**` 触发；base `feat/w1-p0-p1` @ `715b6e9` 远端 run `52942625218` 为 `success`，PR #1 合入 `feat/w1-p0-p1` 后将自动触发远端 `push` CI） |

---

## 3. 实接 / 替身 / 待接入 边界声明

- **实接**：本机 Python 3.12 / `uv` 锁定环境、`scripts/check_project.py` 台账与路线校验、`ruff`/`mypy` 静态检查、本机真实 PostgreSQL 16（`PILOT_TEST_POSTGRES=1` 全量 33 项单元+数据库集成测试）、Node.js v22.23.2 对 D04 原型真实脚本的内存加载实测、GitHub CLI 对远端 PR #1 元数据与 Actions run 状态的实时核查。
- **替身**：`design-system/admin-web/` D04 仍为浏览器端静态内存交互原型（合成样例数据，不接后端 API）；Node `vm` 最小 DOM 桩用于在不改动仓库文件的前提下直接执行原型脚本逻辑（非浏览器像素截图复拍）。
- **待接入**：PR #1 合入 `feat/w1-p0-p1` 后的远端 GitHub Actions `push` CI 运行核验；P2 全部业务代码、`0003` 数据库迁移、`--stage p2` Seed、18 个 `/v1` 端点、`/web/**` Jinja2 页面与 4 文件交付渲染均**尚未实现**，须待人工门禁 #4 另行批准后按 T10–T14 启动。

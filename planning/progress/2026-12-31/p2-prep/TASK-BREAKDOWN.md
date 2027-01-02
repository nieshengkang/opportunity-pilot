# Wave 03 / P2 本地销售闭环 · T10–T14 单任务卡草案、全栈切片编排与 READY 准入体检

- **产出**：本文件为唯一产物；**只读分析**，未修改仓库内任何文件、未创建 commit、未 push。
- **基线**：`feat/w1-p0-p1`（当前分支 HEAD `715b6e9`；P1 业务基线提交 `16fb2de`）。
- **日期**：2026-12-31
- **依据**：`WORK_EXECUTION_PROTOCOL.md` §4、`.ai/OWNERSHIP.md`、`AGENTS.md`、`WORK_STATE.md`、`planning/ISSUE_CATALOG.csv`、`planning/issues/T07–T09.md`、`docs/01-design.md`、`docs/02-roadmap.md`、`docs/03-verification.md`、`docs/07-testing/**`、`docs/00-ssot/01-SSOT-DRAFT.md`、`docs/01-prd/02-业务模型.md`、`docs/02-architecture/02-V0.1-decisions.md`、`fixtures/park.json`、`src/pilot/` 当前目录结构。
- **写作约定**：单任务卡中的相对链接按「归档至 `planning/issues/Txx.md`」后的位置书写；本文件位于仓库外的 scratch 目录，链接需归档后生效。卡内提到的接口路径、错误码与字段名一律写作「契约冻结候选」，最终以主控归档、经人工门禁 #3 批准的契约包为准，任务卡不自行造契约。

## 0. 结论摘要与覆盖映射

**READY 体检汇总**：5 张卡 **0 张 READY，5 张 `NOT_READY / BLOCKED_ON_CONTRACT`**（30 个条件格：✅ 11 / ⚠️ 5 / ❌ 14，详表见 §3）。阻塞主因不是业务规则本身，而是 **P2 契约包尚未冻结**：`docs/04-api/README.md:39` 明确「报价、审批决定、文件下载及模型工具仍未开放」，`docs/03-database/README.md:22` 明确「报价、发布、记忆和文件表仍按后续批次迭代」，`docs/01-design.md:294` 说明 §07 接口表是「P3 以后的接口目标」。在契约补入共享文档并经**人工门禁 #3**批准前，任何任务不得进入 `READY`。

**推荐编排**：T10→T11→T12→T13→T14 是**强串行依赖链**（台账 `dependencies` 逐级串联），并行只发生在「任务内按所有权切片」：全栈任务拆为 Backend / Frontend / QA 三个互不踩文件的切片，单批最多 3 个 worker（硬上限 4，留 1 个机动位）。共 6 个批次（B0 契约与门禁 → B1 T10 → B2 T11 → B3 T12 → B4 T13 → B5 T14 → B6 演示回归）。

**关键阻塞点**：
1. P2 API / Schema / 错误码 / 幂等作用域 / 授权下载契约整体缺失（T10–T14 全部）。
2. P1 的 `review_tasks` 是只读边界桩表（`src/pilot/adapters/tables.py`：仅 `tenant_id, id, opportunity_id, assignee_id, status`），无轮次、对象类型、版本、摘要、deadline、verdict；T13 需要明确的表演进与兼容迁移策略。
3. `content_hash` 规范化序列化规则未定义（`docs/01-design.md:142` 只说「规范化序列化后的摘要」），T12/T13/T14 都依赖它绑定决定与交付。
4. 「价表有效期」无数据依据：`fixtures/park.json` 的 `price_list` 无 `effective_from/to`，而 `docs/02-architecture/02-V0.1-decisions.md` 要求「过期价表不能定价」。
5. 「模板方案」（E05）结构、客户可见引用白名单、「客户历史页」查询范围、多审批人派单与「无人可审提示管理员」的管理员角色均无契约定义。
6. **UI 归属缺口**：`planning/UI_ROUTES.csv` 把 D04（方案报价）映射到 T11、D05（版本比较）映射到 T12，但台账中 T11/T12 的 `owner_role` 均为「后端」；E04–E07 的页面未落在任何 P2 任务的明确范围与 8 人日预算内。需主控/人工裁决（见 §3 CB-6）。
7. `pyproject.toml` 当前不含 Jinja2（`docs/01-design.md` 已选型）；Jinja2 依赖与锁文件只能由 T10 后端切片一次性引入。
8. `T09` 台账 DONE 且已验收，但 `WORK_STATE.md` 显示 P1「待集成」，`feat/w1-p0-p1` 尚未合入 `develop`；P2 开工基线由主控在门禁 #4 明确。

### 覆盖映射（E01–E09 / C01–C04 / 原型）

| 任务 | 人日 | 前置 | 入口 | 用例（P2 范围内） | 原型（UI_ROUTES） | 备注 |
| --- | ---: | --- | --- | --- | --- | --- |
| T10 | 2 | T09 | E01–E03 | C03；C07 读范围复核 | D03（D02 导航） | 显式表单，不接 A1/A2 |
| T11 | 2 | T10 | E04–E06 | C01/C02 金额；20/21 台边界；5%/5.01%/10.01% 阈值 | D04 | 标后端；D04 UI 归属缺口见 §3 CB-6 |
| T12 | 1 | T11 | E07 | C02 预算阻断；旧版不可提交；新版重置草稿 | D05 | C06 完整验收在 P3 T19，P2 不宣称通过 |
| T13 | 2 | T12 | E08 | C01 双审；C04；未审/驳回/自审不可交付 | D06 | 48h 超时/撤销/恢复在 P3 |
| T14 | 1 | T13 | E09 | C01 交付 1 份；C04 0 交付；C07 下载拒绝 | D07 | HTML + 本地文件替身 |

> C05、C06、C08–C10 不在 P2 范围。C06 仅覆盖「旧版不可提交、旧轮次不可批准当前（新）版本、新版重置草稿」这三条 P2 前置不变量；迟到回调、轮次锁与唯一恢复事件属 P3（T19），不得在 P2 验收中声称 C06 通过。

---

# 1. T10–T14 单任务卡草案

> 每张卡严格对齐 `planning/issues/T07.md` 的结构：标题 + 「Wave · 阶段 · 岗位 · 人日」行 + 前置/范围/允许修改/禁止修改/对照 五要素 + `## 验收条件` + 失败处理段；并按本次要求补充「本任务不做」「契约前置」「必测命令」小节。**允许修改均为白名单**：未列出的路径一律禁止。

---

## T10　实现商机和需求表单、确认版本、缺项检测及客户历史页

Wave 03 · P2 · 全栈 · 2 人日。排期和状态以[正式台账](../ISSUE_CATALOG.csv)为准。

- 前置任务　T09（台账 DONE；`feat/w1-p0-p1` 尚未合入 develop，开工基线由主控在门禁 #4 确认）
- 范围　实现 E01–E03 的本地显式表单闭环：商机线索录入、需求字段与来源保存、需求版本确认、缺项检测（C03）及客户历史页。
- 本任务不做　不接 A1/A2 模型与口语抽取（P4 T22，P2 用显式表单）；不计算容量与金额（T11）；不创建审批轮次（T13）；不渲染交付物（T14）；不接文档/图谱检索（P5/P6）；不做客户历史页之外的搜索、导出或自动外发；不实现 48h 超时或撤销（P3）。
- 允许修改（按切片，白名单）
  - 后端切片（Backend）：`src/pilot/api/`、`src/pilot/application/`、`src/pilot/adapters/`、`migrations/versions/`、`pyproject.toml`（仅新增 Jinja2 运行依赖）、`uv.lock`
  - 前端切片（Frontend）：`src/pilot/web/`（新建目录；定义见 `.ai/OWNERSHIP.md` 第 12 行与 `docs/01-design.md` 第 64 行，含 `templates/` 与静态 JS/CSS）
  - QA 切片（QA）：`tests/unit/`、`tests/integration/`、`planning/progress/<YYYY-MM-DD>/p2/T10/`（仅证据归档）
- 禁止修改　非本切片路径一律禁止：后端切片不得改 `src/pilot/web/**`；前端切片不得改 `src/pilot/**`（web 除外）与 `migrations/**`；QA 切片不得改任何实现代码。全员禁止修改 `docs/00-ssot/**`、`docs/01-prd/**`、`docs/02-architecture/**`、`docs/03-database/**`、`docs/04-api/**`、`docs/05-ui-design/**`、`docs/07-testing/**`、`AGENTS.md`、`.ai/**`、`.github/**`、`WORK_STATE.md`、`planning/ISSUE_CATALOG.csv`、`planning/issues/**`、`planning/UI_ROUTES.csv`、`design-system/admin-web/**`、`fixtures/**`、`scripts/**`、`compose.yaml`。未经确认不改封板基线和共享契约。
- 对照　[业务基线](../../docs/00-ssot/01-SSOT-DRAFT.md) · [需求](../../docs/01-prd/01-PRD-DRAFT.md) · [业务模型](../../docs/01-prd/02-业务模型.md) · [计划](../../docs/02-roadmap.md) · [接口边界](../../docs/04-api/README.md) · [数据库](../../docs/03-database/README.md) · [样例矩阵](../../docs/07-testing/01-样例矩阵.md) · [验收方案](../../docs/03-verification.md) · [原型 D03](../../design-system/admin-web/D03.html)

### 契约前置（本卡不自行造契约，放行前由主控/CCR 冻结）

1. E01–E03 的 P2 接口契约：路径、请求/响应字段、错误码、幂等键作用域（`docs/01-design.md:298-315` 的路径是设计稿候选，原文声明为 P3 以后目标；P2 同步返回 200/201）。
2. 需求字段字典与缺项判定：必填字段清单、`site_readers` / `readers_per_site` / `readers_total` 的互斥与一致性规则、显式 null 语义、何时允许进入 T11 定价。
3. 需求版本模型：只追加、版本号、确认人/确认时间、来源引用保存方式；「客户历史页」的查询范围（按客户或按商机）、排序、分页与可见对象。
4. P2 新增表结构（需求/版本等）与迁移顺序；页面模板路径与视图模型（context）字段名。
5. Jinja2 依赖引入：当前 `pyproject.toml` 无 Jinja2，`docs/01-design.md` 已选型；由 T10 后端切片一次性引入并更新锁文件。

### 验收条件

- [ ] **AC1（E01）** 销售 `sales_1` 可新建并读取本人商机；非销售创建返回 403；`t_other` 的 `sales_2` 读取或写入 `OP-001` 返回 404，列表 `items` 为空（C07 复核，沿用 P1 作用域过滤）。可机测：真实库 HTTP 集成测试。
- [ ] **AC2（E02）** 通过显式表单/接口保存需求字段与来源（`message_refs` 或字段级来源）；未提供字段保存为 null，不以默认值回填；拒绝额外字段；重复提交同幂等键同参返回原结果且不新增第二个草稿/版本，同键异参 409；无凭据/原始请求字段写入响应。
- [ ] **AC3（E03）** 确认需求生成只追加的新版本；重复确认不产生第二个版本；未确认需求版本不得进入定价（T11 入口按契约拒绝并返回明确错误码）。
- [ ] **AC4（C03）** 仅 `readers_total=240`、`readers_per_site=null`、`site_readers=null` 时，返回 `ask_for=["site_readers"]`（或契约冻结的等效字段），`quote_count=0`、`approval_task_count=0`，数据库无 quote / review 行；不得假定三园区均分。
- [ ] **AC5（缺项与一致性）** `site_readers=[80,80,80]` 与 `readers_per_site=80, sites=3` 均判定齐全；显式 null 清空不沿用基线；`site_readers` 合计与 `readers_total` 不一致、数量非正整数或越界返回 422；`readers_per_site` 仅在明确均分时使用。
- [ ] **AC6（客户历史页）** 按契约范围返回当前调用者可见对象的版本、状态与时间线；跨租户 0 条；分页默认与上限符合契约；不泄露其他租户名称、金额与客户信息。
- [ ] **AC7（权限沿用 P1）** 未认证 401、成员停用或角色无权 403、对象不可见/跨租户 404；新增字段与接口不放宽 P1 `visible()` 范围；角色、租户、归属不接受客户端指定。
- [ ] **AC8（审计与幂等）** 新增写操作与业务同事务写 `audit_events`（动作常量按契约冻结），审计写失败业务回滚；幂等作用域复用 `idempotency_records`；响应不含请求原文与凭据。
- [ ] **AC9（UI 真实运行）** 真实 uvicorn + 真实 PostgreSQL 完成 E01–E03 与 C03 的页面走查（输入、缺项提示、确认版本、历史页），截图、命令、输入、结果、未验证项归档至 `planning/progress/<YYYY-MM-DD>/p2/T10/`；不得用 D03 原型截图冒充产品实现。
- [ ] **AC10（迁移）** 新迁移单 head、含 `downgrade()`；隔离库执行 `upgrade head → downgrade -1 → upgrade head` 往返通过；`uv run --frozen alembic check` 无待生成变更；不修改 `0001`/`0002` 历史迁移。

### 必测命令

```powershell
uv lock --check
uv sync --frozen --group dev
uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
uv run --frozen pytest -q -m "not postgres"
$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q
uv run --frozen alembic check
uv run --frozen python -X utf8 scripts/verify_postgres.py
python -I -B -X utf8 scripts/check_project.py
```

UI 真机证据：按 `docs/09-deployment/README.md` 启动本机数据库与 `uv run --frozen uvicorn pilot.api.main:app --host 127.0.0.1 --port 8000`，归档页面操作步骤、截图、命令与未验证项至 `planning/progress/<YYYY-MM-DD>/p2/T10/`。

### 失败处理与回滚

保留复现输入（脱敏）、命令、追踪编号与失败记录，只撤回本任务引入的改动，不顺手重构无关模块。数据迁移先在隔离库（`scripts/verify_postgres.py` 同类流程）演练 `upgrade → downgrade → upgrade`，禁止对开发库或含数据业务库直接回退，禁止删除开发卷代替迁移；新迁移必须可逆并保持单 head。Jinja2 依赖或锁文件冲突时回退 `pyproject.toml`/`uv.lock` 并由主控重排，不在任务内临时改依赖来源。失败用例未修复前不得声明完成。

证据归档：`planning/progress/<YYYY-MM-DD>/p2/T10/`（QA 切片提交，主控核销）。

---

## T11　实现固定产品目录、容量计算、模板方案、价表与 Decimal 定价

Wave 03 · P2 · 后端 · 2 人日。排期和状态以[正式台账](../ISSUE_CATALOG.csv)为准。

- 前置任务　T10
- 范围　实现 E04–E06 的确定性服务：固定产品目录（PL-01 的 `READER`/`CTRL`/`PLATFORM`/`INSTALL` 四 SKU）、容量计算（按园区独立向上取整，每台控制器最多 20 个读头）、模板方案（固定结构方案，替代 E05 的 A3 生成）、冻结价表 PL-01 与 Decimal 逐行舍入定价（C01/C02 金额、20/21 台边界、5%/5.01%/10.01% 阈值、超预算判定）。
- 本任务不做　不接 A3/A4 模型建议与差价解释（P4 T23）；不生成报价修订与逐行比较（T12）；不创建审批轮次与派单（T13）；不接文档检索/图谱推理，E05 引用仅用契约冻结的 K1 固定白名单替身；不渲染交付物（T14）；不含 UI（D04 归属缺口见 §3 CB-6，若裁决纳入需另立切片并重排人日）。
- 允许修改（按切片，白名单）
  - 后端切片（Backend）：`src/pilot/api/`、`src/pilot/application/`、`src/pilot/adapters/`、`migrations/versions/`
  - QA 切片（QA）：`tests/unit/`、`tests/integration/`、`planning/progress/<YYYY-MM-DD>/p2/T11/`（仅证据归档）
- 禁止修改　非本切片路径一律禁止：QA 不得改实现代码；全员禁止修改 `src/pilot/web/**`、`pyproject.toml`、`uv.lock`（本任务不新增依赖；如需新依赖由主控重排）、`docs/00-ssot/**`、`docs/01-prd/**`、`docs/02-architecture/**`、`docs/03-database/**`、`docs/04-api/**`、`docs/05-ui-design/**`、`docs/07-testing/**`、`AGENTS.md`、`.ai/**`、`.github/**`、`WORK_STATE.md`、`planning/ISSUE_CATALOG.csv`、`planning/issues/**`、`planning/UI_ROUTES.csv`、`design-system/admin-web/**`、`fixtures/**`、`scripts/**`、`compose.yaml`。未经确认不改封板基线和共享契约。
- 对照　[业务基线](../../docs/00-ssot/01-SSOT-DRAFT.md) · [业务模型](../../docs/01-prd/02-业务模型.md) · [技术方案定价与快照](../../docs/01-design.md) · [样例矩阵](../../docs/07-testing/01-样例矩阵.md) · [验收方案 C01/C02](../../docs/03-verification.md) · [合成样例 PL-01](../../fixtures/park.json) · [原型 D04](../../design-system/admin-web/D04.html)

### 契约前置（本卡不自行造契约，放行前由主控/CCR 冻结）

1. E04–E06 接口契约：路径、请求/响应字段、错误码、幂等键、审计动作；响应中的 `required_roles`、`blockers`、`over_budget_by`、`can_submit` 等字段名与语义。
2. 表结构与约束：`products` / `price_books` / `price_items` / `proposals` / `quotes` / `quote_lines`（沿用或裁剪 `docs/01-design.md:112-113` 的设计表名，需明确 P2 实际列与复合外键、唯一键、索引）；`amounts` 用 `numeric(18,2)`，比率 `numeric(9,6)`，API 十进制字符串。
3. **价表有效期**：`fixtures/park.json` 的 `price_list` 无 `effective_from/to`，需冻结 P2 价表有效性规则（否则 `02-V0.1-decisions.md` 的「过期价表不能定价」无可测依据）。
4. **「模板方案」结构与固定引用白名单**：E05 输出哪些行项/依据块；哪些 K1 文档段落可对客户展示（至少 `D1@2` 第 4 页第 2 段容量 20、`D2@1` 第 2 页第 3 段平台/安装一次）。
5. 折扣/预算策略的来源与输入：策略值来自冻结价表/策略对象（`fixture approval_policy`），不在代码里硬编码两份。
6. 纯 Python 计算函数放 `src/pilot/application/`（仅依赖标准库 `decimal`，不导入 FastAPI/SQLAlchemy）。若主控决定按 `docs/01-design.md` 使用 `src/pilot/domain/`，需在契约包中确认并由 T11 后端切片创建，归属仍为 Backend（`src/pilot/**` 不含 web）。

### 验收条件

- [ ] **AC1（容量与 20/21 边界）** `site_readers=[80,80,80]` → `[4,4,4]` 共 12 台；`site_readers=[79,80,81]` → `[4,4,5]` 共 13 台（`test_site_capacity_uses_independent_ceiling`，不得合并求整得 12）；`[20]` → 1 台、`[21]` → 2 台；仅总数（缺 `site_readers` 且未明确均分）不进入报价；`site_readers` 合计与 `readers_total` 不一致返回 422。
- [ ] **AC2（E04 产品匹配）** 仅 PL-01 的 4 个 SKU 合法，未知 SKU 拒绝；依赖路径按固定 K1 显式依赖 `READER → CTRL → PLATFORM` 输出；不接受客户端传入单价、税率或每台容量；P2 不做图谱传递推理（P6）。
- [ ] **AC3（E05 模板方案与引用）** 按已确认需求生成固定结构模板方案，含行项 SKU/数量/依据引用；引用只能来自契约冻结的 K1 白名单，不存在的证据 ID 必须拒绝；引用缺失/失效按契约停止并保留草稿，不自动删客户明确要求（如「需要统一平台」）。
- [ ] **AC4（E06 逐行金额 C01）** 8% 折扣逐行与 `fixtures/park.json` 完全一致：READER 176640.00 / 22963.20 / 199603.20；CTRL 50784.00 / 6601.92 / 57385.92；PLATFORM 62560.00 / 8132.80 / 70692.80；INSTALL 22816.00 / 2966.08 / 25782.08；汇总 340000.00 / 312800.00 / 40664.00 / 353464.00（`test_quote_8_percent_matches_every_line`）。
- [ ] **AC5（Decimal 逐行舍入）** 两行各 0.50 元、折扣 0、税率 13% → 每行税额 0.07 元，合计 0.14 元；整单先求和再计税得 0.13 的错误实现必须被测试检出；`ROUND_HALF_UP`、quantize 0.01；`0 <= discount <= 0.10`、`0 <= tax_rate <= 1`、数量为正整数、单价非负，越界拒绝；金额 `numeric(18,2)` 存储、API 十进制字符串。
- [ ] **AC6（折扣与预算 C02）** 8% → gross 353464.00、余 6536.00、`required_roles=[technical, finance]`；5% → gross 364990.00、`over_budget_by=4990.00`、`can_submit=false`（超预算禁止送审）；10% → 345780.00；10.01% 即使不超预算也阻断；0% 与 10% 边界内合法。
- [ ] **AC7（审批阈值输入）** 预算 400000 时 5% → 仅 `technical`，5.01% → `technical` + `finance`，10.01% 阻断；`allow_self_approval=false`、`block_if_over_budget=true` 按策略对象读取；本任务只输出「应审岗位/阻断原因」，不创建任务（派单在 T13）。
- [ ] **AC8（目录与价表边界）** 单价、税率、币种只从冻结价表 PL-01 读取并写入快照（`price_version`）；过期/冲突价表按契约（待冻结）停止定价；客户端传入价格类字段返回 422 或按契约拒绝。
- [ ] **AC9（快照）** 报价快照含 `requirement_rev`、`proposal_rev`、`price_version`、`release_id`、`currency`、`discount`、逐行与汇总金额、`required_roles`、`content_hash`（格式按契约）、`valid_until`（按契约）；提交后内容不可修改（约束/用例）。
- [ ] **AC10（权限/租户/审计/幂等）** E04/E05 仅受权 `technical`（按契约角色口径）；E06 仅商机所有者 `sales`；跨租户 404、越权 403、未认证 401；写操作幂等键（同键异参 409）与审计同事务；不扩权。
- [ ] **AC11（迁移）** 新表含租户复合外键、唯一键（如商机+版本）与索引；单 head、可逆；`alembic check` 无差异；隔离库 `upgrade → downgrade → upgrade` 往返通过；不修改历史迁移。

### 必测命令

```powershell
uv lock --check
uv sync --frozen --group dev
uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
uv run --frozen pytest -q -m "not postgres"
$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q
uv run --frozen alembic check
uv run --frozen python -X utf8 scripts/verify_postgres.py
python -I -B -X utf8 scripts/check_project.py
```

要求包含以下命名的自动化用例（名称沿用 `docs/02-roadmap.md` §第一批应先写的测试）：`test_site_capacity_uses_independent_ceiling`、`test_quote_8_percent_matches_every_line`；另需覆盖 20/21 台边界、两行 0.50 元舍入、5%/5.01%/10.01% 阈值、C02 超预算。本任务无界面改动；若引入页面改动则按 `AGENTS.md` §5 补真实运行证据。

### 失败处理与回滚

保留复现输入、命令、追踪编号与失败记录，只撤回本任务引入的改动。迁移先在隔离库演练 `upgrade → downgrade → upgrade`；禁止对含数据业务库直接回退，禁止删卷代替迁移；新表回退按依赖逆序删除，含数据前先备份。金额或权限用例未修复前不得声明完成；不得用「样例算术测试」（`tests/unit/test_park_baseline.py`）通过代替本任务的真实定价服务证据。

证据归档：`planning/progress/<YYYY-MM-DD>/p2/T11/`（QA 切片提交，主控核销）。

---

## T12　加入报价修订、预算阻断、快照摘要和逐行比较

Wave 03 · P2 · 后端 · 1 人日。排期和状态以[正式台账](../ISSUE_CATALOG.csv)为准。

- 前置任务　T11
- 范围　实现 E07 的确定性服务：报价修订（新建版本、旧版 `SUPERSEDED` 且不可提交、新版重置 `DRAFT`）、预算阻断（超预算禁止送审、0 审批任务，C02）、快照摘要（`content_hash`）、逐行比较（行项/税额/含税/汇总/应审岗位差异）。
- 本任务不做　不创建审批轮次与决定（T13）；不处理迟到回调、轮次锁与唯一恢复事件（P3 T19，C06 完整验收在 P3）；不做模型差价解释（P4 T23）；不做超时/撤销/恢复（P3）；不含报价/差异页面 UI（D05 归属缺口见 §3 CB-6；本任务仅返回 JSON 差异与只读视图数据）。
- 允许修改（按切片，白名单）
  - 后端切片（Backend）：`src/pilot/api/`、`src/pilot/application/`、`src/pilot/adapters/`、`migrations/versions/`
  - QA 切片（QA）：`tests/unit/`、`tests/integration/`、`planning/progress/<YYYY-MM-DD>/p2/T12/`（仅证据归档）
- 禁止修改　非本切片路径一律禁止：QA 不得改实现代码；全员禁止修改 `src/pilot/web/**`、`pyproject.toml`、`uv.lock`、`docs/00-ssot/**`、`docs/01-prd/**`、`docs/02-architecture/**`、`docs/03-database/**`、`docs/04-api/**`、`docs/05-ui-design/**`、`docs/07-testing/**`、`AGENTS.md`、`.ai/**`、`.github/**`、`WORK_STATE.md`、`planning/ISSUE_CATALOG.csv`、`planning/issues/**`、`planning/UI_ROUTES.csv`、`design-system/admin-web/**`、`fixtures/**`、`scripts/**`、`compose.yaml`。未经确认不改封板基线和共享契约。
- 对照　[业务基线](../../docs/00-ssot/01-SSOT-DRAFT.md) · [业务模型](../../docs/01-prd/02-业务模型.md) · [技术方案快照与版本](../../docs/01-design.md) · [样例矩阵 C02/C06](../../docs/07-testing/01-样例矩阵.md) · [验收方案 C01/C02/C04](../../docs/03-verification.md) · [V0.1 决策 E07](../../docs/02-architecture/02-V0.1-decisions.md) · [原型 D05](../../design-system/admin-web/D05.html)

### 契约前置（本卡不自行造契约，放行前由主控/CCR 冻结）

1. 修订契约：可变更集（折扣、数量、选型中哪些允许改）、`base_rev` 语义、请求原因必填性、状态枚举（`DRAFT` / `SUPERSEDED` / `REJECTED` / `EXPIRED` / `CANCELLED` / `IN_REVIEW` / `APPROVED` / `DELIVERED` 的精确取值与迁移）、旧版提交拒绝的状态码（409/422）与错误码。
2. 比较输出契约：逐行字段（sku、qty、单价、税前/税后、net、tax、gross 及差额）、汇总差额、`required_roles` 变化、增删行的表示与排序。
3. **`content_hash` 规范化序列化规则**：覆盖字段清单（需求版本、方案版本、逐行金额、折扣、税费、币种、预算、`release_id`、审批策略版本、交付模板版本）、键序、Decimal 格式、编码与测试向量。`docs/01-design.md:142` 仅说明「规范化序列化后的摘要」，需冻结算法。
4. 快照不可变与版本唯一约束（商机+版本唯一等）的列与索引。
5. 预算阻断的判定时机：报价生成时给出 `can_submit=false`，提交送审入口（T13）再次校验，两处共用同一策略函数。

### 验收条件

- [ ] **AC1（修订版本）** 以当前版本为 `base_rev` 创建 `rev+1`；旧版状态置 `SUPERSEDED`，任何提交入口拒绝旧版（状态码按契约）；新版状态为 `DRAFT`，不继承旧审批与旧批准；`resubmit_requires_new_revision=true`（C04 联动）。
- [ ] **AC2（基线冲突）** `base_rev` 非当前版本或 `If-Match` 不匹配返回 412/409（按契约冻结）；并发两次修订仅一个成功；修订原因按契约校验，空原因 422；同请求重放不产生第二个版本。
- [ ] **AC3（预算阻断 C02）** 折扣 5%、预算 360000：gross=364990.00、`over_budget_by=4990.00`、`can_submit=false`；提交送审被拒且 `approval_task_count=0`（无 `review_rounds` / `review_tasks` 行）；`test_budget_blocks_submission_before_tasks` 通过；10.01% 同样阻断。
- [ ] **AC4（快照摘要）** `content_hash` 覆盖契约冻结的全部字段，任一字段变化摘要变化；规范化序列化结果与契约测试向量逐字节一致；客户端不能提交或覆写 hash；数据库存储值与 API 返回值一致；决定与交付均以该摘要绑定（T13/T14 调用同一函数）。
- [ ] **AC5（逐行比较 E07）** 返回 `old_rev`/`new_rev`、逐行 sku/数量/单价（或价表版本）/折扣影响后的 net/tax/gross 及差额、汇总差额、`required_roles` 变化、行项新增/删除；全程 Decimal，逐分一致，不出现浮点误差。
- [ ] **AC6（不可提交状态）** `SUPERSEDED` / `REJECTED` / `EXPIRED` / `CANCELLED` 均拒绝提交或修订；已提交快照内容不可改（约束/用例），只能新建版本；状态迁移不跳步（按 `02-V0.1-decisions.md` E07 走查）。
- [ ] **AC7（权限/租户）** 修订仅商机所有者销售；财务仅按契约读取受派差异且不得改价；跨租户 404、越权 403、未认证 401；不放宽 P1 `visible()`。
- [ ] **AC8（审计/幂等）** 修订动作审计记录 actor、trace_id、资源、新旧 rev；幂等键按契约作用域；审计写入失败业务回滚。
- [ ] **AC9（迁移）** 新字段/表（修订记录或 `quotes.rev` 唯一约束）含租户复合外键与唯一约束；单 head、可逆；`alembic check` 无差异；隔离库往返通过。

### 必测命令

```powershell
uv lock --check
uv sync --frozen --group dev
uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
uv run --frozen pytest -q -m "not postgres"
$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q
uv run --frozen alembic check
uv run --frozen python -X utf8 scripts/verify_postgres.py
python -I -B -X utf8 scripts/check_project.py
```

要求包含 `test_budget_blocks_submission_before_tasks`（`docs/02-roadmap.md` 指定名称），以及「旧版不可提交、新版重置 DRAFT、摘要随字段变化、逐行比较逐分一致、并发修订仅一成功」用例。本任务无界面改动；若引入页面改动则补真实运行证据。

### 失败处理与回滚

保留复现输入、命令、追踪编号与失败记录，只撤回本任务引入的改动。迁移在隔离库演练 `upgrade → downgrade → upgrade`；禁止对含数据业务库直接回退或删卷；摘要算法若与契约向量不符，停止合并并在契约层澄清，不在任务内私改算法。旧版状态迁移在测试中不得用删除历史版本的方式「修复」。

证据归档：`planning/progress/<YYYY-MM-DD>/p2/T12/`（QA 切片提交，主控核销）。

---

## T13　做本地待办、双人决定、驳回与权限校验，审批逻辑独立成用例

Wave 03 · P2 · 全栈 · 2 人日。排期和状态以[正式台账](../ISSUE_CATALOG.csv)为准。

- 前置任务　T12
- 范围　实现 E08 的本地闭环：按折扣阈值/策略派单（技术必审，>5% 加财务，>10% 阻断）、本地待办列表与详情（受派人仅本人 `PENDING` 任务）、同意/驳回决定（驳回理由必填）、申请人不得自审、决定绑定轮次/版本/摘要、驳回关闭本轮且禁止交付、重提需新版本；审批逻辑实现为**独立于 HTTP 的应用用例**并配单元测试；提供发起送审入口与本地待办页面。
- 本任务不做　不接飞书卡片/回调（P7）；不实现 48h 超时自动终止、撤销、对账与恢复（P3 T15–T19）；不处理重复/迟到回调与并发相反决定（P3 T19，C05/C06）；不允许模型代签；不生成交付物（T14）；不做管理员后台。
- 允许修改（按切片，白名单）
  - 后端切片（Backend）：`src/pilot/api/`、`src/pilot/application/`、`src/pilot/adapters/`、`migrations/versions/`
  - 前端切片（Frontend）：`src/pilot/web/`
  - QA 切片（QA）：`tests/unit/`、`tests/integration/`、`planning/progress/<YYYY-MM-DD>/p2/T13/`（仅证据归档）
- 禁止修改　非本切片路径一律禁止：后端切片不得改 `src/pilot/web/**`；前端切片不得改 `src/pilot/**`（web 除外）与 `migrations/**`；QA 切片不得改实现代码。全员禁止修改 `pyproject.toml`、`uv.lock`、`docs/00-ssot/**`、`docs/01-prd/**`、`docs/02-architecture/**`、`docs/03-database/**`、`docs/04-api/**`、`docs/05-ui-design/**`、`docs/07-testing/**`、`AGENTS.md`、`.ai/**`、`.github/**`、`WORK_STATE.md`、`planning/ISSUE_CATALOG.csv`、`planning/issues/**`、`planning/UI_ROUTES.csv`、`design-system/admin-web/**`、`fixtures/**`、`scripts/**`、`compose.yaml`。未经确认不改封板基线和共享契约。
- 对照　[业务基线](../../docs/00-ssot/01-SSOT-DRAFT.md) · [业务模型角色×入口](../../docs/01-prd/02-业务模型.md) · [技术方案审批与契约 C6](../../docs/01-design.md) · [样例矩阵 C01/C04](../../docs/07-testing/01-样例矩阵.md) · [验收方案](../../docs/03-verification.md) · [V0.1 决策 E08](../../docs/02-architecture/02-V0.1-decisions.md) · [原型 D06](../../design-system/admin-web/D06.html)

### 契约前置（本卡不自行造契约，放行前由主控/CCR 冻结）

1. 轮次/任务/决定表结构与约束：`review_rounds` / `review_tasks` / `decisions`（或对 P1 `review_tasks` 的演进取舍），含 `subject_type`、`subject_id`、`subject_rev`、`round_no`、`assignee`、`digest`、`deadline`、`verdict`、`outcome`、`resolved_at`；每对象版本每轮唯一、每轮每岗位一项任务、每任务一条最终决定唯一；租户复合外键。
2. **P1 `review_tasks` 桩表演进/兼容策略**：现有表只有 `tenant_id, id, opportunity_id, assignee_id, status`（`src/pilot/adapters/tables.py`），且 P1 种子不写入审批行；需冻结「改表还是新建表」「P1 现有读取行为与测试如何保持」「迁移前备份与隔离库验证」；不得虚构历史审批结果。
3. 派单人规则：同租户存在多名 `technical`/`finance` 时如何选人（单岗单人/全部可决/指定）；**无人可审**（角色缺失或候选人与申请人同一人）时的阻断错误码与提示对象（「提示管理员」对应的角色在 fixture 中不存在，需契约定义）。
4. 决定契约：决定请求字段（轮次、任务、`content_hash`、verdict、理由）、驳回理由必填校验、重复决定幂等、终态后拒绝、旧轮次/旧版本/摘要不符的状态码与错误码；「自审」的判定口径（申请人=受派人）。
5. 送审入口契约：提交条件（当前版本、已确认需求、已生成报价、折扣 ≤10%、未超预算、策略齐备）、阻塞错误码；提交失败不得产生任何任务行。
6. 48h 超时：`docs/01-design.md:202` 为示例截止时间，但超时终止属 P3（T15/T19）。契约需明确 P2 是否仅保存 `deadline` 字段用于展示、不实现超时状态迁移。
7. 页面模板路径与视图模型（context）字段名（待办列表/详情/驳回表单/只读状态）。

### 验收条件

- [ ] **AC1（阈值派单）** 8% 折扣 → `required_roles=[technical, finance]`（C01 前置）；预算 400000 时 5% → 仅 `technical`，5.01% → `technical` + `finance`；10.01% 阻断且不建任务；`allow_self_approval=false`。
- [ ] **AC2（审批逻辑独立成用例）** `src/pilot/application/` 提供不依赖 FastAPI/SQLAlchemy 行对象的纯用例（输入快照/策略/操作者/决定，输出状态迁移或错误），单测不启动 HTTP/DB 即可覆盖全部阈值、自审与驳回规则；HTTP 路由仅做认证、校验与事务，调用同一用例，不复制规则；阈值/角色常量只出现在策略模块（静态检查/测试断言）。
- [ ] **AC3（待办可见性）** 受派 `tech_1`/`fin_1` 仅看到本人 `PENDING` 待办；非受派人、已结束任务、跨租户任务返回 404；`t_other` 的 `sales_2` 无法读取 t_demo 待办；市场/知识角色不得看到交易待办。
- [ ] **AC4（决定与驳回）** 仅受派且 `PENDING` 可决定；同意记录 verdict、actor、轮次、摘要与时间；驳回必须带理由（空理由 422），驳回终结本轮并关闭其他未决任务；同一任务重复决定只生效一次（唯一约束/幂等），同键异参 409；终态后新决定拒绝。
- [ ] **AC5（版本/摘要绑定）** 决定须匹配轮次、`subject_rev` 与 `content_hash`；旧轮次/旧版本/摘要不符的决定拒收（状态码按契约）；`test_previous_revision_cannot_approve_current` 通过：新版 `DRAFT`/`IN_REVIEW` 不能被旧轮次决定批准。
- [ ] **AC6（终态与不可交付）** 全部必审通过才置 `APPROVED`；未全审、驳回或自审场景下 `can_deliver=false` 且无 `artifacts` 行、`delivery_count=0`；C04：技术同意、财务以「需调整折扣」驳回 → 本轮关闭、旧版不可交付、`resubmit_requires_new_revision=true`。
- [ ] **AC7（无人可审与自审）** 必审角色无可指派成员或候选人与申请人同一人时，按契约阻断并返回明确错误码，任务数为 0，不得回退为自审或降级为单审。
- [ ] **AC8（本地待办 UI）** 页面展示受派任务、版本、摘要、驳回理由输入与只读终态；真实 uvicorn + 真实 PostgreSQL 双账号走查 E08 与 C04（提交 → 技术同意 → 财务驳回 → 重提需新版本），截图与命令归档至 `planning/progress/<YYYY-MM-DD>/p2/T13/`。
- [ ] **AC9（权限矩阵沿用 P1）** technical/finance 仅在本人 `PENDING` 任务有效期间可读商机；任务结束后读权限回收；跨租户 404；不因新增审批接口扩权。
- [ ] **AC10（迁移）** 新表/演进取舍按契约落地，含租户复合外键与三类唯一约束；单 head、可逆；`alembic check` 无差异；隔离库往返通过；种子不虚构审批结果；不修改历史迁移。

### 必测命令

```powershell
uv lock --check
uv sync --frozen --group dev
uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
uv run --frozen pytest -q -m "not postgres"
$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q
uv run --frozen alembic check
uv run --frozen python -X utf8 scripts/verify_postgres.py
python -I -B -X utf8 scripts/check_project.py
```

要求包含 `test_previous_revision_cannot_approve_current`（`docs/02-roadmap.md` 指定名称），以及「派单阈值、自审拒绝、无审批人阻断、驳回关闭本轮、重复决定只生效一次、旧轮次拒收、审批用例独立单测」用例。UI 真实运行证据归档要求同 T10。

### 失败处理与回滚

保留复现输入、命令、追踪编号与失败记录，只撤回本任务引入的改动。审批表演进迁移前必须备份并在隔离库验证 `upgrade → downgrade → upgrade`；禁止对含数据的业务库直接回退或删卷；不伪造历史决定来满足唯一约束。若 P1 `review_tasks` 演进取舍未冻结，停止实现并回主控，不在任务内私改共享表。

证据归档：`planning/progress/<YYYY-MM-DD>/p2/T13/`（QA 切片提交，主控核销）。

---

## T14　按批准快照渲染 HTML 报价、引用和文件清单，提供授权下载

Wave 03 · P2 · 全栈 · 1 人日。排期和状态以[正式台账](../ISSUE_CATALOG.csv)为准。

- 前置任务　T13
- 范围　实现 E09：仅对当前已全审通过且有效的版本，由销售申请生成一份正式交付包（HTML 报价 + 客户可见引用清单 + 文件清单 + 摘要），按批准快照冻结内容渲染；授权下载（下载再次鉴权；跨租户、无权、旧版、未批准拒绝）；每版本同种类同格式仅一份正式文件（幂等）；本地目录文件存储（S3 替身）；`delivery_count` 语义；C01/C04 回放。
- 本任务不做　不做 PDF 渲染（P9 T45/T47）；不接 S3/MinIO 与 OpenSandbox（P9 T46–T48）；不做飞书通知；不生成检索/图谱引用（P5/P6，P2 用固定 K1 白名单）；不做客户签收与交付后事件；不做 48h 过期以外的自动撤回。
- 允许修改（按切片，白名单）
  - 后端切片（Backend）：`src/pilot/api/`、`src/pilot/application/`、`src/pilot/adapters/`、`src/pilot/config.py`（新增本地交付目录配置，默认 `tmp/artifacts`，`tmp/` 已在 `.gitignore`）、`migrations/versions/`
  - 前端切片（Frontend）：`src/pilot/web/`（交付中心页面与交付 HTML 模板）
  - QA 切片（QA）：`tests/unit/`、`tests/integration/`、`planning/progress/<YYYY-MM-DD>/p2/T14/`（仅证据归档）
- 禁止修改　非本切片路径一律禁止：后端切片不得改 `src/pilot/web/**`；前端切片不得改 `src/pilot/**`（web 除外）、`src/pilot/config.py` 与 `migrations/**`；QA 切片不得改实现代码。全员禁止修改 `pyproject.toml`、`uv.lock`、`.env.example`（未在 OWNERSHIP 表分配编辑者，如需补充由主控统一处理）、`docs/00-ssot/**`、`docs/01-prd/**`、`docs/02-architecture/**`、`docs/03-database/**`、`docs/04-api/**`、`docs/05-ui-design/**`、`docs/07-testing/**`、`AGENTS.md`、`.ai/**`、`.github/**`、`WORK_STATE.md`、`planning/ISSUE_CATALOG.csv`、`planning/issues/**`、`planning/UI_ROUTES.csv`、`design-system/admin-web/**`、`fixtures/**`、`scripts/**`、`compose.yaml`。未经确认不改封板基线和共享契约。
- 对照　[业务基线](../../docs/00-ssot/01-SSOT-DRAFT.md) · [业务模型交付包](../../docs/01-prd/02-业务模型.md) · [技术方案交付与快照](../../docs/01-design.md) · [样例矩阵 C01/C04/C07](../../docs/07-testing/01-样例矩阵.md) · [验收方案](../../docs/03-verification.md) · [V0.1 决策 E09](../../docs/02-architecture/02-V0.1-decisions.md) · [原型 D07](../../design-system/admin-web/D07.html)

### 契约前置（本卡不自行造契约，放行前由主控/CCR 冻结）

1. 交付契约：`artifacts` / 文件清单表结构；artifact `kind` / `format` 枚举（P2 仅 HTML）；`(tenant_id, quote_id, rev, kind, format)` 唯一；`object_key` / `digest` / `size` / `created_at` 字段。
2. 生成前置：仅当前版本 `APPROVED`、全部必审通过、`content_hash` 与批准一致、价表有效、`release_id` 有效、调用者为该商机所有者销售；不满足时的状态码与错误码。
3. 授权下载：`GET /artifacts/{id}/download` 的鉴权口径（当前授权用户）、撤权/成员停用/跨租户/旧版/未批准/过期分别返回什么；是否代理下载；文件名与 `Content-Disposition` 由服务端生成；禁止路径穿越。
4. 本地存储边界：`PILOT_ARTIFACT_DIR`（默认 `tmp/artifacts`，`tmp/` 已在 `.gitignore`）；写入与 DB 登记的一致性（失败清理或标记）；存储路径不直接对外暴露。
5. 渲染契约：HTML 模板路径与视图模型字段；交付模板版本写入快照；客户可见引用白名单（同 T11）；**不得出现内部审批意见、成本、记忆、其他租户数据**。
6. 「过期/撤权不可下载」中「过期」在 P2 的判定依据（价表有效期或 artifact 有效期，需契约冻结，与 T11 CB-4 联动）。

### 验收条件

- [ ] **AC1（生成前置）** 仅当前版本 `APPROVED`、全部必审通过、`content_hash` 与批准值一致、价格与 `release_id` 有效、调用者为该商机销售时允许生成；否则按契约拒绝（409/422）且不写 `artifacts`、`delivery_count=0`。
- [ ] **AC2（快照一致性渲染）** HTML 中逐行 SKU/数量/未税/税额/含税/折扣/总额/币种/预算/价表版本/`release_id` 与批准快照逐分一致；不含内部审批意见、成本、记忆或其他租户数据；引用清单仅含客户可见且被授权的证据（至少 `D1@2` 第 4 页第 2 段、`D2@1` 第 2 页第 3 段），标注来源与版本；文件清单列明文件名、类型、格式、SHA-256 摘要与大小。
- [ ] **AC3（幂等唯一）** 同 `tenant / quote / revision / kind / format` 唯一（DB 唯一约束 + 幂等键）；重复申请返回同一 artifact，不产生第二份正式文件；同键异参 409；并发重复申请只成功登记一份。
- [ ] **AC4（授权下载）** 当前授权用户下载得到与登记摘要一致的字节流；未认证 401；跨租户 `sales_2` 404；无权/成员停用/旧版或未批准按契约拒绝；文件名服务端生成、无路径穿越；不泄露其他租户文件。
- [ ] **AC5（C01 回放）** 8% 折扣、双审通过后、销售未申请前 `delivery_count=0`；销售申请后 `delivery_count=1`；重放申请仍为 1；`test_no_download_before_all_approvals` 通过：仅一人通过（或未审）时生成/下载被拒、交付 0。
- [ ] **AC6（C04 回放）** 技术同意、财务驳回 → 无交付、申请交付被拒；修订生成新版后旧版 artifact 不可作为当前版本下载（仅按契约保留审计只读）；驳回后旧轮次决定不能批准新版。
- [ ] **AC7（C07 再验）** `t_other` 的 `sales_2` 访问 OP-001 的 artifact 元数据与下载均不可见（404）；列表不泄露文件名或金额。
- [ ] **AC8（存储与回滚）** 文件写入 `PILOT_ARTIFACT_DIR`（测试使用 `tmp_path`），不写入被跟踪路径，不污染 `git status`；写文件失败与 DB 登记保持可恢复一致性（清理或失败状态）；不记录凭据与原始请求。
- [ ] **AC9（阶段演示证据）** 从线索录入到交付跑通 C01，演示 C02、C03 被拦截与 C04 退回后新版本重审，保存命令、输入、输出、截图、未验证项至 `planning/progress/<YYYY-MM-DD>/p2/T14/`；实接与替身分列，不得以原型 D07 截图冒充。
- [ ] **AC10（迁移）** `artifacts` 等新表含租户复合外键与唯一约束；单 head、可逆；`alembic check` 无差异；隔离库 `upgrade → downgrade → upgrade` 往返通过；不修改历史迁移。

### 必测命令

```powershell
uv lock --check
uv sync --frozen --group dev
uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
uv run --frozen pytest -q -m "not postgres"
$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q
uv run --frozen alembic check
uv run --frozen python -X utf8 scripts/verify_postgres.py
python -I -B -X utf8 scripts/check_project.py
```

要求包含 `test_no_download_before_all_approvals`（`docs/02-roadmap.md` 指定名称），以及「快照逐分一致、唯一登记、重复申请幂等、跨租户下载拒绝、旧版不可下载、C01/C04 回放」用例。UI 真实运行证据归档要求同 T10（交付中心页面 + 交付 HTML 实物）。

### 失败处理与回滚

保留复现输入、命令、追踪编号与失败记录，只撤回本任务引入的改动。迁移在隔离库演练 `upgrade → downgrade → upgrade`；禁止对含数据业务库直接回退或删卷；已生成文件与 DB 记录在失败时清理或标记，不得留下孤儿正式件。渲染模板与契约字段不符时回到契约层澄清，不在任务内私自改快照字段或删除金额行。

证据归档：`planning/progress/<YYYY-MM-DD>/p2/T14/`（QA 切片提交，主控核销）。

---

# 2. 全栈任务切分与并行编排方案

## 2.1 所有权切分规则（严格对照 `.ai/OWNERSHIP.md`）

| 切片 | 岗位 | 唯一可编辑路径（白名单） | 明确不可编辑 |
| --- | --- | --- | --- |
| Backend | 后端 | `src/pilot/**`（**不含** `src/pilot/web/**`）、`migrations/**`、`pyproject.toml`、`uv.lock`、`compose.yaml` | `src/pilot/web/**`、`tests/**`、`planning/**`、`docs/**` |
| Frontend | 前端 | `src/pilot/web/**`（Jinja2 模板、静态 JS/CSS；新建目录，定义见 `.ai/OWNERSHIP.md` 与 `docs/01-design.md`） | `src/pilot/**`（web 除外）、`migrations/**`、`tests/**`、`pyproject.toml`、`uv.lock` |
| QA | QA / 工程治理 | `tests/**`、架构门禁脚本、`.github/workflows/**`、`planning/progress/<YYYY-MM-DD>/p2/**`（证据） | 任何实现代码、`migrations/**`、`src/**`、台账 |
| 主控 | 主控 AI | `WORK_STATE.md`、`planning/ISSUE_CATALOG.csv`、`planning/issues/**`、`docs/**`（经 CCR） | 不充当持续写业务代码的执行者 |

> 说明：P1 的 T07/T08 曾以「允许修改 `tests/integration/`」的方式由后端编写集成测试；那是单卡显式授权。P2 按 `.ai/OWNERSHIP.md`「`tests/**` 由 QA 唯一编辑」执行切分，后端切片不写 `tests/**`，测试由 QA 切片编写；若主控希望沿用 P1 先例，须在归档任务卡时显式写明该例外并登记共享文件交接，本草案不默认沿用。

## 2.2 全栈任务（T10、T13、T14）的切片定义

| 任务 | 切片 ID | 岗位 | 允许路径（白名单） | 交付物 | 依赖 / 交接 |
| --- | --- | --- | --- | --- | --- |
| T10 | T10-BE | 后端 | `src/pilot/api/`、`src/pilot/application/`、`src/pilot/adapters/`、`migrations/versions/`、`pyproject.toml`、`uv.lock` | E01–E03 API、版本与缺项用例、页面路由、Jinja2 依赖、迁移 | 读冻结契约与页面 context 契约；`src/pilot/api/main.py` 仅本切片改 |
| T10 | T10-FE | 前端 | `src/pilot/web/**` | 商机/需求表单、缺项提示、确认版本、客户历史页模板与原生 JS/CSS | 模板文件名与 context 键按契约；先交 `base` 外壳与模板骨架，页面路由由 BE 注册 |
| T10 | QA-T10 | QA | `tests/unit/`、`tests/integration/`、`planning/progress/<YYYY-MM-DD>/p2/T10/` | E01–E03/C03/C07、幂等/审计/迁移往返、真实运行证据 | 不改实现；测试数据自建唯一前缀，不依赖开发库现有数据 |
| T13 | T13-BE | 后端 | `src/pilot/api/`、`src/pilot/application/`、`src/pilot/adapters/`、`migrations/versions/` | 审批用例（独立纯用例）、轮次/任务/决定、送审与待办 API、迁移 | 前置 T12 合并；模板 context 按契约 |
| T13 | T13-FE | 前端 | `src/pilot/web/**` | 待办列表/详情、驳回理由表单、只读终态页面 | 与 BE 并行，按冻结 context 渲染 |
| T13 | QA-T13 | QA | `tests/unit/`、`tests/integration/`、`planning/progress/<YYYY-MM-DD>/p2/T13/` | 阈值派单、自审拒绝、驳回、旧轮次、C04、真实运行证据 | 可与 BE/FE 并行写测试，合并前跑绿 |
| T14 | T14-BE | 后端 | `src/pilot/api/`、`src/pilot/application/`、`src/pilot/adapters/`、`src/pilot/config.py`、`migrations/versions/` | 交付申请与快照校验、HTML 渲染、文件清单、授权下载、本地存储、迁移 | 读取 FE 交付模板（只读）；**须等 T14-FE 模板骨架先合并**再完成渲染用例 |
| T14 | T14-FE | 前端 | `src/pilot/web/**` | 交付中心页面 + 交付 HTML 模板（`src/pilot/web/templates/delivery/`） | 先交模板骨架（按冻结 context），后交交付中心页面 |
| T14 | QA-T14 | QA | `tests/unit/`、`tests/integration/`、`planning/progress/<YYYY-MM-DD>/p2/T14/` | 未批准不可下载、唯一登记、跨租户、C01/C04/C07 回放、演示证据 | 先写授权/幂等/下载矩阵，模板断言待 BE 渲染后跑绿 |

**后端任务（T11、T12）**同样按两切片执行：Backend（同上白名单，不含 `pyproject.toml`/`uv.lock` 修改）+ QA（`tests/**`、证据）。T11/T12 无 FE 切片（其 UI 归属缺口见 §3 CB-6，须先裁决，不在本草案擅自加人日）。

## 2.3 共享文件交接边界

| 共享文件 / 共享面 | 唯一编辑者 | 其他切片约束 | 交接方式与顺序 |
| --- | --- | --- | --- |
| `src/pilot/api/main.py` 与路由注册 | 各任务 Backend | FE、QA 只读 | 路由清单在契约冻结；Backend 注册，FE 只按路径调 API |
| `src/pilot/adapters/tables.py` 与 `metadata` | Backend | QA 只读 | `migrations/env.py` 引用同一 `metadata`；Backend 追加表；任务串行天然不冲突 |
| `migrations/versions/*.py` | Backend | FE、QA 禁止 | 单 head；只追加新迁移文件，不改历史迁移；任务依赖链串行，禁止跨任务并行写迁移 |
| `pyproject.toml`、`uv.lock` | **T10-BE（P2 唯一编辑窗口）** | T11–T14 一律禁止修改 | T10-BE 一次性加入 Jinja2 并锁文件；后续任务如需新依赖 → 回主控重排，禁止并发 `uv lock` |
| `src/pilot/web/templates/base.html` 与静态 JS/CSS 外壳 | Frontend | Backend 只读（渲染加载） | T10-FE 先建外壳；同一批次仅 1 个 FE worker，避免并发改共享 shell |
| 模板文件名与 context 字段名 | 契约冻结（主控/CCR） | 由 FE 实现模板、BE 传 context | 以契约包中的「页面—视图模型表」为唯一依据，禁止口头约定 |
| `tests/conftest.py` 与测试辅助 | QA | Backend 禁止写 `tests/**` | 每批仅 1 个 QA worker；测试数据使用随机唯一前缀，避免并发事务冲突 |
| T14 交付模板 `src/pilot/web/templates/delivery/**` | T14-FE | T14-BE 只读加载 | **FE 先交模板骨架并合并 → BE 接渲染并跑模板断言**；QA 先写授权/幂等用例，再补模板内容断言 |
| `planning/progress/<YYYY-MM-DD>/p2/**` | QA（证据） | BE/FE 不写 | 主控归档核销；台账仍由主控改 |
| `docs/04-api/README.md`、`docs/03-database/README.md`、`docs/00-ssot/**`、`docs/01-prd/**` | 主控 / CCR | 所有 worker 禁止 | 门禁 #3 通过后由主控更新；worker 不自行改契约文档 |
| `fixtures/park.json` | 保护只读 | 所有 worker 禁止 | QA 的测试夹具放 `tests/` 下，不改基线样例 |
| `design-system/admin-web/**` | Frontend（原型归属） | P2 不修改（范围外） | 仅作视觉对照，原型截图不得作为实现证据 |
| `.env.example`、`.gitignore` | 未在 OWNERSHIP 表单独分配 | 所有 worker 不改 | 如需补充（如 `PILOT_ARTIFACT_DIR` 说明）由主控统一处理；默认值 `tmp/artifacts` 已被 `.gitignore` 的 `tmp/` 覆盖 |

## 2.4 推荐批次与并发编排（每批 ≤ 4 个 worker）

**关键约束**：`T10 → T11 → T12 → T13 → T14` 是强串行依赖链（台账 `dependencies`），且共享 `migrations/`、`src/pilot/adapters/tables.py`、`src/pilot/api/main.py`、`tests/**` 等面；**不得用 4 个 worker 同时跑不同任务**（会造成迁移多 head、契约漂移与共享文件抢写）。并行只发生在「同一任务的切片之间」。

```text
B0  契约冻结：主控 + 人工门禁 #3（共享契约）+ 门禁 #4（启动 Wave 03）—— 无 worker
      │
B1  [T10-BE]  [T10-FE]  [QA-T10]                       3 workers（≤4）
      └──────── 合并 → T10 验收 → ────────┘
B2  [T11-BE]  [QA-T11]    （可选：QA-T12 预写用例）     2–3 workers（≤4）
      └──────── 合并 → T11 验收 ────────┘
B3  [T12-BE]  [QA-T12]                                 2 workers（≤4）
      └──────── 合并 → T12 验收 ────────┘
B4  [T13-BE]  [T13-FE]  [QA-T13]                       3 workers（≤4）
      └──────── 合并 → T13 验收 ────────┘
B5  [T14-FE 模板先行] → [T14-BE]  [T14-FE 页面]  [QA-T14]   3 workers（≤4）
      └──────── 合并 → T14 验收 ────────┘
B6  [QA-P2 阶段演示与回归]                             1 worker（≤4）
      └──────── 演示记录归档 → 主控核销 → W3 复核 ────────┘
```

| 批次 | 并发 worker（上限 4） | 内容 | 退出条件 |
| --- | --- | --- | --- |
| B0 | 0（主控 + 人工） | 合并 `p2-contract-audit` 与本草案 → 统一 CCR 编号 → P2 契约包（API/Schema/错误码/幂等/权限/摘要规范/模板 context）→ 门禁 #3、门禁 #4 | 契约冻结并获批；确定 P2 开工基线（`feat/w1-p0-p1` 续用或合并 `develop` 后拉分支）；5 张卡由主控归档 `planning/issues/` |
| B1 | T10-BE、T10-FE、QA-T10（3） | T10 三切片 | 三切片 PR 合并（门禁 #5）；T10 AC1–AC10 全绿；真实运行证据归档 |
| B2 | T11-BE、QA-T11（2）；可选 QA-T12 预写（3） | T11 两切片 | T11 合并；AC1–AC11 全绿；容量/逐行金额/舍入/阈值/预算用例通过 |
| B3 | T12-BE、QA-T12（2） | T12 两切片 | T12 合并；AC1–AC9 全绿；`test_budget_blocks_submission_before_tasks` 通过 |
| B4 | T13-BE、T13-FE、QA-T13（3） | T13 三切片 | T13 合并；AC1–AC10 全绿；审批独立用例单测与双账号真实走查通过 |
| B5 | T14-FE（模板先行）、T14-BE、QA-T14（3） | T14 三切片（`T14-FE` 先交模板骨架合并，BE 再接渲染） | T14 合并；AC1–AC10 全绿；C01/C04/C07 回放与演示记录归档 |
| B6 | QA-P2（1） | 阶段演示：E01→E09 跑通 C01；C02、C03 拦截；C04 退回后新版本重审；回归全套件与 `check_project.py` | 演示记录归档 `planning/progress/<date>/p2/`；主控核销；提交 W3 集成复核 |

**串行约束与可并行点**：
- **先并行（B1/B4/B5 内）**：同一任务的 Backend、Frontend、QA 三切片在契约冻结后同时开工；QA 可左移先写契约测试（预期红，合并前必须绿）；Frontend 与 Backend 依据同一份 page/context 契约并行。
- **仍受强串行**：T10→T11→T12→T13→T14 的任务依赖；共享迁移/元数据/路由注册只允许当前任务 Backend 改；`pyproject.toml`/`uv.lock` 只有 T10-BE 一个窗口；T14 的「FE 模板 → BE 渲染」是批内唯一强序。
- **可选左移**：B2 的第 3 个空位可用于 QA 预写 T12 的预算阻断/摘要/比较契约测试（仅写测试，不写实现、不合并为绿）；不得超过 4 个并发。
- **合并即放行**：每批以 PR 合并 `develop`（人工门禁 #5）为下一批开工条件；未合并时下一任务只可做契约确认，不可往 `migrations/`、`tables.py`、`main.py` 写代码。
- **容量余量**：每批最多 3 个 worker，保留 1 个机动位用于契约澄清、修复阻塞或主控临时验证。

---

# 3. READY 准入体检表（逐条对照 `WORK_EXECUTION_PROTOCOL.md` §4）

## 3.1 六条件体检矩阵

| Ready 条件（协议 §4） | T10 | T11 | T12 | T13 | T14 |
| --- | --- | --- | --- | --- | --- |
| R1 产品规则无歧义 | ⚠️ 字段字典、缺项判定、客户历史页范围未冻结 | ⚠️ 金额/容量规则已明确；模板方案、价表有效期、引用白名单未定义 | ⚠️ 修订可变更集、比较输出 schema、`content_hash` 规范化未定义 | ⚠️ 多审批人派单、无审批人处理与「管理员」角色未定义 | ⚠️ 交付模板/清单字段、撤权与「过期」语义未定义 |
| R2 Owner Role 与 Allowed/Forbidden Modules 明确 | ✅ 本卡按 OWNERSHIP 给出 BE/FE/QA 三切片 | ✅ 本卡给出 BE+QA 切片 | ✅ 本卡给出 BE+QA 切片 | ✅ 本卡给出 BE/FE/QA 三切片 | ✅ 本卡给出 BE/FE/QA 三切片 |
| R3 必要契约已存在（或本任务第一步负责补齐并获批） | ❌ 无 P2 API/Schema 契约（`docs/04-api/README.md`、`docs/03-database/README.md` 仅覆盖 P1） | ❌ 同上；表与 E04–E06 契约缺失 | ❌ 同上；修订/摘要/比较契约缺失 | ❌ 同上；P1 `review_tasks` 为桩表，轮次/决定表未定义 | ❌ 同上；artifacts 与下载契约未定义 |
| R4 前置依赖已完成，或已明确可通过契约/Mock 独立推进 | ✅ T09 台账 DONE 且已验收（分支待集成，开工基线由门禁 #4 定） | ❌ T10 未开始，且无冻结契约/Mock 路径 | ❌ T11 未开始 | ❌ T12 未开始 | ❌ T13 未开始 |
| R5 Acceptance Criteria 与 Required Tests 完整 | ✅ 本卡已给出可机测条目（契约冻结后复核字段名） | ✅ 本卡已给出 | ✅ 本卡已给出 | ✅ 本卡已给出 | ✅ 本卡已给出 |
| R6 无未解决的 Blocking CCR | ❌ P2 契约 CCR 待提/待批 | ❌ 同左 | ❌ 同左 | ❌ 同左 | ❌ 同左 |
| **当前状态** | **NOT_READY / BLOCKED_ON_CONTRACT** | **NOT_READY / BLOCKED_ON_CONTRACT** | **NOT_READY / BLOCKED_ON_CONTRACT** | **NOT_READY / BLOCKED_ON_CONTRACT** | **NOT_READY / BLOCKED_ON_CONTRACT** |

统计：5 张卡 × 6 条件 = 30 格，✅ 11 / ⚠️ 5 / ❌ 14；**READY 0 张，NOT_READY / BLOCKED_ON_CONTRACT 5 张**。

## 3.2 全局阻塞点（CCR 与门禁）

> 以下缺口应并入主控归档的 CCR 清单（编号以 `p2-contract-audit` 输出与主控统一编号为准），通过**人工门禁 #3（重大共享契约 API/Schema/Event 变更）**一次批准后，才可把对应卡的 R3/R6 置为通过。

| 编号 | 阻塞点 | 依据 | 影响任务 | 需走门禁 |
| --- | --- | --- | --- | --- |
| CB-1 | P2 API 契约整体缺失：路径、请求/响应 schema、状态码、错误码、幂等键作用域、审计动作、权限矩阵 | `docs/04-api/README.md:39`「报价、审批决定、文件下载及模型工具仍未开放」；`docs/01-design.md:294`「下表描述 P3 以后的接口目标」 | T10–T14 | 门禁 #3 |
| CB-2 | P2 Schema 缺失：需求/版本、产品/价表、方案/报价行、轮次/任务/决定、交付件等表与约束 | `docs/03-database/README.md:22`「报价、发布、记忆和文件表仍按后续批次迭代」 | T10–T14 | 门禁 #3 |
| CB-3 | P1 `review_tasks` 是只读桩表（无轮次/对象类型/版本/摘要/deadline/verdict），T13 需演进或新建表并保证 P1 兼容 | `src/pilot/adapters/tables.py`；`docs/04-api/README.md:18`；`docs/03-database/README.md:13`「尚无发起、决定或审批轮次」 | T13 | 门禁 #3 |
| CB-4 | `content_hash` 规范化序列化算法与覆盖字段未定义 | `docs/01-design.md:142` 仅说「规范化序列化后的摘要」 | T12、T13、T14 | 门禁 #3 |
| CB-5 | 价表有效期无数据依据：`fixtures/park.json` 的 `price_list` 无 `effective_from/to`，而 V0.1 要求「过期价表不能定价」 | `fixtures/park.json`；`docs/02-architecture/02-V0.1-decisions.md` E06 行 | T11、T14 | 门禁 #3（+ 若需改样例基线则门禁 #1） |
| CB-6 | **UI 归属缺口**：`UI_ROUTES.csv` 将 D04→T11、D05→T12，但二者台账 `owner_role` 为「后端」；E04–E07 页面未落在任何 P2 任务的明确范围与 8 人日预算内 | `planning/UI_ROUTES.csv`；`planning/ISSUE_CATALOG.csv` T11/T12 行 | T11、T12（及 P2 总预算） | 门禁 #4 范围确认；若扩范围/加人日 → 门禁 #1/#2 |
| CB-7 | 「模板方案」（E05）结构、客户可见引用白名单未定义 | 设计表仅列 `proposals` 表名（`docs/01-design.md:111`）；样例仅有 K1 文档 | T11、T14 | 门禁 #3；若属新客户口径 → 门禁 #1 |
| CB-8 | 派单人规则与「无人可审提示管理员」未定义（多 technical/finance 如何选；fixture 无 admin 角色） | `docs/01-design.md:35`「无人可审时阻断并提示管理员」；`fixtures/park.json` actors 无 admin | T13 | 门禁 #3；若需新增角色/新规则 → 门禁 #1 |
| CB-9 | 交付文件清单字段、artifact kind/format、授权下载与撤权/「过期」语义、本地存储边界未定义 | `docs/01-design.md:120`；`docs/03-verification.md` C07「P9 再验」；`02-V0.1-decisions.md` E09 行 | T14 | 门禁 #3 |
| CB-10 | 「客户历史页」范围与需求字段字典/缺项判定未定义 | `planning/issues/P2.md` T10 行；`docs/01-prd/02-业务模型.md` 无可核对字段清单 | T10 | 门禁 #3；若属新产品口径 → 门禁 #1 |
| CB-11 | 48h 超时/撤销/恢复归属需明确（P3 T15/T19），P2 不得半实现 | `docs/01-design.md:202`；`docs/02-roadmap.md` T15/T19 | T13 | 门禁 #3 契约注明；范围确认 |
| CB-12 | T09 已验收但 `feat/w1-p0-p1` 未合入 `develop`（`WORK_STATE.md`「待集成」）；P2 开工基线需主控确定 | `WORK_STATE.md:8-9` | T10（及后续） | 门禁 #4 时明确（不阻塞规划） |
| CB-13 | Jinja2 未在 `pyproject.toml` 依赖中（已选型，未引入）；T10-BE 为 P2 唯一锁文件修改窗口 | `pyproject.toml`；`docs/01-design.md:48` | T10 | 随门禁 #4 一并确认；非共享契约变更 |
| CB-14 | OD-02 合成折扣/税率/审批规则未经财务签认（仅本地演练） | `planning/OPEN_DECISIONS.md` OD-02；`docs/00-ssot/01-SSOT-DRAFT.md` | T11、T13 | 不阻断本地 P2（`OPEN_DECISIONS.md` 注明「不阻断本地复现」）；真实试点前须复核，不得宣称财务签认 |

## 3.3 各卡放行前必须补齐的项（按执行顺序）

**T10**
1. 冻结契约（门禁 #3）：E01–E03 API/schema/错误码/幂等；需求字段字典与缺项规则（含 C03 输出字段）；需求版本模型；客户历史页查询范围与分页；页面模板路径与 context 字段。
2. 冻结 `requirements` 等新表结构与迁移草案（门禁 #3）。
3. 门禁 #4：批准启动 Wave 03，并确定 P2 开工基线（续用 `feat/w1-p0-p1` 或等待合并 `develop` 后拉分支）。
4. 若字段字典/客户历史页需要现有 SSOT/PRD 之外的新产品规则 → 追加门禁 #1 规则裁决。
5. 通过后：`src/pilot/issues` 归档本卡（主控），B1 启动；T10-BE 一次性引入 Jinja2 依赖并锁文件。

**T11**
1. 冻结契约（门禁 #3）：E04–E06 API/schema/幂等；`products`/`price_books`/`price_items`/`proposals`/`quotes`/`quote_lines` 表与约束；价表有效期规则（CB-5）；模板方案结构与引用白名单（CB-7）；阻断/阈值返回字段。
2. CB-6 的 D04 UI 归属裁决：确认 P2 是否包含报价/方案页面及其人日来源（门禁 #4 范围确认；扩范围走门禁 #1/#2）。
3. T10 合并后放行（B2）。
4. 通过后：B2 启动 T11-BE 与 QA-T11。

**T12**
1. 冻结契约（门禁 #3）：修订可变更集与 `base_rev`/`If-Match` 语义；状态枚举与迁移；比较输出 schema；`content_hash` 规范化算法与测试向量（CB-4）；旧版拒绝状态码。
2. CB-6 的 D05 UI 归属裁决（同 T11）。
3. T11 合并后放行（B3）。

**T13**
1. 冻结契约（门禁 #3）：`review_rounds`/`review_tasks`/`decisions` 表与三类唯一约束；P1 `review_tasks` 桩表演进/兼容与备份迁移策略（CB-3）；派单人规则与无人可审错误码/提示对象（CB-8）；决定请求字段、驳回理由、重复决定幂等、终态拒绝、旧轮次/旧摘要拒绝；自审判定；送审入口条件与阻塞错误码。
2. 若派单/无人可审/「管理员」规则无 SSOT 依据 → 门禁 #1 规则裁决。
3. 契约明确 48h 超时仅存 `deadline` 展示、不实现状态迁移（CB-11），避免 P3 返工。
4. T12 合并后放行（B4）。

**T14**
1. 冻结契约（门禁 #3）：`artifacts`/文件清单表与唯一约束；artifact kind/format 枚举；生成前置与错误码；授权下载与撤权/过期/旧版语义；本地存储配置 `PILOT_ARTIFACT_DIR`（默认 `tmp/artifacts`）；文件清单字段与 SHA-256 摘要；交付模板路径、模板版本写入快照与视图模型。
2. 复用 T12 的 `content_hash` 与 T11 的引用白名单/价表有效期契约（CB-4、CB-5、CB-7）。
3. 若交付模板引入新的客户可见口径 → 门禁 #1。
4. T13 合并后放行（B5）；`T14-FE` 模板骨架先合并。

## 3.4 人工门禁对照（`WORK_EXECUTION_PROTOCOL.md` §3）

| 门禁 | 是否触发 | 说明 |
| --- | --- | --- |
| #1 修改 SSOT / 新产品规则裁决 | 条件触发 | 仅当契约审计发现现有 SSOT/PRD 无依据的新规则（字段字典、客户历史页、模板方案、模板内容、管理员角色等）。OD-02 合成财务规则已登记且注明不阻断本地复现。 |
| #2 新能力加入 V1 范围 | 条件触发 | P2 本身已在路线图与 W1 授权范围内；若 CB-6 裁决把 D04/D05 页面纳入 P2 并增加人日，需主控确认范围与预算（必要时上报）。 |
| #3 重大共享契约（API / Schema / Event）变更 | **必须** | 一次批准 P2 契约包（API + Schema + 错误码 + 幂等 + 审计动作 + 摘要规范 + 模板 context）。这是 5 张卡从 BLOCKED 转 READY 的主钥匙。 |
| #4 启动新一波开发 | **必须** | 「批准规划 ≠ 批准开发」；同时确定 P2 开工基线与并发上限（≤4）。 |
| #5 合并 PR 到 develop | 每批必须 | B1–B6 每批以 PR 合并 `develop` 为下一批开工条件；`feat/w1-p0-p1` 亦未合并。 |
| #6 开启生产开关 / 发布 main | 不触发 | P2 不新增生产开关、不发布 main；本地交付目录为开发配置，非生产开关。 |

## 3.5 放行最短路径（建议主控）

1. 合并 `p2-contract-audit` 发现与本草案 → 统一 CCR 编号 → 产出《P2 契约包草案》（API/Schema/错误码/幂等/权限/摘要规范/模板 context/迁移顺序）。
2. 人工审批门禁 #3 与门禁 #4（可同一会议，但**分别记录**「批准契约」与「批准开工」，不得互相外推）。
3. 主控归档 5 张卡至 `planning/issues/T10.md`–`T14.md` 并更新 `ISSUE_CATALOG.csv` 的 `notes`/状态（主控专属；worker 不写台账），同步 `UI_ROUTES.csv` 的 `code` 字段策略（实现后由主控填）。
4. 按 §2.4 B1 启动，每批合并后由主控复核 READY 清单并对下一批放行。

---

# 4. 实接 / 替身 / 待接入 边界声明

## 4.1 实接（P2 真实运行、真实测试，不允许用替身冒充实接）

| 组件 | P2 实接内容 | 验证方式 |
| --- | --- | --- |
| PostgreSQL 16 + pgvector | 真实库、真实迁移、真实约束（租户复合外键、唯一约束、`numeric(18,2)`）、事务回滚 | `PILOT_TEST_POSTGRES=1` 集成测试、`scripts/verify_postgres.py` 隔离库 |
| Alembic | 新增版本迁移、单 head、`downgrade` 往返、`alembic check` | 隔离库 `upgrade → downgrade → upgrade`；CI |
| FastAPI + Pydantic v2 | 真实 HTTP 路由、请求校验、统一错误体（`code/message/trace_id/retryable/field_errors`）、`X-Trace-ID` | `TestClient` + 真实 uvicorn 实测 |
| SQLAlchemy 2 + psycopg 3 | 参数化读写、租户作用域过滤、幂等键与审计同事务 | 集成测试（同键同参重放、异参 409、审计失败回滚） |
| PyJWT（HS256 本地测试签发） | 真实令牌校验、成员角色每次请求重读、停用/改岗即时失效 | 现有 `tests/unit/test_identity.py` + 新增集成用例 |
| Jinja2 + 原生 JavaScript | P2 真实页面渲染与交互（无前端框架/构建链）；Jinja2 由 T10-BE 引入 | 真实 uvicorn + PostgreSQL 页面走查，截图与命令归档 |
| Decimal 定价 | 真实 `decimal.Decimal` + `ROUND_HALF_UP` 逐行舍入 | 单元 + 集成测试（逐行、0.50 元舍入、20/21 边界、阈值） |
| 本地文件交付（本地目录） | 真实文件写入/读取/SHA-256 校验/授权下载（存储介质为本地目录替身） | 集成测试（字节摘要一致、跨租户 404、唯一登记） |
| 真实权限与事务测试 | 角色/租户/归属/受派任务作用域、审计、幂等、并发唯一约束 | `PILOT_TEST_POSTGRES=1` 全量；`test_other_tenant_cannot_read_opportunity` 扩展到新接口 |

## 4.2 替身（P2 使用合成/确定性替身，须在证据中明确标注）

| 替身项 | 替代对象 | P2 具体做法 | 边界/风险 |
| --- | --- | --- | --- |
| 固定产品目录 | 真实产品主数据/PLM | 仅 `fixtures/park.json` PL-01 的 4 个 SKU（READER/CTRL/PLATFORM/INSTALL） | 未知 SKU 必须拒绝；P2 不做目录管理后台 |
| 合成价表与规则 | 真实财务价目/税率/折扣政策 | 单价、13% 模拟税率、折扣 0–10%、>5% 加财务、>10% 阻断、36 万预算（`fixtures/park.json`） | OD-02 尚未签认；仅本地演练，不得宣称真实财务政策 |
| 合成账号与身份 | 真实身份供应商/SSO | fixture actors（`sales_1`/`tech_1`/`fin_1`/…）+ 测试期临时签发 JWT | 无登录/发令牌接口；真实 IdP 待接入 |
| 固定方案模板与引用白名单 | A3/A4 方案生成 + 文档检索/图谱证据 | 固定结构方案；引用仅来自 K1 固定文档白名单（`D1@2` 第 4 页第 2 段、`D2@1` 第 2 页第 3 段） | 不接模型、不接检索；引用缺失时停止而非编造 |
| 显式表单（A1/A2 的替身） | 模型口语抽取与澄清 | E01–E03 用显式表单录入字段与来源；缺失用 null | 不宣称 E02 的模型抽取已实现（P4 T22） |
| 本地待办 | 飞书卡片/回调 | 工作台待办列表、决定、驳回；仅本地 HTTP/Jinja2 | 无飞书、无回调、无 SSE、无超时/恢复（P3/P7） |
| 本地文件交付（HTML） | S3/MinIO 对象存储 + PDF 渲染 + OpenSandbox | HTML 渲染到本地目录（`PILOT_ARTIFACT_DIR`，默认 `tmp/artifacts`），代理下载 | 不做 PDF、不做沙箱、不做对象存储；P9 实接 |
| 固定知识版本 K1 | 知识发布与版本治理 | 报价快照固定记录 `release_id=K1` | K2/回退/E10 属 P6 |
| 时间与截止 | 真实 SLA/超时 | P2 不实现 48h 超时终止（P3）；deadline 仅按契约存储/展示 | 不宣称超时已验收 |

## 4.3 待接入（明确不在 P2 范围，后续阶段接入）

| 能力 | 计划阶段/任务 | 说明 |
| --- | --- | --- |
| 持久化工作流/Worker/队列/SSE 断线续传（LangGraph） | P3（T15–T20） | P2 同步请求内执行；P3 才引入 202 + 轮询/SSE、租约、发件箱、对账、超时/撤销/恢复 |
| LLM / LiteLLM Proxy / FakeModel / A1–A4 提示词 | P4（T21–T25） | P2 不接任何模型；模型只做建议，不改价、不审批 |
| 文档解析、切片、中文全文检索、pgvector 检索、引用校验与拒答 | P5（T26–T30） | P2 引用用固定白名单；不建文档索引表 |
| 产品本体、RDFLib/owlrl/pySHACL、GraphDB、关系推理、知识发布与回退（E10） | P6（T31–T36） | P2 不用传递推理；K1 依赖为固定数据 |
| 飞书应用、卡片、回调校验、双人联调 | P7（T37–T40） | P2 仅本地待办 |
| 长期记忆、隐私、删除传播 | P8（T41–T44） | P2 不存用户记忆 |
| 私有 S3/MinIO 适配器、文件清单与授权下载（对象存储）、PDF 渲染、OpenSandbox 受限执行、渲染去重与回收 | P9（T45–T48） | P2 为本地目录 + HTML 替身 |
| Nacos 配置中心、Langfuse 观测、评测与回归门槛、Compose profiles | P10（T49–T54） | P2 沿用现有环境变量/本地配置 |
| 全链路验收与交接、异地恢复、发布标签 | P11（T55–T60） | 尚未开始 |
| 真实身份供应商、真实客户数据、合同签署、自动对外发送、生产高可用 | V1 明确不做/后续 | `AGENTS.md` §4 红线 |

**一行声明**：P2 的 PostgreSQL 16、FastAPI、Alembic、Jinja2+原生 JS、真实权限/事务测试与本地文件读写为**实接**；固定产品目录、合成价表与财务规则（OD-02）、合成账号/令牌、固定 K1 引用白名单、模板方案、本地待办与本地 HTML 交付为**替身**；LLM、RAG、GraphDB、飞书、S3/MinIO、OpenSandbox、PDF、LangGraph 工作流与 Nacos/Langfuse 均为**待接入**。

---

# 附录 A · 已核对的依据（只读）

- 治理与协议：`AGENTS.md`、`WORK_EXECUTION_PROTOCOL.md`、`.ai/OWNERSHIP.md`、`.ai/roles/{backend,frontend,qa}.md`、`WORK_STATE.md`、`planning/AI_TEAM_OPERATING_MODEL.md`。
- 台账与模板：`planning/FIRST_WAVE.md`、`planning/ISSUE_CATALOG.csv`（T10–T14 行：Wave 03、P0、BACKLOG、2/2/1/2/1 人日、依赖 T09–T13）、`planning/issues/P2.md`、`planning/issues/T07.md`、`T08.md`、`T09.md`、`planning/UI_ROUTES.csv`（D03→T10、D04→T11、D05→T12、D06→T13、D07→T14）、`planning/OPEN_DECISIONS.md`（OD-01、OD-02）。
- 计划与验收：`docs/02-roadmap.md`（P2 T10–T14 行、§第一批应先写的测试）、`docs/03-verification.md`（C01–C04、C07 与补齐条件）、`docs/07-testing/01-样例矩阵.md`、`docs/07-testing/README.md`。
- 业务与技术：`docs/00-ssot/01-SSOT-DRAFT.md`、`docs/01-prd/01-PRD-DRAFT.md`、`docs/01-prd/02-业务模型.md`、`docs/02-architecture/01-TECH-BASELINE-DRAFT.md`、`docs/02-architecture/02-V0.1-decisions.md`、`docs/03-database/README.md`、`docs/04-api/README.md`、`docs/05-ui-design/README.md`、`docs/01-design.md`、`fixtures/park.json`。
- 代码现状：`src/pilot/{api,application,adapters}/`、`src/pilot/config.py`、`src/pilot/cli.py`、`migrations/versions/{0001_enable_vector,0002_tenant_foundation}.py`、`migrations/env.py`、`tests/{unit,integration}/`、`scripts/check_project.py`、`scripts/verify_postgres.py`、`pyproject.toml`、`.gitignore`、`.github/workflows/ci.yml`。
- 只读核对结论：`src/pilot/web/` 当前不存在（由 T10-FE 新建，定义见 `.ai/OWNERSHIP.md` 与 `docs/01-design.md`）；`src/pilot/domain/` 当前不存在（本草案不新建，纯计算放 `src/pilot/application/`）；`pyproject.toml` 无 Jinja2；`review_tasks` 为 P1 只读桩表；`fixtures/park.json` 的 `price_list` 无有效期字段；`tmp/` 已在 `.gitignore` 中。

# 附录 B · 只读校验记录

在工作区根目录执行：

```text
$ git status --short
 M docs/01-design.md
 M docs/02-roadmap.md
 M docs/figures/delivery.json
 M docs/figures/validation.json
 M planning/issues/P10.md
 M planning/issues/P11.md
 M planning/issues/P2.md
 M planning/issues/P3.md
 M planning/issues/P4.md
 M planning/issues/P5.md
 M planning/issues/P6.md
 M planning/issues/P7.md
 M planning/issues/P8.md
 M planning/issues/P9.md
 M scripts/Manage-CanvasSync.ps1
 M "scripts/\345\220\257\345\212\250\345\225\206\346\234\272\346\231\272\350\210\252\346\234\215\345\212\241.bat"
 M "scripts/\345\220\257\345\212\250\347\240\224\345\217\221\345\205\250\346\231\257\346\216\247\345\210\266\345\217\260.bat"
```

**说明（如实记录）**：上述 17 个路径均为**本任务开始前就已存在**的工作区改动，内容为 CRLF/LF 行尾差异（`git diff --ignore-cr-at-eol --stat` 无任何统计行，仅输出行尾警告；`git status --short` 行数在本任务开始前后均为 17、排序后 SHA-256 一致，均为 `fb29e1ed8f77cff97650c6be05c59aa4bc9e8045ad0e045a12b0f9c5e880fdfb`）。因此 `git status --short` **并非空输出**，但它不是本任务造成的；本任务未对仓库内任何文件执行写入、格式化、checkout 或提交操作，唯一产物为仓库外文件：

`C:\Users\Lenovo\AppData\Roaming\orca\chat-scratch\e7fd48bf8485648582adede7821d4427\p2-prep\out-p2-task-breakdown.md`

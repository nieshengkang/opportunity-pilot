# PR #3 / T11 两切片异源独立盲审与本机实测复核报告（只读）

- **审查对象**：PR #3（`https://github.com/nieshengkang/opportunity-pilot/pull/3`，`feat/p2-t11 -> feat/w1-p0-p1`）
- **审查提交**：
  - HEAD：`80bdc5d7a8918a9197cd5ac513528b2a3f4738f1`（`test(T11-QA): add domain unit and PostgreSQL E04-E06 acceptance suites`，6 文件）
  - Base BE：`9ccba506f34ee23230ae9fd6b109af1c491d4ae3`（`feat(T11-BE): add pure domain pricing, K1 catalog/proposals and E04-E06 quote APIs`，14 文件）
  - 对比基线：`origin/feat/w1-p0-p1`
- **审查角色**：独立异源只读盲审 Worker（`t11-blind-review`，未修改仓库内任何文件，未 commit/push/approve/merge）
- **对照基准**：`AGENTS.md`、`WORK_EXECUTION_PROTOCOL.md`、`.ai/OWNERSHIP.md`、`.ai/roles/qa.md`、`.ai/templates/reviewer-prompt.md`、`planning/issues/T11.md`、`docs/01-prd/10-P2范围与规则人工裁决补充-v1.0.md`（R1–R7）、`docs/03-database/02-P2-schema.md`、`docs/04-api/02-P2-sales-loop.md`、`fixtures/park.json`

---

## 一、分级结论汇总

| 级别 | 数量 | 摘要 |
|---|---:|---|
| **Blocking** | **0** | 无阻断级代码、算术、哈希、权限、并发、迁移或所有权违规 |
| **High** | **1** | `H1`（仅 `QA-T11` 测试与证据缺陷，`T11-BE` 零缺陷）：`test_p2_quoting.py` 未对 E06 `POST /v1/opportunities/{id}/quotes` 直接测试 401/403/404 权限、缺 `Idempotency-Key`（422）与同键异参（409 `idempotency_conflict`），而 `VERIFICATION.md` §2 AC10 误称「E04/E05/E06 仅 sales owner… 由三组集成用例逐端点覆盖」 |
| **Medium** | **5** | `M1` `VERIFICATION.md` 4 处相对链接少一层 `../`；`M2` `GET /v1/opportunities/{id}` 新增 `latest_quote_summary` 需在 PR 描述披露/后续同步至 §2.2.2；`M3` `format_money`/`format_rate` 先判零再舍入（负极小值会输出 `-0.00`，T11 无负值但 T12 比较差额复用前应调整）；`M4` 领域层 `controllers_by_site([])` 未拒绝空数组（API 层已拦截）及 `GET /v1/quotes/{id}` 留给 T13 的 `review_progress`/懒过期衔接备注；`M5` E04/E05 审计故障回滚未单独注入（仅 E06 注入）及 `test_p2_quoting.py` L556/L560 重复断言 |
| **Passed** | **全核验项通过** | 20 文件 100% 落在白名单且 BE/QA 两提交严格隔离、领域层纯 Python 零框架导入、定价/容量/3 个 `content_hash` SHA-256 向量独立复算全中、E04–E06 与 `GET /v1/quotes/{id}` 契约/并发/价表有效期/审计回滚实现严谨、本机 10 条必测命令全绿、远端 CI 全绿、PostgreSQL 开发库零残留 |

**合并建议**：**`修改后复审`**（依据：`T11-BE` 后端实现零 Blocking/High 缺陷且 10 条本机实测与远端 CI 全绿，但 `QA-T11` 遗漏了 E06 写接口的直接权限/缺幂等键/同键异参集成断言且 `VERIFICATION.md` AC10 表述与实际断言不完全一致；建议仅由 `QA-T11` 补齐 E06 上述断言并修正 `VERIFICATION.md` 文案与 4 处断链后快速复核再提请人工 CTO 合并；若人工 CTO 明确豁免 `H1` 并记入后续补测，则 `T11-BE` 无需改动即可合并）。

---

## 二、逐级发现详情

### Blocking（0 项）

无。

---

### High（1 项）

#### H1（QA 切片测试与证据不符）：E06 `POST /v1/opportunities/{opportunity_id}/quotes` 缺少直接权限 / 缺幂等键 / 同键异参集成测试，且 `VERIFICATION.md` 存在过度宣称

- **位置**：
  - `tests/integration/test_p2_quoting.py`（全文 `post_quote` 调用点）
  - `planning/progress/2027-01-01/p2/T11/VERIFICATION.md` §2 AC10（第 37 行）
- **核验事实**：
  1. `tests/integration/test_p2_quoting.py` 中，`post_match`（E04）与 `post_proposal`（E05）均完整覆盖了 `401 unauthorized`、`403 forbidden`（`technician`/`accountant`/`manager`/`disabled`）、`404 not_found`（`colleague`/`outsider`）、缺 `Idempotency-Key`（`422 ["idempotency-key"]`）以及同键异参（`409 idempotency_conflict`）；`GET /v1/quotes/{quote_id}` 也完整覆盖了 401/403/404。
  2. 但对 **E06 `POST /v1/opportunities/{opportunity_id}/quotes`**（`post_quote`），全文件**从未**使用非 `owner` 角色（`technician`/`accountant`/`manager`/`disabled`/`colleague`/`outsider`）或未认证请求调用，也**从未**测试 `with_key=False`（缺 `Idempotency-Key` 返回 422）或同键不同折扣/不同参数返回 `409 idempotency_conflict`（现有 `test_e06_quote_exists_second_key_and_concurrent_first_creation` 用的是不同 key 测试 `quote_exists`，并未用同一个 `first_key` 改折扣测试 `idempotency_conflict`）。
  3. 与此同时，`VERIFICATION.md` 第 37 行声称：「`E04/E05/E06 仅 sales owner（非销售 403，同租户非 owner 与跨租户 404，未认证 401，停用成员 403）由三组集成用例逐端点覆盖`」，实际上覆盖权限的三组用例是 E04、E05 和 `GET /v1/quotes/{id}`，并非 E06 写接口。
- **实现层影响评估**：代码审查确认 `src/pilot/api/quotes.py` 与 `src/pilot/application/quoting.py` 已正确使用 `Principal`、`Key`、`transaction()`（实时校验 `member()`）、`require_sales_owner(conn, actor, opportunity_id, lock=True)` 以及 `idempotency.reserve(...)`，**后端实现本身无缺陷**；风险在于资金/报价创建的写入口缺乏端到端权限与幂等冲突回归护栏，且验收报告表述不符合 `.ai/roles/qa.md` Anti-Fake 原则与 `T11.md` AC10 的逐端点要求。
- **修复建议（仅 `QA-T11` 切片）**：在 `tests/integration/test_p2_quoting.py` 中为 `POST /v1/opportunities/{id}/quotes` 补齐 401/403/404 权限断言、缺 `Idempotency-Key` 422 断言与同键异参 `409 idempotency_conflict` 断言，并同步核实 `VERIFICATION.md` 用例数与描述。

---

### Medium（5 项）

#### M1：`VERIFICATION.md` 顶部 4 处相对 Markdown 链接路径层级错误（断链）

- **位置**：`planning/progress/2027-01-01/p2/T11/VERIFICATION.md` 第 3 行
- **说明**：该文件位于仓库根下第 5 层目录（`planning/progress/2027-01-01/p2/T11/`），但前 4 个链接仅使用了 4 级 `../../../../`（`../../../../planning/issues/T11.md`、`../../../../docs/...`），实际指向 `planning/planning/...` 与 `planning/docs/...`；同行的后 5 个测试文件链接正确使用了 5 级 `../../../../../tests/...`。建议统一修正为 5 级 `../../../../../`（或 `../../../issues/T11.md`）。

#### M2：`GET /v1/opportunities/{opportunity_id}` 新增 `latest_quote_summary` 需在 PR 描述披露并在后续同步契约文档

- **位置**：`src/pilot/api/opportunities.py`（L40–55）、`src/pilot/application/opportunities.py`（L197）
- **说明**：`OpportunityDetail` 向后兼容追加了 `latest_quote_summary: LatestQuoteSummary | None`，其结构与 `docs/04-api/02-P2-sales-loop.md` §8.6.3 的 W04 `quote_summary` 完全一致，且严格做了 `if is_owner else None` 隔离（`test_p2_quoting.py` 已验证受派技术查看商机详情时返回 `null`，零价格泄露），未破坏任何 P1/T10 测试。但 §2.2.2 的 JSON API 字段列表尚未显式列出 `latest_quote_summary`；按 `AGENTS.md` §5，应在 PR 描述显式披露该向后兼容增补字段，并在后续文档同步窗口补录 §2.2.2。

#### M3：`pricing.format_money` / `pricing.format_rate` 先判零再舍入，负极小值会输出 `"-0.00"` / `"-0.000000"`

- **位置**：`src/pilot/domain/pricing.py`（L19–30）
- **说明**：当前实现为 `if amount == 0: return "0.00"; return format(money(amount), ".2f")`。对 `Decimal("-0.001")` 会因舍入前 `amount != 0` 而输出 `"-0.00"`；`format_rate(Decimal("-0.0000001"))` 同理输出 `"-0.000000"`。T11 全部金额/比率均非负，不会触发；但 T12 `Comparison` 的 `delta` 复用该函数时可能涉及有符号差额，建议先 `quantized = money(amount)` 再判断 `if quantized == 0: return "0.00"`。

#### M4：领域层 `controllers_by_site([])` 允许空数组 & `GET /v1/quotes/{id}` 的 T13 衔接点记录

- **位置**：`src/pilot/domain/pricing.py`（L41–45）、`src/pilot/application/quoting.py`（L191, L461–525）
- **说明**：
  1. `controllers_by_site([])` 返回 `[]` 而未抛 `ValueError`（API 层 `requirements.py` 与 `catalog.py::confirmed_site_readers` 已拦截空数组，不构成线上漏洞，但领域层主动拒绝空序列更紧致）。
  2. `GET /v1/quotes/{quote_id}` 当前固定返回 `review_progress: None` 且尚未执行 `valid_until` 同步懒过期——这完全符合 `T11.md` 范围边界（送审轮次与懒过期归属 T13），记录以便 T13 顺利接续。
  3. 另注：`create_proposal` 在商机已存在 `rev=1` 方案且需求升版至 `rev=2` 后再次建方案时，受冻结 Schema `ck_proposals_rev (rev = 1)` 与 `uq_proposals_rev` 约束，`on_conflict_do_nothing()` 命中冲突后返回 `412 version_mismatch`（安全 fail-closed，无 500 崩溃）。

#### M5：E04/E05 审计故障回滚未单独注入 & `test_p2_quoting.py` 一处冗余断言

- **位置**：`tests/integration/test_p2_quoting.py`（L556 & L560；E04/E05 用例）
- **说明**：审计写入失败（`SQLAlchemyError` → `503` + 全事务回滚）仅在 E06（`test_e06_audit_failure_rolls_back_quotes_lines_and_idempotency`）做了故障注入，E04/E05 共用同一 `transaction()` + `audit.record_audit` 事务模式但无独立故障注入用例；此外第 556 行与第 560 行重复写了同一句 `assert records[0]["actor_id"] == case.owner`。

---

### Passed（核验通过的关键点）

1. **所有权、白名单与两切片零越界**：
   - `git diff --name-status origin/feat/w1-p0-p1...HEAD` 精确为 **20 个文件**：
     - Commit `9ccba506f34ee23230ae9fd6b109af1c491d4ae3`（`T11-BE`）：14 个文件，全部落在 `src/pilot/api/`（4）、`src/pilot/application/`（4）、`src/pilot/domain/`（6：`__init__.py`、`approval.py`、`content_hash.py`、`pricing.py`、`reference_data.py`、`states.py`）。
     - Commit `80bdc5d7a8918a9197cd5ac513528b2a3f4738f1`（`QA-T11`）：6 个文件，全部落在 `tests/unit/`（4）、`tests/integration/`（1）、`planning/progress/2027-01-01/p2/T11/VERIFICATION.md`（1）。
   - 两提交严格零交叉；零触碰 `src/pilot/web/**`（CB-6/R7）、`migrations/**`、`pyproject.toml`、`uv.lock`、`src/pilot/config.py`、既有 P1/T10 测试、`docs/**`、`AGENTS.md`、`.ai/**`、`.github/**`、`WORK_STATE.md`、`planning/ISSUE_CATALOG.csv`、`planning/issues/**`、`fixtures/**`、`scripts/**`。
2. **领域层纯度（AC11）**：
   - 人工逐文件审查 + AST 单测证实 `src/pilot/domain/*.py` 仅导入 Python 标准库（`collections.abc`、`dataclasses`、`decimal`、`enum`、`hashlib`、`json`、`typing`）及包内模块，零导入 FastAPI/Pydantic/SQLAlchemy/psycopg/模型 SDK；阈值（`0.05`/`0.10`）与角色策略仅存于 `approval.py`，路由与服务层无复制规则。
3. **容量、Decimal 逐行定价与 `content_hash` 3 向量（AC1, AC4, AC5, AC6, AC7, AC9）**：
   - 逐园区向上取整 `(value + divisor - 1) // divisor` 且严格拒 `bool`/`float`/`<=0`；`[80,80,80]→[4,4,4]=12`、`[79,80,81]→[4,4,5]=13`、`[20]→[1]`、`[21]→[2]`。
   - 逐行 `ROUND_HALF_UP` `0.01` 舍入：两行 `0.50` 元 13% 税额 = `0.07 + 0.07 = 0.14`（不等于整单汇总计税的 `0.13`）；C01（8%，`353464.00`）、C02（5%，`364990.00` / `over_budget_by=4990.00` / `can_submit=false` / `required_roles=["technical"]`）、C06（10%，`345780.00` / `can_submit=true` / 双审）逐行与 `fixtures/park.json` 一致；`0.1001` 返回 `422 discount_out_of_range` 且 0 落库、不占位。
   - 独立 Python 脚本复算 3 个 SHA-256 向量全部精确命中：
     - 向量 1（8%）：`421cf87c889c5dd2d2159612d843ee430fb12ee16d76779cbe2eb532a80ea441`（`v1_ok=True`）
     - 向量 2（10%）：`de89fa899faa4ec2cd61c34ce19091d3ca74143efc84e464e1e5f6aed37fb186`（`v2_ok=True`）
     - 向量 3（5%）：`376f8a3e750c480beb54d3de268b0cc89b23543455e21322422787f77f90a163`（`v3_ok=True`）
   - `test_p2_content_hash.py` 严格硬编码全部 3 个向量与向量 1 完整规范 JSON，且验证修改 20 个契约字段任一字段都会改变哈希。
   - `reference_data.py` 与 `fixtures/park.json` 逐字段一致，`k1_citations()` 仅含 `D1@2`（p4¶2）与 `D2@1`（p2¶3）、按 `(release_id, document_id)` 升序、永不含 `D1@1`；`get_quote` 读取 `proposals.citations` 数据库快照，常量篡改后历史快照零漂移。
4. **E04–E06 & `GET /v1/quotes/{id}` 并发、价表窗口、审计白名单与回滚（AC2, AC3, AC8, AC10）**：
   - `create_quote` 按 §5.3 锁序对 `opportunities` 执行 `SELECT ... FOR UPDATE`，并发首次创建实测稳定 `[201, 409]`（`quote_exists`）、DB 仅 1 条 `quotes` + 4 条 `quote_lines` + 1 条审计 + 1 条幂等。
   - E04/E05 自然键已存在时返回 `200` 同一对象且不新增业务行/不新增审计，并使用 `ON CONFLICT DO NOTHING` 防并发重复。
   - 价表有效期使用 PostgreSQL `SELECT now(), now() + make_interval(days => :days)` 判定半开区间 `[effective_from, effective_to)`，过期与未生效均返回 `409 price_expired` 且 0 落库；恢复后同 key 重试 `201` 且 `valid_until - created_at == 30 days`。
   - 请求体均设 `ConfigDict(extra="forbid")`，拒绝客户端传入 `unit_price`/`tax_rate`/`lines`/`content_hash`（422）。
   - 审计 `match.created`（3 键）、`proposal.created`（5 键含 `rev: 1`）、`quote.created`（7 键）严格匹配 §7.2 白名单；注入 `SQLAlchemyError` 后返回 `503 service_unavailable`（`retryable=true`）且 `quotes`/`quote_lines`/审计/幂等全回滚。
   - `GET /v1/quotes/{id}` 对受派 `technical`/`finance` 返回 `403 forbidden`（不泄露金额/哈希），对未受派/非 owner/跨租户返回 `404 not_found`，停用成员返回 `403`，未认证返回 `401` + `WWW-Authenticate: Bearer`。
   - `GET /v1/opportunities/{id}` 对非 owner 返回 `latest_quote_summary: None`。
5. **测试真实性与库清理**：
   - 全部 51 条单测 + 14 条集成测试均为真实断言（集成测试走真实 `create_app` ASGI 栈 + 真实 PostgreSQL 16 + 真实查库断言，无核心逻辑 Mock）；包含精确命名用例 `test_site_capacity_uses_independent_ceiling` 与 `test_quote_8_percent_matches_every_line`；实测后 PostgreSQL 开发库洁净（`tenants=2, users=6, opportunities=1, quotes=0, product_matches=0, proposals=0, audit_events=0, idempotency_records=0, temp_dbs=[]`）。

---

## 三、AC1–AC12 逐条核验结论

| AC | 实现层 (`T11-BE`) | 测试/证据层 (`QA-T11`) | 综合结论 | 关键核验依据 |
|---|---|---|---|---|
| **AC1** 容量与 20/21 边界 | 通过 | 通过 | **通过** | `[80,80,80]→12`、`[79,80,81]→[4,4,5]=13`、`[20]→1`、`[21]→2`；缺 `site_readers` 409；`test_site_capacity_uses_independent_ceiling` 通过 |
| **AC2** E04 产品匹配（R1） | 通过 | 通过 | **通过** | 权限 401/403/404、仅 4 SKU、K1 依赖路径、`PLATFORM`/`INSTALL` 条件入项、409/412 版本门禁、201 重放与 200 自然键复用全通过 |
| **AC3** E05 模板方案与 K1 引用白名单 | 通过 | 通过 | **通过** | 权限 401/403/404、固定行结构与条件省略、`D1@2`/`D2@1` 升序且永无 `D1@1`、201/200 复用与 `proposal.created`（含 `rev: 1`）全通过 |
| **AC4** E06 逐行金额 C01 | 通过 | 通过 | **通过** | 4 行金额及 `340000.00`/`312800.00`/`40664.00`/`353464.00` 与 `fixtures/park.json` 逐字一致；`test_quote_8_percent_matches_every_line` 与真实 API/DB 核对通过 |
| **AC5** Decimal 逐行舍入 | 通过 | 通过 | **通过** | 两行 `0.50` @13% 税额 `0.07+0.07=0.14 != 0.13`、`ROUND_HALF_UP`、`numeric(18,2)`/`numeric(9,6)` 与 2/6 位字符串格式验证通过（附 `M3` 负极小值优化项） |
| **AC6** 折扣与预算 C02（R2） | 通过 | 通过 | **通过** | 5% `364990.00`/`over_budget_by=4990.00`/`can_submit=false`/仅 `technical`；10% `345780.00`/双审；`0.1001` 422 `discount_out_of_range` 0 落库；400k 预算 5%/5.01%/0% 边界通过 |
| **AC7** `content_hash` 规范与 3 向量 | 通过 | 通过 | **通过** | 20 键规范 JSON 与 3 个硬编码 SHA-256 向量独立复算全中；客户端传入 `content_hash` 422；DB/API/审计三处一致 |
| **AC8** 价表有效期与快照（R3） | 通过 | 通过 | **通过** | DB UTC `now()` 判定 `[effective_from, effective_to)`、过期/未生效 409 `price_expired`、30 天 `valid_until > created_at`、并发 `201/409 quote_exists`、拒绝客户端价/行字段 |
| **AC9** K1 固定引用常量 | 通过 | 通过 | **通过** | `reference_data.py` 与 `fixtures/park.json` 逐字段对齐；报价后篡改常量，历史快照读取零漂移；`fixtures/park.json` 未修改 |
| **AC10** 权限/租户/审计/幂等 | **通过** | **部分缺口（H1）** | **有条件通过 / 待补 E06 断言** | 实现层 E04/E05/E06/`GET quote` 全部到位；但 `test_p2_quoting.py` 未对 E06 写接口直接测 401/403/404、缺 `Idempotency-Key` 422 与 `409 idempotency_conflict`，且 `VERIFICATION.md` 误称三端点逐一覆盖（见 `H1`） |
| **AC11** 领域层纯 Python | 通过 | 通过 | **通过** | 6 个领域模块零框架导入、阈值/角色仅在 `approval.py`、服务层完全复用领域纯函数 |
| **AC12** 迁移与回归 | 通过 | 通过 | **通过** | 零迁移/零 Web/零锁文件/零既有测试改动；`alembic check` 无差异；P1+T10 全部既有测试回归通过（207 passed） |

---

## 四、本机 10 条必测命令独立复跑结果 + 远端 CI 核验

在盲审独立 worktree（`C:\Users\Lenovo\orca\workspaces\opportunity-pilot\t11-blind-review`）进程内加载 `F:\study\opportunity-pilot\.env`（未复制文件、未打印凭据）后，全部 10 条必测命令独立复跑结果如下（**10/10 退出码为 0**）：

| # | 命令 | 退出码 | 精确结果摘要 |
|---:|---|---:|---|
| 1 | `python -I -B -X utf8 scripts/check_project.py` | 0 | `校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项` |
| 2 | `uv lock --check` | 0 | `Resolved 42 packages in 1ms` |
| 3 | `uv sync --frozen --group dev` | 0 | `Installed 41 packages in 1.44s`（新建隔离 `.venv`） |
| 4 | `uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | 0 | `All checks passed!` |
| 5 | `uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | 0 | `61 files already formatted` |
| 6 | `uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | 0 | `Success: no issues found in 61 source files` |
| 7 | `uv run --frozen pytest -q -m "not postgres"` | 0 | `148 passed, 59 deselected in 6.83s`（含 T11 新增 51 条单测） |
| 8 | `$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q` | 0 | `207 passed in 50.81s`（含 T11 新增 51 单测 + 14 集成测试，共 65 条） |
| 9 | `uv run --frozen alembic check` | 0 | `No new upgrade operations detected.` |
| 10 | `uv run --frozen python -X utf8 scripts/verify_postgres.py` | 0 | `No new upgrade operations detected.`；seed `16 / 0`；`59 passed, 148 deselected in 41.53s`；`隔离验证完成，临时数据库已清理。` |

**远端 GitHub Actions CI 核验**（`gh pr view 3 --repo nieshengkang/opportunity-pilot --json state,mergeStateStatus,headRefOid,statusCheckRollup`）：
- PR 状态：`OPEN`，`mergeStateStatus`: `CLEAN`，`headRefOid`: `80bdc5d7a8918a9197cd5ac513528b2a3f4738f1`（与本地复跑 HEAD 完全一致）
- `CI / governance-check`：`COMPLETED` / `SUCCESS`
- `CI / backend`：`COMPLETED` / `SUCCESS`

**复跑后数据库洁净度复核**：`tenants=2, users=6, opportunities=1, quotes=0, product_matches=0, proposals=0, audit_events=0, idempotency_records=0`，`pg_database` 中 `pilot_%` 临时库数量 `0`。

---

## 五、实接 / 替身 / 待接入声明

- **实接**：本机真实 PostgreSQL 16（`0003_p2_sales_loop`）全量建表/约束/读写/行锁并发/数据库 UTC `now()` 价表与 30 天有效期判定/6 列幂等与白名单审计事务回滚、FastAPI 真实 ASGI 路由与 JWT 实时成员鉴权、纯 Python 领域层 Decimal 定价与 `content_hash` 3 向量、以及 GitHub Actions 远端 CI 实测；**替身**：`K1` 固定白名单引用（`D1@2`/`D2@1`）、依赖路径、容量 20、`PL-01` 合成目录/价表与演示有效期（OD-02 OPEN）及测试临时 JWT，集成测试以进程内 `TestClient` 驱动；**待接入**：T12 报价修订与逐行比较、T13 审批轮次/待办/决定/同步懒过期与 `review_progress`、T14 交付包与下载、P3 异步/SSE、P5/P6 真实知识发布检索与图谱、D04/D05 页面及真实身份认证与财务政策签认。

# T11 验收记录 · 2027-01-01（Wave 03 / P2 QA-T11）

[任务卡](../../../../../planning/issues/T11.md) · [人工裁决补充 R1/R2/R3/R7](../../../../../docs/01-prd/10-P2范围与规则人工裁决补充-v1.0.md) · [P2 API 契约](../../../../../docs/04-api/02-P2-sales-loop.md) · [P2 数据库契约](../../../../../docs/03-database/02-P2-schema.md) · [定价单测](../../../../../tests/unit/test_p2_pricing.py) · [摘要单测](../../../../../tests/unit/test_p2_content_hash.py) · [引用数据单测](../../../../../tests/unit/test_p2_reference_data.py) · [状态枚举单测](../../../../../tests/unit/test_p2_states.py) · [E04–E06 集成测试](../../../../../tests/integration/test_p2_quoting.py)

**范围**　`T11` 按 CB-6/R7 只含后端服务与接口（无前端页面切片）。本记录为 `QA-T11` 切片证据：交付分支 `feat/p2-t11` 以 `origin/feat/p2-t11-be`（`9ccba506f34ee23230ae9fd6b109af1c491d4ae3`，父基线 `origin/feat/w1-p0-p1` @ `939b5208`）为起点，仅新增 `tests/unit/test_p2_pricing.py`、`tests/unit/test_p2_content_hash.py`、`tests/unit/test_p2_reference_data.py`、`tests/unit/test_p2_states.py`、`tests/integration/test_p2_quoting.py` 与本文件；未修改任何实现代码、既有测试、迁移、锁文件或受保护文档。

## 1. 执行环境与真实依赖

| 项 | 值 |
|---|---|
| 工作区 | `C:\Users\Lenovo\orca\workspaces\opportunity-pilot\qa-t11`（Windows 11，PowerShell） |
| Python | CPython 3.12.14（`uv` 管理的项目 `.venv`） |
| 数据库 | 本机 PostgreSQL 16（`127.0.0.1:55432`，用户 `pilot`），`alembic current = 0003_p2_sales_loop (head)` |
| 测试服务 | FastAPI `TestClient` 加载真实 `create_app(Settings(...))`（完整 ASGI 路由、中间件、异常处理器与 JWT 鉴权），**非 Mock 路由** |
| 环境加载 | 每一条必测命令执行前在进程内加载 `F:\study\opportunity-pilot\.env` 的 `PILOT_*` 变量（未复制入仓、未打印凭据）；命令 8 设置 `PILOT_TEST_POSTGRES=1` |
| 隔离方式 | 每个集成测试生成随机唯一租户（含跨租户对照租户）、随机用户与独立 `PL-01` 价表/4 SKU 目录行；测试结束按外键逆序清理全部租户数据；实测结束后业务库仅保留种子租户 `t_demo`/`t_other`（2 租户、1 商机、6 用户、0 报价），`pg_database` 无 `pilot_%` 临时库残留 |

**测试文件与用例数（实测收集）**：

| 文件 | 标记 | 用例数 |
|---|---|---:|
| `tests/unit/test_p2_pricing.py` | 纯 Python | 32 |
| `tests/unit/test_p2_content_hash.py` | 纯 Python | 8 |
| `tests/unit/test_p2_reference_data.py` | 纯 Python | 6 |
| `tests/unit/test_p2_states.py` | 纯 Python | 5 |
| `tests/integration/test_p2_quoting.py` | `@pytest.mark.postgres` | 16 |
| **合计新增** | | **67（51 单测 + 16 集成）** |

命名用例存在并实测通过：`test_site_capacity_uses_independent_ceiling`（`tests/unit/test_p2_pricing.py`）、`test_quote_8_percent_matches_every_line`（`tests/unit/test_p2_pricing.py`）。

## 2. 验收条件 AC1–AC12 逐项核对

| AC | 核对结果 | 实测依据（测试用例与真实断言） |
|---|---|---|
| **AC1 容量与 20/21 边界** | 通过 | `test_site_capacity_uses_independent_ceiling`：`[80,80,80]→[4,4,4]` 共 12；`[79,80,81]→[4,4,5]` 共 13，并显式断言合并计算 `ceil(240/20)=12` 与逐园区 13 不等；`[20]→[1]`、`[21]→[2]`、`[1]→[1]`、`[19,20,21]→[1,1,2]`；`capacity_result` 精确结构。`test_capacity_rejects_illegal_site_readers` / `test_capacity_rejects_illegal_divisor_and_values`：`0`、负数、浮点、布尔、字符串、`None`、非法除数均抛 `ValueError`。集成 `test_e04_matches_confirmation_version_permissions_and_idempotency`：C03 有序但 `site_readers=None` 的 DRAFT 需求调用 E04 → `409 requirement_not_confirmed`，不落匹配/审计；`test_e04_capacity_distribution_conditional_items_and_catalog_fail_closed`：`[79,80,81]` 返回 `4,4,5` 共 13、`[80,80,80]` 返回 `4,4,4` 共 12。既有 T10 用例 `test_p2_requirements.py` 的 `site_total_mismatch` 422 回归通过。 |
| **AC2 E04 产品匹配（R1）** | 通过 | 集成 `test_e04_matches_confirmation_version_permissions_and_idempotency`：`technical`/`finance`/`product_manager`/停用成员 → `403 forbidden`（R1：非销售不得发起 E04）；同租户非 owner 销售与跨租户 → `404 not_found`；未认证 → `401`；缺 `Idempotency-Key` → `422 ["idempotency-key"]`；额外字段 `unit_price` → `422 ["request"]`；无需求或最新需求为 DRAFT → `409 requirement_not_confirmed`；`requirement_rev` 落后最新已确认版本 → `412 version_mismatch`；首次 `201` 核对 capacity/dependency_path/unknowns/items；`match.created` 审计 `details` 精确 3 键；同键同参重放 `201` 同对象且不增行/不增审计；同键异参 `409 idempotency_conflict`；不同键同 `requirement_rev` 返回 `200` 同一对象且不增第二行/不增审计。`test_e04_capacity_distribution_conditional_items_and_catalog_fail_closed`：`PLATFORM`/`INSTALL` 仅在 `needs_platform`/`needs_install` 为 true 时出现；未知额外 SKU 不进入 `items`；所需目录 SKU 停用时 `503 service_unavailable`（fail-closed，不臆造）。`test_e04_and_e05_audit_failure_rolls_back_rows_and_idempotency`：E04 审计注入 `SQLAlchemyError` → `503` 且 `product_matches`/`match.created` 审计/`idempotency_records` 全回滚 0 行，同键重试 `201` 成功。 |
| **AC3 E05 模板方案与 K1 引用白名单** | 通过 | 集成 `test_e05_proposal_k1_whitelist_lines_audit_and_idempotency`：仅 `sales owner`（`technical`/`finance`/`product_manager`/停用 `403`，同租户非 owner 销售、跨租户 `404`，未认证 `401`）；首次 `201` 精确核对 4 行 `line_no/sku/name/qty/unit/basis/source_refs`；`citations` 仅 `D1@2`（p4¶2）与 `D2@1`（p2¶3）且按 `(release_id, document_id)` 升序，正文/页码/段落与 `fixtures/park.json` 一致，响应全文不含 `D1@1`；`proposal.created` 审计含 `rev: 1` 与精确 5 键；同键重放 `201`、不同键复用 `200` 且不增行/审计；跨商机 `match_id` 与不存在 `match_id` → `404`；过期 `requirement_rev` → `412`。`test_e05_conditional_lines_and_version_gates`：`needs_platform=False` 或 `needs_install=False` 时对应行省略且 `line_no` 从 1 连续递增；最新需求推进后旧 `requirement_rev`/旧匹配 → `412`。`test_e04_and_e05_audit_failure_rolls_back_rows_and_idempotency`：E05 审计注入 `SQLAlchemyError` → `503` 且 `proposals`/`proposal.created` 审计/`idempotency_records` 全回滚 0 行，同键重试 `201` 成功。 |
| **AC4 E06 逐行金额 C01** | 通过 | 单测 `test_quote_8_percent_matches_every_line`：逐行对比 `fixtures/park.json` C01 四行 `READER`（192000.00 / 176640.00 / 22963.20 / 199603.20）、`CTRL`（55200.00 / 50784.00 / 6601.92 / 57385.92）、`PLATFORM`（68000.00 / 62560.00 / 8132.80 / 70692.80）、`INSTALL`（24800.00 / 22816.00 / 2966.08 / 25782.08）及汇总 `340000.00 / 312800.00 / 40664.00 / 353464.00`、`over_budget_by=0.00`、`can_submit=true`、`blockers=()`、`required_roles=["technical","finance"]`。集成 `test_e06_c01_eight_percent_quote_persists_all_fields_hash_and_summary`：API 响应与数据库 `quotes`/`quote_lines` 逐字段核对同一组金额；`ETag: "1"`；`content_hash` 命中向量 1；`valid_until > created_at` 且差值 30 天；审计精确 7 键白名单；商机详情返回 `latest_quote_id/latest_quote_rev=1/quote_status="DRAFT"/latest_quote_summary`。 |
| **AC5 Decimal 逐行舍入** | 通过 | 单测 `test_decimal_per_line_rounding_sums_to_014_not_013`：两行未税各 `0.50`、折扣 0、税率 13% → 每行税额 `0.07`、合计 `0.14`，并显式断言整单先求和算法 `1.00×13%=0.13` 与 `0.14` 不等；`test_money_rounds_half_up_and_formats_without_negative_zero`：`ROUND_HALF_UP` 半分边界（`0.005→0.01`、`0.125→0.13`、`2.665→2.67`、`0.065→0.07`）、固定 2/6 位字符串、无科学计数法、无负零；`test_discount_out_of_range_is_rejected`、`test_tax_rate_out_of_range_is_rejected`、`test_price_line_rejects_illegal_quantity`、`test_price_line_rejects_negative_unit_price_and_bad_budget` 覆盖 `0<=discount<=0.10`、`0<=tax<=1`、正整数数量、非负单价/预算。集成在 C01/C02/C06 中核对 DB `numeric(18,2)`/`numeric(9,6)` 的 `Decimal` 精确值及 API 字符串格式。 |
| **AC6 折扣与预算 C02（R2）** | 通过 | 单测 `test_discount_and_approval_thresholds`：`0%`、`5%`（预算 400000 仅 `technical`；预算 360000 `gross=364990.00`、`over_budget_by=4990.00`、`can_submit=False`、blocker `over_budget` 精确文案）、`5.01%`（`0.0501`/`0.050001` 双审）、`8%`、`10%`（`345780.00`、双审）、`10.01%` 越界拒绝；预算边界 `364990.00` 可提交、超 0.01 阻断。集成 `test_e06_c02_five_percent_over_budget_draft_and_blockers`：C02 5% 返回 `201` `DRAFT`、`gross_total=364990.00`、`over_budget_by=4990.00`、`can_submit=false`、blockers 精确含 `over_budget`、`required_roles=["technical"]`、向量 3、DB `review_rounds`/`review_tasks` 0 行；`test_e06_c06_ten_percent_and_budget_400k_boundaries`：10% 向量 2/`345780.00`/双审，预算 400000 时 5% 仅技术、5.01% 双审、0% 合法；`test_e06_r2_discount_out_of_range_is_rejected_and_key_is_reusable`：`"0.1001"` → `422 discount_out_of_range` `field_errors=["discount_requested"]`、DB `quotes` 0 行、无幂等残留，同键改 `"0.10"` 重试 `201` 命中向量 2。 |
| **AC7 `content_hash` 规范与 3 个向量** | 通过 | 单测 `test_vector_1_eight_percent_matches_exact_canonical_json` 逐字符比对 8% 规范 JSON 字符串并核对向量 1 `421cf87c889c5dd2d2159612d843ee430fb12ee16d76779cbe2eb532a80ea441`；`test_vector_2_ten_percent_hash` 核对向量 2 `de89fa899faa4ec2cd61c34ce19091d3ca74143efc84e464e1e5f6aed37fb186`；`test_vector_3_five_percent_over_budget_hash` 核对向量 3 `376f8a3e750c480beb54d3de268b0cc89b23543455e21322422787f77f90a163`；`test_every_contract_field_changes_content_hash` 逐一修改 20 个契约键（含 `requirement_rev`/`proposal_rev`/`price_version`/`release_id`/`approval_policy_version`/`template_version`/`budget_incl_tax`/`discount_rate`/`tax_rate`/`required_roles`/任一行数额与数量/任一 citation 页码与段落/四个合计）均使摘要变化；`test_citations_and_lines_order_stay_stable_when_line_no_present` 验证带 `line_no` 重排行与重排 citations 后规范输出与哈希稳定；`test_display_fields_and_extra_keys_never_enter_canonical_payload` 验证展示文案不进入摘要；`test_payload_builder_validates_revisions_lines_and_citations` 验证非法输入拒绝。集成核对 API 返回 `content_hash` 与 DB `quotes.content_hash`、审计 `content_hash` 三处一致；客户端额外提交 `content_hash` → `422 invalid_request`。 |
| **AC8 价表有效期与快照（R3）** | 通过 | 集成 `test_e06_price_book_window_expired_and_recovery_r3`：将独立租户 `PL-01` 窗口改到过去（`effective_to < db now()`）→ `409 price_expired` 且 `quotes`/`quote_lines`/审计/幂等 0 残留；改到未来（`effective_from > db now()`）→ `409 price_expired`；恢复有效窗口后同一 `Idempotency-Key` 重试 `201` 成功，`valid_until > created_at` 且差值恰为 `30 days`。`test_e06_quote_exists_second_key_and_concurrent_first_creation`：首建 `rev=1/base_rev=null/change_reason=null/row_version=1`，不同幂等键再次创建 → `409 quote_exists`，两线程并发首次创建仅 1 个 `201`、另 1 个 `409 quote_exists`，DB 仅 1 条 `rev=1` 报价与 4 行明细、仅 1 条审计与 1 条幂等记录。`test_e06_quote_preconditions_missing_objects_and_versions` 覆盖缺失需求/匹配/方案与版本不符。`test_e06_r2_discount_out_of_range_is_rejected_and_key_is_reusable` 核对 `unit_price`/`tax_rate`/`lines` 等额外字段 → `422 invalid_request ["request"]`。 |
| **AC9 K1 固定引用常量** | 通过 | 单测 `test_catalog_matches_park_price_list_and_versions`、`test_k1_citations_match_park_documents_and_exclude_d1_at_1`、`test_reference_data_returns_fresh_defensive_copies`、`test_source_refs_follow_k1_whitelist_per_sku`、`test_dependency_edges_and_capacity_examples_match_park`、`test_approval_policy_constants_match_park_policy` 逐字段核对 `fixtures/park.json` 的 `price_list.items`、税率 `0.13`、`knowledge.releases.K1`（`active_documents` 仅 `D1@2`/`D2@1`、依赖边、容量 20）、`knowledge.documents` 正文/页码/段落、`capacity_examples` 与审批策略，并验证 `k1_citations()` 永不包含 `D1@1` 且每次返回独立副本、`dependency_path()`/`source_refs_for()` 防御性副本。集成 `test_e06_c01_eight_percent_quote_persists_all_fields_hash_and_summary` 在报价创建后 monkeypatch `reference_data.k1_citations` 指向 `D1@1`，再 `GET /v1/quotes/{id}` 仍返回已冻结的 `D1@2`/`D2@1` 快照且响应与创建时完全一致（历史快照不随常量漂移）。`fixtures/park.json` 未修改。 |
| **AC10 权限/租户/审计/幂等** | 通过 | E04/E05/E06 仅 `sales owner` 且逐端点直接断言：E04 `test_e04_matches_confirmation_version_permissions_and_idempotency` 覆盖未认证 `401`、`technical`/`finance`/`product_manager`/停用成员 `403 forbidden`、同租户非 owner 与跨租户 `404 not_found`、缺 `Idempotency-Key` → `422 ["idempotency-key"]`、额外字段 `422 ["request"]`、同键同参重放 `201` 不增行/审计、同键异参 `409 idempotency_conflict`；E05 `test_e05_proposal_k1_whitelist_lines_audit_and_idempotency` 覆盖同类直接权限/缺键/重放/异参；E06 `test_e06_quotes_create_permissions_missing_key_and_idempotency_conflict` 直接向 `POST /v1/opportunities/{id}/quotes` 发起请求并断言未认证 `401`（含 `WWW-Authenticate: Bearer`）、`technical`/`finance`/`product_manager`/停用成员 `403`、`colleague`/`outsider` `404` 时 DB `quotes` 均 0 写入、缺 `Idempotency-Key` `422`、同键改 `discount_requested` `409 idempotency_conflict` 且 `quotes`/`quote_lines`/`audit_events`/`idempotency_records` 行数不变，同键同参仍可重放 `201`。`test_get_quote_permissions_assigned_reviewers_and_cross_tenant` 验证 `GET /v1/quotes/{id}`：owner `200 + ETag "1"`、`?revision=1` `200`、`?revision=2` `404`、`?revision=0` `422 ["revision"]`、未认证 `401`；插入该 `quote_id` 的 `review_rounds`/`review_tasks` 后受派 `technical`/`finance` → `403 forbidden` 且错误响应不泄露摘要/金额；未受派技术/财务、同租户非 owner 销售、跨租户 `sales_2`（C07）、`product_manager` 统一 `404 not_found`；停用成员 `403`。幂等记录按 `(tenant_id, actor_id, operation, route, resource_id, key)` 六列落库，E04/E05/E06 用例按 `key` 查询并核对 `tenant_id`/`actor_id`/`operation`/`route`/`resource_id`/`status_code`；审计 `match.created`/`proposal.created`/`quote.created` 仅白名单 `details` 键且 `trace_id` 与响应 `X-Trace-ID` 一致；E04/E05 审计故障注入（`test_e04_and_e05_audit_failure_rolls_back_rows_and_idempotency`）与 E06 审计故障注入（`test_e06_audit_failure_rolls_back_quotes_lines_and_idempotency`）均断言 patch `pilot.application.audit.record_audit` 抛 `SQLAlchemyError` → `503 service_unavailable`（`retryable=true`、不回显内部错误），对应业务表与 `idempotency_records` 全回滚 0 行，去掉故障后同键重试成功。 |
| **AC11 领域层纯 Python** | 通过 | `tests/unit/test_p2_pricing.py::test_domain_package_is_pure_python_without_framework_imports` 用 AST 扫描 `src/pilot/domain/*.py` 全部 Import/ImportFrom：零导入 `fastapi`/`pydantic`/`sqlalchemy`/`psycopg`/`starlette`，导入集合仅为 Python 标准库子集与 `pilot.domain`；并断言阈值与角色常量未复制到 `pricing.py`（审批策略只存在于 `approval.py`，`pricing` 委托 `approval.required_roles/over_budget`）。集成接口实际调用同一组领域函数：C01/C02/C06 金额、容量、角色、`content_hash` 3 向量均由真实 API/DB 结果核对；无路由内重复定价规则（`src/**` 只读复核）。 |
| **AC12 迁移与回归** | 通过 | `git diff origin/feat/w1-p0-p1...HEAD --name-only` 仅包含 T11-BE 14 个 `src/pilot/**` 文件 + QA-T11 新增 `tests/**` 与 `planning/progress/2027-01-01/p2/T11/VERIFICATION.md`；零 `migrations/**`、零 `src/pilot/web/**`、零 `pyproject.toml`/`uv.lock`、零既有测试改动。`uv run --frozen alembic check` → `No new upgrade operations detected.`。既有 P1/T10 测试（`test_foundation.py`、`test_seed.py`、`test_p2_requirements.py`、`test_p2_web_t10.py` 等）在完整套件中零改动通过：`148 passed, 61 deselected`（非 postgres）与 `209 passed`（全量）。 |

## 3. 10 条必测命令精确输出（最终代码状态，退出码全部为 0）

> 执行前在进程内加载 `F:\study\opportunity-pilot\.env` 的 `PILOT_*` 变量；第 8 条同时设置 `PILOT_TEST_POSTGRES=1`。以下为该最终状态一次连续执行的实际输出（`uv` 将进度输出至 stderr，退出码均为 0）：

```text
python -I -B -X utf8 scripts/check_project.py
  exit=0
  校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项

uv lock --check
  exit=0
  Resolved 42 packages in 1ms

uv sync --frozen --group dev
  exit=0
  Checked 41 packages in 7ms

uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  exit=0
  All checks passed!

uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  exit=0
  61 files already formatted

uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  exit=0
  Success: no issues found in 61 source files

uv run --frozen pytest -q -m "not postgres"
  exit=0
  148 passed, 61 deselected in 1.44s

$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q
  exit=0
  209 passed in 39.29s

uv run --frozen alembic check
  exit=0
  No new upgrade operations detected.

uv run --frozen python -X utf8 scripts/verify_postgres.py
  exit=0
  No new upgrade operations detected.
  新增 16 行，已有记录保持不变。
  新增 0 行，已有记录保持不变。
  .............................................................            [100%]
  61 passed, 148 deselected in 42.68s
  隔离验证完成，临时数据库已清理。
```

**测试计数对比（证明新增覆盖且无回归）**：

- 非 PostgreSQL 套件：97（T10 基线）→ **148 passed**（+51 条新增纯 Python 单测），61 deselected。
- 全量套件：142（T10 基线）→ **209 passed**（+67 条新增：51 单测 + 16 条 `@pytest.mark.postgres` 集成），0 failed。
- `scripts/verify_postgres.py` 隔离临时库：45（T10 基线）→ **61 passed**（+16 条），148 deselected；临时库已清理。

## 4. 未验证项、边界与回滚说明

- **无界面变更**：按 CB-6/R7，T11 仅后端服务与接口，未新增/修改任何 `/web/**` 页面或模板；因此不产生 uvicorn 浏览器走查截图证据（T10 的 W01–W07 真实页面截图保持原样）。D04/D05 页面仍为延后/单列。
- **不在 T11 范围且未验证**：T12 的报价修订与逐行比较（`POST /quotes/{id}/revisions`、`GET /quotes/{id}/compare`）、T13 的送审/审批轮次/决定/同步懒过期（`POST /reviews`、`GET /review-tasks` 等）、T14 的交付包生成与下载、P3 的 202 + `run_id` 异步接口与 SSE；本分支未实现也未以 Mock 冒充通过。
- **替身与合成边界**：`K1` 引用白名单（`D1@2` p4¶2、`D2@1` p2¶3）、依赖路径、容量 20、目录/价表 `PL-01` 与演示有效期均来自受控常量/合成 fixture（OD-02 仍 OPEN，非真实财务政策）；测试 JWT 为本地临时签发（真实身份供应商/登录未接入）；P5/P6 真实知识发布、检索与图谱推理未接入。
- **集成测试传输边界**：16 个 E04–E06 场景通过 FastAPI `TestClient`（进程内真实 ASGI 栈）驱动，未启动外部 `uvicorn` 进程或做网络/TLS 压测；并发用例在单进程内用双线程 Barriers 触发 PostgreSQL 行锁竞争，未覆盖多实例部署或跨地域时钟偏差（有效期判定均以数据库 `now()` 为准）。
- **回滚方案**：本分支仅新增测试与证据文档，未新增迁移、未改实现、未改锁文件；撤回只需 revert 本分支提交即可，无需数据库回滚。测试失败路径（审计失败）由事务回滚验证；价表窗口用例仅在各自随机测试租户内临时改窗并在测试结束清理，不触碰业务库既有数据。若后续发现 `T11-BE` 实现与冻结契约偏差，按任务约束保留复现断言并回报主控返工，不在 QA 切片修改 `src/**`。

## 5. 实接 / 替身 / 待接入声明

- **实接**：真实 PostgreSQL 16（`0003_p2_sales_loop`）上的 `products`/`price_books`/`price_items`/`product_matches`/`proposals`/`quotes`/`quote_lines`/`requirements`/`opportunities`/`idempotency_records`/`audit_events`/`review_tasks`/`review_rounds` 真实读写；真实 FastAPI ASGI 路由/中间件/异常处理与 JWT 实时成员鉴权；真实 6 列幂等、白名单审计与事务回滚（含审计故障 503 回滚）；数据库 UTC `now()` 判定价表窗口与 30 天报价有效期；纯 Python 领域定价与 `content_hash` 3 个固定向量逐字节命中。
- **替身**：`K1` 固定引用白名单与 `D1@2`/`D2@1` 文本/页码/段落、依赖路径、容量 20、`PL-01` 目录与价表、演示有效期与测试 JWT 签发（合成常量/演示配置，P5/P6 与真实身份供应商将替换；历史报价/方案快照已复制引用，不随常量漂移）。
- **待接入**：T12 修订与比较、T13 审批轮次/待办/决定与懒过期、T14 交付包/下载、P3 异步与 SSE、P5/P6 真实知识发布/检索、OD-02 真实财务有效期与折扣政策签认、D04/D05 前端页面。

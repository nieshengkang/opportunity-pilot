# QA-T10 第一阶段测试报告（T10-BE 基线 / API · Schema 0003 · 两阶段 Seed）

- **任务**：QA-T10 第一阶段（基于 `origin/feat/p2-t10-be` 的自动化测试矩阵）
- **分支**：`feat/p2-t10-qa`（已推送 `origin/feat/p2-t10-qa`）
- **基线**：`origin/feat/p2-t10-be` @ `b984aecd68fa303c3485f00b5b4c0ce8482d5d91`
- **提交**：`e1c55e6e3f21dc7edc6f978bda62b4a1e4d5ab7a` — `test(T10-QA): add P2 seed, requirements and migration roundtrip test matrix`
- **暂存/提交范围核验**：`git diff --cached --name-only` 仅 3 个 `tests/**` 新增文件；`git diff -- tests` 为空（未改 `test_foundation.py` / `test_seed.py` / `test_identity.py`，未触碰 `src/**`、`migrations/**`、`docs/**`、`planning/**`、`scripts/**`、`pyproject.toml`、`uv.lock`）
- **编码/行尾**：3 个新文件均 UTF-8 无 BOM、LF 行尾
- **未创建 T10 PR**（按任务要求：第一阶段只测后端/迁移/Seed/配置与 `/v1` 契约，待 `T10-FE` 合入后由主控续跑第二阶段）

## 1. 新增测试文件与用例统计

| 文件 | 测试函数数 | pytest 用例数（含参数化） | 覆盖 |
|---|---:|---:|---|
| `tests/unit/test_p2_t10_unit.py` | 16 | 77 | P2 5 项 Settings 默认值/归一化/非法值、审计 `details` 白名单 fail-closed、`If-Match` 解析、需求字段模型与 `field_errors` 白名单映射、CLI `--stage` 分派 |
| `tests/integration/test_seed_p2.py` | 3 | 3 | 两阶段 Seed 16/9/0、精确目录与价表数据、编辑保留、跨租户复合外键拒绝 |
| `tests/integration/test_p2_requirements.py` | 19 | 19 | AC1–AC8、AC10（含隔离临时库 0003 往返迁移） |
| **合计新增** | **38** | **99** | 基线 33 + 新增 99 = **132 passed** |

## 2. 验收条件逐条对照（新增测试函数名）

### `tests/integration/test_p2_requirements.py`

- **AC1（E01 扩展与兼容）**
  - `test_ac01_e01_creates_with_raw_request_and_p1_compatibility`：带 `raw_request`/`message_id` 创建 201、`revision == 0`、`message_id` 回显、`updated_at`/`created_at` 以 `Z` 结尾、`ETag == '"1"'`、`X-Trace-ID` 存在、响应不含 `raw_request` 与原话；DB `opportunity_messages` 1 行（`id`/`body`/`created_by`）、`audit_events` 1 行 `opportunity.create` 且 `details == {}`、`trace_id` 与响应一致；缺省 `message_id` 生成 `m-<32hex>`；不带 `raw_request` 兼容 P1（`message_id is None`、无消息行、仍写审计）。
  - `test_ac01_e01_message_id_validation_and_schema_errors`：无 `raw_request` 却传 `message_id` → 422 `invalid_request` `field_errors == ["message_id"]`；`raw_request` 空/空白/4001 字/NUL → 422 `["raw_request"]`；非法 `message_id` 格式 → 422 `["message_id"]`；未知字段（如 `owner_id`）→ 422 `["request"]`；DB 0 行增长，敏感/非法输入不回显。
  - `test_ac01_e01_idempotency_replay_conflict_and_c07_tenant_isolation`：同键同参重放同 201/同响应/同 `ETag`/新 `X-Trace-ID`，消息/机会/审计/幂等行数均不增；同键异参 409 `idempotency_conflict`；核对 `idempotency_records` `operation='opportunity.create'`、`route='/v1/opportunities'`、`resource_id='-'`、`status_code=201`；非销售（technical/finance/product_manager）创建 403 `forbidden`；跨租户 `sales_2` 读详情 404、列表 `items == []`、在本租户外客户创建 404；同租户非 owner 销售同样不可见（404/空列表）。
- **AC2（E02 需求草稿与 `If-Match`/ETag）**
  - `test_ac02_e02_get_missing_and_draft_create_roundtrip`：无版本 `GET .../requirements` 404；首次 `POST .../requirements/drafts` 带 `If-Match: "0"` → 201、`revision == 1`、`ETag == '"1"'`、`base_revision is None`、`status == "DRAFT"`、7 键 `fields` 完整（未填为 `None` 不补默认，`"360000"` 归一化 `"360000.00"`、`"0.08"` 归一化 `"0.080000"`）、`missing/ask_for` 固定顺序、`source_refs` 回显；DB `requirements` 行与 `audit_events` `requirement.draft_saved`（`details == {"opportunity_id", "rev": 1}`、`resource_id == requirement_id`、`trace_id` 一致）核对；`GET` 最新与 `?rev=1` 200 + `ETag: "1"` 且响应体与创建一致、`?rev=99` 404、`?rev=0` 422 `["rev"]`；响应与错误体不含客户原话。
  - `test_ac02_e02_source_refs_must_belong_to_opportunity`：引用其他商机 `message_id` 或不存在 `message_id` → 422 `invalid_request` `["source_refs"]`，不落库、不写审计、不写 requirement 幂等记录；本商机消息通过，省略 `span` 输出 `null`。
  - `test_ac02_e02_if_match_header_rules_and_version_mismatch`：缺 `If-Match`、弱 ETag `W/"0"`、非引号/`*`/前导零/空值 → 422 `invalid_request` `["if-match"]`，零写入；`If-Match` 不匹配（`"0"`/`"2"`）→ 412 `version_mismatch`；`"1"` 正确升级 `rev=2`、`ETag '"2"'`、`base_revision=1`；`PUT .../requirements` 缺/弱 `If-Match` → 422 `["if-match"]`、失配 `"1"` → 412 `version_mismatch`。
  - `test_ac02_e02_draft_idempotent_replay_and_conflict`：同键同参重放同 201/同 `ETag`/新 trace、版本与审计不增；同键异参 409 `idempotency_conflict`；核对 `idempotency_records` `operation='requirement.draft.create'`、`route='/v1/opportunities/{opportunity_id}/requirements/drafts'`、`resource_id=opportunity_id`、`status_code=201`。
- **AC3 & AC4（E03 确认与 C03 缺项 200 唯一口径）**
  - `test_ac03_ac04_c03_missing_site_readers_is_200_draft_without_side_effects`：`readers_total=240, site_readers=None` 调 `PUT .../requirements`（`confirm=true`）返回 **HTTP 200**、`status="DRAFT"`、`confirmed=false`、`missing == ["site_readers"]`、`ask_for == ["site_readers"]`、`ETag '"1"'`；PostgreSQL 断言该商机 `requirements.status='CONFIRMED'` 行数 0、`quotes` 0、`review_rounds` 0、`review_tasks` 0；仅有 1 条 `requirement.draft_saved`（`details={opportunity_id, rev:1}`），无 `requirement.confirmed`；新幂等键同内容再次提交复用 rev 1、不增版本/审计/报价/轮次/任务。
  - `test_ac03_e03_confirm_creates_version_and_reconfirm_is_idempotent`：字段齐全 + `confirm=true` → 200 `CONFIRMED`、`confirmed is True`、`missing/ask_for == []`、`confirmed_by == owner`、`confirmed_at` 非空且 `Z` 结尾、`fields` 精确（含折扣 `0.080000`）、`source_refs` 保留；DB 行 `CONFIRMED`、审计 `requirement.confirmed` `details == {"opportunity_id", "rev": 1}`；无报价/审批任务。用新幂等键 + 最新 `If-Match: "1"` 重提归一化后完全相同的 `fields`（`"360000"`/`"0.08"`）/`source_refs` → 200 复用 rev 1、`requirement_id`/`confirmed_at` 不变、DB 不新增版本、不重复写审计；改为 `discount="0.10"` 再确认 → 新版本 rev 2 `CONFIRMED`、`base_revision=1`、`ETag '"2"'`、审计 `rev=2`，历史 `?rev=1` 保持可读且 `ETag '"1"'`（只追加）。
  - `test_ac03_e03_confirm_false_keeps_draft_and_missing_order`：仅 `readers_total=240` 时 `missing/ask_for` 按固定顺序 `["site_readers","budget_incl_tax","currency","needs_platform","needs_install","discount_requested"]`；字段齐全 + `confirm=false` → 200 `DRAFT`（`confirmed=false`、`missing=[]`、`confirmed_by/at is None`）、rev 2 + `base_revision=1`、审计 `requirement.draft_saved`（`rev=2`），无 `requirement.confirmed`。
  - `test_ac03_e03_put_idempotent_replay_and_conflict`：`PUT` 同键同参重放同 200/同 `ETag`/新 trace、版本/审计不增；同键异参 409 `idempotency_conflict`；核对 `idempotency_records` `operation='requirement.confirm'`、`route='/v1/opportunities/{opportunity_id}/requirements'`、`resource_id=opportunity_id`、`status_code=200`。
- **AC5（边界校验与 R2 `>10%` 折扣硬拦截）**
  - `test_ac05_field_validation_rejects_without_writes_or_echo`：`site_readers=[]`/`[0]`/101 项 → 422 `invalid_request` `["site_readers"]`；`readers_total=0` → 422 `["readers_total"]`；`needs_platform="true"` → 422 `["needs_platform"]`；`[80,80,79]` + `readers_total=240` → 422 `site_total_mismatch` `["readers_total","site_readers"]`（草稿与确认均验证）；`discount_requested="0.1001"`/`"0.15"`/`"0.100001"`（草稿与确认，含 `confirm=false`）→ 422 `discount_out_of_range` `["discount_requested"]`；额外未知字段（body 顶层与 `fields` 内）→ 422 `invalid_request` `["request"]` 且敏感字符串/未知键名不回显；全部失败后 `requirements`/审计/幂等（除 `opportunity.create`）/`quotes`/`review_rounds`/`review_tasks` 零增长。
  - `test_ac05_explicit_null_clears_previous_values`：已保存完整字段（含 `site_readers=[80,80,80]`）后显式传 `site_readers=null, needs_install=null` → rev 2 `DRAFT` 对应字段为 `null` 不沿用基线，`missing == ["site_readers","needs_install"]`。
  - `test_ac05_discount_boundary_and_failed_key_is_reusable`：草稿 `"0.1001"` → 422 不落库，**同一 `Idempotency-Key`** 修正为 `"0.10"` 成功 201 且归一化 `"0.100000"`；确认 `"0.15"` → 422 不落库/不写 `quotes`，同一幂等键修正 `"0.10"` 成功 200 `CONFIRMED`（rev 2）；`"0"` 归一化 `"0.000000"` 可确认。
- **AC6（客户历史过滤）**
  - `test_ac06_account_history_respects_visible_scope`：同租户 `owner` 与 `colleague` 各自在 `ACME` 建商机，`GET /v1/opportunities?account_id=ACME` 仅返回调用者本人 `visible()` 商机（同事订单不可见）；列表项含 `revision`（最新需求版本）/`message_id`（无原话为 `null`）与 P1 字段；`?account_id=BETA` 精确过滤；无过滤时仍仅本人商机；不存在客户与跨租户客户 ID 均 200 空 `items` + `limit=20/offset=0`；跨租户销售查询 `ACME` 200 空 `items`；不泄露原话/同租户同事 ID/其他租户 ID；分页默认 20、`limit=100` 通过、`limit=0/101`/`offset=-1`/`account_id` 超长 → 422 白名单 `["limit"]`/`["offset"]`/`["account_id"]`。
- **AC7（权限矩阵与 P1 `review_tasks` 兼容）**
  - `test_ac07_permission_matrix_and_p1_review_tasks_compatibility`：未认证 GET/POST 401 `unauthorized` + `WWW-Authenticate: Bearer` + trace 对齐；过期 JWT 401；停用成员 GET/POST/PUT 403 `forbidden` 且 E01 创建 403；同租户非 owner 销售、technical、finance、product_manager、跨租户销售访问 requirements GET/POST/PUT 一律 404 `not_found` 且零行增长。插入 P1 5 列 `PENDING` `review_tasks`（technical/finance）后：二者可 200 读取商机摘要（`raw_request is None`、`message_id` 存在、`revision == 0`、`latest_quote_* is None`、`ETag '"1"'`、不含原话），可读各自 `/v1/review-tasks/{id}`；但 `GET/POST/PUT .../requirements` 仍全部 404 且不产生需求行；技术任务置 `APPROVED` 后商机摘要立即 404（P1 `visible()` 零回归）、财务 PENDING 期间仍 200 且 `raw_request is None`；owner 详情可见 `raw_request`；E01 额外 `owner_id` 字段 422 `["request"]` 不接受客户端指定归属。
- **AC8（审计同事务回滚与 6 列幂等作用域）**
  - `test_ac08_audit_failure_rolls_back_business_rows_and_idempotency`：patch `pilot.application.audit.record_audit` 抛 `SQLAlchemyError`：草稿请求 503 `service_unavailable`（`retryable is True`、不含异常细节），`requirements`/审计/幂等占位全部回滚；去除故障后同一键成功 201。确认请求同法 503，版本行与幂等记录回滚，同键重试成功 200 `CONFIRMED` rev 2。额外验证 `RuntimeError` 审计故障 → 500 `internal_error`、回滚、无幂等残留。
  - `test_ac08_idempotency_six_column_scope_and_audit_details`：两个不同 `opportunity_id` 使用相同 `Idempotency-Key` 均 201，`idempotency_records` 生成 2 行且 `operation/route/resource_id/actor_id/status_code/response_json` 精确；同一 `key` 在同一资源上复用于另一操作（`requirement.confirm` + 另一 `route`）成功 200（6 列作用域含 operation+route+resource_id）；`opportunity.create` 行为 `route='/v1/opportunities'`、`resource_id='-'`；全量 `audit_events` 核对 `opportunity.create` `details == {}`、requirement 事件 `details` 键仅 `{opportunity_id, rev}`、`resource_id` 为 `REQ-...`，`details` 文本不含原话/`raw_request`/`reason`/`span`/`token`。

### `tests/integration/test_seed_p2.py`（AC11）

- `test_two_stage_seed_counts_and_exact_rows`：默认 p1 首跑 `== 16`、重跑 `== 0`；`seed_p2_fixture` 首跑 `== 9`、重跑 `== 0`、再跑 p1 `== 0`；精确核对 4 个产品（`READER` 门禁读头/个/`NULL`；`CTRL` 控制器/台/`20`；`PLATFORM` 统一管理平台/套/`NULL`；`INSTALL` 安装调试/项/`NULL`，`active=True`）、1 条 `price_books`（`PL-01`/`CNY`/`0.130000`/`ROUND_HALF_UP`/`0.010000`、`effective_from/to == Settings` 默认窗口）、4 条 `price_items`（READER `800.00`、CTRL `4600.00`、PLATFORM `68000.00`、INSTALL `24800.00`，均挂 `PL-01`）。
- `test_p2_seed_replay_preserves_edits`：修改 `CTRL.name`/`capacity_per_controller=25`、`READER` 单价 `900.00`、`PL-01.tax_rate=0.060000` 后重跑 `--stage p2` 返回 0，编辑值全部保留不被覆盖。
- `test_cross_tenant_price_references_are_rejected`：两个随机前缀租户各自 p1+p2 播种；`price_items` 引用另一租户 `price_book_id='PL-B'` 或仅存在于另一租户的 `sku='ONLY-B'` 均被 PostgreSQL 复合外键 `IntegrityError` 拒绝；同租户新增 `PL-02` + `READER` 价项成功（对照）。
- CLI 两阶段：`tests/unit/test_p2_t10_unit.py::test_cli_seed_defaults_to_p1_and_accepts_p2` 验证 `pilot seed` 默认 `--stage p1`、显式 `--stage p2` 透传、非法 stage 退出码 2；`test_ac10_migration_0003_roundtrip_in_isolated_database` 在隔离临时库真实执行 `python -m pilot.adapters.seed --fixture fixtures/park.json`（默认 p1）、`--stage p2` 两次（第二轮幂等）并核对行数。

### `tests/unit/test_p2_t10_unit.py`（离线单测）

- **P2 5 项 Settings**：`test_p2_settings_defaults_match_contract`（`2026-01-01T00:00:00Z` / `2028-12-31T23:59:59Z` / 30 / 48 / `tmp/artifacts`）、`test_p2_price_window_normalizes_to_utc`（纯日期、带偏移、naive 视为 UTC、负偏移换算）、`test_p2_settings_reject_invalid_values`（`effective_to <= effective_from` 等号与早于、`quote_valid_days <= 0`、`review_deadline_hours <= 0` 均 `ValidationError`）、`test_p2_settings_parse_environment_overrides`（`PILOT_*` 环境变量解析与非法值拒绝）。
- **审计 `details` 白名单 fail-closed**：`test_audit_whitelist_accepts_catalog_actions_and_keys`（合法目录动作/键通过）、`test_audit_whitelist_fails_closed`（未知 action；`opportunity.create` 塞 `raw_request`/未知键；`requirement.confirmed` 塞 `reason`/`token`/`span`/换行/超长串/`rev` 为 bool/字符串/浮点；`quote.created` 的 `can_submit` 非 bool、`required_roles` 非数组/非字符串/超 16 项；`artifact.generated` 非数组与超 4KB 全部 `RuntimeError`）、`test_record_audit_fails_closed_before_writing`（`record_audit` 在触碰连接前即拦截未知 action 与未授权 `details` 键）。
- **`If-Match` 解析**：`test_parse_if_match_accepts_strong_etags`（`"0"`/`"1"`/`"42"`/带外层空白）、`test_parse_if_match_rejects_missing_or_malformed`（`None`、空串、无引号、弱 ETag `W/"0"`、前导零 `"01"`、负数、多值、`*`、畸形引号、含内部空白、非数字，全部 422 `invalid_request` `("if-match",)`）。
- **需求字段校验/错误映射**：`test_requirement_fields_default_to_null_and_forbid_extra`、`test_requirement_fields_reject_invalid_values`（23 组：`site_readers` 空/0/超上限/超 100 项/bool/字符串、`readers_total` 越界/类型、预算格式、币种、布尔严格性、折扣格式负值/超 6 位小数/非字符串）、`test_requirement_fields_accept_valid_boundaries`、`test_draft_confirm_and_source_ref_models_enforce_contract`、`test_field_errors_from_maps_nested_locations_to_whitelist`、`test_problem_field_errors_are_deduplicated_and_sorted`。

### `tests/integration/test_p2_requirements.py::test_ac10_migration_0003_roundtrip_in_isolated_database`（AC10）

- 使用真实 PostgreSQL 管理连接创建随机临时库 `pilot_qa_<uuid>`（仅允许本机 host），`finally` 中 `DROP DATABASE IF EXISTS ... WITH (FORCE)` 清理（不触碰开发库）。
- 子进程真实执行：`alembic upgrade 0002_tenant_foundation` → `python -m pilot.adapters.seed`（p1，16 行）→ 用 psycopg/SQLAlchemy 写入 P1 旧 `review_tasks` 5 列行、P1 `audit_events` 行、P1 `idempotency_records` 行（0002 表结构）→ `alembic upgrade head` 验证到 `0003_p2_sales_loop`、13 张 P2 表齐全、`opportunities.updated_at`/`audit_events.details`/`idempotency_records.route,resource_id` 到位、主键为 `pk_idempotency_records`、旧 `review_tasks` 行保留且新列为 `NULL`、P1 幂等行 `route/resource_id == ''` → `--stage p2` 两轮（4/1/4 行，第二轮 0 新增）→ 写入 P2 `requirements` 行与 P2 作用域 `idempotency_records` 行 → `alembic downgrade -1` 验证回到 `0002_tenant_foundation`、13 张 P2 表全部消失、四张 P1 表列集合精确还原为 0002 列清单、P1 `opportunities`/`audit_events`/旧 `review_tasks`/P1 幂等行完整保留、P2 幂等行按契约清理、主键恢复 `idempotency_records_pkey` → 再次 `alembic upgrade head` 成功、P2 表重建、旧 `review_tasks` 行保留（`round_id NULL`）、`--stage p2` 重新可播种 9 行。

### AC12（Jinja2 与依赖窗口）

- 本切片未修改 `pyproject.toml`/`uv.lock`/`src/**`；`uv lock --check`、全量 ruff/mypy/pytest 均通过，证明依赖与锁文件保持 `T10-BE` 交付状态；`/web/**` 路由与页面断言属 `T10-FE` 合入后的第二阶段（当前基线 `src/pilot/web` 不存在，`/web/**` 返回 404，符合 `T10-BE` 报告）。

## 3. 必测命令精确输出（全部退出码 0）

> PostgreSQL 命令前在 shell 进程内加载 `F:\study\opportunity-pilot\.env`（仅 `PILOT_*`，未复制入仓、未打印凭据）：

```text
$ python -I -B -X utf8 scripts/check_project.py
校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项                         [exit 0]

$ uv lock --check
Resolved 42 packages in 1ms                                                       [exit 0]

$ uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
All checks passed!                                                                [exit 0]

$ uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
40 files already formatted                                                         [exit 0]

$ uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
Success: no issues found in 40 source files                                        [exit 0]

$ uv run --frozen pytest -q -m "not postgres"
97 passed, 35 deselected in 1.36s                                                  [exit 0]

$ set -a; . /f/study/opportunity-pilot/.env; set +a; PILOT_TEST_POSTGRES=1 uv run --frozen pytest -q
132 passed in 26.45s                                                               [exit 0]

$ uv run --frozen alembic check           # 已加载 .env
No new upgrade operations detected.                                                [exit 0]

$ uv run --frozen python -X utf8 scripts/verify_postgres.py   # 已加载 .env
No new upgrade operations detected.
新增 16 行，已有记录保持不变。
新增 0 行，已有记录保持不变。
...................................                                                [100%]
35 passed, 97 deselected in 26.20s
隔离验证完成，临时数据库已清理。                                                    [exit 0]
```

### P1 零回归专项

```text
$ PILOT_TEST_POSTGRES=1 uv run --frozen pytest -q tests/integration/test_foundation.py tests/integration/test_seed.py tests/unit/test_identity.py
19 passed in 4.04s                                                                 [exit 0]
```

- `git diff -- tests` 为空：`test_foundation.py`、`test_seed.py`、`test_identity.py` 零改动通过，其中 `test_review_approvers_are_scoped_to_their_own_task` 与 `test_seed_replay_preserves_edits == 16` 保持绿色。

## 4. 后端契约偏差 / Bug 发现

- **未发现 `T10-BE` 契约偏差或后端 bug**；AC1–AC8、AC10、AC11 在真实 PostgreSQL 与隔离临时库上全量通过，无需后端修复。
- 实测确认的关键口径（与 `docs/04-api/02-P2-sales-loop.md`、`docs/03-database/02-P2-schema.md` 一致）：
  - C03 缺项唯一口径：`readers_total=240, site_readers=null` 确认返回 HTTP 200 `DRAFT` + `missing=ask_for=["site_readers"]`，不产生 `CONFIRMED`/`quotes`/`review_rounds`/`review_tasks`；与最新 DRAFT 内容相同的新幂等键重试复用原版本且不重复写审计。
  - R2 折扣硬拦截在 E02 草稿与 E03 确认（含 `confirm=false`）一致返回 422 `discount_out_of_range`，4xx 事务回滚不污染幂等缓存，同 key 修正为 `"0.10"` 后可成功。
  - 同一商机最新 `CONFIRMED` 且归一化字段/来源完全一致时重复确认复用最新版本（不递增 rev、不重复写审计），内容变化时追加新 `CONFIRMED` 版本。
  - E01 `opportunity.create` 请求摘要覆盖完整请求体（含 `title` 等字段）：同键重放须同参（测试已按契约使用同参重放）；不存在后端偏差。

## 5. 实接 / 替身 / 待接入（一行声明）

**实接**：本次全部新增测试均为真实 PostgreSQL（随机租户隔离 + 独立临时库 0003 `upgrade → downgrade → upgrade` 往返）与真实 HTTP（`TestClient` + 真实 0003 迁移库）自动化验证，离线单测直接读取真实 `Settings`/`audit`/`requirements` 实现，未用 Mock 替代数据库或业务不变量（仅按契约在审计故障注入用例中 patch `pilot.application.audit.record_audit` 以验证回滚）。**替身**：沿用 `T10-BE` 的合成 `PL-01` 价表/演示有效期配置（OD-02 OPEN）与 `fixtures/park.json` 合成租户/商机数据；无真实模型/外部系统调用。**待接入**：`src/pilot/web/**` 页面与 `/web/**` 集成断言、真实 `uvicorn` + PostgreSQL 的 W01–W07/C03 页面走查证据（AC9）以及 T11–T14 端点（matches/quotes/reviews/artifacts）留待 `T10-FE` 合入后的 QA-T10 第二阶段；按任务要求第一阶段未创建 PR。

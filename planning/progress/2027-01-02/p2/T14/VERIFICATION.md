# T14 验收记录 · 2027-01-02（Wave 03 / P2 末项 · QA-T14 全阶段：单测/集成 + W11–W13 Web 集成 + 真机回放）

[任务卡](../../../../../planning/issues/T14.md) · [P2 范围与规则裁决 R1–R7](../../../../../docs/01-prd/10-P2范围与规则人工裁决补充-v1.0.md) · [CCR-T12 数据库时间判定](../../../../../docs/01-prd/11-P2数据库时间判定人工裁决补充-v1.0.md) · [P2 API 契约](../../../../../docs/04-api/02-P2-sales-loop.md) · [P2 数据库契约](../../../../../docs/03-database/02-P2-schema.md) · [交付单测](../../../../../tests/unit/test_p2_delivery_unit.py) · [交付集成](../../../../../tests/integration/test_p2_delivery.py) · [W11–W13 Web 集成](../../../../../tests/integration/test_p2_web_t14.py)

**范围**　T14 汇合分支 `feat/p2-t14`（相对 `origin/feat/w1-p0-p1` 精确 **32 个白名单文件**：`T14-BE 8`（`c942c67` + R1 返工 `df20792`/`14dac8d`）+ `T14-FE 10`（`a6c4780` 5 + M3 落盘 5，`3ef7269`）+ `QA-T14 14`；零越界）。本记录覆盖 QA-T14 全阶段：第一阶段（`feat/p2-t14-qa` @ `aefc692`）交付 E09 纯领域/存储/渲染单测与真实 PostgreSQL 16 集成测试；第二阶段合入 T14-FE 后新增 W11–W13 `/web/**` 集成测试并在隔离临时库 + 真实 `uvicorn` + 无头 Microsoft Edge 上完成 C01–C04 全链真机回放；第三阶段（盲审 R1 返工）补齐 H1/H3/H4/M1/M2/M3 全部回归、修复 H2 截图（真实 app.css 渲染 + 完整视口）并刷新全部真机证据。

## 1. 执行环境与真实依赖

| 项 | 值 |
|---|---|
| 工作区 | `C:\Users\Lenovo\orca\workspaces\opportunity-pilot\qa-t14`（Windows 11，bash/Git Bash） |
| Python | CPython 3.12.14（`uv` 管理的项目 `.venv`） |
| 数据库 | 本机 PostgreSQL 16（`127.0.0.1:55432`），`alembic current = 0003_p2_sales_loop (head)` |
| 测试服务 | FastAPI `TestClient` 加载真实 `create_app(Settings(...))`（完整 ASGI 路由、中间件、异常处理器、JWT 鉴权与 `/web` 页面路由），**非 Mock 路由** |
| 真机回放 | 隔离临时库 `pilot_t14_ui_<hex>`（`CREATE DATABASE` → `alembic upgrade head` → `pilot.adapters.seed`（p1 16 行 + p2 9 行））+ 临时 `PILOT_ARTIFACT_DIR` + 真实 `uvicorn pilot.api.main:app`（随机空闲端口）+ 无头 Edge `--headless=new`（1440×2400 全高视口，逐张独立临时 profile；回环代理对全部路径（含 `/web/static/**`）原样转发上游 Content-Type，截图经 `read_file` 高分辨率逐张目检）；跑完立即 `uvicorn.terminate()` + `DROP DATABASE … WITH (FORCE)` + 清理临时目录 |
| 环境加载 | 每条必测命令执行前在进程内加载 `F:\study\opportunity-pilot\.env` 的 `PILOT_*` 变量（未复制入仓、未打印凭据）；命令 8 设置 `PILOT_TEST_POSTGRES=1` |
| 测试文件隔离 | 全部交付/网页测试通过 fixture `monkeypatch.setenv("PILOT_ARTIFACT_DIR", tmp_path/artifacts)` 隔离文件存储，零 `tmp/artifacts` 污染；`/web` Cookie 全程经 `headers |= cookie_header(cookies)` 传递，规避 Starlette 弃用告警（0 warnings） |

**测试文件与用例数（实测收集）**：

| 文件 | 标记 | 用例数 |
|---|---|---:|
| `tests/unit/test_p2_delivery_unit.py` | 纯 Python（55 第一阶段 + 2 R1 返工） | 57 |
| `tests/integration/test_p2_delivery.py` | `@pytest.mark.postgres`（15 第一阶段 + 4 R1 返工） | 19 |
| `tests/integration/test_p2_web_t14.py` | `@pytest.mark.postgres`（QA-T14 第二阶段） | 10 |
| **合计新增** | | **86（57 单测 + 29 集成）** |

命名用例存在并实测通过：`test_no_download_before_all_approvals`（`tests/integration/test_p2_delivery.py`，路线图强制命名）、`test_w11_shows_blockers_without_request_form_before_approval`、`test_w12_submit_redirects_to_w11_with_package_and_files`、`test_w13_owner_downloads_all_four_files_with_headers_and_audits`（`tests/integration/test_p2_web_t14.py`）。

## 2. AC1–AC10 逐条验收结论

| AC | 结论 | 依据（测试/代码/截图） |
|---|---|---|
| **AC1 生成前置** | **通过** | 集成 `test_generate_preconditions_revision_hash_and_key`（`revision` 不符 `412 version_mismatch`、`content_hash` 不符 `412 content_hash_mismatch`、缺 `Idempotency-Key` `422 ["idempotency-key"]`、非法 key `422`、额外字段 `422 ["request"]`，全程 0 行）；`test_no_download_before_all_approvals`（DRAFT/IN_REVIEW 0 通过/仅 tech 通过三阶段均 `409 not_approved` 且 0 行）；`test_c04_rejection_blocks_generation_and_artifacts`（REJECTED → `409 quote_rejected`、0 行、0 审计）；`test_superseded_old_version_cannot_generate_or_download`（旧 rev → `412 version_mismatch`）；`test_validity_expiry_blocks_generate_and_persists_expired_with_no_files`（过期 → `409 quote_expired`、EXPIRED + `quote.expired` 审计先提交）；`test_price_window_expiry_blocks_generate_and_download_and_recovers`（价表过期 → `409 price_expired`、恢复后同键 `201`）。锁后采样 DB 时钟（`expiry.database_now`）与最新已批准轮次 + `required_roles` 均有 `APPROVE` 且摘要一致的防绕过校验由 `_round_fully_approved` 实测覆盖（单审未全通 409）。 |
| **AC2 一版一包 4 文件与快照一致性** | **通过** | 单测 `test_artifact_specs_fix_the_four_files_in_frozen_order`/`test_render_artifacts_produces_the_four_files_in_fixed_order`（固定顺序/格式/文件名/`content_type`）；`test_citations_csv_bytes_rfc4180_header_order_and_crlf`/`test_citations_csv_bytes_doubles_quotes_and_quotes_special_fields`（RFC 4180、CRLF、UTF-8 无 BOM、引号加倍）；`test_build_manifest_schema_files_and_self_descriptor`/`test_manifest_json_bytes_are_sorted_indented_and_newline_terminated`（`p2-manifest-v1`、`files` 仅 3 文件、`manifest_file` 无自身 digest、排序缩进尾换行）；`test_visible_citations_*`（仅 D1@2/D2@1、永不 D1@1、缺白名单 fail-closed）；`test_rendered_quote_html_carries_the_c01_snapshot` + 集成 `test_c01_generate_snapshot_download_headers_digests_and_audits`（`quote.html` 含 353464.00/312800.00/40664.00/340000.00/360000.00/0.080000/0.130000 与 4 SKU 行金额，`proposal.html` 含 `D1@2`/`D2@1` 零 `D1@1`，任何文件零内部审批意见/驳回理由/成本/路径/其他租户数据）；`test_template_version_mismatch_is_refused`（`P2-TPL-1` 不一致 fail-closed 503）。真机样本 [samples/quote.html](samples/quote.html)、[samples/proposal.html](samples/proposal.html)、[samples/citations.csv](samples/citations.csv)、[samples/manifest.json](samples/manifest.json) 逐一核验：manifest 中 3 文件 SHA-256/字节数与实际字节完全一致。R1 H3 收口：`test_h3_render_artifacts_keeps_csv_rfc4180_and_html_escaped`——标题 `含"引号"&<标签>,逗号`、原文 `a"b
c` 经 `render_artifacts` 输出合法 RFC 4180 CSV（双引号加倍、原始 `&`/`<`/`>` 保留、零 `&#34;`/`&amp;`/`&lt;`/`&gt;`），manifest 登记 digest/size 与 CSV 实际字节一致；同用例验证 QUOTE/PROPOSAL HTML 对 `<script>alert("x")</script>` 仍执行 HTML 转义（`&lt;script&gt;`）。R1 M3 收口：`test_m3_disk_templates_load_with_version_binding_and_fail_closed`——磁盘 `src/pilot/web/templates/artifacts/` 5 文件齐备、`VERSION=="P2-TPL-1"`、磁盘渲染字节与内嵌回退逐字节一致；篡改 `VERSION=P2-TPL-999` 或缺 `manifest.json.j2` 均 fail-closed 503。 |
| **AC3 幂等与唯一** | **通过** | 集成 `test_generate_idempotency_same_key_replay_conflict_and_different_key`（同键重放 201 原响应体、同键异参 `409 idempotency_conflict`、不同键 200 同 manifest，三态下 `delivery_count`/文件集合/审计数零变化）；`test_generate_concurrent_same_key_and_different_keys`（双线程同键 `[201,201]` 同响应 + 恰 1 条幂等记录；双线程不同键 `{200,201}`、1 包 4 文件、恰 1 条 `artifact.generated`/`quote.delivered`，无死锁无重复文件）；DB 唯一约束 `uq_delivery_packages_quote_rev`/`uq_artifacts_quote_kind_format` 兜底由并发用例实证。R1 H1 收口：同用例新增 key_b 断言——不同键命中既有包 200 后 `idempotency_records` 中 `key_b` 行 `status_code==200` 且 `response_json` 非空，同键重放稳定 200（绝不 503）且仍 1 包 4 文件。 |
| **AC4 本地存储与防穿越** | **通过** | 单测 `test_object_key_for_builds_the_canonical_relative_path`/`test_validate_object_key_rejects_traversal_and_illegal_shapes`（`../`、绝对路径、反斜杠、段数、非法字符全拒）/`test_store_rejects_every_traversal_attempt`（7 种穿越一律 503 且零越界写入）；`test_store_staging_then_promote_is_atomic_and_clean`（`_staging/{package_id}/` → 整目录原子 rename → 4 文件 SHA-256 一致、staging 清空）；`test_store_read_formal_verifies_digest_and_tamper_fails_closed`/`test_store_read_formal_missing_file_is_service_unavailable`（篡改/缺失 503）；`test_store_discard_staging_and_formal_leave_no_residue`/`test_store_promote_refuses_to_overwrite_existing_formal_dir`；集成 `test_audit_failure_rolls_back_rows_files_and_retries`（DB 回滚后 `tmp_path` 下 **0 孤儿文件**）与 `test_download_fails_closed_when_disk_bytes_are_tampered_or_missing`；`object_key` 不写入响应/审计（`test_download_stream_headers_never_carry_paths_or_internal_ids`）。全部测试经 `tmp_path` 隔离 `PILOT_ARTIFACT_DIR`，`git status` 零污染。R1 M2 收口：`test_m2_generated_at_matches_manifest_exactly_and_promote_failure_cleans`——C01 生成后 DB `delivery_packages.generated_at`（ISO-Z）与 `manifest.json["generated_at"]` **逐微秒一致**（单一锁后 `clock_timestamp()` 采样）；注入 `idempotency.store` 在 promote 之后抛异常 → 503 且 victim 报价正式目录 0 孤儿文件/目录残留，恢复后同键重试 `201` 成功且新包双时钟仍一致。 |
| **AC5 授权下载 R6 实时鉴权** | **通过** | 集成 `test_c01_generate_snapshot_download_headers_digests_and_audits`（7 个响应头齐全：`Content-Type`/`Content-Length`/`Content-Disposition: attachment; filename="…"`/`X-Content-SHA256`/`X-Trace-ID`/`Cache-Control: no-store`/`X-Content-Type-Options: nosniff`；下载字节 SHA-256 == API digest == DB digest == 磁盘字节；每次成功恰 1 条 `artifact.downloaded` 且 details 精确 6 键）；`test_c07_cross_tenant_and_non_owner_generation_downloads_are_hidden`（未认证 401、非 sales 403、跨租户/非 owner 404 零泄露、拒绝不写审计）；`test_r6_revocation_role_change_and_transfer_block_replay_and_download`（停用/改岗/转 owner 后重放与下载全拒且不泄露缓存或字节）；Web 端 `test_w13_and_w11_w12_are_hidden_or_forbidden_for_other_principals`（W11/W12/W13 全链 401/403/404 HTML）；`test_w13_expired_quote_persists_expiry_and_answers_409`（409 + EXPIRED 先持久化）；`test_w13_superseded_legacy_artifact_is_not_downloadable`（409、不返回字节流、不写审计）。R1 H4 收口：`test_h4_assigned_reviewers_get_403_and_unassigned_get_404` + `test_c07_*` 修正断言——受派 `tech_1`/`fin_1` 调生成 **403 `forbidden`**（§2.3 受派审批人走审批端点），未受派 `pm_1`/`kb_1`/非 owner 销售/跨租户仍 **404 `not_found`**。R1 M1 收口：`test_m1_cancelled_artifact_download_is_state_conflict_without_bytes`（CANCELLED 下载 **409 `state_conflict`** 零字节零审计）、`test_m1_corrupted_snapshot_without_whitelisted_citations_fails_closed`（损坏快照空 citations → 生成 **503** 且 0 包 0 文件 0 占位）。 |
| **AC6 C01 回放与 `delivery_count`** | **通过** | `test_no_download_before_all_approvals`（路线图指定命名用例）：8% 双审报价在 DRAFT/IN_REVIEW（0 通过）/IN_REVIEW（仅 tech_1）三阶段生成均 `409 not_approved`、`delivery_packages`=0、`artifacts`=0、`delivery_count`=0 且不可下载；`fin_1` 通过进入 APPROVED 后未申请前仍 0，申请后变 1 且可授权下载。`test_c01_generate_snapshot_download_headers_digests_and_audits`：申请后 `delivery_count==1`、`quotes.status=="DELIVERED"`、`row_version==4`、4 artifact 固定顺序。Web `test_w11_approved_shows_request_form_with_hidden_bindings`（APPROVED 显示 `data-delivery-count="0"` 与生成表单）→ `test_w12_submit_redirects_to_w11_with_package_and_files`（提交后 `data-delivery-count="1"`、同键/异键重复提交均保持 1）。真机截图 [01-w11-blocked-before-approval.png](01-w11-blocked-before-approval.png)（`正式交付包数量 0`）与 [03-w11-formal-package-ready.png](03-w11-formal-package-ready.png)（`正式交付包数量 1`、4 文件清单）逐张目检证实。 |
| **AC7 C04 与 C07 回放** | **通过** | `test_c04_rejection_blocks_generation_and_artifacts`（tech 同意 + fin 驳回「需调整折扣」→ 生成 `409 quote_rejected`、0 交付；DELIVERED 修订 `409 state_conflict`）；`test_superseded_old_version_cannot_generate_or_download`（修订后旧版生成 412、旧版 artifact 下载 `409 version_superseded` 不返回字节流不写审计）；`test_c07_cross_tenant_and_non_owner_generation_downloads_are_hidden`（`t_other` 的 `sales_2` 访问生成/下载均 404 零文件名/金额泄露）；Web 端 `test_w11_shows_blockers_without_request_form_before_approval`（REJECTED 页面阻断且不泄露内部驳回理由）与 `test_w13_and_w11_w12_are_hidden_or_forbidden_for_other_principals`（跨租户三路由 404 HTML）。真机回放 C04 全程见 §3（驳回复现 + 新版重审通过）。 |
| **AC8 审计与幂等** | **通过** | `test_c01_generate_snapshot_download_headers_digests_and_audits`（`artifact.generated` 1 条精确 7 键、`quote.delivered` 1 条精确 4 键、`artifact.downloaded` 每次成功 1 条精确 6 键，全部 details 无路径/原话/理由，逐用例 `set(details)` 精确断言）；`test_audit_failure_rolls_back_rows_files_and_retries`（注入 `record_audit` 抛 `SQLAlchemyError` → `503 service_unavailable` `retryable=true`、DB 0 包/0 artifact/0 幂等占位/报价仍 APPROVED、磁盘 0 孤儿文件、恢复后同键 `201`）；幂等作用域 `(tenant,actor,'artifact.generate','/v1/quotes/{quote_id}/artifacts',quote_id,key)` 由 `test_generate_idempotency_*` 与 W12 同键重放实证（W12 幂等键作用域与 `/v1` 一致）；审计 `details` 白名单由 `audit.validate_details` fail-closed + 全部集成用例 `assert_details_whitelisted` 复核。 |
| **AC9 交付中心与交付模板（R7）** | **通过** | W11/W12/W13 页面路由复用 E09 应用用例（`generate_package`/`read_download`/`package_manifest`），零规则复制；`tests/integration/test_p2_web_t14.py` 10 条用例覆盖 §8.6.3 Context（`quote`/`package`/`artifacts`/`request_form`/`blockers`/`actor`/`csrf_token`/`flash`/`errors`）、W12 表单 4 隐藏域（`csrf_token`/`idempotency_key`/`revision`/`content_hash`）、CSRF 双提交（缺/错 403 HTML）、412 重渲染换发新 `idempotency_key`、成功 303 `?flash=delivery_generated`、4 文件清单表（文件名/kind/format/`size_bytes`/SHA-256/W13 链接）；真机 `uvicorn` + 无头 Edge C01–C04 全链走查并归档 6 张截图（§3/§4，逐张目检：真实 uvicorn 渲染、中文清晰、无错位、无 500、非 D07 原型）。 |
| **AC10 迁移与回归** | **通过** | `git diff --name-status origin/feat/w1-p0-p1...HEAD` 仅含 T14-BE 8 + T14-FE 5 + QA-T14 文件，零 `migrations/**`、零 `pyproject.toml`/`uv.lock`、零既有测试改动；`uv run --frozen alembic check` → `No new upgrade operations detected.`；全量套件 413 passed（P1/T10–T13 既有测试零回归）；未引入 PDF/S3/沙箱。 |

## 3. AC9 真机回放记录（真实 uvicorn + 无头 Edge，C01–C04 全链）

隔离环境：临时库 `pilot_t14_ui_<hex>`（建库 → `alembic upgrade head` → p1 seed 16 行 + p2 seed 9 行）+ 临时 `PILOT_ARTIFACT_DIR` + `uvicorn pilot.api.main:app` 随机空闲端口；演示账号来自 `fixtures/park.json`（`sales_1`/`tech_1`/`fin_1`/`sales_2`，租户 `t_demo`/`t_other`）。所有 `/web` 请求使用真实 HS256 JWT Cookie（`pilot_access_token`）+ CSRF 双提交；无头 Edge 无法预设 Cookie，截图阶段经本机回环一次性代理按 `?walkthrough_actor=` 注入对应角色 JWT（与 T13 同模式），W11 三个状态页为代理直接回放的 uvicorn 真实渲染字节（浏览器无法回放 POST，页面字节均为 uvicorn 产出）。

| 阶段 | 输入 / 命令 | 实测输出 |
|---|---|---|
| C03 缺 `site_readers` 拦截 | `GET /web/opportunities/OP-001/requirements`（Cookie，取 `csrf_token`/`if_match`）→ `POST intent=confirm`，`fields` 缺 `site_readers` | **HTTP 200** 重渲染 `requirements/edit.html`：缺项提示展示 `missing/ask_for=["site_readers"]`，不显示报价入口（E03 缺项 200 DRAFT，C03 口径） |
| C01 需求确认 | 同表单补 `fields.site_readers="80, 80, 80"` 重新确认 | **HTTP 303** → `…/requirements?flash=requirement_confirmed`；需求 CONFIRMED |
| E04/E05 | `POST /v1/opportunities/OP-001/matches`、`POST /v1/opportunities/OP-001/proposals`（Bearer） | 201（match 容量 12 控制器、proposal 4 行 K1 引用） |
| C02 超预算拦截 | `POST /v1/opportunities/OP-001/quotes`（5% 折扣，预算 360000）→ `can_submit=false`（gross 364990.00 > 预算）→ `POST /v1/quotes/{id}/reviews` | 创建 201 `DRAFT`、`over_budget_by=4990.00`；送审 **HTTP 409 `quote_blocked`**（报价超出预算，禁止送审），不产生轮次/任务/审计 |
| C01 8% 报价 | `POST /v1/quotes/{id}/revisions`（5% 草稿修订为 8%，`reason=按客户要求调整折扣`） | 201：V2 `gross_total=353464.00`、`content_hash` 64hex、V1 `SUPERSEDED` |
| C01 送审+双审 | `POST /reviews`（If-Match）→ tech_1/fin_1 各 `POST decisions approve`；期间 `GET /web/quotes/{id}/delivery` | 送审 201；仅 tech 通过时 W11 无生成表单（单审拦截）；双审后 quote `APPROVED` |
| C01 交付生成 | `GET /web/quotes/{id}/delivery`（取表单）→ `POST /web/quotes/{id}/artifacts`（Cookie+CSRF，4 隐藏域） | **HTTP 303** `Location: /web/quotes/{id}/delivery?flash=delivery_generated`；DB 1 包 4 件、quote `DELIVERED`、`row_version+1` |
| W13 真实下载 | 逐件 `GET /web/artifacts/{ART-id}/download`（Cookie） | 4 件全部 200，字节 SHA-256 与清单一致（quote.html 2831 B、proposal.html 2617 B、citations.csv 394 B、manifest.json 1498 B），原始字节存档 `samples/` |
| C07 跨租户 | `t_other` 的 `sales_2` 调 `POST /v1/quotes/{id}/artifacts` | **HTTP 404 `not_found`**（零文件名/金额泄露） |
| C04 驳回 | 新商机（E01 创建）→ 需求确认 → match/proposal → 8% 报价 → 送审 → tech_1 approve → fin_1 reject（`reason=需调整折扣`）→ 生成 | quote `REJECTED`；生成 **HTTP 409 `quote_rejected`**（报价已被驳回，请创建新版本）、0 包 0 件 |
| C04 新版重审 | `POST /v1/quotes/{id}/revisions`（10%，`reason=按财务意见调整`）→ 送审 → tech_1 + fin_1 双 approve | 修订 201（V2 DRAFT、旧轮次 CANCELLED）；重审 201；双 approve 200；quote 终态 `APPROVED` |

取证收尾：`uvicorn.terminate()`（进程退出确认）→ `DROP DATABASE pilot_t14_ui_<hex> WITH (FORCE)` → 复查 `pg_database` 无 `pilot_t14_ui_*`/`pilot_check_*` 残留、无 uvicorn 后台进程、临时 artifact 目录清理。

## 4. 真实页面截图（本目录 `.png`，均为真实 `uvicorn` 渲染 + 无头 Edge 截屏，1440×2400 全高视口，逐张高分辨率人工目检）

> H2 收口说明：本轮截图代理对全部路径（含 `/web/static/app.css`、`/web/static/app.js`）完整反向代理至 `uvicorn` 并原样透传上游 `Content-Type`（前一轮误将 `text/css` 改写为 `text/html`，浏览器在 nosniff 下拒绝样式表导致 4 张截图裸 HTML），并改用 1440×2400 视口消除 `02`/`03`/`06` 的下缘截断。以下目检均在全新隔离临时库 + 临时 `PILOT_ARTIFACT_DIR` 上完整重跑 C01–C04 后取证。

| 截图 | 目检结论 |
|---|---|
| [01-w11-blocked-before-approval.png](01-w11-blocked-before-approval.png) | `app.css` 已加载：左侧深色/浅色导航栏（商机列表高亮）、卡片边框、徽章 tag 齐备。sales_1 W11 交付中心（双审前）：页头状态 tag「草稿（未送审）」、黄色警示框「当前版本暂不可交付或下载 · 报价尚未送审，暂不可申请交付。」、报价快照卡含 353464.00 CNY/0.080000/PL-01/K1/P2-TPL-1/内容摘要/有效期、`正式交付包数量 0`、右栏「交付说明」与「安全提示」卡片完整，**无生成表单**。中文清晰、无错位、无 500。 |
| [02-w11-ready-to-generate.png](02-w11-ready-to-generate.png) | `app.css` 已加载：状态 tag「已批准」、报价快照卡 `正式交付包数量 0`、「待生成的正式交付文件（4 份）」预览表 4 行完整（quote.html/proposal.html/citations.csv/manifest.json 与内容说明）、右栏「生成正式交付包」表单卡与绿色主按钮**完整可见零裁切**（H2 修复项）。 |
| [03-w11-formal-package-ready.png](03-w11-formal-package-ready.png) | `app.css` 已加载：顶部绿色 flash 横幅「正式交付包已生成，共 4 份交付文件，可逐一授权下载。」、状态 tag「已交付」、`正式交付包数量 1`、「正式交付包 FORMAL」元数据（PKG-编号/生成时间 `2027-01-02T07:22:13.533211Z`/模板/价表/知识发布/内容摘要）、**完整的「交付文件（4 份）」清单表：全部 4 个文件名、类型（中文+原码）、格式、字节大小、完整 SHA-256 与全部 4 个下载按钮（下载报价单/实施方案/引用清单/文件清单）完全可见零截断**（H2 修复项）；生成时间与 [samples/manifest.json](samples/manifest.json) 的 `generated_at` **逐微秒一致**（R1 M2 单时钟修复实证）。 |
| [04-downloaded-quote-html.png](04-downloaded-quote-html.png) | W13 真实下载的 `quote.html`（SHA-256 与 [samples/quote.html](samples/quote.html) 一致）直接渲染：正式报价单含 4 行 SKU（READER 240/CTRL 12/PLATFORM 1/INSTALL 1）逐列金额、未税合计 340000.00/312800.00、税额合计（税率 0.130000）40664.00、含税总额 353464.00、预算 360000.00、折扣率 0.080000、PL-01/K1/P2-TPL-1/审批策略 P2-AP-1/内容摘要/有效期。目检确认零内部审批意见、零物理路径、零 `D1@1`。 |
| [05-downloaded-proposal-html.png](05-downloaded-proposal-html.png) | W13 真实下载的 `proposal.html`（SHA-256 与 [samples/proposal.html](samples/proposal.html) 一致）：实施方案含配置方案 4 行（数量依据 sum(site_readers)/sum(ceil(site_readers/20))/needs_platform/needs_install）、部署范围、配置依据（客户可见引用）仅 D1@2（K1·第 4 页第 2 段）与 D2@1（K1·第 2 页第 3 段），零 `D1@1`。 |
| [06-w04-delivered-status.png](06-w04-delivered-status.png) | `app.css` 已加载：左侧导航栏完整、sales_1 W04 商机详情（OP-001 三园区门禁项目）：商机摘要卡最新报价 `Q-… · v2 · DELIVERED`、右栏「报价与审批」状态 tag「已交付」、含税总额 353464.00 CNY、提示「报价已交付，可在交付中心下载 4 份正式交付文件。」、**「进入交付中心」入口按钮完整清晰可见零截断**（H2 修复项）、需求状态 CONFIRMED v2。 |

**4 份真实下载交付实物**（[samples/](samples/) 目录，W13 下载原始字节，供盲审核验；本轮全链重跑后刷新）：

| 文件 | 下载字节 | SHA-256（W13 下载原字节） | 核验 |
|---|---:|---|---|
| [samples/quote.html](samples/quote.html) | 2831 B | `ae508562b248a8042247e725f335dcfdd659a763effa9f670185d14f6d8dbe8e` | 与 manifest `files[0]` `sha256`/`size_bytes` 一致；UTF-8 无 BOM + LF |
| [samples/proposal.html](samples/proposal.html) | 2617 B | `48b651cea89eb250775d0f35e1c4953d3db91990a5d785a6f54bd62b714a6b4f` | 与 manifest `files[1]` 一致；零 `D1@1` |
| [samples/citations.csv](samples/citations.csv) | 394 B | `387476a747a311fd9c33635202da26958e49b610854af6a7872fbb4be7cdb7f1` | 与 manifest `files[2]` 一致；HTTP 下载字节为 RFC 4180 CRLF（394 B，表头精确、仅 D1@2/D2@1） |
| [samples/manifest.json](samples/manifest.json) | 1498 B | `ddb892a0ae6293e0f99d5fc17c3603f8d7c1afe1d68483cddeec8fd5a2e841ea` | `p2-manifest-v1`、`gross_total="353464.00"`、`generated_at="2027-01-02T07:22:13.533211Z"`（与截图 03 页面显示逐微秒一致）、`files` 仅 3 文件、`manifest_file` 无自身 digest |

> **`samples/citations.csv` 行尾统一口径（§4 与 §6 一致）**：HTTP 下载字节为 RFC 4180 CRLF 行尾（394 B，SHA-256 为上表原字节值，`test_w13_owner_downloads_all_four_files_with_headers_and_audits` 断言 `content` 以 CRLF 表头行开头）；入库样本受仓库 `.gitattributes`（`*.csv text eol=lf`）归一化为 LF（391 B），还原 CRLF 行尾后与 manifest `files[2].sha256` **逐字节一致**——§4 与 §6 采用同一表述，无自相矛盾。`quote.html`/`proposal.html`/`manifest.json` 为 UTF-8 无 BOM + LF，仓库内哈希与上表一致可直接复核。

## 5. 10 条必测命令精确输出（最终代码状态，退出码全部为 0）

> 执行前在进程内加载 `F:\study\opportunity-pilot\.env` 的 `PILOT_*` 变量；第 8 条同时设置 `PILOT_TEST_POSTGRES=1`。以下为最终汇合分支一次连续执行的实际输出：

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
  80 files already formatted

uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  exit=0
  Success: no issues found in 80 source files

uv run --frozen pytest -q -m "not postgres"
  exit=0
  259 passed, 160 deselected in 3.47s

$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q
  exit=0
  419 passed in 133.92s (0:02:13)

uv run --frozen alembic check
  exit=0
  No new upgrade operations detected.

uv run --frozen python -X utf8 scripts/verify_postgres.py
  exit=0
  160 passed, 259 deselected in 185.63s (0:03:05)
  隔离验证完成，临时数据库已清理。
```

**计数对比（证明新增覆盖且 T01–T13/T14-BE/T14-FE 零回归）**：

- 非 PostgreSQL 套件：202（T14-BE 基线）→ **259 passed**（+57 条交付单测，含 R1 H3/M3 新增 2 条），160 deselected。
- 全量套件：333（T14-BE 基线）→ **419 passed**（+86 条：57 单测 + 19 交付集成（含 R1 H1/H4/M1×2/M2 新增 4 条）+ 10 W11–W13 Web 集成），0 failed，0 warnings。
- `scripts/verify_postgres.py` 隔离临时库：131（T14-BE 基线）→ **160 passed**（+29 条 postgres 用例），临时库已清理。

## 6. 零警告 / 零孤儿 / 零污染核验（命令 8 执行前后）

- **开发库核验**（命令 8 前后各一次）：`users_total=6`、`tenants=['t_demo','t_other']`、`orphans=0`（memberships→users 左连接零孤儿）、业务表全 0 行（`quotes`/`quote_lines`/`review_rounds`/`review_tasks`/`review_decisions`/`delivery_packages`/`artifacts`/`audit_events`/`idempotency_records` 均为 0）、`pg_database` 无 `pilot_check_%`/`pilot_t14_%` 残留库（净增用户 = 0）。
- **无后台残留**：真机回放后复查无 `uvicorn` 进程残留；Edge 截图进程为前台短命进程，逐张退出。
- **零 `tmp/artifacts` 污染**：全部测试与真机回放的 `PILOT_ARTIFACT_DIR` 均指向 `tmp_path`/临时目录；`git status` 无任何 `tmp/`/`artifacts` 条目。
- **文件编码**：本目录 Markdown/HTML/JSON 均 UTF-8 无 BOM + LF；Python 测试文件 UTF-8 无 BOM + LF；`samples/citations.csv` 行尾口径与 §4 统一——HTTP 下载字节为 RFC 4180 CRLF（394 B），入库样本受 `.gitattributes`（`*.csv text eol=lf`）归一化为 LF（391 B），还原 CRLF 后与 manifest 登记的 SHA-256 逐字节一致。
- **pytest 输出**：全量套件 0 warnings、0 errors（419 passed 干净收尾）。

## 7. 相对链接完整性核验

本文件全部相对 Markdown 链接（到仓库根为 5 级 `../../../../../`）已用 Python 脚本逐一解析并检查目标文件存在，**0 断链**（每轮提交前重新核验；本轮覆盖 9 个文档/测试链接与 11 个证据文件链接）。

## 8. 未验证项、边界与回滚说明

- **不在 T14 范围且未验证**：PDF 渲染（P9 T45/T47）、S3/MinIO 与 OpenSandbox（P9 T46–T48）、飞书通知、检索/图谱真实引用（P5/P6）、客户签收与交付后事件、48h 过期以外的自动撤回。
- **替身与合成边界**：`PILOT_ARTIFACT_DIR` 本地目录为 S3 替身；`PL-01` 合成价表与演示有效期（OD-02 仍 OPEN）；`K1` 固定引用白名单（D1@2/D2@1 文本/页码/段落为合成常量）；测试 JWT 为本地临时签发（真实身份供应商/登录未接入）。
- **集成测试传输边界**：29 条集成用例通过 FastAPI `TestClient`（进程内真实 ASGI 栈）驱动；真机回放为单实例 `uvicorn` + 无头 Edge 本机回环，未覆盖多实例部署或跨地域时钟偏差（有效期判定均以数据库 `clock_timestamp()` 为准）；W11 三状态页经回环代理注入 Bearer 后由浏览器加载（代理原样转发 uvicorn 渲染字节）。
- **回滚方案**：本分支仅新增 QA 切片文件（1 个测试文件 + 本证据目录）并合入既有 T14-BE/T14-FE 提交；撤回只需 revert 本分支 QA 提交与合并提交，无需数据库回滚。若后续发现 T14-BE/T14-FE 实现与冻结契约偏差，按任务约束保留复现断言并回报主控返工，不在 QA 切片修改 `src/**`。

## 9. 实接 / 替身 / 待接入声明

- **实接**：真实 PostgreSQL 16（迁移 `0003_p2_sales_loop`）上 `delivery_packages`/`artifacts`/`quotes`/`quote_lines`/`review_rounds`/`review_tasks`/`review_decisions`/`idempotency_records`/`audit_events` 真实读写；真实 FastAPI ASGI 路由/中间件/异常处理与 JWT 实时成员鉴权（`/v1` 与 `/web` 双通道）；真实本地文件存储（原子 staging→promote、digest 校验、防穿越、失败清理）；真实 `uvicorn` + 无头 Edge 的 W11/W12/W13 全链真机走查与 6 张截图；6 列幂等、白名单审计与事务回滚（审计故障 503 + 零孤儿文件）；数据库 `clock_timestamp()` 懒过期（CCR-T12）与价表窗口。
- **替身**：本地 `PILOT_ARTIFACT_DIR` 目录为 S3 对象存储替身（P9 T46–T48 替换）；`PL-01` 合成价表与演示有效期（OD-02 待财务签认）；`K1` 固定引用白名单与文档内容（P5/P6 真实知识发布替换）；测试期临时签发的 HS256 JWT 与截图代理注入（无真实登录/身份供应商）。
- **待接入**：P3 异步任务与 SSE、P7 报表、P9 PDF/S3/沙箱、真实身份供应商与 SSO、生产高可用与真实客户数据（V1 明确不做正式合同签署/自动对外发送）。

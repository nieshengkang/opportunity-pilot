# T14-QA 第一阶段执行报告 · 2027-01-02（Wave 03 / P2 末项 · 后端交付包单测 + 真实 PostgreSQL 集成测试）

- **分支**：`feat/p2-t14-qa`（基于 `origin/feat/p2-t14-be` @ `c942c67f2a904019f7ed1ed013e8755925e9784f`，未创建 PR，等待 T14-FE 汇合后第二阶段统一创建）
- **Commit**：`aefc692`（已推送 `origin/feat/p2-t14-qa`）
- **新增文件（白名单内，仅 2 个）**：
  - `tests/unit/test_p2_delivery_unit.py` — **55 条**纯离线单测（零 PostgreSQL、零 HTTP）
  - `tests/integration/test_p2_delivery.py` — **15 条**真实 PostgreSQL 16 集成测试（全部 `@pytest.mark.postgres`，全部通过 fixture `monkeypatch.setenv("PILOT_ARTIFACT_DIR", tmp_path/artifacts)` 隔离文件存储）
- **合计新增 70 条用例**，未修改任何 `src/**`、既有测试、`migrations/**`、`pyproject.toml`、`uv.lock`、`docs/**`、`planning/**`、`scripts/**`、`compose.yaml`。
- **实接 / 替身 / 待接入**：真实 PostgreSQL 16（`0003_p2_sales_loop`）+ 真实 FastAPI ASGI 栈（TestClient 装载 `create_app(Settings(...))`，非 Mock 路由）+ 真实本地文件存储（pytest `tmp_path` 隔离目录）实接；K1 引用为合成替身常量（P5/P6 替换）、测试 JWT 本地临时签发替身（真实身份供应商待接入）；无阻塞待接入项。

---

## 1. 必测用例覆盖清单（逐条对齐 T14.md AC1–AC10）

### 1.1 `tests/unit/test_p2_delivery_unit.py`（55 条，零 PostgreSQL）

| 分组 | 覆盖点 | 用例 |
|---|---|---|
| 领域纯度（AST） | 全量 `src/pilot/domain/*.py` 零 `fastapi/pydantic/sqlalchemy/psycopg/starlette` 导入，顶层导入 ⊆ `{collections,dataclasses,decimal,enum,hashlib,json,typing,pilot}`；`delivery_render.py` 不引用 `pilot.web` 且 `TEMPLATE_VERSION=="P2-TPL-1"` | `test_domain_package_is_pure_python_without_framework_imports`、`test_delivery_render_stays_out_of_the_web_package` |
| 4 文件固定顺序（AC2/§8.1） | `ARTIFACT_SPECS` 精确 `(QUOTE,html,quote.html,text/html; charset=utf-8) → (PROPOSAL,html,proposal.html,…) → (CITATIONS,csv,citations.csv,…) → (MANIFEST,json,manifest.json,application/json; charset=utf-8)`；`render_artifacts` 输出同序、可 UTF-8 解码无 BOM | `test_artifact_specs_fix_the_four_files_in_frozen_order`、`test_render_artifacts_produces_the_four_files_in_fixed_order` |
| K1 白名单（AC2） | `visible_citations` 仅保留 `D1@2`/`D2@1`（绝无 `D1@1`）；缺任一白名单文档 fail-closed 返回空；非 list/非 dict/其他 release 拒绝 | `test_visible_citations_keep_only_the_k1_whitelist`、`test_visible_citations_fail_closed_when_a_whitelisted_document_is_missing` |
| RFC 4180 CSV（AC2/§8.5） | 表头精确 `release_id,document_id,title,page,paragraph,quote`、CRLF 行尾、UTF-8 无 BOM、`(release_id,document_id)` 升序；引号加倍、含逗号/引号/换行字段全引号包裹；正文无 `D1@1` | `test_citations_csv_bytes_rfc4180_header_order_and_crlf`、`test_citations_csv_bytes_doubles_quotes_and_quotes_special_fields` |
| `p2-manifest-v1`（AC2/§8.3） | `schema_version`/`status=FORMAL`/`gross_total="353464.00"` 2 位小数；`files` 仅列 3 个先渲染文件且 `sha256`/`size_bytes` 与实际字节一致；`manifest_file` 恰 4 键（无 `sha256`/`digest`）；`manifest_json_bytes` 键排序 + 2 空格缩进 + 尾换行 + 无 BOM | `test_build_manifest_schema_files_and_self_descriptor`、`test_format_gross_is_fixed_two_decimals`、`test_manifest_json_bytes_are_sorted_indented_and_newline_terminated` |
| `object_key` 校验（AC4/§8.4） | 规范 `{tenant}/{quote}/r{rev}/{filename}`；`../`、绝对路径、反斜杠、段数不符、`rev1` 段、非法字符（空格/`?`）全部 `ValueError`；空段/含 `/` 文件名拒绝；`r0` 通过形状校验（字符集口径） | `test_object_key_for_builds_the_canonical_relative_path`、`test_validate_object_key_rejects_traversal_and_illegal_shapes`、`test_object_key_segments_reject_empty_and_illegal_segments`、`test_object_key_accepts_contractual_shapes` |
| 状态映射（AC1/§2.4） | `APPROVED/DELIVERED→None`；`DRAFT/IN_REVIEW→not_approved`；`REJECTED→quote_rejected`；`EXPIRED→quote_expired`；`SUPERSEDED/CANCELLED→version_superseded`；未知状态 fail-closed `state_conflict` | `test_delivery_state_error_maps_frozen_statuses`、`test_delivery_state_error_fails_closed_on_unknown_status` |
| 渲染内容与安全（AC2/§8.5） | `quote.html` 含 C01 全部金额（353464.00/312800.00/40664.00/340000.00/360000.00/0.080000/0.130000/192000.00/176640.00/199603.20 等逐行）、`VECTOR_1`、`P2-TPL-1`、`PL-01`、`K1` 与 4 SKU；`proposal.html` 含 `D1@2`/`D2@1`/容量依据/零 `D1@1`；4 文件零内部审批意见/驳回理由/成本/`Bearer`/绝对路径/租户 id（manifest 元数据除外）；`<script>` 注入被 `autoescape=True` 转义为 `&lt;script&gt;`；渲染确定性（两次渲染字节相同）与 manifest digest 自洽 | `test_rendered_quote_html_carries_the_c01_snapshot`、`test_rendered_proposal_and_citations_carry_only_whitelisted_evidence`、`test_rendered_artifacts_never_leak_internal_or_sensitive_content`、`test_render_escapes_script_injection_with_autoescape`、`test_render_is_deterministic_and_digests_match_manifest`、`test_render_manifest_places_its_own_digest_nowhere` |
| 模板版本 fail-closed（§8.2） | `_fail_closed_template("P2-TPL-2")` → 503 `service_unavailable` `retryable=true`；`P2-TPL-1` 通过 | `test_template_version_mismatch_is_refused`、`test_wrong_quote_template_version_never_renders_at_the_use_case_boundary` |
| `ArtifactStore`（AC4，`tmp_path`） | staging→promote 原子落盘（4 文件字节 SHA-256 一致、staging 清空）；`read_formal` 摘要一致通过、篡改字节/文件缺失 503；`../`、绝对路径、反斜杠、段数不符一律 503 且零越界写入；`discard_staging`/`discard_formal` 彻底清理；promote 拒绝覆盖既有正式目录且原字节不变 | `test_store_staging_then_promote_is_atomic_and_clean`、`test_store_read_formal_verifies_digest_and_tamper_fails_closed`、`test_store_read_formal_missing_file_is_service_unavailable`、`test_store_rejects_every_traversal_attempt`（7 参数）、`test_store_discard_staging_and_formal_leave_no_residue`、`test_store_promote_refuses_to_overwrite_existing_formal_dir`、`test_store_staging_writes_survive_and_read_back_byte_exact`、`test_digest_of_matches_domain_content_hash_for_bytes` |

### 1.2 `tests/integration/test_p2_delivery.py`（15 条，真实 PostgreSQL 16 + 真实 FastAPI 栈）

| 用例 | 覆盖（AC） |
|---|---|
| **`test_no_download_before_all_approvals`**（路线图指定命名用例，AC5/AC6） | 8% 双审报价在 `DRAFT`、`IN_REVIEW`（0 通过）、`IN_REVIEW`（仅 `tech_1` 通过、`fin_1` 仍 `PENDING`）三阶段 `POST /v1/quotes/{id}/artifacts` 均 `409 not_approved`；`delivery_packages`=0、`artifacts`=0、`artifact.generated`/`quote.delivered`/`artifact.downloaded` 审计全 0、磁盘无 staging 残留；`fin_1` 通过进入 `APPROVED` 后未申请前 `delivery_count==0`；申请后 `delivery_count==1` 且首个 artifact 可授权下载（`200`，字节数与登记一致，恰 1 条 `artifact.downloaded`） |
| `test_c01_generate_snapshot_download_headers_digests_and_audits`（AC1/AC2/AC3/AC4/AC5/AC6） | 双审通过后销售申请 `201`；`delivery_count==1`、`quotes.status=="DELIVERED"`、`row_version==4`；`artifacts` 精确 4 件固定顺序/`content_type`/`FORMAL`/`object_key` 前缀 `{tenant}/{quote}/r1/`；`PackageManifest` 逐字段（package_id/status/revision/content_hash=VECTOR_1/template_version/price_version/release_id/approval_policy_version/generated_at Z/artifacts 顺序/download_url）；逐一 `GET /v1/artifacts/{id}/download` 全部 7 个响应头（`Content-Type`/`Content-Length`/`Content-Disposition: attachment; filename="…"`/`X-Content-SHA256`/`X-Trace-ID`/`Cache-Control: no-store`/`X-Content-Type-Options: nosniff`）且下载字节 SHA-256 == API `digest` == DB `artifacts.digest` == 磁盘字节；`quote.html` 逐分包含全部 C01 金额/4 SKU/`content_hash`/`P2-TPL-1`/`PL-01`/`K1`，零内部审批备注/驳回理由/绝对路径/其他租户信息/`D1@1`；`proposal.html` 含 `D1@2`/`D2@1` 引用与容量依据（零 `D1@1`）；`citations.csv` 表头 + `D1@2`/`D2@1` 行序正确（零 `D1@1`）；`manifest.json` 合法 JSON == DB `delivery_packages.manifest`、`schema_version=="p2-manifest-v1"`、3 文件 SHA-256/字节数与实测一致、`manifest_file` 无自身 digest；审计：`artifact.generated` 1 条（精确 7 键白名单 details）、`quote.delivered` 1 条（精确 4 键）、`artifact.downloaded` 4 条（每次成功 1 条、精确 6 键、无物理路径/原话/理由）；全库审计 details 无 `\`、`../`、`需调整折扣` |
| `test_generate_idempotency_same_key_replay_conflict_and_different_key`（AC3/§6.1） | 同键同参重放 → `201` 原响应体（逐字节同 JSON）、`delivery_count` 仍 1、磁盘文件集合与审计总数零变化；同键异参 → `409 idempotency_conflict`；不同键再次申请同一已交付版本 → `200` 同一 `PackageManifest`、`delivery_count` 仍 1、无新文件/无新审计、`artifact.generated`/`quote.delivered` 各恰 1 条 |
| `test_generate_concurrent_same_key_and_different_keys`（AC3/§5.3 #9） | 双线程同键并发生成（Barrier）→ `[201,201]` 同响应体、1 包 4 文件、幂等记录恰 1 条且 `status_code=201`；双线程不同键并发（另一报价）→ `{200,201}` 同 manifest、各自 `delivery_count==1`、恰 1 条 `artifact.generated` + 1 条 `quote.delivered`（无死锁、无重复文件） |
| `test_c04_rejection_blocks_generation_and_artifacts`（AC1/AC4/AC6） | C04（`tech_1` 同意、`fin_1` 驳回「需调整折扣」）→ 生成 `409 quote_rejected`、`delivery_count==0`、`artifacts==0`、无生成审计、幂等零占位；已交付 `DELIVERED` 报价修订 → `409 state_conflict` 且状态保持 `DELIVERED` |
| `test_superseded_old_version_cannot_generate_or_download`（AC4/AC7） | V1 `APPROVED` 后修订出 V2 → V1 `SUPERSEDED`/`superseded_by_rev=2`；旧版参数生成 → `412 version_mismatch`、0 行；DB 模拟旧版 `FORMAL` artifact 后销售下载旧版 → `409 version_superseded`、不返回字节流（`legacy-bytes` 不在响应中）、不写 `artifact.downloaded` |
| `test_c07_cross_tenant_and_non_owner_generation_downloads_are_hidden`（AC4/AC7） | `t_other` 的 `sales_2` 生成与下载 → 均 `404 not_found`（响应零文件名/金额泄露、`other` 租户 id 不出现）；同租户非 owner 销售 → 生成/下载均 `404`；非 sales 角色（`tech_1`/`fin_1`/`pm_1`/`kb_1`）→ 生成 `404`、下载 `403 forbidden`；未认证 → 生成/下载均 `401`；全程 `delivery_count` 不变、无下载审计 |
| `test_r6_revocation_role_change_and_transfer_block_replay_and_download`（AC5/R6） | 成员停用后：重放旧幂等键生成 → `403 forbidden`（缓存永不旁路），下载已生成 artifact → `403` 且响应无文件字节；改岗 `sales→finance` 后：重放 → `404`、下载 → `403`；商机转给同事后：旧 owner 重放 → `404`、下载 → `403/404`；恢复后 owner 正常下载，恰 2 条成功下载审计（同事 1 + owner 1），全部拒绝零审计 |
| `test_validity_expiry_blocks_generate_and_persists_expired_with_no_files`（AC1/AC4/CCR-T12） | `APPROVED` 报价 `valid_until` 过期 → 生成 `409 quote_expired`；库内持久化 `EXPIRED` + `quote.expired` 审计 1 条（`cause="quote_validity"`）；0 包/0 文件/0 幂等占位/磁盘零残留；二次生成仍 `409` 且不重复写过期审计 |
| `test_delivered_quote_lazy_expiry_blocks_download_and_persists_once`（AC1/AC4/CCR-T12） | `DELIVERED` 报价过期后下载 → `409 quote_expired`、持久化 `EXPIRED` + `quote.expired` 审计恰 1 条；二次下载幂等不重复写审计、不写 `artifact.downloaded` |
| `test_price_window_expiry_blocks_generate_and_download_and_recovers`（AC1/AC4/R3） | `PL-01` 窗口过期 → 生成 `409 price_expired`（0 文件、0 幂等占位、报价状态不变）；已交付报价在窗口过期时下载 → `409 price_expired`、无下载审计；恢复窗口后同键重试 `201` 成功、已交付报价下载恢复 `200` |
| `test_generate_preconditions_revision_hash_and_key`（AC1/§6.1/§2.5） | `revision` 不符 → `412 version_mismatch`；`content_hash` 不符 → `412 content_hash_mismatch`；缺 `Idempotency-Key` → `422 ["idempotency-key"]`；非法 key（空格+换行）→ `422 ["idempotency-key"]`；额外字段 → `422 ["request"]`（extra=forbid）；`content_hash` 非 64hex → `422`；全程 0 行/0 审计/报价保持 `APPROVED`，随后同 body 携新键正常 `201` |
| `test_audit_failure_rolls_back_rows_files_and_retries`（AC8/§7.4） | 注入 `pilot.application.audit.record_audit` 抛 `SQLAlchemyError` → `503 service_unavailable`（`retryable=true`、内部错误文本不回显）；DB 0 包/0 artifact/0 幂等占位/报价保持 `APPROVED` `row_version==3`；`tmp_path` 下 **0 孤儿文件**（无 `quote.html`/`manifest.json`/正式目录残留）；恢复后同键重试 `201` 成功且幂等记录 `response_json` 与响应一致 |
| `test_download_fails_closed_when_disk_bytes_are_tampered_or_missing`（AC4/AC5） | 篡改磁盘 `quote.html` 字节后下载 → `503 service_unavailable`（不返回篡改内容、不写下载审计）；删除 `proposal.html` 后下载 → `503`；未篡改的 `citations.csv` 仍 `200` 且 SHA-256 与登记一致、恰 1 条下载审计 |
| `test_download_stream_headers_never_carry_paths_or_internal_ids`（AC4/AC5） | `manifest.json` 下载 `Content-Disposition: attachment; filename="manifest.json"`；响应体不含 `PILOT_ARTIFACT_DIR` 绝对路径、不含 `tmp`、不含 `object_key`；三个客户可见文件响应零租户 id/路径泄露；manifest 响应体与磁盘字节逐字节一致 |

## 2. 10 条必测命令精确结果（最终提交 `aefc692`，退出码全 0、0 warnings）

执行前在进程内加载 `F:\study\opportunity-pilot\.env` 的 `PILOT_*` 变量（未复制入仓、未打印凭据）；命令 8 同时设置 `PILOT_TEST_POSTGRES=1`：

```text
python -I -B -X utf8 scripts/check_project.py
  exit=0
  校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项

uv lock --check
  exit=0
  Resolved 42 packages in 1ms

uv sync --frozen --group dev
  exit=0
  Checked 41 packages in 6ms

uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  exit=0
  All checks passed!

uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  exit=0
  79 files already formatted

uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  exit=0
  Success: no issues found in 79 source files

uv run --frozen pytest -q -m "not postgres"
  exit=0
  257 passed, 146 deselected in 2.64s

$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q
  exit=0
  403 passed in 111.52s (0:01:51)

uv run --frozen alembic check
  exit=0
  No new upgrade operations detected.

uv run --frozen python -X utf8 scripts/verify_postgres.py
  exit=0
  146 passed, 257 deselected in 111.95s (0:01:51)
  隔离验证完成，临时数据库已清理。
```

**计数对比（证明新增覆盖且 T01–T13 零回归）**：

- 非 PostgreSQL 套件：202（T14-BE 基线）→ **257 passed**（+55 条新增单测），146 deselected。
- 全量套件：333（T14-BE 基线）→ **403 passed**（+70 条新增：55 单测 + 15 条 `@pytest.mark.postgres` 集成），0 failed。
- `scripts/verify_postgres.py` 隔离临时库：131（T14-BE 基线）→ **146 passed**（+15 条），257 deselected；临时库已清理。

## 3. 零警告 / 零孤儿 / 零污染实测（命令 8 执行后）

- **开发库核验**（全量套件 + `verify_postgres.py` 后实测）：`users_total=6`、`tenants=['t_demo','t_other']`、`orphans=0`（memberships→users 左连接零孤儿、非种子用户 0）、业务表全 0 行（`artifacts=0, delivery_packages=0, quotes=0, quote_lines=0, review_rounds=0, review_tasks=0, review_decisions=0, proposals=0, product_matches=0, requirements=0, audit_events=0, idempotency_records=0`）、`pg_database` 无 `pilot_check_%` 临时库残留（净增用户 = 0）。
- **git status 零污染**：`tmp/` 目录在工作区根本不存在（`PILOT_ARTIFACT_DIR` 全部落在 pytest `tmp_path`）；`git status` 仅含 2 个新增测试文件与检出时携带的他人工作区噪音（`docs/figures/*.json`、`planning/issues/P*.md`、`scripts/*.bat` 的既有未暂存改动，与本任务无关、未纳入提交）。
- **文件编码**：两文件 UTF-8 无 BOM + LF（`file` 识别 UTF-8 text、0 个 CRLF 行、无 BOM 头 `EF BB BF`）。
- **pytest 输出**：全量套件 0 warnings、0 errors（403 passed 干净收尾）。

## 4. T14-BE 契约偏差与缺陷核对结论

**未发现任何需要返工的契约偏差或缺陷。** 核对要点（全部实测通过）：

1. §2.2.10 生成/下载两端点的权限矩阵（sales owner 之外的 404/403/401 语义、R6 实时鉴权顺序）与冻结契约一致；
2. 错误码精确映射：`not_approved`/`quote_rejected`/`quote_expired`/`price_expired`/`version_superseded`/`version_mismatch`/`content_hash_mismatch`/`idempotency_conflict`/`state_conflict`/`unauthorized`/`forbidden`/`not_found`/`service_unavailable` 全部命中契约 §2.4；
3. 一版一包 4 文件、固定顺序、`content_type`、`object_key` 布局与 §8.1/§8.4 逐字一致；
4. `quote.html`/`proposal.html`/`citations.csv`/`manifest.json` 内容与 §8.5 Context 白名单一致，零 `D1@1`、零内部数据、零路径泄露；
5. 幂等三态（同键重放 201 缓存 / 同键异参 409 / 不同键 200）与并发唯一性（§5.3 #9、§6.1）符合；
6. CCR-T12 懒过期：EXPIRED + `quote.expired` 审计先提交、409 后答、幂等占位随调用方事务回滚、二次判定不重复写审计；
7. AC8 审计故障：DB 行/幂等占位/磁盘字节全回滚，零孤儿文件，同键恢复重试成功；
8. 审计 `details` 全程白名单键（逐用例断言 `set(details)` 精确键集合）。

已知边界（与 T14-BE 报告 §6 一致，非缺陷）：`read_download` 整体读入内存后返回（本地演示规模 ≤ 数十 KB；契约 §8.4 建议 64KiB 流式，T14-FE 汇合切片再评估）；`delivery_render` 模板为应用层内嵌 Jinja2 字面量（磁盘模板归 T14-FE，需同步 `TEMPLATE_VERSION` 校验点）。

## 5. 实接 / 替身 / 待接入声明（一行）

**实接**：真实 PostgreSQL 16（迁移 0003）上的 `delivery_packages`/`artifacts`/`quotes`/`quote_lines`/`review_rounds`/`review_tasks`/`review_decisions`/`idempotency_records`/`audit_events` 真实读写、真实 FastAPI ASGI 路由/中间件/JWT 鉴权、真实本地文件存储（pytest `tmp_path` 隔离 `PILOT_ARTIFACT_DIR`）与原子 staging→promote、真实事务回滚（审计故障 503 + 零孤儿文件）；**替身**：K1 合成引用常量（D1@2/D2@1 文本/页码/段落，P5/P6 替换）、S3 对象存储以本地目录替身（P9 T46–T48）、测试 JWT 本地临时签发（真实身份供应商待接入）、演示价表/有效期窗口（OD-02）；**待接入**：T14-FE W11–W13 页面（第二阶段汇合后联测）、P3 异步/SSE、P5/P6 真实知识发布与检索、真实 S3/沙箱。

## 6. 第二阶段待办（本阶段未做，按主控指令续跑）

- 汇合 `origin/feat/p2-t14-fe` 后补齐 `src/pilot/web/**` W11–W13 集成测试（交付中心、W12 表单、W13 页面侧下载）；
- 隔离库启动真实 `uvicorn` + 无头 Edge 跑通 C01–C04 全链，归档截图 + 交付 HTML 实物 + `VERIFICATION.md` 至 `planning/progress/2027-01-02/p2/T14/`；
- 创建 PR #7（第一阶段按指令未创建）。

# PR #8 / T14 返工第二轮异源独立盲审报告（R2 · 只读）

- **审查对象**：PR #8（分支 `feat/p2-t14`，HEAD `d89f14594c2dbb273e40ebcd5076f0b741437e6b`，基准 `feat/w1-p0-p1`，相对 T14 前基线 `5051969` 与初版 PR #7 `2567b1f`）
- **审查方式**：异源独立盲审 R2（只读隔离 worktree `C:\Users\Lenovo\orca\workspaces\opportunity-pilot\t14-blind-review-r2`，零仓库文件修改，未执行 `gh pr merge`/`git merge`/`git commit`；远端 CI 仅单次快照查询）
- **审查时间**：2027-01-02
- **合并建议**：**`Ready to Merge`**（**0 Blocking / 0 High / 0 Medium**；R1 全部 7 项缺陷 `H1–H4` / `M1–M3` 均已逐条闭环验证通过，全量 32 文件 / PR #8 增量 19 文件白名单零越界，全套 10 条必测命令全绿且 **0 warnings**，时点 A/B/C 本机开发库 `users_total=6 / orphans=0` 零泄漏，远端 CI 双任务 `SUCCESS`）

---

## 一、一句话结论与分级统计

PR #8 返工提交（`df20792` + `3ef7269` + `14dac8d` + `d89f145`）已彻底关闭 [BLIND-REVIEW-PR7-R1.md](BLIND-REVIEW-PR7-R1.md) 提出的全部 7 项问题（4 High / 3 Medium）及 QA 联调期间发现的 `.html.j2` 双后缀转义与下载专用 409 状态码问题，无新增回归；T14 累计 32 个白名单文件（含 PR #8 增量 19 个文件）零越界、Git Blob 编码与 6 张重制 PNG 截图高分辨率目检合规，10 条必测命令（419 条测试 + 隔离库 160 条测试与迁移升/降/复升）全通过且 0 warnings，开发库洁净度完全保持，远端 CI 与 HEAD 一致全绿，建议 **`Ready to Merge`**（合入后覆盖 PR #7 初版带入远端 `feat/w1-p0-p1` 的 R1 缺陷）。

| 级别 | 数量 | 条目摘要 |
|---|---:|---|
| **Blocking** | **0** | 无（无越界修改、无 AB-BA 死锁、无租户隔离击穿、无测试失败或孤儿数据/文件残留） |
| **High** | **0** | 无（R1 `H1`、`H2`、`H3`、`H4` 均已彻底关闭） |
| **Medium** | **0** | 无（R1 `M1`、`M2`、`M3` 均已彻底关闭） |
| **Passed** | **20** | 32 文件全量白名单 & 19 文件 PR #8 增量零越界、26 个文本 Git Blob 全 UTF-8 无 BOM + LF、6 张 PNG 均 1440×2400 且真实加载 `app.css` 无截断、R1 7 项（`H1–H4`/`M1–M3`）逐行代码与单测/集成回归闭环、领域层 9 文件 AST 零框架导入、4 份 `samples/` 独立 SHA-256 互验一致（`citations.csv` 还原 CRLF 后一致）且零泄露含合成规则声明、`VERIFICATION.md` 28 条相对链接 0 断链、全套 10 条必测命令全 `0` 退出（`419 passed, 0 warnings`）、时点 A/B/C 开发库 `users_total=6 / orphans=0` 零残留、`tmp/artifacts` 不存在、远端 CI 双任务 `SUCCESS` |

> 另附 **3 项非阻塞 Low 观察**（见 §7），均不构成合入阻塞。

---

## 二、R1 全部 7 项（`H1–H4` / `M1–M3`）逐条关闭核验表

对照 [BLIND-REVIEW-PR7-R1.md](BLIND-REVIEW-PR7-R1.md) 与 PR #8 增量 diff（`2567b1f..d89f145`，19 个文件）：

| R1 编号 | 原级别 | 核验状态 | 逐行代码、截图与独立复跑闭环依据 |
|---|---|---|---|
| **H1** | High | **已彻底关闭** | `src/pilot/application/delivery.py:360-378`：命中 `existing = _formal_package(...)` 返回 200 前显式调用 `idempotency.store(conn, actor, operation=_GENERATE_OPERATION, route=_GENERATE_ROUTE, resource_id=quote_id, key=idempotency_key, status_code=200, body=body)`，不再遗留 `status_code=NULL` 占位行。集成测试 `tests/integration/test_p2_delivery.py::test_generate_idempotency_same_key_replay_conflict_and_different_key` 已补充校验 `idempotency_records` 中 `key_b` 行 `status_code == 200` 且 `response_json` 非空、同键二次重放稳定返回 200。 |
| **H2** | High | **已彻底关闭** | 6 张 PNG 均经高分辨率 `read_file` 人工目检确认（详见 §5）：`01`/`02`/`03`/`06` 完整加载 `app.css`（导航栏、徽章、表单、警示框布局正常），`1440×2400` 全高视口无下缘裁切；`02` 展示完整「生成正式交付包」主按钮，`03` 展示完整「交付文件（4 份）」清单表（4 文件名/SHA-256/4 个下载按钮）且 `生成时间 2027-01-02T07:22:13.533211Z` 与 `samples/manifest.json` 逐微秒一致，`06` 展示完整「进入交付中心」入口按钮，与 `VERIFICATION.md` §4 描述完全吻合。 |
| **H3** | High | **已彻底关闭** | `src/pilot/application/delivery_render.py:179-188, 283-291`：`CITATIONS` 直接由 `delivery.citations_csv_bytes(citations)` 纯函数直出 RFC 4180 字节、`MANIFEST` 由 `delivery.manifest_json_bytes(manifest)` 直出 JSON，不经 HTML 转义；HTML 渲染改用显式后缀判定 `_autoescape_html`（覆盖 `.html.j2` 双后缀，解决 `select_autoescape` 不匹配 `.j2` 导致的 XSS 转义失效）。单测 `tests/unit/test_p2_delivery_unit.py::test_h3_render_artifacts_keeps_csv_rfc4180_and_html_escaped` 验证含 `"` / `,` / `&` / `<` / `>` / CRLF 的引用无 HTML 实体污染，且 `<script>` 在 HTML 产物中被转义为 `&lt;script&gt;`。 |
| **H4** | High | **已彻底关闭** | `src/pilot/application/delivery.py:269-280`：在 `idempotency.reserve` 之前的实时鉴权门禁中，当 `actor.role in states.REVIEWER_ROLES` 且同租户 `review_tasks` 存在该 `quote_id` 受派给 `actor.user_id` 的任务行时抛出 `forbidden()`（403），其余非 `sales` 角色与非 owner 返回 `not_found()`（404），与契约 §2.3 及 T12/T13 对齐。新增集成测试 `tests/integration/test_p2_delivery.py::test_h4_assigned_reviewers_get_403_and_unassigned_get_404` 并同步校准 `test_c07_*` 断言，全部通过。 |
| **M1** | Medium | **已彻底关闭** | ① `src/pilot/application/delivery.py:805-813`：`read_download` 改为仅放行 `{APPROVED, DELIVERED}` 白名单，保留 §2.2.10 第 4 步专用状态码（`SUPERSEDED→version_superseded`、`REJECTED→quote_rejected`、`EXPIRED→quote_expired`、`DRAFT`/`IN_REVIEW`→`not_approved`），`CANCELLED` 及任何未知状态统一回落 `state_conflict`（409）；<br>② `src/pilot/application/delivery.py:420-426`：`generate_package` 检查 `if not citations: raise unavailable()`（503），对缺失 K1 白名单文档的损坏快照 fail-closed。集成测试 `test_m1_cancelled_artifact_download_is_state_conflict_without_bytes` 与 `test_m1_corrupted_snapshot_without_whitelisted_citations_fails_closed` 均已通过。 |
| **M2** | Medium | **已彻底关闭** | ① `src/pilot/application/delivery.py:502-560`：将 `artifact_store.promote(staging, object_root)`、包回读与 `idempotency.store` 全部纳入同一 `try...except` 清理块，失败调用 `discard_formal(object_root)` + `discard_staging(package_id)`；<br>② `delivery.py:513, 608, 626`：`_insert_delivery_rows` 显式写入同一锁后 `db_now`（`clock_timestamp()`）至 `delivery_packages.generated_at`，消除与 `manifest.json["generated_at"]` 的 17ms 双时钟漂移；<br>③ `delivery.py:465, 577-582`：`_proposal_lines_payload` 直接复用已查询 `proposal_row["lines"]`，删除未使用的 `_DOWNLOAD_AUDIT_CHUNK` 常量。单测/集成 `test_m2_generated_at_matches_manifest_exactly_and_promote_failure_cleans` 实测通过。 |
| **M3** | Medium | **已彻底关闭** | ① FE 提交 `3ef7269` 已按 §8.1 落盘 `src/pilot/web/templates/artifacts/{VERSION,quote.html.j2,proposal.html.j2,citations.csv.j2,manifest.json.j2}` 共 5 个文件，`VERSION` 为 `P2-TPL-1`；BE `delivery_render.py:39-41, 171-176, 191-223` 在目录存在时强制校验 4 个 `.j2` 文件齐全且 `VERSION == TEMPLATE_VERSION == expected_template_version`，任一缺失或篡改返回 503 fail-closed；单测 `test_m3_disk_templates_load_with_version_binding_and_fail_closed` 验证仓库磁盘模板渲染字节与内嵌回退逐字节一致，篡改/缺文件均 503；<br>② [VERIFICATION.md](VERIFICATION.md#L88) 与 §6（[L148](VERIFICATION.md#L148)）已统一 `citations.csv` HTTP 下载 CRLF 与仓库 `.gitattributes` 归一化 LF 表述，消除矛盾。 |

---

## 三、白名单、Git Blob 编码与领域纯度核验

- **全量 T14 范围**（`git diff --name-status 5051969...d89f145`）：精确 **32 个文件**（`T14-BE 8` + `T14-FE 10` + `QA-T14 14`），零触碰 `migrations/**`、`pyproject.toml`、`uv.lock`、既有 P1/T10–T13 测试、`docs/**`、`AGENTS.md`、`.ai/**`、`WORK_STATE.md`、`planning/ISSUE_CATALOG.csv`、`planning/issues/**`、`planning/UI_ROUTES.csv`、`design-system/**`、`fixtures/**`、`scripts/**`、`compose.yaml`。
- **PR #8 增量范围**（`git diff --name-status 2567b1f..d89f145`）：精确 **19 个文件**（BE `delivery.py`/`delivery_render.py` 2 + FE `templates/artifacts/*` 5 + QA `test_p2_delivery_unit.py`/`test_p2_delivery.py` 2 + `VERIFICATION.md` 1 + 6 张 PNG 6 + `samples/{quote.html,proposal.html,manifest.json}` 3）。
- **Git Blob 编码校验**（直接读取 `d89f145` Git 对象，排除 Windows `autocrlf` 干扰）：26 个文本 Blob `bad_text_blobs=[]`（全部 UTF-8 无 BOM + 纯 LF）；6 个 PNG Blob 均为合法 `\x89PNG\r\n\x1a\n` 签名，IHDR 像素尺寸全部为 `1440×2400`。
- **`VERIFICATION.md` 相对链接**：解析全部 **28 条**相对 Markdown 链接，`broken=[]`（**0 断链**）。
- **领域层纯度 AST 扫描**：扫描 `src/pilot/domain/*.py` 共 **9 个文件**，`fastapi`/`pydantic`/`sqlalchemy`/`psycopg`/`starlette`/`jinja2` 导入数均为 **0**。

---

## 四、4 份 `samples/` 独立 SHA-256 与内容脱敏互验表

直接从 `git cat-file -p d89f145:planning/progress/2027-01-02/p2/T14/samples/*` 逐字节重算并交叉核验：

| 样本文件 | `manifest.json` 登记大小 | 实算 Git Blob 大小 | `manifest.json` 登记 SHA-256 | 独立实算 SHA-256 | 内容脱敏与合规结论 |
|---|---:|---:|---|---|---|
| `quote.html` | 2,831 B | 2,831 B | `ae508562b248a8042247e725f335dcfdd659a763effa9f670185d14f6d8dbe8e` | `ae508562b248a8042247e725f335dcfdd659a763effa9f670185d14f6d8dbe8e` | **完全一致**；含 C01 合成金额（`353464.00`、`312800.00`、`40664.00`、`0.080000`、`0.130000` 等，属演示合成规则，`OD-02` 待签认）；含「演示有效期/合成规则，非真实财务政策」声明；零泄露 |
| `proposal.html` | 2,617 B | 2,617 B | `48b651cea89eb250775d0f35e1c4953d3db91990a5d785a6f54bd62b714a6b4f` | `48b651cea89eb250775d0f35e1c4953d3db91990a5d785a6f54bd62b714a6b4f` | **完全一致**；仅含 `D1@2`/`D2@1`，零 `D1@1`；含「演示有效期/合成规则，非真实财务政策」声明；零泄露 |
| `citations.csv` | 394 B | 391 B（LF）/ **394 B（还原 CRLF）** | `387476a747a311fd9c33635202da26958e49b610854af6a7872fbb4be7cdb7f1` | **还原 CRLF：`387476a747a311fd9c33635202da26958e49b610854af6a7872fbb4be7cdb7f1`** | **还原 CRLF 后完全一致**（受仓库 `.gitattributes` `*.csv text eol=lf` 归一化）；仅 `D1@2`/`D2@1`，零 `D1@1` |
| `manifest.json` | （无自身 digest） | 1,498 B | （`manifest_file` 无 digest） | `ddb892a0ae6293e0f99d5fc17c3603f8d7c1afe1d68483cddeec8fd5a2e841ea` | **完全一致**；`schema_version="p2-manifest-v1"`，`generated_at="2027-01-02T07:22:13.533211Z"` 与截图 03 逐微秒一致，`files` 仅 3 项，零敏感路径或令牌 |

---

## 五、6 张重制 PNG 截图高分辨率逐张目检记录（1440×2400）

| 截图 | 视觉目检所见事实 | 结论 |
|---|---|---|
| [01-w11-blocked-before-approval.png](01-w11-blocked-before-approval.png) | `app.css` 完整加载；左侧导航、状态标签「草稿（未送审）」、黄色警示框「当前版本暂不可交付或下载 · 报价尚未送审，暂不可申请交付。」、报价快照（`353464.00 CNY`、`0.080000`、`PL-01`、`K1`、`P2-TPL-1`、`正式交付包数量 0`）、右栏交付说明与安全提示、页脚 `OD-02` 合成演示声明完整清晰，无生成表单。 | **通过** |
| [02-w11-ready-to-generate.png](02-w11-ready-to-generate.png) | `app.css` 完整加载；「已批准」、`正式交付包数量 0`、「待生成的正式交付文件（4 份）」四行表、右栏绿色主按钮「生成正式交付包」完整无裁切。 | **通过** |
| [03-w11-formal-package-ready.png](03-w11-formal-package-ready.png) | `app.css` 完整加载；顶部绿色 flash 横幅、「已交付」、`正式交付包数量 1`、`PKG-b3405fd9c199425baf3435fa25cd0888`、生成时间 `2027-01-02T07:22:13.533211Z`（与 `samples/manifest.json` 逐微秒一致），**完整「交付文件（4 份）」清单表与 4 个下载按钮完全可见无截断**。 | **通过** |
| [04-downloaded-quote-html.png](04-downloaded-quote-html.png) | 真实下载的 `quote.html` 渲染清晰：4 行 SKU、逐分金额（合成规则：`340000.00`/`312800.00`/`40664.00`/`353464.00`/`360000.00`/`0.080000`）、页脚「演示有效期/合成规则，非真实财务政策」完整，零内部审批意见与物理路径。 | **通过** |
| [05-downloaded-proposal-html.png](05-downloaded-proposal-html.png) | 真实下载的 `proposal.html` 渲染清晰：配置方案 4 行、部署范围、配置依据仅 `D1@2`（p4¶2）与 `D2@1`（p2¶3），零 `D1@1`，页脚合成规则声明完整。 | **通过** |
| [06-w04-delivered-status.png](06-w04-delivered-status.png) | `app.css` 完整加载；`OP-001 三园区门禁项目`、`v2 · DELIVERED`、「已交付」、`353464.00 CNY`、「进入交付中心」按钮完整无截断，页脚 `OD-02` 合成演示声明完整。 | **通过** |

---

## 六、全套 10 条必测命令独立复跑与开发库洁净度实测

在 `t14-blind-review-r2`（HEAD `d89f14594c2dbb273e40ebcd5076f0b741437e6b`）进程内加载 `F:\study\opportunity-pilot\.env`（零复制、零打印凭据），独立连续执行全部 10 条必测命令：

| # | 命令 | 退出码 | 精确输出摘要 |
|---:|---|---:|---|
| 1 | `python -I -B -X utf8 scripts/check_project.py` | **0** | `校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项` |
| 2 | `uv lock --check` | **0** | `Resolved 42 packages in 1ms` |
| 3 | `uv sync --frozen --group dev` | **0** | `Checked 41 packages in 8ms` |
| 4 | `uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | **0** | `All checks passed!` |
| 5 | `uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | **0** | `80 files already formatted` |
| 6 | `uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | **0** | `Success: no issues found in 80 source files` |
| 7 | `uv run --frozen pytest -q -m "not postgres"` | **0** | `259 passed, 160 deselected in 6.53s`（**0 warnings**） |
| 8 | `$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q` | **0** | `419 passed in 169.71s (0:02:49)`（**0 warnings**，0 skipped） |
| 9 | `uv run --frozen alembic check` | **0** | `No new upgrade operations detected.` |
| 10 | `uv run --frozen python -X utf8 scripts/verify_postgres.py` | **0** | `No new upgrade operations detected.` / `新增 16 行，已有记录保持不变。` / `新增 0 行，已有记录保持不变。` / `160 passed, 259 deselected in 163.35s (0:02:43)` / `隔离验证完成，临时数据库已清理。` |

**本机开发库洁净度与本地目录污染实测（时点 A / B / C）**：

| 检查时点 | `tenants` | `users_total` | `user_orphans` / `membership_orphans` | `opportunities` | 其余 13 张业务/审计/幂等表 | 残留 `pilot_check_%` / `pilot_t14_%` 库 | `tmp/artifacts` 存在 |
|---|---|---:|---:|---:|---|---|---|
| **时点 A（命令 8 前）** | `['t_demo', 't_other']` | `6` | `0` / `0` | `1`（种子 `OP-001`） | 全 `0` | `[]` | — |
| **时点 B（命令 8 后）** | `['t_demo', 't_other']` | `6` | `0` / `0` | `1`（种子 `OP-001`） | 全 `0` | `[]` | — |
| **时点 C（命令 10 后）** | `['t_demo', 't_other']` | `6` | `0` / `0` | `1`（种子 `OP-001`） | 全 `0` | `[]` | `False` |

---

## 七、非阻塞 Low 观察（仅供后续阶段参考，不阻塞 PR #8 合并）

1. **`citations.csv.j2` 与 `manifest.json.j2` 的落盘职责**：`src/pilot/web/templates/artifacts/{citations.csv.j2,manifest.json.j2}` 已落盘并在 `_resolve_environment` 强制校验存在性（M3），而实际字节为防止 HTML 转义污染仍由领域纯函数直出（H3）。当前行为完全符合契约字节精度且零 XSS/转义风险，建议保留并在模板变更时同步保持校验。
2. **`read_download` 内存流返回**：`src/pilot/api/deliveries.py:105-110` 与 `/web` 路由当前将数十 KB 的本地演示文件整块读入内存返回（P2 规模完全可接受）；契约 §8.4 建议的 64 KiB `StreamingResponse` 分块流式读取可在 P9（`T46–T48` 对接 S3/MinIO 大文件与 PDF）时一并切换。
3. **`promote` 与 DB `COMMIT` 极端断电窗口**：`delivery.py:541-560` 已将 `promote` 及之后失败纳入 `try...except` 清理，应用异常时零孤儿目录；仅在 DB `COMMIT` 瞬间发生进程强杀/断电的极端场景仍依赖 P9 `T48` 的孤儿文件回收任务兜底。

---

## 八、远端 PR #8 CI 单次快照

命令：`gh pr view 8 --repo nieshengkang/opportunity-pilot --json number,title,state,mergeable,mergeStateStatus,headRefOid,baseRefName,statusCheckRollup`（仅执行一次，未轮询）

- **PR 状态**：`OPEN` · `baseRefName=feat/w1-p0-p1` · `mergeable=MERGEABLE` · `mergeStateStatus=CLEAN`
- **`headRefOid`**：`d89f14594c2dbb273e40ebcd5076f0b741437e6b`（与本地审查 HEAD `d89f145` 精确一致）
- **`statusCheckRollup`**：
  - `CI / governance-check`：`COMPLETED` · **`SUCCESS`**（`2027-01-02T07:32:50Z` → `07:32:56Z`）
  - `CI / backend`：`COMPLETED` · **`SUCCESS`**（`2027-01-02T07:32:59Z` → `07:34:21Z`）

---

## 九、合并建议与实接 / 替身 / 待接入声明

- **合并建议**：**`Ready to Merge`**。PR #8（`feat/p2-t14` @ `d89f145`）已完整关闭 R1 全部 7 项缺陷，0 Blocking / 0 High / 0 Medium，32 文件白名单零越界，全套 10 条必测命令全部通过且 0 warnings，开发库零孤儿零残留，远端 CI 双绿。建议人工 CTO 批准合入 `feat/w1-p0-p1` 覆盖初版 PR #7 缺陷并核销 `T14 DONE`。
- **实接 / 替身 / 待接入**：
  - **实接**：本机真实 PostgreSQL 16（`0003_p2_sales_loop`）持久化、并发锁与 `clock_timestamp()` 懒过期；真实 FastAPI ASGI `/v1` 与 `/web` 双通道、JWT 实时成员鉴权、CSRF 双提交、6 列幂等（含 200 回写）、白名单审计与 `ArtifactStore` 本地原子落盘及磁盘模板 `VERSION==P2-TPL-1` 校验；全套 10 条必测命令（`419 passed` + 隔离库 `160 passed`）与远端 CI 双绿；6 张带 `app.css` 真实渲染截图与 4 份 `samples/` SHA-256 互验。
  - **替身**：本地目录 `PILOT_ARTIFACT_DIR`（S3 替身）；`PL-01` 合成价表（`353,464.00` / `364,990.00` / `345,780.00` 等金额、`13%` 模拟税率、`0%–10%` 折扣与 `5%` 双审阈值）及 `PILOT_DEMO_PRICE_*` / `30` 天 / `48h` 演示有效期（**均属合成规则，非真实财务政策，`OD-02` 仍 `OPEN`**）；`K1` 固定白名单引用（`D1@2`/`D2@1`）；测试期临时签发 HS256 JWT。
  - **待接入**：P3（Wave 04）持久化工作流/发件箱/SSE/回调对账（`T15–T20`）、P5/P6 真实检索与图谱知识发布、P7 飞书审批、P9 PDF/S3/MinIO/OpenSandbox、真实身份供应商/SSO（V1 明确不做正式合同签署、自动对外发送、真实客户数据接入与生产高可用）。

# T14-QA 盲审 R1 返工报告 · 2027-01-02（H1–H4 / M1–M3 全部收口 + H2 截图重制 + PR #7 刷新）

- **分支**：`feat/p2-t14`（PR #7 head）
- **新 HEAD SHA**：`d89f145`（已推送 `origin/feat/p2-t14`，未合并 PR、未轮询 CI）
- **合入**：`origin/feat/p2-t14-be` `df20792`（R1 BE 返工）+ `14dac8d`（QA 热修：`.html.j2` autoescape + 下载专用 409 码恢复）+ `origin/feat/p2-t14-fe` `3ef7269`（M3 磁盘模板落盘 5 文件），三次合并全部零冲突
- **白名单核验**：`git diff --name-status origin/feat/w1-p0-p1...HEAD` 精确 **32 个文件** = T14-BE 8 + T14-FE 10 + QA-T14 14，零越界（零 `src/**` 手改、零 migrations/pyproject/uv.lock/docs/既有测试改动）
- **QA 新增/修改（白名单内）**：`tests/unit/test_p2_delivery_unit.py` 55→57 条（+H3、+M3）、`tests/integration/test_p2_delivery.py` 15→19 条（+H1 扩展、+H4、+M1×2、+M2；H4 断言修正 c07）、`planning/progress/2027-01-02/p2/T14/`（6 张截图全量重制 + samples 4 份刷新 + VERIFICATION.md 全量刷新）

## 1. R1 七项收口明细

| 项 | BE/FE 修复（合入的 commit） | QA 回归（本轮新增，全部 PASS） |
|---|---|---|
| **H1** 既有包 200 遗漏 `idempotency.store` | `df20792`：200 路径返回前补 `idempotency.store(status_code=200, body=body)` | `test_generate_idempotency_same_key_replay_conflict_and_different_key` 扩展：新 `key_b` 命中既有包 200 后查库 `status_code==200` 且 `response_json` 非空；同键重放稳定 **200**（绝不 503）且仍 1 包 4 文件 |
| **H2** 4 张截图缺 `app.css` + `02`/`03`/`06` 截断 | 无（QA 侧截图代理缺陷） | 根因定位：代理误将上游 `text/css` Content-Type 改写为 `text/html; charset=utf-8`，uvicorn 静态响应带 `X-Content-Type-Options: nosniff`，无头 Edge 拒载样式表 → 全页裸 HTML。修复代理（全部路径原样反向代理并透传上游 Content-Type，`/web/static/**` 正常 200）+ 视口 1440×2400；全新隔离临时库完整重跑 C01–C04，6 张截图全部重制并逐张高分辨率目检（见 §2） |
| **H3** citations.csv 被 autoescape 破坏 | `df20792`+`14dac8d`：CSV/JSON 由 `delivery.citations_csv_bytes`/`manifest_json_bytes` 纯函数直出零模板渲染；HTML 模板改显式 `_autoescape_html`（`select_autoescape` 不匹配 `.html.j2` 双后缀导致转义全失效——**QA 升级发现并复现，BE 已修复**） | `test_h3_render_artifacts_keeps_csv_rfc4180_and_html_escaped`：标题 `含"引号"&<标签>,逗号`、原文 `a"b\r\nc` → CSV 双引号加倍、原始 `&`/`<`/`>` 保留、**零 `&#34;`/`&amp;`/`&lt;`/`&gt;`**、manifest digest/size 与 CSV 字节互验一致；同用例断言 QUOTE/PROPOSAL HTML 对 `<script>alert("x")</script>` 输出 `&lt;script&gt;`（§8.5 转义契约回归锁定） |
| **H4** 受派审批人误 404 | `df20792`：`generate_package` 鉴权门禁对齐 T12/T13——`REVIEWER_ROLES` 且存在本报价受派任务行 → `forbidden()`，其余非 sales → `not_found()` | 新增 `test_h4_assigned_reviewers_get_403_and_unassigned_get_404`（受派 tech_1/fin_1 生成 **403 forbidden**，未受派 pm_1 404）并修正 `test_c07_*` 断言（受派 403 / 未受派 404 / 下载一律 403） |
| **M1** 下载黑名单遗漏 CANCELLED/未知态 + 空 citations 不 fail-closed | `df20792`+`14dac8d`：白名单仅放行 APPROVED/DELIVERED，恢复专用码（SUPERSEDED→version_superseded、REJECTED→quote_rejected、EXPIRED→quote_expired、DRAFT/IN_REVIEW→not_approved），CANCELLED 与未知态 → `state_conflict`；`generate_package` 空 `visible_citations` → `unavailable()`（QA 升级发现白名单首版折叠了专用码，BE 已二次修复） | `test_m1_cancelled_artifact_download_is_state_conflict_without_bytes`（CANCELLED 下载 **409 state_conflict**、零 artifact 字节、零审计）+ `test_m1_corrupted_snapshot_without_whitelisted_citations_fails_closed`（损坏快照仅含 D1@1 → 生成 **503**、0 包 0 文件 0 幂等占位 0 citations.csv 残留） |
| **M2** promote 孤儿窗口 + 双时钟漂移 | `df20792`：promote/包回读/`idempotency.store` 纳入同一 try/except（失败 `discard_formal`+`discard_staging`）；`delivery_packages` INSERT 显式传 `generated_at=db_now`（与 manifest 同一锁后 `clock_timestamp()`） | `test_m2_generated_at_matches_manifest_exactly_and_promote_failure_cleans`：C01 后 DB `generated_at`（ISO-Z）≡ `manifest["generated_at"]` **逐微秒**；patch `idempotency.store` 在 promote 后抛异常 → 503 且 victim 正式目录 0 残留（earlier 包合法保留）、恢复后同键 `201` 且新包双时钟仍一致 |
| **M3** 磁盘模板未落盘 + VERIFICATION §4/§6 矛盾 | FE `3ef7269` 落盘 `src/pilot/web/templates/artifacts/{VERSION,quote.html.j2,proposal.html.j2,citations.csv.j2,manifest.json.j2}`（与内嵌逐字节一致）；BE `df20792` 磁盘加载 + `VERSION==P2-TPL-1` + 缺文件/篡改 fail-closed 503 | `test_m3_disk_templates_load_with_version_binding_and_fail_closed`：仓库磁盘 5 文件齐备、VERSION 精确、磁盘渲染字节 ≡ 内嵌回退字节；篡改 `VERSION=P2-TPL-999` → 503（含 `expected_template_version` 双绑定）、缺 `manifest.json.j2` → 503。VERIFICATION §4/§6 统一 citations.csv 行尾口径（见 §4） |

## 2. H2 重制的 6 张截图（逐张 `read_file` 高分辨率目检结论）

全新隔离临时库（`pilot_t14_ui_82454e7b` → alembic → p1+p2 seed）+ 临时 `PILOT_ARTIFACT_DIR` + 真实 `uvicorn`（随机端口）+ 无头 Edge `--headless=new` 1440×2400 逐张独立 profile；跑完立即停 uvicorn + `DROP DATABASE WITH (FORCE)` + 清理临时目录（复查零残留）。

| 截图 | 目检结论（全部 PASS） |
|---|---|
| `01-w11-blocked-before-approval.png` | `app.css` 已加载：左侧深色/浅色导航栏（商机列表高亮）、卡片边框、徽章齐备；状态 tag「草稿（未送审）」、黄色警示框「当前版本暂不可交付或下载 · 报价尚未送审，暂不可申请交付。」、报价快照 353464.00 CNY/0.080000/PL-01/K1/P2-TPL-1/内容摘要、`正式交付包数量 0`、右栏交付说明/安全提示完整；无生成表单 |
| `02-w11-ready-to-generate.png` | `app.css` 已加载：状态「已批准」、`正式交付包数量 0`、「待生成的正式交付文件（4 份）」预览表 4 行完整、右栏「生成正式交付包」绿色主按钮**完整零裁切** |
| `03-w11-formal-package-ready.png` | `app.css` 已加载：绿色 flash 横幅、「已交付」tag、`正式交付包数量 1`、FORMAL 包元数据（生成时间 `2027-01-02T07:22:13.533211Z`）、**完整「交付文件（4 份）」清单表：4 文件名 + 类型/格式/字节大小 + 完整 SHA-256 + 全部 4 个下载按钮零截断**；生成时间与 `samples/manifest.json["generated_at"]` **逐微秒一致**（M2 实证） |
| `04-downloaded-quote-html.png` | W13 真实下载 quote.html（SHA-256 ≡ samples）渲染清晰：4 行 SKU 逐列金额、340000.00/312800.00、40664.00（税率 0.130000）、353464.00、360000.00、0.080000、PL-01/K1/P2-TPL-1/P2-AP-1/content_hash；零内部意见/零路径/零 D1@1 |
| `05-downloaded-proposal-html.png` | W13 真实下载 proposal.html（SHA-256 ≡ samples）：配置方案 4 行含数量依据、部署范围、客户可见引用仅 D1@2（p4¶2）与 D2@1（p2¶3）、零 D1@1 |
| `06-w04-delivered-status.png` | `app.css` 已加载：侧栏完整、最新报价 `v2 · DELIVERED`、状态 tag「已交付」、353464.00 CNY、提示「报价已交付，可在交付中心下载 4 份正式交付文件。」、**「进入交付中心」按钮完整清晰可见零截断** |

## 3. 刷新后的 4 份 samples（W13 真实下载字节，全链重跑后）

| 文件 | 下载字节 | SHA-256 | 核验 |
|---|---:|---|---|
| `samples/quote.html` | 2831 B | `ae508562b248a8042247e725f335dcfdd659a763effa9f670185d14f6d8dbe8e` | ≡ manifest `files[0]` |
| `samples/proposal.html` | 2617 B | `48b651cea89eb250775d0f35e1c4953d3db91990a5d785a6f54bd62b714a6b4f` | ≡ manifest `files[1]` |
| `samples/citations.csv` | 394 B（CRLF） | `387476a747a311fd9c33635202da26958e49b610854af6a7872fbb4be7cdb7f1` | ≡ manifest `files[2]` |
| `samples/manifest.json` | 1498 B | `ddb892a0ae6293e0f99d5fc17c3603f8d7c1afe1d68483cddeec8fd5a2e841ea` | `generated_at=2027-01-02T07:22:13.533211Z` ≡ 截图 03 页面显示（逐微秒） |

## 4. 10 条必测命令（最终 HEAD `d89f145`，退出码全 0、0 warnings）

进程内加载 `F:\study\opportunity-pilot\.env` 的 `PILOT_*`（未复制、未打印凭据）；命令 8 设置 `PILOT_TEST_POSTGRES=1`：

| # | 命令 | 结果 |
|---|---|---|
| 1 | `python -I -B -X utf8 scripts/check_project.py` | 0（校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项） |
| 2 | `uv lock --check` | 0（Resolved 42 packages in 1ms） |
| 3 | `uv sync --frozen --group dev` | 0（Checked 41 packages in 8ms） |
| 4 | `uv run --frozen ruff check src tests migrations scripts/…` | 0（All checks passed!） |
| 5 | `uv run --frozen ruff format --check …` | 0（80 files already formatted） |
| 6 | `uv run --frozen mypy …` | 0（Success: no issues found in 80 source files） |
| 7 | `uv run --frozen pytest -q -m "not postgres"` | 0（**259 passed, 160 deselected** in 3.47s） |
| 8 | `$env:PILOT_TEST_POSTGRES='1'; uv run --frozen pytest -q` | 0（**419 passed** in 133.92s；333 基线 → +86，零回归，0 warnings） |
| 9 | `uv run --frozen alembic check` | 0（No new upgrade operations detected.） |
| 10 | `uv run --frozen python -X utf8 scripts/verify_postgres.py` | 0（**160 passed, 259 deselected** in 185.63s；临时库已清理） |

**计数对比**：非 postgres 202（BE 基线）→ 259（+57 单测）；全量 333 → 419（+86）；隔离库 131 → 160（+29 postgres 用例）。

## 5. 核验结果汇总

- **0 warnings**：全量套件 419 passed 干净收尾。
- **0 孤儿**：命令 8 前后开发库实测 `users_total=6`、`tenants=['t_demo','t_other']`、`orphans=0`、业务表（quotes/quote_lines/review_*/delivery_packages/artifacts/audit_events/idempotency_records）全 0 行、无 `pilot_check_%`/`pilot_t14_%` 临时库、无 uvicorn 后台残留、`git status` 无 tmp/artifacts 条目（演示临时目录已清理，`tmp/` 已被 .gitignore 忽略）。
- **0 断链**：Python 脚本核验 VERIFICATION.md 全部相对链接（到仓库根 5 级 `../../../../../`），**28 条全部存在，0 断链**。
- **6 张截图目检**：全部为真实 uvicorn + Jinja2 渲染 + app.css 完整样式，非 D07 原型；02/03/06 关键元素（生成按钮/4 文件表与下载按钮/交付中心入口）零截断；03 `generated_at` 与样本逐微秒一致。
- **文件编码**：VERIFICATION.md/测试文件 UTF-8 无 BOM + LF；samples HTML/JSON UTF-8 无 BOM + LF；citations.csv 下载字节 RFC 4180 CRLF（394 B）、入库受 `.gitattributes` 归一化 LF（391 B），还原后与 manifest 登记逐字节一致（VERIFICATION §4/§6 统一口径）。

## 6. 实接 / 替身 / 待接入（一行）

**实接**：真实 PostgreSQL 16（0003 迁移）+ 真实 FastAPI ASGI `/v1` 与 `/web` 双通道（JWT 实时鉴权、CSRF 双提交、6 列幂等含 200 回写、白名单审计、事务回滚）+ 真实本地文件存储（原子 staging→promote、digest 校验、防穿越、promote 后失败清理）+ 磁盘 `templates/artifacts/` 加载与 `VERSION==P2-TPL-1` fail-closed + 真实 uvicorn 与无头 Edge 全链真机走查（6 截图 + 4 样本）；**替身**：本地 `PILOT_ARTIFACT_DIR` 为 S3 替身（P9 T46–T48）、`PL-01`/`OD-02` 演示价表与有效期、`K1` 合成引用白名单（P5/P6 替换）、本地临时签发 HS256 JWT（无真实身份供应商）；**待接入**：P3 异步/SSE、P7 报表、P9 PDF/S3/沙箱、真实 SSO。

## 7. PR #7

- URL：https://github.com/nieshengkang/opportunity-pilot/pull/7
- 已用 `gh pr edit 7 --body-file` 刷新描述（最新 HEAD `d89f145`、32 文件清单、419 passed / 0 warnings、R1 七项收口表、AC1–AC10 摘要、实接/替身/待接入、回滚方案与遗留风险）
- 按指令**未合并 PR、未轮询远端 CI**

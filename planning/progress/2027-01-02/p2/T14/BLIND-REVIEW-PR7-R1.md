# PR #7 / T14 异源独立盲审报告（只读）

- **审阅角色**：异源独立盲审员（Independent Blind Reviewer，Gemini 模型，与 `t14-be`/`qa-t14` `claude` 及 `t14-fe` `dsh` 完全异源隔离）
- **审阅目标**：分支 `feat/p2-t14` · PR #7 · HEAD `2567b1f`（完整 OID `2567b1ff85f2d2ecf2b0b0c4b48b18c19ca52171`）· 基准 `origin/feat/w1-p0-p1`
- **审阅时间**：2027-01-02
- **工作目录**：`C:\Users\Lenovo\orca\workspaces\opportunity-pilot\t14-blind-review`（只读零改动）
- **最终合并建议**：**`Revise`**

---

## 一、分级统计与结论摘要

| 严重级别 | 数量 | 摘要 |
|---|---:|---|
| **Blocking** | **0** | 无越界修改、无 AB-BA 死锁、无租户隔离击穿、无测试失败或孤儿数据残留 |
| **High** | **4** | H1：既有包 200 路径遗漏 `idempotency.store` 留 NULL 占位致重放永久 503；H2：4 张 `/web` 截图未加载 `app.css` 且 `03`/`06` 截断丢失核心元素并与 `VERIFICATION.md` 目检描述不符；H3：`delivery_render.py` 对 `citations.csv` 启用 Jinja2 `autoescape=True` 破坏含特殊字符的 RFC 4180 CSV；H4：`generate_package` 未按 §2.3 对受派审批人返回 403 |
| **Medium** | **3** | M1：`read_download` 状态检查用黑名单遗漏 `CANCELLED`/未知态兜底且 `generate_package` 未对空 `visible_citations` fail-closed；M2：`promote()` 位于异常清理块外且 `delivery_packages.generated_at` 与 `manifest.json["generated_at"]` 双时钟漂移（+ `_proposal_lines_payload` 漏 `rev` 过滤 / 死常量）；M3：未按 `T14.md` AC2/§8.1 落盘 `src/pilot/web/templates/artifacts/*.j2` + `VERSION`，且 `VERIFICATION.md` §6 对 `citations.csv` 仓库行尾描述与 §4 自相矛盾 |
| **Passed** | **12** | 27 文件白名单零越界；Git Blob 编码与 PNG 签名合规；领域层 AST 零框架导入；锁序无 AB-BA 死锁；实时鉴权先于幂等重放；CCR-T12 锁后 `clock_timestamp()` 与同连接懒过期持久化；`quote.html`/`proposal.html` 脱敏与 C01 逐分一致；`manifest.json` 3 文件 SHA-256 互验一致（CSV 还原 CRLF 一致）；`VERIFICATION.md` 25 链接 0 断链；全套 10 条必测命令全 0 退出（413 passed，0 warnings）；DB 前中后 0 孤儿/0 业务残留/无 `tmp/artifacts` 污染；远端 CI 双任务全绿 |

---

## 二、问题详单（High / Medium）

### [High-1] `generate_package` 既有包 200 路径遗漏 `idempotency.store`，提交 NULL 占位行导致重放永久 `503 service_unavailable`

- **位置**：`src/pilot/application/delivery.py` L304–L313、L357–L363（对照 `src/pilot/application/catalog.py` L290–L301）
- **事实与根因**：
  1. `generate_package` 在 L304 调用 `idempotency.reserve(...)`，向 `idempotency_records` 插入 `(..., status_code=NULL, response_json=NULL)` 占位行。
  2. 当该报价版本已存在 FORMAL 交付包（不同 `Idempotency-Key` 顺序调用，或双线程不同键并发竞态的 loser），L357 命中 `existing = _formal_package(...)`，L363 直接 `return PackageResult(200, body)`，**未调用 `idempotency.store(..., status_code=200, body=body)`**。
  3. 路由事务正常提交，该 key 在 `idempotency_records` 中被永久固化为 `status_code=NULL, response_json=NULL`。
  4. 客户端后续按正常网络重试再次提交同一 `Idempotency-Key` 时，`idempotency.reserve(...)`（`src/pilot/application/idempotency.py` L63–L66）检测到 `not isinstance(cached, dict) or status_code is None`，**永久返回 `503 service_unavailable`**。
- **契约依据**：`docs/04-api/02-P2-sales-loop.md` §6.1（幂等缓存必须完整写回并支持同键重放）、`planning/issues/T14.md` AC3/AC8。
- **修改建议**：在 `delivery.py` L362 返回前补充 `idempotency.store(conn, actor, operation=_GENERATE_OPERATION, route=_GENERATE_ROUTE, resource_id=quote_id, key=idempotency_key, status_code=200, body=body)`，并在 `tests/integration/test_p2_delivery.py` 增加对 200 不同键的二次重放断言及 `idempotency_records` 完整性检查。

### [High-2] 4 张 `/web` 真实截图未加载 `app.css` 且 `03`/`06` 截断丢失核心元素，与 `VERIFICATION.md` §4 目检记录不符

- **位置**：`planning/progress/2027-01-02/p2/T14/{01-w11-blocked-before-approval,02-w11-ready-to-generate,03-w11-formal-package-ready,06-w04-delivered-status}.png` 与 `planning/progress/2027-01-02/p2/T14/VERIFICATION.md` §4（L84–L92）
- **高分辨率目检实证**：
  - `01-w11-blocked-before-approval.png`：全页无 `app.css`（纯浏览器默认裸 HTML，无左侧导航栏、无黄色警示卡片、无右栏）；`VERIFICATION.md` 声称「黄色阻断区…侧栏…布局正常」与图片实况不符。
  - `02-w11-ready-to-generate.png`：全页无 `app.css`，且底部「生成正式交付包」按钮被视口下缘裁切过半。
  - `03-w11-formal-package-ready.png`：全页无 `app.css`，画面在「内容摘要」处截断，**「交付文件（4 份）」清单表、4 个文件名、SHA-256 及 4 个下载按钮均未出现在截图中**；`VERIFICATION.md` 声称「与 4 文件清单表（含 SHA-256 与「下载报价单/实施方案/引用清单/文件清单」按钮）」与图片实况明显不符。
  - `06-w04-delivered-status.png`：全页无 `app.css`，画面在「必审岗位」处截断，**「进入交付中心」入口链接未出现在截图中**；`VERIFICATION.md` 声称「交付中心入口链接可见」与图片实况不符。
- **契约依据**：`AGENTS.md` §5、`.ai/roles/qa.md`（Anti-Fake 铁律）、`T14.md` AC9。
- **修改建议**：修复截图代理使 `/web/static/app.css` 与 `/web/static/app.js` 正常转发至 `uvicorn`（或直接对全路径反向代理仅附加认证头），重截 `01`/`02`/`03`/`06` 并保证 `03` 完整展示 4 文件表与下载按钮、`06` 完整展示「进入交付中心」链接，同步更新 `VERIFICATION.md` §4。

### [High-3] `delivery_render.py` 对 `citations.csv` 启用 Jinja2 `autoescape=True`，破坏含特殊字符的 RFC 4180 CSV 输出

- **位置**：`src/pilot/application/delivery_render.py` L164–L173、L217–L225
- **独立复现实证**：直接调用 `delivery_render.render_artifacts(...)` 传入标题含 `含"引号"&<标签>,逗号`、原文含 `a"b\r\nc` 的引用时，`delivery.citations_csv_bytes(...)` 输出合法 RFC 4180 字节，但经过 `_ENV`（`autoescape=True`）渲染 `artifacts/citations.csv.j2` 后产出：
  `K1,D1@2,&#34;含&#34;&#34;引号&#34;&#34;&amp;&lt;标签&gt;,逗号&#34;,4,2,&#34;a&#34;&#34;b\r\nc&#34;`
  双引号与特殊符号被破坏为 HTML 实体（`&#34;`/`&amp;`/`&lt;`/`&gt;`），不再是合法 RFC 4180 CSV。该缺陷仅因 K1 合成文本恰好无上述字符且单测未覆盖 `render_artifacts` 特殊字符场景而被掩盖。
- **契约依据**：`docs/04-api/02-P2-sales-loop.md` §8.5（HTML 用 Jinja2 `autoescape=True`，CSV 按 RFC 4180 逐字段转义）。
- **修改建议**：`CITATIONS` 直接取 `delivery.citations_csv_bytes(citations)` 字节（或用 `select_autoescape(["html", "xml"])` 仅转义 HTML 模板），并在 `tests/unit/test_p2_delivery_unit.py` 增加 `render_artifacts` 含 `"`, `,`, `&`, `<`, `>` 引用的回归单测。

### [High-4] `generate_package` 对受派审批人返回 `404` 而非契约 §2.3 规定的 `403 forbidden`

- **位置**：`src/pilot/application/delivery.py` L282–L283；`tests/integration/test_p2_delivery.py` L1068
- **事实与对照**：`docs/04-api/02-P2-sales-loop.md` §2.3 权限矩阵规定 `POST /quotes/{id}/revisions`、`POST /quotes/{id}/reviews`、`POST /quotes/{id}/artifacts` 对「受派本任务的 `technical`/`finance`」统一返回 **403 `forbidden`（受派审批人走审批端点）**，对未受派角色返回 `404`。T12 `src/pilot/application/quoting.py::revise_quote`（L852–L864）与 T13 `src/pilot/application/reviews.py::submit_review`（L173–L185）均已按此实现；T14 `delivery.py::generate_package` 却一律 `if actor.role != "sales": raise not_found()`，导致受派审批人获得 404，与冻结契约及 T12/T13 不一致。
- **修改建议**：在 `generate_package` 实时鉴权门禁中对齐 `submit_review`/`revise_quote`：若 `actor.role in states.REVIEWER_ROLES` 且该 `quote_id` 存在受派给 `actor.user_id` 的 `review_tasks` 行，则抛 `forbidden()`（403）；其余非 `sales` 返回 `not_found()`（404），并同步修正 `test_p2_delivery.py` 断言。

### [Medium-1] `read_download` 状态判定非 fail-closed（遗漏 `CANCELLED`/未知态）且 `generate_package` 未对空 `visible_citations` fail-closed

- **位置**：`src/pilot/application/delivery.py` L770–L782、L413–L415
- **细节**：
  1. `read_download` 逐一枚举排除 `SUPERSEDED`/`REJECTED`/`EXPIRED`/`DRAFT`/`IN_REVIEW`，未复用 `delivery.delivery_state_error(status)` 或白名单断言 `status in {"APPROVED", "DELIVERED"}`；若报价行处于 `CANCELLED`（`ck_quotes_status` 合法态）或未来新增状态，会越过门禁继续放行下载（违反 AC5 与 fail-closed 原则）。
  2. `delivery.visible_citations(...)` 明确以返回 `[]` 表示快照缺失白名单文档（fail-closed），但 `generate_package` L413–L415 未检查 `if not citations: raise unavailable()`，损坏快照将生成无数据行的空 `citations.csv`。
- **修改建议**：`read_download` 对 `status` 统一调用 `delivery.delivery_state_error(status)`（或校验 `status in {"APPROVED", "DELIVERED"}`）；`generate_package` 在 `not citations` 时抛 `unavailable()`。

### [Medium-2] `promote()` 位于异常清理块外存在孤儿文件窗口，且 `delivery_packages.generated_at` 与 `manifest.json["generated_at"]` 双时间戳不一致

- **位置**：`src/pilot/application/delivery.py` L527–L573、L631–L643、L591–L602、L61
- **细节**：
  1. `artifact_store.promote(staging, object_root)` 位于 L553 `try...except` 之外：若 `promote` 抛异常，`_staging/{package_id}` 不会被清理；若 `promote` 成功后 `idempotency.store(...)` / `PackageManifestOut.model_validate` / DB `COMMIT` 失败，已 promote 的正式目录不会被 `discard_formal(object_root)` 清除，遗留孤儿目录并将阻断后续重试。
  2. `render_artifacts` 传入 `generated_at=iso_z(db_now)`（`clock_timestamp()`），但 `_insert_delivery_rows` 插入 `delivery_packages` 时未传 `generated_at=db_now`，导致 DB 列使用事务起始时间 `now()`。实证：`samples/manifest.json` 的 `generated_at` 为 `2027-01-02T06:23:56.281205Z`，而 `03-w11-formal-package-ready.png` 中显示的 `delivery_packages.generated_at` 为 `2027-01-02T06:23:56.263845Z`（差 17 ms）。
  3. 附带小瑕疵：L591 `_proposal_lines_payload` 忽略已查询的 `proposal_row["lines"]` 且重查 `proposals` 未带 `p.rev == proposal_rev` 过滤；L61 `_DOWNLOAD_AUDIT_CHUNK = 64 * 1024` 未被使用。
- **修改建议**：将 `promote()` 与 `idempotency.store()` 纳入失败回滚清理保护（或在提交失败回调中 `discard_formal`）；向 `delivery_packages` INSERT 显式传入 `generated_at=db_now` 统一时间源；复用 `proposal_row["lines"]` 并清理死常量。

### [Medium-3] 未按 `T14.md` AC2 / §8.1 落盘 `src/pilot/web/templates/artifacts/*.j2` + `VERSION`，且 `VERIFICATION.md` §6 行尾说明与 §4 矛盾

- **位置**：`src/pilot/application/delivery_render.py` vs `planning/issues/T14.md` AC2 / `docs/04-api/02-P2-sales-loop.md` §8.1/§8.2/§8.6.2；`planning/progress/2027-01-02/p2/T14/VERIFICATION.md` §4 L99 vs §6 L149
- **细节**：
  1. 冻结契约与 `T14.md` 规定交付模板文件落盘于 `src/pilot/web/templates/artifacts/{quote.html.j2,proposal.html.j2,citations.csv.j2,manifest.json.j2,VERSION}`。当前实现为遵守切片互不越界改为在 `delivery_render.py` 内联 `DictLoader` + 常量 `P2-TPL-1` 校验（功能上满足版本 fail-closed，但路径偏离契约文档）。建议由主控在门禁记录中明确登记豁免，或按契约由 `T14-FE` 落盘 5 文件并由渲染器加载校验。
  2. `VERIFICATION.md` §4 如实披露了 `.gitattributes`（`*.csv text eol=lf`）将入库 `samples/citations.csv` 归一化为 LF（391 B），但 §6 L149 仍写「`citations.csv` 保持 RFC 4180 CRLF 行尾原样」，需统一措辞。

---

## 三、27 文件白名单、编码与零越界核验表

命令：`git diff --name-status origin/feat/w1-p0-p1...HEAD`（总计 **27** 文件：`T14-BE 8 + T14-FE 5 + QA-T14 14`）。
零越界确认：未触碰 `migrations/**`、`pyproject.toml`、`uv.lock`（零 `python-multipart`）、既有 P1/T10–T13 测试、`docs/**`、`AGENTS.md`、`.ai/**`、`WORK_STATE.md`、`planning/ISSUE_CATALOG.csv`、`planning/issues/**`、`design-system/**`、`fixtures/**`、`scripts/**`、`compose.yaml`。
（注：当前 Windows worktree `git status --short` 显示的 16 个旧文件 `M` 经 `git diff --ignore-cr-at-eol --stat` 确认为空，系本机检出 CRLF 归一化噪声，未改动任何仓库提交内容。）

| # | 切片 | 状态 | 文件路径 | Git Blob 大小 | 编码 / 行尾 / 签名核验 | 结果 |
|---:|---|---|---|---:|---|---|
| 1 | T14-BE | A | `src/pilot/adapters/artifact_store.py` | 4,889 B | UTF-8 无 BOM · LF | 通过 |
| 2 | T14-BE | A | `src/pilot/api/deliveries.py` | 3,257 B | UTF-8 无 BOM · LF | 通过 |
| 3 | T14-BE | M | `src/pilot/api/main.py` | 2,816 B | UTF-8 无 BOM · LF | 通过 |
| 4 | T14-BE | A | `src/pilot/application/delivery.py` | 28,521 B | UTF-8 无 BOM · LF | 通过 |
| 5 | T14-BE | A | `src/pilot/application/delivery_render.py` | 10,845 B | UTF-8 无 BOM · LF | 通过 |
| 6 | T14-BE | M | `src/pilot/application/errors.py` | 3,722 B | UTF-8 无 BOM · LF | 通过 |
| 7 | T14-BE | M | `src/pilot/application/expiry.py` | 8,129 B | UTF-8 无 BOM · LF | 通过 |
| 8 | T14-BE | A | `src/pilot/domain/delivery.py` | 9,012 B | UTF-8 无 BOM · LF（AST 纯度 0 禁用导入） | 通过 |
| 9 | T14-FE | M | `src/pilot/web/forms.py` | 8,242 B | UTF-8 无 BOM · LF（标准库 `parse_qs`，零 `python-multipart`） | 通过 |
| 10 | T14-FE | M | `src/pilot/web/rendering.py` | 3,908 B | UTF-8 无 BOM · LF | 通过 |
| 11 | T14-FE | M | `src/pilot/web/routes.py` | 46,422 B | UTF-8 无 BOM · LF | 通过 |
| 12 | T14-FE | A | `src/pilot/web/templates/delivery/center.html` | 9,768 B | UTF-8 无 BOM · LF | 通过 |
| 13 | T14-FE | M | `src/pilot/web/templates/opportunities/detail.html` | 10,973 B | UTF-8 无 BOM · LF | 通过 |
| 14 | QA-T14 | A | `tests/unit/test_p2_delivery_unit.py` | 27,386 B | UTF-8 无 BOM · LF（55 条单测） | 通过 |
| 15 | QA-T14 | A | `tests/integration/test_p2_delivery.py` | 57,779 B | UTF-8 无 BOM · LF（15 条集成） | 通过 |
| 16 | QA-T14 | A | `tests/integration/test_p2_web_t14.py` | 40,245 B | UTF-8 无 BOM · LF（10 条 Web 集成） | 通过 |
| 17 | QA-T14 | A | `planning/progress/2027-01-02/p2/T14/VERIFICATION.md` | 27,558 B | UTF-8 无 BOM · LF（25 链接 0 断链） | 通过（见 H2/M3） |
| 18 | QA-T14 | A | `planning/progress/2027-01-02/p2/T14/samples/quote.html` | 2,831 B | UTF-8 无 BOM · LF | 通过 |
| 19 | QA-T14 | A | `planning/progress/2027-01-02/p2/T14/samples/proposal.html` | 2,617 B | UTF-8 无 BOM · LF | 通过 |
| 20 | QA-T14 | A | `planning/progress/2027-01-02/p2/T14/samples/citations.csv` | 391 B | UTF-8 无 BOM · LF（`.gitattributes` `*.csv eol=lf` 归一化；还原 CRLF=394 B） | 通过（见 M3） |
| 21 | QA-T14 | A | `planning/progress/2027-01-02/p2/T14/samples/manifest.json` | 1,498 B | UTF-8 无 BOM · LF | 通过 |
| 22 | QA-T14 | A | `planning/progress/2027-01-02/p2/T14/01-w11-blocked-before-approval.png` | 110,816 B | PNG 签名合法（`\x89PNG\r\n\x1a\n`） | 需重截（见 H2） |
| 23 | QA-T14 | A | `planning/progress/2027-01-02/p2/T14/02-w11-ready-to-generate.png` | 117,718 B | PNG 签名合法 | 需重截（见 H2） |
| 24 | QA-T14 | A | `planning/progress/2027-01-02/p2/T14/03-w11-formal-package-ready.png` | 86,686 B | PNG 签名合法 | 需重截（见 H2） |
| 25 | QA-T14 | A | `planning/progress/2027-01-02/p2/T14/04-downloaded-quote-html.png` | 70,465 B | PNG 签名合法 | 通过 |
| 26 | QA-T14 | A | `planning/progress/2027-01-02/p2/T14/05-downloaded-proposal-html.png` | 75,446 B | PNG 签名合法 | 通过 |
| 27 | QA-T14 | A | `planning/progress/2027-01-02/p2/T14/06-w04-delivered-status.png` | 82,084 B | PNG 签名合法 | 需重截（见 H2） |

**全量 `src/pilot/domain/*.py` AST 纯度独立扫描**：`__init__.py`、`approval.py`、`comparison.py`、`content_hash.py`、`delivery.py`、`pricing.py`、`reference_data.py`、`review_rules.py`、`states.py` 共 9 个文件，禁用包（`fastapi`/`pydantic`/`sqlalchemy`/`psycopg`/`starlette`/`jinja2`）导入数均为 **0**。

**锁序独立审阅（§5.3）**：`generate_package` 锁路径为 `quotes(FOR UPDATE) → review_rounds(读/过期时 FOR UPDATE) → review_tasks(读/过期时 UPDATE) → delivery_packages(查/插) → artifacts(插)`；`read_download` 锁路径为 `quotes(FOR UPDATE) → review_rounds(过期时 FOR UPDATE) → review_tasks(过期时 UPDATE)`；均不锁 `opportunities`，与 `revise_quote`/`submit_review`/`record_decision` 锁序完全一致，**无 AB-BA 死锁风险**。

---

## 四、AC1–AC10 逐条核验表

| AC | 核验结论 | 盲审实证与缺陷关联 |
|---|---|---|
| **AC1（生成前置）** | **部分通过（见 H4）** | `revision`/`content_hash` 412、锁后 `clock_timestamp()` 懒过期持久化 409 `quote_expired`、价表窗口 409 `price_expired`、状态码映射、`required_roles` 全员有效 `APPROVE` + 摘要防绕过均已实现并有实库测试覆盖；但受派审批人调生成返回 404 而非 §2.3 的 403（**H4**）。 |
| **AC2（一版一包 4 文件与快照一致性）** | **部分通过（见 H3/M1/M2/M3）** | 固定顺序 4 文件、`p2-manifest-v1`（3 文件真实摘要 + `manifest_file` 无自身 digest）、C01 逐分金额与 `D1@2`/`D2@1` 白名单（零 `D1@1`）、脱敏与 HTML `autoescape=True`、模板版本 `P2-TPL-1` fail-closed 均实现；但 `citations.csv` 经 Jinja2 `autoescape=True` 破坏特殊字符（**H3**）、空 `visible_citations` 未 fail-closed（**M1**）、`generated_at` 双时钟漂移（**M2**）、模板未落盘 `src/pilot/web/templates/artifacts/*.j2` + `VERSION`（**M3**）。 |
| **AC3（幂等与唯一）** | **部分通过（见 H1）** | 数据库唯一约束 + 同键 201 重放 + 同键异参 409 + 并发竞态单包单审计均通过；但不同键命中既有 FORMAL 包返回 200 时漏调 `idempotency.store`，残留 NULL 占位行导致该键重放永久 503（**H1**）。 |
| **AC4（本地存储与防穿越）** | **部分通过（见 M2）** | `PILOT_ARTIFACT_DIR` 隔离、四段字符集校验 + `resolve().is_relative_to` 防穿越、staging → 原子 rename、不静态挂载、不泄露路径均到位；但 `promote()` 位于异常清理块外且 `idempotency.store`/commit 失败未 `discard_formal`（**M2**）。 |
| **AC5（授权下载 R6 实时鉴权）** | **部分通过（见 M1）** | 401/成员停用 403/非 sales 403/跨租户及非 owner 404、懒过期持久化 409、价表过期 409、旧版 409、文件缺失/篡改 503、7 个安全响应头与 `artifact.downloaded` 6 键白名单审计均实测通过；但 `read_download` 状态判断遗漏 `CANCELLED` 及未知态 fail-closed（**M1**）。 |
| **AC6（C01 回放与 `delivery_count`）** | **通过** | 路线图强制命名用例 `test_no_download_before_all_approvals` 与 `test_c01_generate_snapshot_download_headers_digests_and_audits` 独立复跑通过；单审/未申请前 `delivery_count=0`，申请后 `1`，重放不变。 |
| **AC7（C04 与 C07 回放）** | **通过** | 驳回 409 `quote_rejected` 0 交付、DELIVERED 修订 409 `state_conflict`、修订后旧版下载 409 `version_superseded` 零字节泄露、跨租户 `sales_2` 生成与下载全 404 零泄露均实测通过。 |
| **AC8（审计与幂等）** | **部分通过（见 H1/M2）** | `artifact.generated`（7 键）、`quote.delivered`（4 键）、`artifact.downloaded`（6 键）白名单审计与注入审计 503 回滚零孤儿实测通过；但 200 路径遗漏 `idempotency.store`（**H1**）且 `promote()` 后失败缺少 formal 目录回滚（**M2**）。 |
| **AC9（交付中心与交付模板，R7）** | **未通过（见 H2/M3）** | W11/W12/W13 路由复用 E09 应用用例、CSRF 双提交、409/412/422/503 重渲染换发新 `idempotency_key`、W04 「已交付」衔接与 10 条 Web 集成测试均通过；但 4 张 `/web` 真实截图未加载 CSS 且 `03`/`06` 截断丢失核心元素并与 `VERIFICATION.md` §4 描述不符（**H2**），且 `templates/artifacts/**` 未落盘（**M3**）。 |
| **AC10（迁移与回归）** | **通过** | 零迁移变更、`alembic check` 无差异、零锁文件改动、未引入 PDF/S3/沙箱、P1/T10–T13 及 T14 全量 413 passed 零回归。 |

---

## 五、4 份样本独立 SHA-256 与内容互验表

独立使用 Python 直接读取 `git show HEAD:planning/progress/2027-01-02/p2/T14/samples/*` 逐字节重算：

| 样本文件 | `manifest.json` 登记大小 | 实算 Git Blob 大小 | `manifest.json` 登记 SHA-256 | 独立实算 SHA-256 | 逐字节核验 & 内容脱敏结论 |
|---|---:|---:|---|---|---|
| `quote.html` | 2,831 B | 2,831 B | `65c3d250f00d9ff6623365888bca6ef61a14bc425891ea1478d51f41320122fc` | `65c3d250f00d9ff6623365888bca6ef61a14bc425891ea1478d51f41320122fc` | **完全一致**；含 C01 全部 19 个逐分金额/费率；0 泄露（无内部审批意见/路径/`D1@1`/`t_demo`） |
| `proposal.html` | 2,617 B | 2,617 B | `c2056a785770388dfecdb67ef54ce062608376eee8dd9ab6b06b801ce10cfa55` | `c2056a785770388dfecdb67ef54ce062608376eee8dd9ab6b06b801ce10cfa55` | **完全一致**；仅含 `D1@2`/`D2@1`，0 泄露、零 `D1@1` |
| `citations.csv` | 394 B | 391 B（LF） / **394 B（还原 CRLF）** | `387476a747a311fd9c33635202da26958e49b610854af6a7872fbb4be7cdb7f1` | LF：`0013531a...` / **还原 CRLF：`387476a747a311fd9c33635202da26958e49b610854af6a7872fbb4be7cdb7f1`** | **还原 CRLF 后完全一致**（受 `.gitattributes` `*.csv eol=lf` 归一化影响，`VERIFICATION.md` §4 已披露，§6 需同步修正）；仅 `D1@2`/`D2@1`，零 `D1@1` |
| `manifest.json` | （自描述无 digest） | 1,498 B | （`manifest_file` 无自身 digest） | `950b133c6c265290612286faba5a8f03476989771021b8512f96b6207cefb03d` | **完全一致**（与 `VERIFICATION.md` 登记一致）；`schema_version=p2-manifest-v1`、`gross_total="353464.00"`、`files` 仅 3 项、`manifest_file` 无自身 digest |

---

## 六、6 张真实 PNG 截图高分辨率逐张目检记录

全部 6 张截图均通过 `read_file(MediaResolution="high")` 逐张人工视觉检查：

| 截图 | 视觉目检所见事实 | 是否真实渲染 | 结论 |
|---|---|---|---|
| `01-w11-blocked-before-approval.png` | 内容确为 W11 交付中心（`Q-53302db3736d4ff290da30e2d13a2d07 · v2 · OP-001`、草稿未送审、阻断提示「报价尚未送审，暂不可申请交付。」、`353464.00 CNY`、`正式交付包数量 0`、无生成表单、无泄露），**但 `app.css` 未加载**，呈裸 HTML 默认排版，无黄色警示框与侧栏布局。 | 是（非 D07 原型），但缺失样式 | **需重截（H2）** |
| `02-w11-ready-to-generate.png` | 内容确为 W11 已批准态（`已批准`、`正式交付包数量 0`、「待生成的正式交付文件（4 份）」四行表、「生成正式交付包」提示），**但 `app.css` 未加载**，且底部的「生成正式交付包」按钮被视口下缘裁切过半。 | 是（非 D07 原型），但缺失样式与裁切 | **需重截（H2）** |
| `03-w11-formal-package-ready.png` | 顶部确见 flash「正式交付包已生成，共 4 份交付文件，可逐一授权下载。」、`已交付`、`正式交付包数量 1`、`PKG-44276e91d4264c2182ef490bdf432eef`、`生成时间 2027-01-02T06:23:56.263845Z`，**但 `app.css` 未加载，且画面在「内容摘要」处截断，「交付文件（4 份）」清单表与 4 个下载按钮完全不可见**（与 `VERIFICATION.md` §4 描述不符）。 | 是（非 D07 原型），但缺失样式且关键表被截断 | **需重截（H2）** |
| `04-downloaded-quote-html.png` | 真实下载的 `quote.html`（内嵌 `<style>`），排版清晰整洁：正式报价单含 4 行 SKU（READER 240 / CTRL 12 / PLATFORM 1 / INSTALL 1）逐列金额、未税合计 `340000.00 / 312800.00`、税额 `40664.00`、含税总额 `353464.00`、预算 `360000.00`、折扣率 `0.080000`、`PL-01/K1/P2-TPL-1/P2-AP-1`、内容摘要与有效期；零内部审批意见、零物理路径泄露。 | 是（真实下载交付物） | **通过** |
| `05-downloaded-proposal-html.png` | 真实下载的 `proposal.html`（内嵌 `<style>`），排版清晰整洁：实施方案含配置方案 4 行（含数量依据公式）、部署范围、配置依据仅 `D1@2`（K1 第 4 页第 2 段）与 `D2@1`（K1 第 2 页第 3 段），零 `D1@1`、零内部意见与路径泄露。 | 是（真实下载交付物） | **通过** |
| `06-w04-delivered-status.png` | 内容确为 W04 商机详情（`OP-001 三园区门禁项目`、`最新报价 v2 · DELIVERED`、需求 `CONFIRMED v2`、报价状态 `已交付`、`353464.00 CNY`、`0.080000`），**但 `app.css` 未加载，且画面在「必审岗位」处截断，「进入交付中心」入口链接不可见**（与 `VERIFICATION.md` §4 描述不符）。 | 是（非 D07 原型），但缺失样式且入口被截断 | **需重截（H2）** |

---

## 七、全套 10 条必测命令独立复跑精确输出与 DB 洁净度实测

进程内加载 `F:\study\opportunity-pilot\.env`（未复制入仓、未打印凭据），在当前盲审 worktree 独立连续执行全部 10 条命令：

| # | 命令 | 退出码 | 精确输出摘要 |
|---:|---|---:|---|
| 1 | `python -I -B -X utf8 scripts/check_project.py` | **0** | `校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项` |
| 2 | `uv lock --check` | **0** | `Resolved 42 packages in 1ms` |
| 3 | `uv sync --frozen --group dev` | **0** | `Installed 41 packages in 1.81s`（新建 worktree `.venv`，零锁文件改动） |
| 4 | `uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | **0** | `All checks passed!` |
| 5 | `uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | **0** | `80 files already formatted` |
| 6 | `uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | **0** | `Success: no issues found in 80 source files` |
| 7 | `uv run --frozen pytest -q -m "not postgres"` | **0** | `257 passed, 156 deselected in 11.10s`（0 warnings） |
| 8 | `$env:PILOT_TEST_POSTGRES='1'; uv run --frozen pytest -q` | **0** | `413 passed in 147.96s (0:02:27)`（0 warnings，0 skipped） |
| 9 | `uv run --frozen alembic check` | **0** | `No new upgrade operations detected.` |
| 10 | `uv run --frozen python -X utf8 scripts/verify_postgres.py` | **0** | `No new upgrade operations detected.` / `新增 16 行…` / `新增 0 行…` / `156 passed, 257 deselected in 125.81s (0:02:05)` / `隔离验证完成，临时数据库已清理。` |

**数据库洁净度与本地目录污染实测**：

| 检查时点 | `tenants` | `users_total` | `user_orphans` / `membership_orphans` | 非种子业务表 9 表行数 | 残留 `pilot_check_%` / `pilot_t14_%` 库 | `tmp/artifacts` 存在 |
|---|---|---:|---:|---|---|---|
| 命令 8 前 | `['t_demo', 't_other']` | `6` | `0` / `0` | 全 `0`（`quotes`/`quote_lines`/`review_rounds`/`review_tasks`/`review_decisions`/`delivery_packages`/`artifacts`/`audit_events`/`idempotency_records`） | `[]` | — |
| 命令 8 后 | `['t_demo', 't_other']` | `6` | `0` / `0` | 全 `0` | `[]` | — |
| 命令 10 后 | `['t_demo', 't_other']` | `6` | `0` / `0` | 全 `0` | `[]` | `False` |

**测试代码质量核查**：
- `tests/unit/test_p2_delivery_unit.py`（55 条）、`tests/integration/test_p2_delivery.py`（15 条，含 `test_no_download_before_all_approvals`）、`tests/integration/test_p2_web_t14.py`（10 条）均无虚假断言、无跳过；teardown 按外键逆序完整删除所有租户业务表、`list(roles)` 用户与测试租户；全部使用 `tmp_path` 隔离 `PILOT_ARTIFACT_DIR`；但需按 H1/H3/H4 补充对应边界用例。

---

## 八、远端 CI 单次快照

命令：`gh pr view 7 --repo nieshengkang/opportunity-pilot --json state,mergeStateStatus,mergeable,headRefOid,statusCheckRollup`（仅执行一次，未轮询）

- **PR 状态**：`OPEN` · `mergeable=MERGEABLE` · `mergeStateStatus=CLEAN`
- **`headRefOid`**：`2567b1ff85f2d2ecf2b0b0c4b48b18c19ca52171`（与本地 HEAD `2567b1f` 一致）
- **`statusCheckRollup`**：
  - `CI / governance-check`：`COMPLETED` · `SUCCESS`（`2027-01-02T06:33:41Z` → `06:33:47Z`）
  - `CI / backend`：`COMPLETED` · `SUCCESS`（`2027-01-02T06:34:02Z` → `06:35:14Z`）

---

## 九、合并建议与实接 / 替身 / 待接入声明

- **合并建议**：**`Revise`**。请优先修复 **H1–H4**（`delivery.py` 200 路径补 `idempotency.store` 与受派审批人 403、`delivery_render.py` 解除对 `citations.csv` 的 HTML `autoescape`、重截带 `app.css` 且无核心截断的 `01`/`02`/`03`/`06` 截图并校正 `VERIFICATION.md` §4），并同步处理 **M1–M3**（下载状态 fail-closed、空引用 fail-closed、`promote` 清理与 `generated_at` 统一、模板路径豁免或落盘与 §6 措辞一致），随后快速复审放行。
- **实接 / 替身 / 待接入**：
  - **实接**：本机真实 PostgreSQL 16（`0003_p2_sales_loop`）全表持久化、并发锁与 `clock_timestamp()` 懒过期；真实 FastAPI ASGI `/v1` 与 `/web` 路由、实时成员鉴权、CSRF 双提交、白名单审计与 `ArtifactStore` 本地原子落盘；全套 10 条必测命令（413 passed + 隔离库 156 passed）与远端 GitHub Actions CI 双绿快照；`04`/`05` 两张真实下载交付 HTML 渲染截图与 4 份真实样本 SHA-256 互验。
  - **替身**：本地目录 `PILOT_ARTIFACT_DIR`（S3 替身）；`PL-01` 合成价表与演示有效期（OD-02 仍 OPEN）；`K1` 固定白名单引用（`D1@2`/`D2@1`）；测试期临时签发 HS256 JWT（无登录/身份供应商）；QA 归档的 `01`/`02`/`03`/`06` 截图经本机代理抓取且丢失了 `/web/static/app.css`。
  - **待接入**：P3 异步任务与 SSE、P5/P6 真实知识发布与图谱引用、P9 PDF/S3/MinIO/OpenSandbox、真实身份供应商/SSO 及生产高可用部署（V1 明确不做正式合同签署与自动对外发送）。

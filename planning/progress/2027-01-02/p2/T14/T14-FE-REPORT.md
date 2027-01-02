# T14-FE 执行报告 · W11–W13 交付中心与授权下载页面（Wave 03 / P2 末项前端切片）

- **分支**：`feat/p2-t14-fe`（基于 `origin/feat/p2-t14-be` @ `c942c67f2a904019f7ed1ed013e8755925e9784f`）
- **Commit**：`a6c4780f1a56e16062d6eec46aedcf7c8db70372`
- **推送**：`origin/feat/p2-t14-fe` 已推送（未创建 PR，等待 QA-T14 汇合后统一创建 PR #7）
- **变更**：5 个文件（4 微调 1 新增），+465 / −2 行，全部位于 T14-FE 白名单 `src/pilot/web/**`
- **实接 / 替身 / 待接入**：本地 PostgreSQL 16 实接（10 条必测命令 + 隔离临时库 E2E 冒烟 104/104）；本地文件存储 `PILOT_ARTIFACT_DIR` 实接（S3 替身，P9 T46–T48 再换）；W11–W13 全部复用 `pilot.application.delivery` 应用用例（`generate_package` / `read_download` / `package_manifest`）+ `ArtifactStore(request.app.state.settings.artifact_dir)`（逐请求构造，无模块级缓存），未在 web 层重复任何领域规则或渲染逻辑；无待接入项阻塞本切片。

---

## 1. 精确变更文件清单

| 文件 | 状态 | 说明 |
|---|---|---|
| `src/pilot/web/routes.py` | +243 行 | W11 `GET /web/quotes/{quote_id}/delivery`、W12 `POST /web/quotes/{quote_id}/artifacts`、W13 `GET /web/artifacts/{artifact_id}/download` 三条页面路由 + `_delivery_center_context` / `_web_artifacts` / `_delivery_blockers` / `_rerender_delivery_center` 辅助；全部规则经应用用例，`ArtifactStore(settings.artifact_dir)` 逐请求构造 |
| `src/pilot/web/templates/delivery/center.html` | 新增 205 行 | W11 交付中心页（报价快照、交付包元数据、4 文件清单表、生成表单、阻断提示、不可下载标注），UTF-8 无 BOM + LF |
| `src/pilot/web/forms.py` | +12 行 | `parse_delivery_request_form`：W12 表单 `revision`（正整数）+ `content_hash`（64hex）解析（标准库 `parse_qs`，未新增任何依赖） |
| `src/pilot/web/rendering.py` | +1 行 | flash 白名单新增 `delivery_generated` → success「正式交付包已生成，共 4 份交付文件，可逐一授权下载。」 |
| `src/pilot/web/templates/opportunities/detail.html` | +4/−2 行 | W04 报价状态改为中文标签 tag（`DELIVERED`→「已交付」等 8 态映射，未知名回落原码）；新增 DELIVERED 分支提示「报价已交付，可在交付中心下载 4 份正式交付文件。」；`links.delivery` 按钮与 W11 路由本就一致，未改动 |

**未触碰（红线全部守住）**：`src/pilot/**`（web 除外）、`tests/**`、`migrations/**`、`pyproject.toml`、`uv.lock`、`docs/**`、`planning/**`、`scripts/**`、`fixtures/**`、`design-system/**`、`compose.yaml`、`src/pilot/web/static/*`（复用既有样式/脚本，零 CSS/JS 改动）。worktree 中 docs/planning/scripts 的 13 个既有未暂存 CRLF 噪音文件为派发时携带的他人工作区改动，未触碰、未暂存。

## 2. W11–W13 精确路由 / 表单字段 / HTML 选择器（供 QA-T14 编写 `/web/**` 测试与截图脚本）

### 2.1 路由与状态码

| # | 方法与路径 | 成功 | 权限 / 失败（全部 HTML） |
|---|---|---|---|
| W11 | `GET /web/quotes/{quote_id}/delivery` | sales owner `200`（`delivery/center.html`） | 未认证 `401 unauthorized`；停用成员 `403 forbidden`；受派审批人（technical/finance 且有本报价任务）`403 forbidden`（`get_quote` 语义）；非 sales / 非 owner / 跨租户 / 不存在 `404 not_found`；库不可用 `503 service_unavailable` |
| W12 | `POST /web/quotes/{quote_id}/artifacts` | `303 See Other` → `/web/quotes/{quote_id}/delivery?flash=delivery_generated`（201/200 均重定向） | Cookie 认证缺/错 `csrf_token` → `403 forbidden` 错误页；`409 not_approved/quote_rejected/quote_expired/version_superseded/price_expired/idempotency_conflict`、`412 version_mismatch/content_hash_mismatch`、`422 invalid_request`、`503 service_unavailable` → **重渲染 W11 返回对应状态码**（错误 code pill + 中文提示 + **换发新 `idempotency_key`**）；`403/404` → `errors/error.html` |
| W13 | `GET /web/artifacts/{artifact_id}/download` | `200` 文件流 + `Content-Type`（DB 登记值）、`Content-Length`、`Content-Disposition: attachment; filename="<filename>"`、`X-Content-SHA256`、`X-Trace-ID`、`Cache-Control: no-store`、`X-Content-Type-Options: nosniff` | 未认证 `401`；停用成员/非 sales 角色 `403 forbidden`；跨租户 / 非 owner / 不存在 `404 not_found`；旧版 `409 version_superseded`、驳回 `409 quote_rejected`、过期 `409 quote_expired`（EXPIRED 先持久化）、未批准 `409 not_approved`、价表过期 `409 price_expired`；文件缺失/digest 不符 `503 service_unavailable`（均渲染 HTML 错误页，零字节/零路径泄露） |

- W11 数据源：`quoting.get_quote`（自动触发 §5.4 懒过期）+ `delivery.package_manifest`（最新 revision 的 FORMAL 包，无包 `None`）；`delivery_count = 1 if package else 0`（一版一包唯一约束下与 §2.6 计数口径一致）。
- W12 表单经标准库 `parse_qs` 解析，`idempotency_key` 用 `security.validate_idempotency_key`（`^[!-~]{1,128}$`），非法 → `422 invalid_request`（field_errors `["idempotency_key"]`）重渲染换新键。
- W13 与 `/v1/artifacts/{id}/download` 共用 `read_download`（同一鉴权/状态检查/审计/头），成功写 `artifact.downloaded` 审计。

### 2.2 W12 表单字段（`POST`，`application/x-www-form-urlencoded`）

| 字段 | 类型 | 说明 |
|---|---|---|
| `csrf_token` | hidden | 与 `pilot_csrf` cookie 双提交；Bearer 头豁免 |
| `idempotency_key` | hidden | 服务端每渲染生成 32-hex；错误重渲染必换新 |
| `revision` | hidden | 正整数（`^[1-9][0-9]*$`），错误 → `422 invalid_request`（field `revision`） |
| `content_hash` | hidden | 64 位小写 hex，错误 → `422 invalid_request`（field `content_hash`） |

### 2.3 `delivery/center.html` Context（§8.6.3）

- `quote`：`quote_id / opportunity_id / revision / status / currency / gross_total / discount_rate / content_hash / valid_until / row_version / can_request` + 任务要求展示的 `price_version / release_id / template_version`
- `package`：`PackageManifest`|null（含 `manifest` / `artifacts`）；`artifacts`：4 行，`download_url` 已改写为 `/web/artifacts/{artifact_id}/download`
- `request_form`：`{"idempotency_key": 32hex, "revision": int, "content_hash": 64hex}`
- `blockers`：`[str]` 服务端中文计算；`delivery_count`：`0/1`
- 通用：`actor / csrf_token / flash / errors / nav`

### 2.4 HTML 选择器（QA 断言锚点）

| 锚点 | 选择器 / 文本 |
|---|---|
| 生成表单 | `form.delivery-request-form[action="/web/quotes/{quote_id}/artifacts"]`，含 `data-single-submit`，4 个 hidden（`csrf_token`/`idempotency_key`/`revision`/`content_hash`），提交按钮文本「生成正式交付包」 |
| `delivery_count` | 报价快照 panel `section.panel[data-delivery-count="0|1"]`，及 `dd[data-delivery-count-value]` |
| 文件清单表 | `.delivery-files-table table`，列：文件名（`<code>`）/ 类型（「报价单（QUOTE）」等中文+原码）/ 格式 / 字节大小（`td.num`）/ SHA-256（`code.hash-code`）/ 下载 |
| 下载链接 | `a.artifact-download[href="/web/artifacts/{artifact_id}/download"]`，按钮文本「下载报价单/实施方案/引用清单/文件清单」 |
| 不可下载标注 | `<span class="tag tag-neutral">已失效，不可下载</span>`（EXPIRED/SUPERSEDED 等状态下的历史包行） |
| 阻断提示 | `div.alert-warning.delivery-blockers ul li`（DRAFT/IN_REVIEW/REJECTED/EXPIRED/SUPERSEDED/CANCELLED 中文文案见 §3.4 落地表） |
| 状态 tag | `quote_summary`（W04）与 W11 页头均为 `span.tag` 中文标签；`DELIVERED`→「已交付」 |
| flash | `?flash=delivery_generated` → `div.flash-success`「正式交付包已生成…」 |
| 错误重渲染 | `div.alert-error span.code-pill`（如 `content_hash_mismatch`），HTTP 状态码与业务码一致 |

### 2.5 服务端中文阻断文案（`_DELIVERY_STATE_HINTS`）

| 状态 | blockers[0] |
|---|---|
| DRAFT | 报价尚未送审，暂不可申请交付。 |
| IN_REVIEW | 报价审批进行中，暂不可申请交付。 |
| REJECTED | 报价已被驳回，需创建新版本后重新送审。 |
| EXPIRED | 报价已过期，需创建新版本。 |
| SUPERSEDED | 该版本已被新版本替代，请进入最新版本的交付中心。 |
| CANCELLED | 该版本已取消，不可交付。 |

存在历史包且状态不可下载时追加：「已生成过的历史交付包不再提供下载。」（页面不渲染任何有效下载按钮）

## 3. 必测命令结果（10/10 退出码 0，在最终提交 `a6c4780` 上；`PILOT_*` 进程内加载 `F:\study\opportunity-pilot\.env`，未复制未打印）

| # | 命令 | 结果 |
|---|---|---|
| 1 | `python -I -B -X utf8 scripts/check_project.py` | 0（校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项） |
| 2 | `uv lock --check` | 0（Resolved 42 packages） |
| 3 | `uv sync --frozen --group dev` | 0 |
| 4 | `uv run --frozen ruff check src tests migrations scripts/…` | 0（All checks passed） |
| 5 | `uv run --frozen ruff format --check …` | 0（77 files already formatted） |
| 6 | `uv run --frozen mypy …` | 0（Success: no issues found in 77 source files，strict） |
| 7 | `uv run --frozen pytest -q -m "not postgres"` | 0（202 passed） |
| 8 | `PILOT_TEST_POSTGRES=1 uv run --frozen pytest -q` | 0（**333 passed**，T10/T13 既有 `/web/**` 断言零回归） |
| 9 | `uv run --frozen alembic check` | 0（No new upgrade operations detected） |
| 10 | `uv run --frozen python -X utf8 scripts/verify_postgres.py` | 0（隔离临时库迁移升/降/复升 + 131 项 postgres 测试通过，库已清理） |

## 4. 隔离 E2E 冒烟结果（临时库 `pilot_t14fe_smoke_*` + 临时 `PILOT_ARTIFACT_DIR`，TestClient(create_app())，**104/104 全 PASS**）

冒烟脚本（chat-scratch，不入库）：`C:\Users\Lenovo\AppData\Roaming\orca\chat-scratch\e7fd48bf8485648582adede7821d4427\p2-t14\smoke_t14_fe.py`。覆盖：

- **W04 → W11 全态**：DRAFT（无表单 + 阻断 + `data-delivery-count="0"`）→ 提交审批 → IN_REVIEW 无表单 → 仅 tech 同意（单审）仍无表单 → 双审通过 APPROVED：渲染生成表单（hidden 绑定 revision=1 / content_hash=C01 向量 `421cf87c…`，csrf 隐藏值与 Set-Cookie 一致，idempotency_key 32-hex）。
- **W12**：缺 CSRF `403` HTML 且 0 包；错误 `content_hash` → `412` HTML 重渲染（`content_hash_mismatch` pill + 表单保留 + **新 idempotency_key**）；正确提交 → `303` → `/web/quotes/{id}/delivery?flash=delivery_generated`；DB 1 包 4 件、quote `DELIVERED`；同键重放与不同键重复申请均 `303` 且仍 1 包 4 件。
- **W11 生成后**：flash 提示、`data-delivery-count="1"`、4 份文件清单（quote.html/proposal.html/citations.csv/manifest.json，含字节大小、SHA-256 摘要与 W13 链接）、包元数据（PKG-*/P2-TPL-1/PL-01/K1）；零泄露（无 artifact_dir 路径、无 `r1/` object_key、无审批意见、无 `D1@1`）。
- **W13 授权下载**：4 文件逐一 `200`，响应头齐全（`Content-Disposition: attachment; filename="…"`、`X-Content-SHA256`、`Content-Length`、`no-store`、`nosniff`、`X-Trace-ID`），下载字节 SHA-256 与清单逐字节一致；`quote.html` 含 353464.00/312800.00/40664.00/0.080000/PL-01/K1/P2-TPL-1；`citations.csv` 表头 + D1@2/D2@1、无 D1@1；`manifest.json` `p2-manifest-v1`、files=3、manifest_file 无自身 digest；`artifact.downloaded` 审计恰 4 条。
- **错误与权限**：跨租户 `sales_2` W11/W12/W13 → `404` HTML；`tech_1`/`fin_1`/`pm_1` W13 → `403` HTML（tech_1 W11 `403`、pm_1 W11 `404`）；停用成员 W11/W13 `403`、Bearer 同键重放 W12 亦 `403`（实时鉴权先于幂等）；未认证 `401` HTML；过期报价 W13 → `409 quote_expired` 且库内持久化 `EXPIRED`，W11 显示过期阻断 + 历史包「已失效，不可下载」且无下载链接；REJECTED 报价 W11 无表单且不泄露内部驳回理由。
- **W01–W10 回归**：W01/W02/W04/W06/W08 抽查 200，`/web/nope` 404 HTML。
- **清理与隔离**：跑完 `DROP DATABASE` + 删除临时 artifact 目录；开发库冒烟前后快照完全一致（users_total=6、orphans=0、无 `pilot_*` 临时库残留）；磁盘对象路径布局 `{tenant}/{quote}/r1/{filename}` 冒烟中实测。

## 5. 开发库终态披露（诚实核对）

`tenants=['t_demo','t_other']`、`users_total=6`、`orphans=0`、无 `pilot_*` 临时库残留 ✔；`quotes / delivery_packages / artifacts / audit_events` 全 0 行 ✔。业务表非全 0：`t_demo` 含本地演示种子数据（`OP-001` 三园区门禁项目、`ACME`、8 产品、双租户 PL-01 价表，源自 park.json 演示种子，为本机演示环境有意布设，**非 T14-FE 写入**；冒烟前后快照逐表一致证明本切片零新增零修改）。另在冒烟前的一次采样中观察到 2 个瞬态 UUID 测试租户（并发集成测试进行中的在途行，无用户/无报价，随后自行消失，终态不存在）。git status：`src/pilot/web/**` 全部已提交；worktree 内 docs/planning/scripts 13 个文件的既有 CRLF 噪音未触碰。

## 6. 给 QA-T14 的补充口径

1. **W11 由受派审批人访问是 `403`**（`get_quote` §2.2.7 语义），而 **W12 POST 由非 sales 角色调用是 `404`**（`generate_package` 的 owner 隐藏口径，T14-BE 报告 §2.5 已定）——两者分别与 §2.3 矩阵的「受派 403（审批端点）」「生成非 owner 404」对应，QA 断言请按各自端点区分。
2. `delivery_count` 以包计（一版一包，唯一约束兜底），W11 页面 `data-delivery-count` 即 §2.6 口径；无包 `0`、最新 revision 有 FORMAL 包 `1`。
3. W12 幂等键作用域与 `/v1` 完全一致（`operation='artifact.generate'`，`route='/v1/quotes/{quote_id}/artifacts'`），web 层不另设作用域；同键重放 303、不同键 200 → 均表现为 303 重定向回 W11，QA 用 DB 行数/审计数区分。
4. 412 重渲染保留表单与全部隐藏域并**换发新 idempotency_key**（`hidden_value(body, "idempotency_key")` 前后不同）；422（revision/content_hash 格式错）同样重渲染。
5. 懒过期路径（`409 quote_expired`）在 `web_transaction` 内与 `/v1` 走同一 `commit_round_expiry` 短事务模式，EXPIRED 已在答 409 前持久化（冒烟实测）。
6. 页面错误全链 HTML：`errors/error.html`（`请求未完成` + `<code class="code">{code}</code>` + `X-Trace-ID`），无 JSON 兜底泄漏；`/web/**` 未知路径仍由既有 catch-all 返回 HTML 404。

# T14-BE 盲审 R1 返工报告（H1 / H3 / H4 / M1 / M2 / M3 后端项）

- **分支**：`feat/p2-t14-be`（未动基线，未触碰 `feat/p2-t14`）
- **返工 Commit**：`df20792`（`fix(T14-BE): R1 blind-review rework — H1/H3/H4 and M1/M2/M3 backend fixes`），接续 `c942c67`
- **推送**：`origin/feat/p2-t14-be` `c942c67..df20792` 已推送；未创建 PR
- **变更**：2 个白名单文件，+157 / −84 行；**零触碰** `src/pilot/web/**`、`tests/**`、`migrations/**`、`pyproject.toml`/`uv.lock`、`docs/**`、`planning/**`、`scripts/**`
- **实接 / 替身 / 待接入**：PostgreSQL 16 与本地 `PILOT_ARTIFACT_DIR` 存储实接（S3 替身留 P9）；K1 引用为合成替身常量（P5/P6 替换）；M3 磁盘模板加载已实接、待 `feat/p2-t14` 汇合后自动生效（汇合前自动回退内嵌模板，无阻塞待接入）。

## 1. 变更文件清单

| 文件 | 修复项 | 内容 |
|---|---|---|
| `src/pilot/application/delivery.py` | H1/H4/M1/M2 | 见 §2 逐项 |
| `src/pilot/application/delivery_render.py` | H3/M3 | 见 §2 逐项 |

## 2. 逐项修复说明

### H1 · 既有包 200 路径补齐 `idempotency.store`
`generate_package` 命中 `existing = _formal_package(...)` 后、返回 `PackageResult(200, body)` 前，显式调用 `idempotency.store(..., status_code=200, body=body)`。不同键命中既有 FORMAL 包（含并发竞态 loser）不再遗留 `status_code=NULL` 占位行，同一键重试稳定返回缓存 200（冒烟实测：`H1 dup-key replay 200` + `idempotency_records.status_code == 200` 且 `response_json` 非空）。

### H3 · CSV/JSON 不再经 HTML 转义
- Jinja2 环境改用 `select_autoescape(enabled_extensions=("html","htm","xml"), default_for_string=False)`：仅真实模板文件按扩展名转义，`quote.html`/`proposal.html` 保持 `autoescape` 防 XSS；
- `CITATIONS` 直接输出 `delivery.citations_csv_bytes(citations)` 原始 RFC 4180 字节；`MANIFEST` 直接输出 `delivery.manifest_json_bytes(...)`（`sort_keys=True, indent=2` + 换行），两者完全不经过模板渲染；
- 冒烟实测（H3 四项 PASS）：`含"引号"&<标签>,逗号` 与 `a"b\r\nc` 输出为 `""` 双引号转义的合法 CSV，零 `&#34;`/`&amp;`/`&lt;`/`&gt;`；manifest `files[2].size_bytes` 与 CSV 实际字节一致；HTML 仍含转义。

### H4 · 受派审批人 403
实时鉴权门禁（`idempotency.reserve` 之前）对齐 T12/T13：`actor.role in REVIEWER_ROLES` 且同租户 `review_tasks` 存在 `quote_id==quote_id AND assignee_id==actor.user_id` 行 → `errors.forbidden()`（403）；其余非 sales（未受派审批人、pm、knowledge_admin）与非 owner 销售 → 404。冒烟实测：tech_1/fin_1 403 `forbidden`，pm_1/curator_1 404。

### M1 · fail-closed
1. `read_download` 状态判定改为白名单：仅 `APPROVED`/`DELIVERED` 继续走文件校验；`CANCELLED`、任何未知/未来状态一律 409 `state_conflict`（旧版/REJECTED/EXPIRED/DRAFT/IN_REVIEW 仍保留各自精确码：先 `version_superseded` 门禁，再 `not_approved`/`quote_rejected`/`quote_expired` 由 `delivery.delivery_state_error` 于生成路径共用）。说明：`delivery_state_error` 保留 AC1 生成语义（`SUPERSEDED/CANCELLED → version_superseded`），下载路径按返工指令使用独立白名单 → `CANCELLED` 下载 409 `state_conflict`（冒烟实测）。
2. `generate_package` 在 `visible_citations(...)` 返回空时立即 `raise unavailable()`（503），不再生成无数据行的 `citations.csv`。

### M2 · promote 纳入保护 + 单一时钟 + 清理
1. `artifact_store.promote(staging, object_root)`、包回读、`idempotency.store` 全部移入同一个 `try/except` 块：promote 前失败 → `discard_staging`；promote 成功后任何失败 → `discard_formal(object_root)` + `discard_staging`，绝不留孤儿正式目录阻断重试（单测实测：promote 成功→注入清理→正式目录与 staging 均消失；二次 promote 冲突→staging 可清理）。
2. `_insert_delivery_rows` 显式传 `generated_at=db_now`（与 `render_artifacts(..., generated_at=iso_z(db_now))` 同一锁后 `clock_timestamp()` 采样），冒烟实测 DB `delivery_packages.generated_at` 与 `manifest["generated_at"]` 逐微秒一致（17ms 双时钟漂移消除）。
3. `_proposal_lines_payload` 改为直接复用已查询的 `proposal_row["lines"]`（删除无 rev 过滤的重复查询）；删除死常量 `_DOWNLOAD_AUDIT_CHUNK`。

### M3 · 磁盘模板加载 + VERSION 校验
- 新增 `DEFAULT_ARTIFACTS_TEMPLATE_DIR = src/pilot/web/templates/artifacts`（模块常量）；
- `render_artifacts(..., templates_dir: Path | None = None, expected_template_version: str = TEMPLATE_VERSION)`：当模板目录存在时，四个 `.j2` 文件齐备 + `(dir/"VERSION").read_text().strip()` 必须同时等于冻结常量 `P2-TPL-1` 与 `expected_template_version`，否则 fail-closed 503；HTML 用 `FileSystemLoader` + `select_autoescape` 加载；`citations.csv.j2`/`manifest.json.j2` 仅做存在性校验，实际字节仍由纯函数生成（RFC 4180 / JSON 零 HTML 转义污染）；
- 目录不存在（本分支未汇合 FE 前）自动回退内嵌模板（`DictLoader`，同名键 `quote.html.j2`/`proposal.html.j2`），10 条命令在本分支独立全绿；
- `templates_dir` 参数可注入：冒烟实测临时目录 + 合法 `VERSION` 渲染成功、篡改 `VERSION=P2-TPL-9` 503、缺 `proposal.html.j2` 503。

## 3. 必测命令结果（10/10 退出码 0，提交 `df20792`）

| # | 命令 | 结果 |
|---|---|---|
| 1 | `python -I -B -X utf8 scripts/check_project.py` | 0 |
| 2 | `uv lock --check` | 0 |
| 3 | `uv sync --frozen --group dev` | 0 |
| 4 | `ruff check …` | 0（All checks passed，0 warnings） |
| 5 | `ruff format --check …` | 0（77 files already formatted） |
| 6 | `mypy …` | 0（no issues in 77 source files, strict） |
| 7 | `pytest -q -m "not postgres"` | 0（202 passed） |
| 8 | `PILOT_TEST_POSTGRES=1 pytest -q` | 0（**333 passed**，T01–T13 零回归） |
| 9 | `alembic check` | 0 |
| 10 | `python -X utf8 scripts/verify_postgres.py` | 0（隔离库 131 passed，临时库已清理） |

环境：`PILOT_*` 进程内加载 `F:\study\opportunity-pilot\.env`（未复制、未打印）；冒烟用临时库 + 临时目录，未污染 git status。

## 4. 隔离冒烟 R1 项实测（81 项检查全 PASS，临时库 `pilot_t14_smoke_*`）

- **H1**：不同键 key2 命中既有包 200 → 同键重放仍 200；`idempotency_records.status_code==200`、`response_json` 非 NULL。
- **H3**：特殊字符引用（`含"引号"&<标签>,逗号` / `a"b\r\nc`）→ CSV 为 `""` 转义合法 RFC 4180，零 HTML 实体；HTML 产物仍转义；manifest 尺寸与 CSV 字节互验一致。
- **H4**：tech_1/fin_1 生成 403 `forbidden`；pm_1/curator_1 404。
- **M1**：CANCELLED 报价下载 409 `state_conflict`（白名单拒绝）；`delivery_state_error("CANCELLED")=="version_superseded"`、未知态 `=="state_conflict"`（生成路径口径）。
- **M2**：`delivery_packages.generated_at` ≡ `manifest["generated_at"]`（逐微秒）；promote 后注入异常 → 正式目录 0 残留（既有 audit-failure 503 用例 0 孤儿文件继续 PASS）。
- **M3**：临时模板目录 + 合法 `VERSION` 渲染成功；篡改 `VERSION` fail-closed；缺模板文件 fail-closed。
- 既有链路全部保持 PASS：C01 全链、幂等、下载字节/头/审计、C07 跨租户、撤权、C04、过期懒提交、AC8 回滚、防穿越、412 前提码。
- 开发库洁净：`users_total=6, orphans=0`，非种子业务表全 0 行（仅 P1/P2 seed 基线 1 商机/1 客户/每租户 4 products+1 price_book），无临时库残留。

## 5. 备注

- M1 的 `CANCELLED → state_conflict`（下载）与 AC1 的 `CANCELLED → version_superseded`（生成）并存：两者分别遵循返工指令 M1 与冻结契约 AC1 原文，互不冲突（不同端点）。
- H2（FE 截图）与 M3 的 `src/pilot/web/**` 落盘归 `T14-FE`；本切片已按指令提供加载与 fail-closed 校验，汇合后即刻生效。

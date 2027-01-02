# T14-BE 执行报告 · E09 交付包 / 授权下载（Wave 03 / P2 末项后端切片）

- **分支**：`feat/p2-t14-be`（基于 `origin/feat/w1-p0-p1` @ `5051969`）
- **Commit**：`c942c67f2a904019f7ed1ed013e8755925e9784f`
- **推送**：`origin/feat/p2-t14-be` 已推送（未创建 PR，等待 T14-FE / QA-T14 汇合后统一创建）
- **变更**：8 个文件（5 新增 3 微调），+1615 / -1 行，全部位于 T14-BE 白名单内
- **实接 / 替身 / 待接入**：本地 PostgreSQL 16 实接、本地文件存储 `PILOT_ARTIFACT_DIR` 实接（S3 替身，P9 T46–T48 再换）；K1 引用为合成替身常量（P5/P6 替换）；无待接入项阻塞本切片。

---

## 1. 精确变更文件清单

| 文件 | 状态 | 说明 |
|---|---|---|
| `src/pilot/domain/delivery.py` | 新增 253 行 | 纯 Python：4 文件 ArtifactSpec 计划、`visible_citations` K1 白名单（永不出现 D1@1）、`p2-manifest-v1` 构建、RFC 4180 CSV 字节、`object_key` 四段字符集校验。仅 import `json/dataclasses/pilot`（通过既有 domain 纯度扫描 allowlist） |
| `src/pilot/application/delivery_render.py` | 新增 277 行 | 冻结 P2-TPL-1 渲染器：4 个 Jinja2 模板内嵌于应用层（**未触碰 `src/pilot/web/**`**），`autoescape=True`；manifest 字节由 domain 层 `json.dumps(sort_keys, indent=2)+"\n"` 生成；CSV 字节由 domain 层序列化后经模板占位输出 |
| `src/pilot/application/delivery.py` | 新增 824 行 | 应用用例 `generate_package` / `read_download` / `package_manifest`（W11 复用） |
| `src/pilot/adapters/artifact_store.py` | 新增 125 行 | 本地存储：`_staging/{package_id}/` 写入→摘要复核→整目录原子 rename 到 `{tenant}/{quote}/r{rev}/`；`resolve().is_relative_to` 防穿越；失败清理 staging 与 formal |
| `src/pilot/api/deliveries.py` | 新增 110 行 | `POST /v1/quotes/{quote_id}/artifacts`、`GET /v1/artifacts/{artifact_id}/download` 路由（仅鉴权/解析/事务包裹，规则全部在应用用例） |
| `src/pilot/api/main.py` | +2 行 | 注册 `deliveries_router` |
| `src/pilot/application/errors.py` | +5 行 | 新增 `not_approved()` 409 工厂并注册进 `for_code` 映射（§2.4 契约码，此前缺失） |
| `src/pilot/application/expiry.py` | +19 行 | 新增 `price_book_window_valid(conn, tenant_id, db_now)`：用采样后的 `db_now` 判 PL-01 窗口（CCR-T12 口径） |

**未触碰（红线全部守住）**：`src/pilot/web/**`、`tests/**`、`migrations/**`、`pyproject.toml`、`uv.lock`、`docs/**`、`planning/**`、`scripts/**`、`fixtures/**`、`compose.yaml`（本 worktree 中 docs/planning/scripts 的既有未暂存改动是检出时携带的他人工作区噪音，未纳入提交）。

## 2. 供 T14-FE（W11–W13）与 QA-T14 直接复用的契约

### 2.1 路由

| 方法与路径 | 成功码 | 权限 | 幂等 |
|---|---|---|---|
| `POST /v1/quotes/{quote_id}/artifacts` | 201 新建；200 已有包（不同键）；201 同键缓存重放 | 仅 `sales owner`；未认证 401；停用 403；受派审批人/其他角色 404；非 owner 销售 404 | 必须（`operation="artifact.generate"`，`route="/v1/quotes/{quote_id}/artifacts"`，`resource_id=quote_id`） |
| `GET /v1/artifacts/{artifact_id}/download` | 200 文件流 | R6 实时鉴权：非 sales 角色 403；不存在/跨租户/非 owner 404；停用 403 | 不需要；每次成功写 `artifact.downloaded` 审计 |

### 2.2 应用用例签名（W11–W13 直接调用，禁止绕开）

```python
# src/pilot/application/delivery.py
def generate_package(
    conn, actor: Member, quote_id: str, *,
    payload: Mapping | DeliveryRequest,       # {"revision": int>=1, "content_hash": 64hex} extra=forbid
    idempotency_key: str, trace_id: str,
    artifact_store: ArtifactStore,            # ArtifactStore(settings.artifact_dir)
) -> PackageResult                             # .status_code (201/200), .body: PackageManifest dict

def read_download(
    conn, actor: Member, artifact_id: str, *,
    trace_id: str, artifact_store: ArtifactStore,
) -> ArtifactDownload                          # .body: {artifact_id, package_id, kind, format, filename,
                                               #         content_type, size_bytes, digest}; .data: bytes

def package_manifest(conn, actor: Member, quote_id: str) -> dict | None
# W11 交付中心用：sales owner，无包返回 None；任何不可见 404
```

```python
# src/pilot/adapters/artifact_store.py
ArtifactStore(root: Path)     # root = settings.artifact_dir（config 已有，默认 tmp/artifacts，tmp/ 已被 .gitignore 忽略）
  .render_to_staging(package_id, [(filename, bytes)]) -> Path
  .promote(staging, object_key)               # 原子 rename staging 目录 → {tenant}/{quote}/r{rev}/
  .discard_staging(package_id) / .discard_formal(object_key)
  .read_formal(object_key, expected_digest) -> bytes   # 503 兜底：越界/缺失/摘要不符
```

```python
# src/pilot/application/delivery_render.py
TEMPLATE_VERSION = "P2-TPL-1"                  # 与 quotes.template_version 不一致 → 503 fail-closed
render_artifacts(*, package_id, tenant_id, opportunity, requirement, proposal,
                 quote, citations, generated_at) -> list[RenderedArtifact]
# 输入全部来自批准快照（§8.5 Context 白名单）；固定顺序 QUOTE→PROPOSAL→CITATIONS→MANIFEST
```

### 2.3 响应结构 `PackageManifest`（201/200 同体；Pydantic 模型 `PackageManifestOut`）

```json
{
  "package_id": "PKG-...", "status": "FORMAL",
  "quote_id": "Q-...", "revision": 1, "content_hash": "<64hex>",
  "template_version": "P2-TPL-1", "price_version": "PL-01",
  "release_id": "K1", "approval_policy_version": "P2-AP-1",
  "generated_at": "2026-12-31T00:00:00Z",
  "manifest": { "...p2-manifest-v1 完整对象（§8.3，files 仅列 3 个先渲染文件，manifest_file 无自身 digest）..." },
  "artifacts": [ { "id": "ART-...", "kind": "QUOTE", "format": "html", "filename": "quote.html",
                   "size_bytes": 2209, "digest": "<64hex>", "content_type": "text/html; charset=utf-8",
                   "download_url": "/v1/artifacts/ART-.../download" }, ... ]
}
```
`artifacts` 固定顺序 `[QUOTE, PROPOSAL, CITATIONS, MANIFEST]`。

### 2.4 artifact 枚举与文件清单（一版一包 4 文件，AC2）

| 顺序 | kind | format | filename | content_type | object_key |
|---:|---|---|---|---|---|
| 1 | `QUOTE` | `html` | `quote.html` | `text/html; charset=utf-8` | `{tenant_id}/{quote_id}/r{rev}/quote.html` |
| 2 | `PROPOSAL` | `html` | `proposal.html` | `text/html; charset=utf-8` | 同目录 |
| 3 | `CITATIONS` | `csv` | `citations.csv` | `text/csv; charset=utf-8` | 同目录 |
| 4 | `MANIFEST` | `json` | `manifest.json` | `application/json; charset=utf-8` | 同目录 |

- `manifest.json`：`schema_version="p2-manifest-v1"`；`files` 仅列 QUOTE/PROPOSAL/CITATIONS（真实 SHA-256/字节数）；`manifest_file` 标识自身（无 digest）；`gross_total` 固定 2 位小数字符串。
- `citations.csv`：表头 `release_id,document_id,title,page,paragraph,quote`，RFC 4180，CRLF，UTF-8 无 BOM，按 `(release_id,document_id)` 升序，仅 `D1@2`、`D2@1`（**永不出现 D1@1**）。
- `quote.html`：SKU/数量/未税单价/未税小计/折后净额/税额/含税/小计/净额/税额/含税总额/预算/折扣率/税率/币种/价表版本 PL-01/release_id K1/模板版本 P2-TPL-1/content_hash 逐分来自批准快照（冒烟已实测 C01 向量 353464.00/312800.00/40664.00 等全部在渲染字节中）。
- 下载响应头：`Content-Type`、`Content-Length`、`Content-Disposition: attachment; filename="<filename>"`（ASCII 白名单文件名，无 CRLF）、`X-Content-SHA256: <digest>`、`X-Trace-ID`、`Cache-Control: no-store`、`X-Content-Type-Options: nosniff`。

### 2.5 错误码映射（生成 + 下载）

| 场景 | HTTP / code |
|---|---|
| 未认证 | 401 `unauthorized` |
| 停用成员（生成/下载/重放） | 403 `forbidden` |
| 非 sales 角色（pm/knowledge_admin/tech/fin）下载 | 403 `forbidden`（§2.2.10 第 1 步 + §2.3 “下载按 2.2.10 第 1 步 403”） |
| artifact 不存在 / 跨租户 / 非 owner 销售 | 404 `not_found`（零文件名/金额泄露） |
| 生成时非 sales 角色 / 受派审批人 | 404 `not_found`（§2.3 矩阵：非 owner 404） |
| body `revision` ≠ 最新 rev | 412 `version_mismatch` |
| body `content_hash` ≠ 当前摘要 | 412 `content_hash_mismatch` |
| 状态 `DRAFT`/`IN_REVIEW`、最新轮次非 APPROVED、决定不齐/摘要不符 | 409 `not_approved` |
| `REJECTED` | 409 `quote_rejected` |
| `EXPIRED`（含懒过期提交后） | 409 `quote_expired`（状态 EXPIRED + `quote.expired` 审计先提交，409 后答，CCR-T12/§5.3） |
| `SUPERSEDED`/`CANCELLED`、旧 rev 下载 | 409 `version_superseded` |
| 价表 PL-01 窗口失效 | 409 `price_expired` |
| 包/文件非 FORMAL、文件缺失、digest 不符、模板版本失配、路径越界 | 503 `service_unavailable`（retryable=true） |
| 同键异参 | 409 `idempotency_conflict` |

### 2.6 `delivery_count` 语义（QA 断言口径）

`delivery_count` = `SELECT count(*) FROM delivery_packages WHERE tenant_id=? AND quote_id=? AND quote_rev=<latest rev> AND status='FORMAL'`（按包计数，SSOT 不变量 6）。申请前 0；申请后 1（1 包 + 4 artifact 行）；同键重放与不同键重复申请均仍为 1（不新增文件/审计）。

### 2.7 审计事件（§7.2 白名单，`src/pilot/application/audit.py` 既有目录已含，无需改）

| action | resource_id | details |
|---|---|---|
| `artifact.generated` | `package_id` | `{quote_id, quote_rev, content_hash, template_version, artifact_ids[4], kinds[4], formats[4]}` |
| `quote.delivered` | `quote_id` | `{revision, package_id, content_hash, template_version}` |
| `artifact.downloaded` | `artifact_id` | `{package_id, quote_id, quote_rev, kind, format, digest}`；拒绝/失败不写 |
| `quote.expired` / `review.round_expired` | 懒过期路径 | 与 T12/T13 既有目录一致 |

## 3. 契约关键口径核对记录

1. **任务卡 §2.2.13–15 编号与冻结契约的映射**：`docs/04-api/02-P2-sales-loop.md` 冻结版端点总数为 18 个，E09 两端点为 **§2.2.10**（生成 + 下载）；任务卡正文引用的 2.2.13/14/15 是编号偏移。以冻结文档为准：**P2 无独立的交付包列表/详情 /v1 端点**（§2.1 表格 18 行可核对），交付包元数据通过生成/重放响应返回；W11 页面数据由应用用例 `package_manifest` 提供（§8.6.3 `package`/`artifacts` 字段），W13 与 `/v1` 下载共用 `read_download`。
2. **生成件数与 kind/format**：严格 4 文件（§8.1 唯一推荐口径，D07 原型一致）：QUOTE/PROPOSAL html + CITATIONS csv + MANIFEST json。DB 约束 `uq_artifacts_quote_kind_format`、`ck_artifacts_kind_format`、`uq_delivery_packages_quote_rev` 兜底。
3. **重复申请 vs 幂等重放（§2.2.10 第 4 步 / §6.1）**：同键同参重放 → 实时鉴权（member/角色/owner 先于 reserve，H1）→ 缓存 201 原响应，不新增文件/审计；不同键已有 FORMAL 包 → **200** 现有 `PackageManifest`，不重复渲染、不新增审计；并发不同键 → 唯一约束兜底，一份 201 其余 200。
4. **DELIVERED 状态流转（§5.1）**：`APPROVED → DELIVERED`（生成，`row_version+1`，终态）；`DELIVERED` 修订 → 409 `state_conflict`（冒烟实测）；`DELIVERED` + `valid_until` 过期 → 懒过期 `EXPIRED`（文件保留私有目录，下载 409 `quote_expired`）。
5. **下载对旧版/过期/撤权/审批人的精确状态码**：非 sales（含历史审批人 tech/fin/pm/knowledge_admin）→ **403**（契约原文 “role 非 sales → 403”，任务卡 AC5 “非 sales 403”；§2.3 “下载按 2.2.10 第 1 步 403”）；不存在/跨租户/非 owner → **404**；旧 rev/SUPERSEDED → 409 `version_superseded`；REJECTED → 409 `quote_rejected`；EXPIRED → 409 `quote_expired`；DRAFT/IN_REVIEW → 409 `not_approved`；价表过期 → 409 `price_expired`（§5.4 第 6 步对下载生效）。
6. **CCR-T12 数据库时钟**：所有 `valid_until`/`deadline_at`/价表窗口判定在取锁后 `expiry.database_now`（`clock_timestamp()`）采样一次共用；生成/下载的懒过期走 T12 守卫模式——先回滚调用方事务（释放锁/丢弃幂等占位），同连接短事务提交 EXPIRED + 审计后再答 409（冒烟实测 `lazy expiry persisted EXPIRED`）。
7. **Windows 存储适配**：staging 整目录原子 rename 的目标必须是「修订目录 `{tenant}/{quote}/r{rev}/`」而非文件路径——Windows `rename(dir→文件路径)` 会把目标变成目录（已实测并修复）；`_fsync_directory` 在 Windows 打开目录句柄即拒（已移除，本地演示可接受）。
8. **domain 纯度 allowlist**：QA 既有门禁（`tests/unit/test_p2_pricing.py::test_domain_package_is_pure_python_without_framework_imports`）固定 `ALLOWED_TOP_LEVEL = {collections, dataclasses, decimal, enum, hashlib, json, typing, pilot}`，故 `domain/delivery.py` 未使用 `csv/io/re`，CSV 序列化手写 RFC 4180（引号加倍），字符集校验用 frozenset。QA-T14 无需扩 allowlist。

## 4. 必测命令结果（10/10 退出码 0，在最终提交 `c942c67` 上）

| # | 命令 | 结果 |
|---|---|---|
| 1 | `python -I -B -X utf8 scripts/check_project.py` | 0（校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项） |
| 2 | `uv lock --check` | 0（Resolved 42 packages） |
| 3 | `uv sync --frozen --group dev` | 0 |
| 4 | `uv run --frozen ruff check src tests migrations scripts/…` | 0（All checks passed） |
| 5 | `uv run --frozen ruff format --check …` | 0（77 files already formatted） |
| 6 | `uv run --frozen mypy …` | 0（no issues in 77 source files, strict） |
| 7 | `uv run --frozen pytest -q -m "not postgres"` | 0（**202 passed**） |
| 8 | `PILOT_TEST_POSTGRES=1 uv run --frozen pytest -q` | 0（**333 passed**，T01–T13 零回归） |
| 9 | `uv run --frozen alembic check` | 0（No new upgrade operations detected） |
| 10 | `uv run --frozen python -X utf8 scripts/verify_postgres.py` | 0（隔离临时库 131 passed，迁移升/降/复升验证，库已清理） |

环境说明：`PILOT_*` 凭据在进程内加载 `F:\study\opportunity-pilot\.env`（未复制、未打印）；冒烟使用独立临时库 + 临时 `PILOT_ARTIFACT_DIR`，未污染 git status；开发库核验 `tenants=['t_demo','t_other']`、`users_total=6`、`orphans=0`、业务表全 0 行、无临时库残留。

## 5. 隔离 E2E 冒烟结果（临时库 `pilot_t14_smoke_*` + 临时 artifact 目录，68 项检查全 PASS）

- **C01 全链**：8% 报价未审生成 409 `not_approved`（0 行）→ 仅 tech 通过仍 409 → 双审通过后生成 **201**（`delivery_count=1`，4 artifact 固定顺序，quote DELIVERED `row_version=1+3`）；`quote.html` 含 353464.00/312800.00/40664.00/176640.00/0.080000/0.130000/PL-01/K1/P2-TPL-1 且零内部审批文案/绝对路径；`citations.csv` 表头与 D1@2/D2@1 正确、无 D1@1；manifest `files=[quote.html,proposal.html,citations.csv]`、无自身 digest；**4 文件磁盘字节 SHA-256 与 DB digest 逐字节一致**。
- **幂等**：同键重放 201 缓存（0 新文件）；不同键 200 同 manifest（仍 1 包）。
- **授权下载**：200、字节与磁盘一致、全部响应头（X-Content-SHA256/nosniff/no-store/attachment/Content-Type）、`artifact.downloaded` 审计恰 1 条。
- **C04**：tech 同意 + fin 驳回 → 生成 409 `quote_rejected`、0 artifact。
- **C07/R6**：`sales_2`（t_other）生成/下载均 404；pm 下载 403；未认证 401；sales_1 停用后同键重放生成与下载均 403。
- **旧版**：DELIVERED 修订 409 `state_conflict`；APPROVED 修订（q2）201 建立旧版场景。
- **过期/价表**：`valid_until` 过期下载 → 409 `quote_expired` 且 EXPIRED 已持久化（审计同事务提交）；PL-01 窗口过期 → 生成 409 `price_expired`。
- **AC8 回滚**：注入 `record_audit` 抛 `SQLAlchemyError` → 503、DB 0 包/0 artifact/0 幂等占位、本地 **0 孤儿文件**。
- **防穿越**：`ArtifactStore.read_formal("../escape/…")` 拒绝；API 侧 `..%2F..%2F` 路径 4xx。
- **412**：错误 rev → 412 `version_mismatch`；错误 hash → 412 `content_hash_mismatch`。

## 6. 已知边界（诚实披露）

1. `read_download` 当前将文件整体读入内存后返回（本地演示规模 ≤ 数十 KB 可接受）；契约 §8.4 建议 64KiB 流式分块，若 QA 压测大文件需在 T14-FE 汇合切片中改为 `StreamingResponse`。
2. `package_manifest`（W11 用）暂未提供 quote-level 的 `delivery_count` 汇总函数；W11 可直接 `SELECT count(*)` 或调用 `package_manifest` 判 None（口径见 §2.6）。
3. `GET /v1/quotes/{id}` / `GET /v1/opportunities/{id}` 未追加 `delivery_count`/`delivery_package` 字段：冻结契约 §2.2.2 的扩展字段清单（`latest_quote_id/latest_quote_rev/quote_status/latest_quote_summary`）不含交付字段，追加属共享契约变更需 CCR；T10–T13 既有 333 测试零回归为最高优先。若 FE 需要，请走契约澄清，不在本切片私自改。
4. 模板为应用层内嵌 Jinja2 字面量（`src/pilot/web/templates/artifacts/*.j2` 归 T14-FE）；若 FE 后续落地磁盘模板，需同步 `TEMPLATE_VERSION` 校验点（`_fail_closed_template` + `delivery_render.TEMPLATE_VERSION`），避免双源渲染。

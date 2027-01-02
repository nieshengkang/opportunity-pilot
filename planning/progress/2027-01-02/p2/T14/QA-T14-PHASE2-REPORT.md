# T14-QA 第二阶段执行报告 · 2027-01-02（W11–W13 Web 集成 + C01–C04 真机回放 + PR #7）

- **分支**：`feat/p2-t14`（由 `feat/p2-t14-qa` @ `aefc692` 创建，`git merge --no-edit origin/feat/p2-t14-fe` 零冲突合入 `a6c4780`）
- **提交**：`17296a4`（合并 T14-FE）+ `2567b1f`（QA 第二阶段测试与证据）
- **HEAD SHA**：`2567b1f`（已推送 `origin/feat/p2-t14`）
- **PR**：#7 https://github.com/nieshengkang/opportunity-pilot/pull/7（base `feat/w1-p0-p1`，按指令未合并、未轮询 CI）
- **总变更文件数（vs `origin/feat/w1-p0-p1`）**：27 = T14-BE 8 + T14-FE 5 + QA-T14 14（2 个第一阶段测试 + `tests/integration/test_p2_web_t14.py` + `VERIFICATION.md` + 6 PNG + `samples/` 4 文件），零越界（零 `src/**` 手改、零 migrations/pyproject/uv.lock/docs/WORK_STATE/ISSUE_CATALOG/既有测试改动）。

## 1. 第二阶段交付内容

1. **`tests/integration/test_p2_web_t14.py`（10 条，`@pytest.mark.postgres`）**，全程 `tmp_path` 覆盖 `PILOT_ARTIFACT_DIR`、Cookie 经 `headers |= cookie_header(cookies)` 清零 Starlette warnings、teardown 完整清理 `[*roles]`（0 孤儿）：
   - **W04 → W11 各状态**：`test_w11_shows_blockers_without_request_form_before_approval`（DRAFT/IN_REVIEW 0 通过/仅 tech 单审/REJECTED/EXPIRED 五态均无 `delivery-request-form`、中文阻断提示、`data-delivery-count="0"`；EXPIRED 懒过期持久化 + `quote.expired` 审计 1 条；REJECTED 不泄露内部驳回理由）+ `test_w11_approved_shows_request_form_with_hidden_bindings`（APPROVED 展示 `delivery_count=0` 与含 4 隐藏域 `csrf_token`/`idempotency_key`(32hex)/`revision`/`content_hash` 的 W12 表单）。
   - **W12**：`test_w12_missing_csrf_is_forbidden_html_and_writes_nothing`（Cookie 认证 CSRF 不匹配/缺失 → 403 HTML 且 0 包 0 审计）；`test_w12_wrong_content_hash_rerenders_w11_with_new_idempotency_key`（错误 `content_hash` → 412 HTML 重渲染 W11、`content_hash_mismatch` code pill、换发新 `idempotency_key`、错误 rev 同验）；`test_w12_submit_redirects_to_w11_with_package_and_files`（有效 CSRF → `303 /web/quotes/{id}/delivery?flash=delivery_generated`、W11 显示 `delivery_count=1`、包元数据、4 文件清单表（文件名/kind/format/`size_bytes`/SHA-256/W13 链接）；同键重放与不同键重复提交均保持 `delivery_count=1` 且无新审计；W04 商机详情显示「已交付」中文标签与交付中心入口）。
   - **W13 与 R6**：`test_w13_owner_downloads_all_four_files_with_headers_and_audits`（4 文件逐一 200、字节 SHA-256 与清单逐字节一致、`Content-Disposition`/`X-Content-SHA256`/`X-Trace-ID`/`no-store`/`nosniff` 齐全、恰 4 条 `artifact.downloaded`）；`test_w13_and_w11_w12_are_hidden_or_forbidden_for_other_principals`（跨租户 sales_2 三路由 404 HTML 零泄露、非 sales 角色 W13 403、同租户非 owner 404、未认证三路由 401、停用成员（Cookie + Bearer 重放）403）；`test_w13_expired_quote_persists_expiry_and_answers_409`（过期 409 HTML + EXPIRED 持久化 + `quote.expired` 审计一次 + W11「已失效，不可下载」无下载链接）；`test_w13_superseded_legacy_artifact_is_not_downloadable`（修订后旧版 artifact W13 → 409 HTML 不返回字节流不写审计）；`test_w11_unknown_quote_is_hidden_404`。
2. **AC9 真机回放**（隔离临时库 `pilot_t14_ui_<hex>` → `alembic upgrade head` → p1+p2 seed → 临时 `PILOT_ARTIFACT_DIR` → 真实 `uvicorn pilot.api.main:app` 随机空闲端口 → 无头 Edge `--headless=new` 1440×1400 逐张独立 profile；回环代理按 `?walkthrough_actor=` 注入角色 JWT）：
   - **C03**：缺 `site_readers` 确认 → 200 重渲染 `requirements/edit.html` 缺项提示（E03 缺项 200 DRAFT 口径）；
   - **C02**：5% 超预算报价（364990.00 > 360000.00）送审 → **409 `quote_blocked`**，0 轮次 0 审计；
   - **C01**：修订为 8% → 送审 → tech_1/fin_1 双审通过 → W12 表单提交 303 `?flash=delivery_generated` → W13 逐件下载 4 文件（quote.html 2831 B / proposal.html 2617 B / citations.csv 394 B / manifest.json 1498 B）；
   - **C07**：`t_other` sales_2 生成 → 404 零泄露；
   - **C04**：独立商机 8% 报价 → tech 同意 + fin 驳回「需调整折扣」→ 生成 **409 `quote_rejected`** → 修订 V2（10%）→ 重审双通过 APPROVED；
   - 收尾：`uvicorn.terminate()` + `DROP DATABASE … WITH (FORCE)` + 临时目录清理；复查无 uvicorn 后台进程、无 `pilot_t14_%` 残留库。
3. **证据归档** `planning/progress/2027-01-02/p2/T14/`：
   - 6 张截图逐张目检（均为真实 uvicorn + Jinja2 渲染、中文清晰、无错位、无 500、非 D07 原型）：01 W11 阻断（草稿、`正式交付包数量 0`、无表单）、02 W11 可生成（已批准、`数量 0`、4 文件预告表 + 生成表单）、03 W11 交付包就绪（flash + 已交付 + `数量 1` + FORMAL 包元数据 + 4 文件清单表含 SHA-256 与下载按钮）、04 W13 下载的 quote.html（C01 逐分金额 353464.00/340000.00/312800.00/40664.00/360000.00/0.080000/0.130000、4 行 SKU、PL-01/K1/P2-TPL-1/content_hash；零内部审批意见零路径）、05 W13 下载的 proposal.html（容量 80/80/80·240、配置依据仅 D1@2/D2@1 零 D1@1）、06 W04 商机详情（`v2 · DELIVERED`、「已交付」tag、交付中心入口）。
   - `samples/` 4 文件为 W13 真实下载原始字节，SHA-256 与 `manifest.json` `files[]` 互验全部一致（脚本核验：`quote.html 65c3d250…`、`proposal.html c2056a78…`、`citations.csv 387476a7…`、`manifest.json 950b133c…`）。
   - `VERIFICATION.md`：AC1–AC10 逐条结论 + C01–C04 回放记录 + 10 条命令精确输出 + 实接/替身/待接入声明。

## 2. 10 条必测命令精确结果（最终 HEAD `2567b1f`，退出码全 0、0 warnings）

进程内加载 `F:\study\opportunity-pilot\.env` 的 `PILOT_*`（未复制、未打印凭据）；命令 8 设置 `PILOT_TEST_POSTGRES=1`：

| # | 命令 | 结果 |
|---|---|---|
| 1 | `python -I -B -X utf8 scripts/check_project.py` | 0（校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项） |
| 2 | `uv lock --check` | 0（Resolved 42 packages in 1ms） |
| 3 | `uv sync --frozen --group dev` | 0（Checked 41 packages in 7ms） |
| 4 | `uv run --frozen ruff check src tests migrations scripts/…` | 0（All checks passed!） |
| 5 | `uv run --frozen ruff format --check …` | 0（80 files already formatted） |
| 6 | `uv run --frozen mypy …` | 0（Success: no issues found in 80 source files，strict） |
| 7 | `uv run --frozen pytest -q -m "not postgres"` | 0（**257 passed, 156 deselected** in 2.56s） |
| 8 | `$env:PILOT_TEST_POSTGRES='1'; uv run --frozen pytest -q` | 0（**413 passed** in 121.27s；T14-BE 基线 333 → +80，零回归，0 warnings） |
| 9 | `uv run --frozen alembic check` | 0（No new upgrade operations detected.） |
| 10 | `uv run --frozen python -X utf8 scripts/verify_postgres.py` | 0（**156 passed, 257 deselected** in 122.36s；隔离临时库升/降/复升，库已清理） |

## 3. 核验结果汇总

- **0 warnings**：全量套件 413 passed 干净收尾；`/web` 测试 Cookie 全走 header 传递，无 Starlette 弃用告警。
- **0 孤儿**：命令 8 前后开发库实测 `users_total=6`、`tenants=['t_demo','t_other']`、`orphans=0`（memberships→users 左连接）、业务表（quotes/quote_lines/review_rounds/review_tasks/review_decisions/delivery_packages/artifacts/audit_events/idempotency_records）全 0 行、无 `pilot_check_%`/`pilot_t14_%` 残留库、无 uvicorn 后台残留、无 `tmp/artifacts` 污染（git status 无 tmp 条目）。
- **0 断链**：Python 脚本解析 `VERIFICATION.md` 全部相对 Markdown 链接，**25 条链接逐一存在，0 断链**（到仓库根为 5 级 `../../../../../`）。
- **6 张截图目检结论**：全部为真实 uvicorn + Jinja2 渲染（含真实 quote_id/package_id/SHA-256/中文文案），非 D07 原型；中文清晰、布局无错位、无 500；04/05 为 W13 真实下载文件直接渲染，逐项核对 C01 金额与引用白名单。
- **文件编码**：Markdown/Python/HTML/JSON 均 UTF-8 无 BOM + LF；`citations.csv` W13 原始字节为 RFC 4180 CRLF（哈希 `387476a7…` 记录于 VERIFICATION.md，集成测试断言下载字节以 CRLF 开头）；仓库 `.gitattributes` 固定 `*.csv eol=lf`，入库 blob 归一化为 LF（已在 VERIFICATION.md 中如实披露，字段/表头/引号结构不受影响）。

## 4. 实接 / 替身 / 待接入（一行）

**实接**：真实 PostgreSQL 16（0003 迁移）+ 真实 FastAPI ASGI `/v1` 与 `/web` 双通道（JWT 实时鉴权、CSRF 双提交、6 列幂等、白名单审计、事务回滚）+ 真实本地文件存储（原子 staging→promote、digest 校验、防穿越）+ 真实 uvicorn 与无头 Edge 全链真机走查（6 截图 + 4 样本归档）；**替身**：本地 `PILOT_ARTIFACT_DIR` 为 S3 替身（P9 T46–T48）、`PL-01`/`OD-02` 演示价表与有效期、`K1` 合成引用白名单（P5/P6 替换）、本地临时签发 HS256 JWT（无真实身份供应商）；**待接入**：P3 异步/SSE、P7 报表、P9 PDF/S3/沙箱、真实 SSO。

## 5. PR #7 信息

- URL：https://github.com/nieshengkang/opportunity-pilot/pull/7
- base：`feat/w1-p0-p1` ← head：`feat/p2-t14`（`2567b1f`）
- 描述含精确文件数（27 = BE 8 + FE 5 + QA 14）、测试数（80 新增 / 全量 413 passed）、0 warnings、0 孤儿、C01–C04 演示与 6 张真机截图说明、AC1–AC10 摘要、实接/替身/待接入、回滚方案与遗留风险。
- 按指令**未合并 PR、未轮询远端 CI**。

# p3-contracts-land 执行证据报告

- **任务**：Wave 04 / P3 获批共享契约包（`CCR-P3-05`–`12`）与 `T15–T20` 单任务卡落盘
- **日期**：2027-01-02
- **worktree**：`C:\Users\Lenovo\orca\workspaces\opportunity-pilot\p3-contracts-land`
- **分支**：`chore/p3-contracts-and-cards`（base = `feat/w1-p0-p1` @ `775f629`）
- **提交记录**：
  - 初版落盘：`aec341c2b8de3c9bbc92b4143d845038029fc9bd`（`docs(p3): land approved Gate #3 P3 contracts and T15-T20 task cards`）
  - 盲审 R1 修复：`77e633d64de5dea09aecbdc503ab16ec6e9c1c6d`（`docs(p3): address PR #9 blind-review findings (T19 quoting path and inbox.event_key width)`）
- **PR**：https://github.com/nieshengkang/opportunity-pilot/pull/9（`OPEN`，base `feat/w1-p0-p1`，head `chore/p3-contracts-and-cards`，等待人工 CTO 批准后合并）
- **盲审记录**：[BLIND-REVIEW-PR9.md](BLIND-REVIEW-PR9.md)（R2 最终结论：**`建议合并`**，`0 Blocking / 0 High`）

---

## 1. 授权依据与执行边界

- **人工门禁 #1**（2027-01-02 已批准）：`P3-R1`–`P3-R4` 四项规则与范围边界裁决（[GATE1-DECISIONS.md](GATE1-DECISIONS.md)）。
- **人工门禁 #3**（2027-01-02 已批准）：《Wave 04 / P3 共享契约包》`CCR-P3-05`–`12` 落盘授权（[GATE3-DECISIONS.md](GATE3-DECISIONS.md)）。
- **人工门禁 #4 边界**：本轮**未编写任何 P3 业务代码、迁移、测试或依赖锁文件修改**；仅落盘获批共享契约文档、增量裁决补充、`AGENTS.md` §6 索引追加、`T15–T20` 六张单任务卡及 `P3.md` 范围卡更新，并推送分支、创建指向 `feat/w1-p0-p1` 的 PR #9。
- 未修改任何禁止路径（主控台账、`docs/00-ssot/**`、`docs/01-prd/10*`、`11*`、`.ai/**`、`.github/**`、`design-system/**`、`fixtures/**`、`scripts/**`、`src/**`、`migrations/**`、`tests/**`、`pyproject.toml`、`uv.lock`、`compose.yaml`、`.env.example`）。

---

## 2. 交付内容与 14 个提交文件清单

| # | 文件路径 | 变更类型 | 核心内容摘要 |
|---:|---|---|---|
| 1 | `docs/01-prd/12-P3范围与规则人工裁决补充-v1.0.md` | 新建 | 按原规定/冲突点/新裁决/生效日期/影响范围完整记录 `P3-R1`–`P3-R4`；声明门禁 #4 前不得开发 |
| 2 | `AGENTS.md` | 修改 | 仅在 `## 6` 末尾追加 1 条 `2027-01-02` P3 门禁 #1/#3 索引（§1–§5 零改动） |
| 3 | `docs/03-database/03-P3-schema.md` | 新建 | 落盘 `T16-BE` 唯一依赖/迁移窗口、`langgraph_ckpt` 隔离 Schema、`ON DELETE CASCADE` 保护 P2 测试、6 张新表完整 DDL（`inbox.event_key varchar(320)`）与 5 项 `Settings` 默认值 |
| 4 | `docs/03-database/README.md` | 修改 | 更新 `0001`–`0003` 共 21 张表与 `--stage p2` 已落地基线；补充 P3 冻结契约章节 |
| 5 | `docs/04-api/03-P3-workflow.md` | 新建 | 落盘双运行 ID、`SalesReviewState`、`C1–C7`、状态机、`jobs` 租约、`PostgresSaver`+advisory lock、`Send` 隔离表单、`inbox`/`outbox`、`C05`/`C06`、SSE/`W15`、10 项 P3 审计与 `pilot worker` CLI |
| 6 | `docs/04-api/README.md` | 修改 | 更新 P1–P2 已开放接口与 P3 冻结契约（待 `T15–T20` 实现）说明 |
| 7 | `docs/02-architecture/01-TECH-BASELINE-DRAFT.md` | 修改 | 同步 P2 `W01–W14` 已落地基线并补充 P3 持久化运行、advisory lock 与 CLI 契约说明 |
| 8 | `planning/issues/P3.md` | 修改 | 补充门禁 #1/#3 裁决索引与范围边界说明，挂载 `T15.md`–`T20.md` 卡片链接 |
| 9–14 | `planning/issues/T15.md` ~ `T20.md` | 新建（6 个） | 严格对齐 `ISSUE_CATALOG.csv`、`02-roadmap.md` 与 `.ai/OWNERSHIP.md` 的单任务卡（含切片白名单、禁止修改、可机测 AC、必测命令与回滚方案；R2 已修正 `T19.md` 为 `src/pilot/application/quoting.py`） |

- `git -c core.quotepath=false diff --name-only 775f629..77e633d`：严格为上述 14 个文件；R2 修复提交 `77e633d` 仅改动 4 个白名单文档文件（`6 insertions(+), 6 deletions(-)`），全部为 UTF-8 无 BOM + 纯 LF、0 冲突标记、0 断链。

---

## 3. 最终提交（`77e633d`）必测命令与精确结果

执行目录：`C:\Users\Lenovo\orca\workspaces\opportunity-pilot\p3-contracts-land`（分支 `chore/p3-contracts-and-cards`，commit `77e633d`；在进程内存中导入 `F:\study\opportunity-pilot\.env` `PILOT_*` 连接本机 Compose `PostgreSQL 16`，未复制/打印凭据）。

| # | 命令 | 退出码 | 精确输出摘要 |
|---:|---|---:|---|
| 1 | 编码 / 行尾 / 冲突标记 / 链接脚本校验 | 0 | `4` 个修复文件及全部 `14` 个变更文件均 UTF-8 无 BOM + LF、0 冲突标记、`92/92` 链接全有效 |
| 2 | `python -I -B -X utf8 scripts/check_project.py` | 0 | `校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 93 项` |
| 3 | `uv lock --check` | 0 | `Resolved 42 packages in 2ms` |
| 4 | `uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | 0 | `All checks passed!` |
| 5 | `uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | 0 | `80 files already formatted` |
| 6 | `uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py` | 0 | `Success: no issues found in 80 source files` |
| 7 | `uv run --frozen pytest -q -m "not postgres"` | 0 | `259 passed, 160 deselected in 4.16s` |
| 8 | `$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q` | 0 | `419 passed in 179.48s (0:02:59)` |
| 9 | `uv run --frozen alembic check` | 0 | `No new upgrade operations detected.` |
| 10 | `uv run --frozen python -X utf8 scripts/verify_postgres.py` | 0 | `No new upgrade operations detected.` / Seed `新增 16 行` / `新增 0 行` / `160 passed, 259 deselected in 170.72s (0:02:50)` / `隔离验证完成，临时数据库已清理。` |

---

## 4. 回滚方案与实接/替身/待接入一行声明

- **回滚方案**：本 PR 为纯文档、契约与任务卡提交，零代码、零迁移、零依赖、零测试数据改动；关闭 PR #9 或 `git revert 77e633d aec341c` 即可完全回滚，对 `feat/w1-p0-p1` 基线与数据库零副作用。
- **实接 / 替身 / 待接入一行声明**：P1/P2 既有的 PostgreSQL 16、FastAPI、Alembic、`public` 21 张业务表与 419 项真库回归测试为**实接**（本轮仅运行验证，零修改）；P2 演示中的固定目录、合成价表/规则（`OD-02` 仍 `OPEN`）、K1 固定引用与本地 HTML 交付包为**替身**；Wave 04 / P3 定义的 `langgraph`/`PostgresSaver`、`langgraph_ckpt`、迁移 `0004`、`jobs`/`inbox`/`outbox`、`pilot worker`、`POST /reviews/cancel`、模拟回调 `POST /v1/reviews/callbacks`、SSE 与 `W15` 当前均为**门禁 #3 已冻结待实现契约（未上线、待门禁 #4 放行）**；真实飞书开放平台、LLM 模型、RAG/pgvector、知识发布、S3/MinIO、OpenSandbox 与生产高可用仍为**待接入**。

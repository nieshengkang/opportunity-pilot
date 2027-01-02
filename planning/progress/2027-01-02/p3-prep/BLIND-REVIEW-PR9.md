# PR #9 独立盲审与复审报告（p3-contracts-blind-review）

- **审查对象**：PR [#9](https://github.com/nieshengkang/opportunity-pilot/pull/9)（`chore/p3-contracts-and-cards` → `feat/w1-p0-p1` @ `775f629`）
- **审查提交**：
  - R1 初审提交：`aec341c2b8de3c9bbc92b4143d845038029fc9bd`
  - R2 复审提交：`77e633d64de5dea09aecbdc503ab16ec6e9c1c6d`
- **审查角色**：独立只读 Senior Code Reviewer（`research` 子智能体 `588626d8-b9c2-44fd-bba1-d3238feb7424`，隔离只读工作树 `C:\Users\Lenovo\orca\workspaces\opportunity-pilot\p3-contracts-blind-review`）
- **审查时间**：2027-01-02（UTC+8）

---

## 0. R2 最终结论与合并建议

| 分级 | R1 发现数 | R2 未关闭数 | 摘要 |
|---|---:|---:|---|
| **Blocking** | 1 | **0** | R1 Blocking #1（`T19.md:9` 误写 `src/pilot/application/quotes.py`）已在 `77e633d` 修正为 `src/pilot/application/quoting.py` |
| **High** | 1 | **0** | R1 High #1（`inbox.event_key varchar(128)` 与 `api:{task_id}:{idempotency_key}` 长度冲突）已在 `77e633d` 扩宽为 `varchar(320)` 并对齐文档口径 |
| **Medium** | 4 | **0（3 项代码文档观察已修，1 项为本地环境说明）** | R1 Medium #1–#3 均已在 `77e633d` 关闭；Medium #4 为盲审工作区 3 个历史 CRLF 告警文件（不在分支差异 `775f629..77e633d` 内） |
| **Passed** | **5 大项** | **5 大项（全通过）** | 白名单边界（14 文件）、UTF-8 无 BOM + LF、0 断链、0 冲突标记、门禁 #1/#3 契约保真度、跨文档自洽、单任务卡与台账/路线图/`.ai/OWNERSHIP.md` 对齐 |

- **最终合并建议（R2）**：**`建议合并`** —— R1 提出的所有 `Blocking`、`High` 与文档类 `Medium` 问题均已在 `77e633d` 准确关闭，14 个授权文件编码、链接、契约保真度与单任务卡白名单全部核验通过。
- **远端 CI 注记**：`gh pr checks 9 --repo nieshengkang/opportunity-pilot` 返回 `no checks reported on the 'chore/p3-contracts-and-cards' branch`（因 `.github/workflows/ci.yml` 仅对 `push: feat/**` 与 `pull_request: [develop, main]` 触发），合入 `feat/w1-p0-p1` 后将自动触发 `push: feat/**` 远端全量 CI 复验；本机 `p3-contracts-land` 工作树已跑通全部必测命令。

---

## 1. R1 发现与 `77e633d` 关闭证据明细

### 1.1 Blocking（R1: 1 项 → R2: 0 项）

1. **`[R1-Blocking-1]` `planning/issues/T19.md:9` 后端切片白名单引用了不存在的模块名 `src/pilot/application/quotes.py`（已关闭）**
   - **R1 核验事实**：`T19` 范围要求改造 E07 修订联动取消活动运行及 `GET /v1/quotes/{quote_id}` `current_round` 增量返回 `run_id`/`run_status`，而仓库中不存在 `src/pilot/application/quotes.py`，E07 与 `get_quote` 实际位于 `src/pilot/application/quoting.py`（`src/pilot/api/quotes.py:10` 为 `from pilot.application import quoting as service`）。
   - **R2 关闭证据**（`77e633d`）：`planning/issues/T19.md:9` 已修正为 `src/pilot/application/quoting.py`。

### 1.2 High（R1: 1 项 → R2: 0 项）

1. **`[R1-High-1]` `docs/03-database/03-P3-schema.md:143`（`inbox.event_key varchar(128)`）与 `docs/04-api/03-P3-workflow.md:244`（`api:{task_id}:{idempotency_key}`）存在长度溢出冲突（已关闭）**
   - **R1 核验事实**：`Idempotency-Key` 最大允许 128 字符（`src/pilot/api/opportunities.py:18`），`task_id` 典型 35 字符（列宽 128 字符），组合键 `api:{task_id}:{idempotency_key}` 长度可达 168–261 字符，超出 `varchar(128)` 会在长幂等键下触发 PostgreSQL 截断异常并返回 `503`。
   - **R2 关闭证据**（`77e633d`）：`docs/03-database/03-P3-schema.md:143` 已将 `inbox.event_key` 扩宽至 `varchar(320)`；`docs/04-api/03-P3-workflow.md:244` 同步写明 `inbox.event_key` 列宽 `varchar(320)` 且同步 API 决定下 `review_decisions.event_key` 保持 `NULL`（回调渠道仍使用 1–128 字符 `body.event_key`）。

### 1.3 Medium（R1: 4 项 → R2 文档项全关闭）

1. **`[R1-Medium-1]` `03-P3-workflow.md:258` 回调过期分支 B1 事务边界说明（已关闭）**：已在 `77e633d` 补齐「`commit_round_expiry` 回滚当前事务后在独立短事务提交……随后开启新短事务登记 `inbox(status='IGNORED', ...)` 并写 `review.callback_ignored` 审计」。
2. **`[R1-Medium-2]` `03-P3-workflow.md:289` SSE cookie 鉴权跨模块边界说明（已关闭）**：已在 `77e633d` 明确由 `src/pilot/api/runs.py` 读取 cookie `pilot_access_token` 后直接调用 `pilot.api.identity` 验签与鉴权，不跨模块依赖 `pilot.web`。
3. **`[R1-Medium-3]` `docs/02-architecture/01-TECH-BASELINE-DRAFT.md:14` 遗留表述（已关闭）**：已在 `77e633d` 澄清「P2 已实现本地销售闭环 `/v1` 与工作台页面（`W01–W14`），后台持久化工作流与 Worker 进程尚未接入」。
4. **`[R1-Medium-4]` 本地 CRLF 观察项**：盲审工作区 `p3-contracts-blind-review` 检出时有 3 个 `scripts/` 脚本（`Manage-CanvasSync.ps1`、`*.bat`）受平台行尾转换呈未暂存 `M`，不在 `775f629..77e633d` 提交差异内。

---

## 2. Passed 全项核验总结（R2 @ `77e633d`）

1. **白名单边界、编码与行尾**：`git diff --name-status 775f629..77e633d` 严格仅含 14 个授权文档与任务卡文件（零 `src/**`、`tests/**`、`migrations/**`、`pyproject.toml`、`uv.lock`、`WORK_STATE.md`、`planning/ISSUE_CATALOG.csv`、`docs/00-ssot/**`、`docs/01-prd/10*`/`11*` 改动）；`AGENTS.md` 仅文末 §6 增加 2 行；14/14 文件均为 UTF-8 无 BOM + 纯 LF、`git diff --check` 零输出、0 冲突标记、0 断链；`scripts/check_project.py` 通过（`12 阶段 / 90 人日 / 台账 60 项 / 设计路线 93 项`）。
2. **门禁 #1/#3 契约保真度与状态声明**：`12-*.md` 完整记录 `P3-R1`–`P3-R4`；各 README 与契约头均清晰区分「P1/P2 已落地 21 张表与 `/v1`/W01–W14」vs「P3 冻结契约待 `T15–T20` 实现且待门禁 #4 授权」。
3. **跨文档技术自洽性**：6 张 P3 新增 `public` 表 + 隔离 `langgraph_ckpt` Schema（`alembic check` 零差异）、外键 `ON DELETE CASCADE`（与 `tests/integration/test_p2_reviews.py` `finally` 清理兼容）、统一锁序、双运行 ID、`C1–C7`、10 类 `run_events`、10 类 `audit_events` 白名单、`C05`/`C06`、`W15` 与 `pilot worker` CLI 全部前后自洽。
4. **单任务卡与台账/路线图/所有权对齐**：`P3.md` 与 `T15.md`–`T20.md` 标题、前置、岗位、人日与 `planning/ISSUE_CATALOG.csv` / `docs/02-roadmap.md` 完全一致；`T16-BE` 独占依赖锁文件与 `0004` 迁移窗口，仅 `T20-FE` 授权改 `src/pilot/web/**`；涉及演练金额/阈值/期限处均已声明 `OD-02` 合成规则。

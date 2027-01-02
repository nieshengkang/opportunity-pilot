# 文件所有权与审核归属

> 目标：支持多 AI 并行而不互踩文件。公共配置与共享目录必须指定**唯一编辑者**，未释放前严禁并发抢写。

- **仓库代码与契约审核人**：`待指定`（同步维护于 `.github/CODEOWNERS`；多人协作时按实际调整）

| 文件 / 目录范围 | 唯一编辑者与修改约束 |
|---|---|
| `WORK_STATE.md`、`planning/` 任务台账 | 主控 AI（Work / Orchestrator）；执行 Worker 只提交任务报告或进度证据，由主控统一更新台账 |
| `docs/00-ssot/**`、`AGENTS.md`、核心共享契约（API / Schema / Event） | 保护基线；任何变更必须走 CCR 并获人工批准 |
| `src/pilot/**`（不含 web）、`pyproject.toml`、`uv.lock`、`migrations/**`、`compose.yaml` | `Backend` 岗位（复杂项目可细分为 `Backend Core` / `Transaction` 等） |
| `src/pilot/web/**`、`design-system/admin-web/**` | `Frontend` 主岗位唯一编辑（多端共享同一工程时，其余端不得并发修改公共配置） |
| `design-system/pilot-desk/**`、`design-system/atlas/**`、`design-system/atlas-prototype/**`、`docs/05-ui-design/**`、`scripts/canvas/**` | `Designer` / 主控 AI 统筹（离线交互原型、静态图册与本地研发全景视图；仅登记设计入口与原型复核证据，严禁触碰 `src/**` 或冒充产品 UI 已交付；`planning/UI_ROUTES.csv` 由主控核对后统一写入） |
| `tests/**`、集成测试、架构门禁脚本、`.github/workflows/**` | `QA` / 工程治理岗位（变更门禁规则需在 PR 中显式说明） |

## 共享文件交接规则

如果某共享文件必须由其他任务接手修改，先在任务记录中登记：`Task/Issue`、`分支`、`提交哈希`、`涉及文件`、`是否已合入释放`。未释放前禁止第二个任务并发编辑。

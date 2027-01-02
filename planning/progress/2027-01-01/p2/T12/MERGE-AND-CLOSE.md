# T12 合并与核销记录（PR #4 → `feat/w1-p0-p1`）

- **任务编号**：`T12`（Wave 03 / P2 · 加入报价修订、预算阻断、快照摘要和逐行比较 · 后端 · 1 人日）
- **合并请求**：[PR #4](https://github.com/nieshengkang/opportunity-pilot/pull/4)（`feat/p2-t12` → `feat/w1-p0-p1`）
- **人工审批**：主人于 Item 4 决策卡片明确批准合并 PR #4 到 `feat/w1-p0-p1`、核验远端构建后核销 `T12` 为 `DONE`，并批准随即启动 `T13` 三切片开发
- **合并时间**：`2027-01-01T07:48:43Z`（本地 `2027-01-01 15:48:43 +08:00`）
- **合并提交（新基线 `VERIFIED_BASELINE`）**：`b3f0d8d8b352699b087f6e84054ddcd9b32040e5`（简写 `b3f0d8d`）
- **分支清理**：远端 `feat/p2-t12` 已于合并时自动删除
- **合入后远端 CI 核验**：
  - Workflow Run：[`53109050689`](https://github.com/nieshengkang/opportunity-pilot/actions/runs/53109050689)（`nieshengkang/opportunity-pilot`，repo ID `1519222387`，`headSha = b3f0d8d8b352699b087f6e84054ddcd9b32040e5`）
  - 终态：`completed` / `success`
  - Jobs：`governance-check`（`completed / success`）、`backend`（`completed / success`，含 `ruff`/`mypy`/离线单测/迁移播种/真实 PostgreSQL 集成测试）
- **全套证据索引**：
  - 后端实现与返工报告：[T12-BE-REPORT.md](T12-BE-REPORT.md)、[T12-BE-REWORK-REPORT.md](T12-BE-REWORK-REPORT.md)
  - QA 验收与返工报告：[VERIFICATION.md](VERIFICATION.md)、[QA-T12-REPORT.md](QA-T12-REPORT.md)、[QA-T12-REWORK-REPORT.md](QA-T12-REWORK-REPORT.md)（新增 61 条测试：35 单测 + 26 真实 PG 集成；全量 `270 passed`、隔离库 `87 passed`、0 断链）
  - 异源独立盲审：[BLIND-REVIEW-PR4-R1.md](BLIND-REVIEW-PR4-R1.md)（发现 H1/M1–M4 并返工收口）、[BLIND-REVIEW-PR4-R2.md](BLIND-REVIEW-PR4-R2.md)（`Ready to Merge`：Blocking 0 / High 0 / Medium 1 非阻断备注 N1 / Passed 14）
- **台账更新**：
  - `planning/ISSUE_CATALOG.csv`：`T12` 标记为 `DONE`（累计 12/60 项），`T13` 标记为 `IN_PROGRESS`
  - `WORK_STATE.md`：`STATE_VERSION` 升至 `2.0`，`VERIFIED_BASELINE` 更新为 `b3f0d8d`

**实接 / 替身 / 待接入**：PR #4 合并、`feat/w1-p0-p1` @ `b3f0d8d` 远端 CI `53109050689` 双任务全绿、真实 PostgreSQL 16 `270 passed` 与 R2 异源盲审为**实接**；`PL-01` 合成目录/价表、演示有效期（`OD-02` OPEN）、`K1` 固定引用与测试 JWT 为**替身**；下一项 `T13`（本地待办、双人决定、驳回与 W08–W10 页面）、`T14`（正式交付包与授权下载及 W11–W13 页面）、P3 轮次锁/迟到回调与 C06 完整验收为**待接入**。

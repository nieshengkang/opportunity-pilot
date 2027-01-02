# T15 合并与核销记录（PR #10 → `feat/w1-p0-p1`）

- **任务编号**：`T15`（Wave 04 / P3 首项 · 定义 graph state、七项契约、两类运行 ID 及事件格式 · 架构 · 1 人日）
- **合并请求**：[PR #10](https://github.com/nieshengkang/opportunity-pilot/pull/10)（`feat/p3-t15` @ `8e9c5903536ebc976755699eb7c84d3934a953ca` → `feat/w1-p0-p1`）
- **人工审批**：人工 CTO 审阅 [BLIND-REVIEW-PR10-R1.md](BLIND-REVIEW-PR10-R1.md)（`建议合并`，`0 Blocking / 0 High / 4 Medium`）后明确同意授权合入 PR #10 并核销 `T15 DONE`（累计 **15/60**，25.0%），同时授权交接新对话开启 **`T16`**（暂不合入 `develop`，未发布 `main`，`OD-01`/`OD-02` 保持 `OPEN`）。
- **PR #10 合并提交（新基线 `VERIFIED_BASELINE`）**：`f6b4ffde48201f2b9a956435d97c84d3934a953ca`（简写 `f6b4ffd`）
- **分支清理**：远端 `feat/p3-t15` 与 `feat/p3-t15-arch` 均已于合并后清理
- **合入后远端 CI 核验**：
  - Workflow Run：[`53281485212`](https://github.com/nieshengkang/opportunity-pilot/actions/runs/53281485212)（`nieshengkang/opportunity-pilot`，`headSha = f6b4ffde48201f2b9a956435d97c84d3934a953ca`，`event = push`）
  - 终态：`completed` / `success`
  - Jobs：`governance-check`（`7s`，`completed / success`）、`backend`（`1m19s`，`completed / success`，含 `ruff`/`mypy`/离线单测/迁移播种/真实 PostgreSQL 集成测试）
- **全套证据索引**：
  - 架构切片报告：[T15-ARCH-REPORT.md](T15-ARCH-REPORT.md)（`src/pilot/domain/{__init__.py,states.py,workflow.py}`）
  - QA 与验收报告：[QA-T15-REPORT.md](QA-T15-REPORT.md)、[VERIFICATION.md](VERIFICATION.md)（离线 `266 passed` + 7 新增单测、全量真库 `426 passed`、`alembic check` 零差异、`verify_postgres.py` `160 passed`）
  - 异源独立盲审：[BLIND-REVIEW-PR10-R1.md](BLIND-REVIEW-PR10-R1.md)（`建议合并`，`0 Blocking / 0 High`）
- **留交后续任务对齐的 4 项非阻断观察（源自盲审 R1）**：
  1. `T19` 应用层按 `03-P3-workflow.md` §4.2(2) 先执行 `CCR-T12` 懒过期检查，再校验 `round_no`（可在应用层先防或顺带调整 `transition_withdraw_review` 顺序）；
  2. `T17`/`T19` 实现对账循环时补齐检查点越过中断到达 `END` 后的 `project_succeeded` 投影分支；
  3. `T19` 回调入站区分 `round_cancelled`（主动撤回）与 `version_superseded`（E07 修订替代）；
  4. 后续可顺带补测 4096B 载荷字节上限、`REJECTED` 迁移与 `check_c4_evidence_version` 分支。
- **台账更新与下一步**：
  - `planning/ISSUE_CATALOG.csv`：`T15` 核销为 `DONE`（`pr_or_evidence = planning/progress/2027-01-02/p3/T15/VERIFICATION.md`），累计 **15/60**（25.0%）；`T16` 标记为 `READY`（已获人工 CTO 授权在交接新对话中启动）；`T17–T20` 保持 `BACKLOG`。
  - `README.md`：同步进度为 `15/60`（25.0%）。
  - `WORK_STATE.md`：`STATE_VERSION` 升至 `2.10`，`VERIFIED_BASELINE` 更新为 `f6b4ffd`。

**实接 / 替身 / 待接入声明**：PR #10 合并、`feat/w1-p0-p1` @ `f6b4ffd` 远端 CI `53281485212` 全绿、既有 419 项真库基线 + 7 项 `T15` 纯单测全部通过与独立盲审为**实接**；P2 演示目录/合成价表（`OD-02` OPEN）与本地文件存储为**替身**；P3 依赖（`langgraph`/`langgraph-checkpoint-postgres`）、迁移 `0004`、`langgraph_ckpt`、`jobs`/`inbox`/`outbox`、`pilot worker`、回调去重与 SSE（`T16–T20`）仍为**待接入**（交接新对话首先推进 `T16`）。

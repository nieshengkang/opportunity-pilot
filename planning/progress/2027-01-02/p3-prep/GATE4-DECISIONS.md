# Wave 04 / P3 契约落盘合并核验与人工门禁 #4（`T15` 开工）记录

- **日期**：2027-01-02
- **裁决人**：人工 CTO（批复：`批准将 PR #9 合入 feat/w1-p0-p1 并确认远端 CI 全绿后，再按你的指令开启 门禁 #4 推进 T15`）
- **前置记录**：[GATE1-DECISIONS.md](GATE1-DECISIONS.md) · [GATE3-DECISIONS.md](GATE3-DECISIONS.md) · [CONTRACTS-LAND-REPORT.md](CONTRACTS-LAND-REPORT.md) · [BLIND-REVIEW-PR9.md](BLIND-REVIEW-PR9.md)

## 1. PR #9 合并与远端 CI 实测核验

- **PR**：[#9](https://github.com/nieshengkang/opportunity-pilot/pull/9)（`chore/p3-contracts-and-cards → feat/w1-p0-p1`）已执行合并并删除源分支 `chore/p3-contracts-and-cards`。
- **合并后基线提交**：`f1908c889deb4bcadc772e89e2bd48f96ec41ca9`（分支 `feat/w1-p0-p1`）。
- **远端 GitHub Actions CI 核验**：自动触发 run [`53278275939`](https://github.com/nieshengkang/opportunity-pilot/actions/runs/53278275939)，`governance-check`（12s）与 `backend`（1m25s）两项任务均 `completed / success`。

## 2. 人工门禁 #4（启动 Wave 04 第一项代码任务 `T15`）

- **授权内容**：在 PR #9 合入且远端构建全绿的前提下，批准按 `T15-ARCH` / `QA-T15` 切片启动 **`T15`（定义 graph state、七项契约、两类运行 ID 及事件格式）**。
- **切片执行编排（严格遵守 `.ai/OWNERSHIP.md` 与 `planning/issues/T15.md`）**：
  1. **阶段 1（`T15-ARCH`）**：基于 `origin/feat/w1-p0-p1` 拉取 `feat/p3-t15-arch`，仅在 `src/pilot/domain/{workflow.py,states.py,__init__.py}` 实现纯 Python P3 工作流状态枚举与分区、两类运行 ID（`thread_id` / `run_id` + `attempt_no` / `claim_epoch`）、`SalesReviewState` 脱敏结构与去重 reducer、七项契约 `C1–C7` 校验器、全对象状态迁移矩阵与 10 类 `run_events` 载荷白名单（保持零外部框架与受限标准库导入，确保 `test_p2_pricing.py` AST 纯度白名单零回归）。
  2. **阶段 2（`QA-T15`）**：基于 `origin/feat/w1-p0-p1` 拉取 `feat/p3-t15`，合并 `feat/p3-t15-arch` 后仅新增 `tests/unit/test_p3_workflow_contracts.py` 与证据记录 `planning/progress/2027-01-02/p3/T15/`，运行全套 9 条必测命令并提交 PR，再由异源只读子智能体执行独立盲审。
- **范围边界**：本次门禁 #4 仅放行 `T15`；`T16–T20` 严格保持 `BACKLOG`，暂不改 `pyproject.toml`/`uv.lock` 或新增迁移；暂不合入 `develop` 或发布 `main`；`OD-01`/`OD-02` 保持 `OPEN`。

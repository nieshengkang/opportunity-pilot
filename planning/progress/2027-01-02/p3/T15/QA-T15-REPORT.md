# QA-T15 切片测试与证据报告

- **任务 / 切片**：`T15` / `QA-T15`（单元测试 + 全套门禁回归）
- **日期**：2027-01-02
- **工作树**：`C:\Users\Lenovo\orca\workspaces\opportunity-pilot\qa-t15`
- **分支**：`feat/p3-t15`（合入 `feat/p3-t15-arch` @ `6875e9c` 后基于 `origin/feat/w1-p0-p1` @ `207cd18`）

## 1. 修改文件清单（严格 QA 白名单）

1. `tests/unit/test_p3_workflow_contracts.py`（新建）：覆盖 `T15.md` AC1–AC5 的 6 组纯 Python 单元测试，验证 AST 零框架依赖、双运行 ID 与 `claim_epoch` 防混用、`SalesReviewState` 脱敏边界与去重 reducer、七项契约 `C1–C7` 正反向、`workflow_runs`/`jobs`/撤回/替代状态迁移矩阵（含已过期报价拒绝退回 `DRAFT` 与撤回后拒绝迟到恢复）以及 10 类 `run_events` 载荷白名单 fail-closed 拦截。
2. `planning/progress/2027-01-02/p3/T15/{T15-ARCH-REPORT.md,QA-T15-REPORT.md,VERIFICATION.md}`：切片与全套验证证据归档。

## 2. 边界声明

- 未修改 `src/**` 任何实现文件，未修改既有 P1/P2 测试文件，未新增依赖或数据库迁移。
- 全量 9 条必测命令精确输出结果见 [VERIFICATION.md](VERIFICATION.md)。

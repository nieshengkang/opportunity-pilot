# T13 合并与核销记录（PR #6 → `feat/w1-p0-p1`）

- **任务编号**：`T13`（Wave 03 / P2 · 做本地待办、双人决定、驳回与权限校验，审批逻辑独立成用例 · 全栈 · 2 人日）
- **合并请求**：[PR #6](https://github.com/nieshengkang/opportunity-pilot/pull/6)（`feat/p2-t13` → `feat/w1-p0-p1`）
- **人工审批**：主人于 Item 5 决策卡片明确批准合并 PR #6 到 `feat/w1-p0-p1` 并在核验远端构建后核销 `T13` 为 `DONE`（跳过 `T14` 启动问题，暂不启动 `T14`）
- **合并时间**：`2027-01-01T14:12:18Z`（本地 `2027-01-01 22:12:18 +08:00`）
- **合并提交（新基线 `VERIFIED_BASELINE`）**：`505196973170c9c35a3ebbe2766b0992cea0a388`（简写 `5051969`，自然叠加此前合入的 `CCR-T12` `9b4fc6e`）
- **分支清理**：远端 `feat/p2-t13` 已于合并时自动删除
- **合入后远端 CI 核验**：
  - Workflow Run：[`53150007105`](https://github.com/nieshengkang/opportunity-pilot/actions/runs/53150007105)（`nieshengkang/opportunity-pilot`，repo ID `1519222387`，`headSha = 505196973170c9c35a3ebbe2766b0992cea0a388`）
  - 终态：`completed` / `success`
  - Jobs：`governance-check`（`completed / success`）、`backend`（`completed / success`，含 `ruff`/`mypy`/离线单测/迁移播种/真实 PostgreSQL 集成测试）
- **全套证据索引**：
  - 后端实现与返工报告：[T13-BE-REPORT.md](T13-BE-REPORT.md)、[T13-BE-REWORK-REPORT.md](T13-BE-REWORK-REPORT.md)
  - 前端实现报告：[T13-FE-REPORT.md](T13-FE-REPORT.md)（W04 送审与进度 + W08–W10 SSR 页面、CSRF 双提交与角色视角零泄露）
  - QA 验收与返工报告：[VERIFICATION.md](VERIFICATION.md)、[QA-T13-PHASE1-REPORT.md](QA-T13-PHASE1-REPORT.md)、[QA-T13-PHASE2-REPORT.md](QA-T13-PHASE2-REPORT.md)、[QA-T13-REWORK-REPORT.md](QA-T13-REWORK-REPORT.md)（全量 `330 passed, 0 warnings`、隔离库 `128 passed, 0 warnings`、开发库 `users_total=6 / orphans=0`、6 张真实 `uvicorn` + 无头 Edge 双账号走查截图、13 条相对链接 0 断链）
  - 异源独立盲审：[BLIND-REVIEW-PR6-R1.md](BLIND-REVIEW-PR6-R1.md)（定位 B1/B2/H1/H2/M1/M2/M3 并返工收口）、[BLIND-REVIEW-PR6-R2.md](BLIND-REVIEW-PR6-R2.md)（`Ready to Merge`：Blocking 0 / High 0 / Medium 0 / Passed 33）
- **台账更新**：
  - `planning/ISSUE_CATALOG.csv`：`T13` 标记为 `DONE`（累计 **13/60** 项），`T14` 保持 `BACKLOG`（待门禁 #4 明确授权）
  - `WORK_STATE.md`：`STATE_VERSION` 升至 `2.3`，`VERIFIED_BASELINE` 更新为 `5051969`

**实接 / 替身 / 待接入**：PR #6 合并、`feat/w1-p0-p1` @ `5051969` 远端 CI `53150007105` 双任务全绿、真实 PostgreSQL 16 `330 passed (0 warnings)`、6 张真实 `uvicorn` + 无头 Edge 截图与 R2 异源盲审为**实接**；`PL-01` 合成目录/价表、演示有效期（`OD-02` OPEN）、`K1` 固定引用与测试 JWT 为**替身**；P2 末项 `T14`（正式 HTML 交付包渲染、授权下载与 W11–W13 页面）、P3 超时撤销/恢复/迟到回调及飞书回调为**待接入**。

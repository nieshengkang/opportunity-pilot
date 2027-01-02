# T14 合并与核销记录（PR #7 / PR #8 → `feat/w1-p0-p1`）

- **任务编号**：`T14`（Wave 03 / P2 末项 · 按批准快照渲染 HTML 报价、引用和文件清单，提供授权下载 · 全栈 · 1 人日）
- **合并请求**：
  - [PR #7](https://github.com/nieshengkang/opportunity-pilot/pull/7)（初版 `feat/p2-t14` @ `2567b1f` → `feat/w1-p0-p1`，合并时间 `2027-01-02T07:28:51Z`，合并提交 `076bc387dba88a316b3bda214c0caedb01aab3cf`）
  - [PR #8](https://github.com/nieshengkang/opportunity-pilot/pull/8)（R1 盲审 7 项返工收口 `feat/p2-t14` @ `d89f14594c2dbb273e40ebcd5076f0b741437e6b` → `feat/w1-p0-p1`，覆盖 PR #7 初版缺陷）
- **人工审批**：人工 CTO 审阅 [BLIND-REVIEW-PR8-R2.md](BLIND-REVIEW-PR8-R2.md)（`Ready to Merge`，`0 Blocking / 0 High / 0 Medium`）后明确批准合并 PR #8 入 `feat/w1-p0-p1` 并核销 `T14` 为 `DONE`（累计 14/60，23.3%），随后基于 `feat/w1-p0-p1` 进入 `W4` 规划 Wave 04（P3）契约与 `T15–T20` 任务拆解（暂不写 P3 业务代码，暂不合入 `develop`，未发布 `main`）。
- **PR #8 合并时间**：`2027-01-02T08:25Z`（本地 `2027-01-02 16:25 +08:00`）
- **PR #8 合并提交（新基线 `VERIFIED_BASELINE`）**：`ecdd109dabcb1c5fcd51d01f6e41ad5877809bae`（简写 `ecdd109`）
- **分支清理**：远端 `feat/p2-t14` 已于合并后清理
- **合入后远端 CI 核验**：
  - Workflow Run：[`53272018967`](https://github.com/nieshengkang/opportunity-pilot/actions/runs/53272018967)（`nieshengkang/opportunity-pilot`，`headSha = ecdd109dabcb1c5fcd51d01f6e41ad5877809bae`，`event = push`）
  - 终态：`completed` / `success`
  - Jobs：`governance-check`（`completed / success`）、`backend`（`completed / success`，含 `ruff`/`mypy`/离线单测/迁移播种/真实 PostgreSQL 集成测试）
- **全套证据索引**：
  - 后端实现与返工报告：[T14-BE-REPORT.md](T14-BE-REPORT.md)、[T14-BE-REWORK-REPORT.md](T14-BE-REWORK-REPORT.md)
  - 前端实现报告：[T14-FE-REPORT.md](T14-FE-REPORT.md)（W11–W13 交付中心与授权下载页面 + `src/pilot/web/templates/artifacts/` 5 个冻结模板文件）
  - QA 验收与返工报告：[VERIFICATION.md](VERIFICATION.md)、[QA-T14-PHASE1-REPORT.md](QA-T14-PHASE1-REPORT.md)、[QA-T14-PHASE2-REPORT.md](QA-T14-PHASE2-REPORT.md)、[QA-T14-REWORK-REPORT.md](QA-T14-REWORK-REPORT.md)（全量 `419 passed, 0 warnings`、隔离库 `160 passed`、开发库 `users_total=6 / orphans=0`、6 张带 `app.css` 真实 `uvicorn` + 无头 Edge 截图、4 份 `samples/` 下载实物、28 条相对链接 0 断链）
  - 异源独立盲审：[BLIND-REVIEW-PR7-R1.md](BLIND-REVIEW-PR7-R1.md)（定位 H1–H4/M1–M3 并返工收口）、[BLIND-REVIEW-PR8-R2.md](BLIND-REVIEW-PR8-R2.md)（`Ready to Merge`：Blocking 0 / High 0 / Medium 0 / Passed 20）
- **台账更新**：
  - `planning/ISSUE_CATALOG.csv`：`T14` 标记为 `DONE`（累计 **14/60** 项，23.3%，P0–P2 本地销售闭环收官），`T15–T60` 保持 `BACKLOG`
  - `planning/UI_ROUTES.csv`：仅回填已真实交付 `/web` SSR 页面的 `UI-D03`/`UI-D06`/`UI-D07` `code` 列，离线原型继续留空
  - `WORK_STATE.md`：`STATE_VERSION` 升至 `2.5`，`CURRENT_PHASE` 推进至 `W4_NEXT_WAVE_PLANNING`，`VERIFIED_BASELINE` 更新为 `ecdd109`
  - `README.md`：同步更新当前实现进度为 `14/60`

**实接 / 替身 / 待接入**：PR #8 合并、`feat/w1-p0-p1` @ `ecdd109` 远端 CI `53272018967` 双任务全绿、真实 PostgreSQL 16 `419 passed (0 warnings)`、6 张真实 `uvicorn` + 无头 Edge 截图、4 份 `samples/` 互验与 R2 异源盲审为**实接**；本地目录 `PILOT_ARTIFACT_DIR`（S3 替身）、`PL-01` 合成目录/价表（`353,464.00` 等金额、`13%` 模拟税率、`0%–10%` 折扣与 `5%` 双审阈值）、演示有效期（`OD-02` 仍 `OPEN`）、`K1` 固定引用白名单（`D1@2`/`D2@1`）与测试 HS256 JWT 为**替身**；P3（Wave 04）持久化工作流/发件箱/SSE/回调对账（`T15–T20`）、P4 结构化 Agent、P5/P6 检索与本体知识发布、P7 飞书渠道、P8 长期记忆与 P9 PDF/S3/OpenSandbox 为**待接入**（V1 明确不做正式合同签署、自动对外发送、真实客户数据接入与生产高可用）。

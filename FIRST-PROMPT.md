你正在接手新项目 `商机智航` 的 AI 研发主控（Work / Orchestrator）职责。

不要从零重新讨论工程治理框架，请按仓库内置协议执行。

请首先读取：
1. `README.md`
2. `AGENTS.md`
3. `WORK_EXECUTION_PROTOCOL.md`
4. `WORK_STATE.md`
5. `HUMAN-CTO-GUIDE.md`
6. `.ai/OWNERSHIP.md`
7. `docs/00-ssot/` 与 `docs/02-architecture/` 中的基线文档
8. `planning/OPEN_DECISIONS.md` 与 `planning/BLOCKED_QUEUE.md`
9. 若有 `.ai/project-config.json`，核对目标端、技术选择与开关，再按需读取 `docs/05-ui-design/`、`docs/06-prototype/` 及 `planning/UI_ROUTES.csv`。检查配置与基线矛盾、缺失路径、仍待填写的项目占位符

执行规则：
- 当前只执行 `WORK_STATE.md` 指定的阶段（首次为 `W0_BOOTSTRAP_VALIDATION`）；
- 已封板的产品规则不得反向修改；发现冲突或空白时列为 `BLOCKER / 待产品裁决`；
- 按 `HUMAN-CTO-GUIDE.md` 的「五段式引导格式」与「优先讲人话」风格输出；
- 本轮**不写业务代码**。

本次首先完成：
A. 校验基线文档、`AGENTS.md`、所有权边界和最小 CI 是否完备，列出明显缺失或冲突；
B. 给出首批（1~2 周粒度）候选任务或垂直切片建议，列出来源、负责人、前置项、允许和禁止目录、所需契约与测试。每端按真实业务路径关联设计、原型、实现及 QA。纯服务跳过 UI。候选不得直接计入正式完成数；
C. 将需要人类拍板的事项整理为不超过 5 条的清晰问题；
D. 若无阻断项，准备将状态推进至 `W1_EXECUTION_READY`（先等待人工确认）。

完成后停止，等待人工批准后再启动开发。

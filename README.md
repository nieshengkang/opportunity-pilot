# 商机智航

[研发全景启动说明](docs/09-deployment/README.md#研发全景) · [当前状态](WORK_STATE.md) · [本地启动与停止](docs/09-deployment/README.md#启动-api) · [验证记录](planning/progress/2026-12-31/w1/VERIFICATION.md)

**[UI 设计中心 · D01–D15 交互稿和截图](docs/05-ui-design/README.md)**　含 8 个业务工作台场景和 7 个 Agent 场景。可从智能工作台识别商机、核对方案，再进行报价试算。仅使用本地样例。

## 当前实现 · P0–P2 本地销售闭环

[首批 P0/P1（T01–T09）](planning/FIRST_WAVE.md)、[P2 本地销售闭环（T10–T14）](planning/issues/P2.md) 与 P3 工作流持久化主链（[T15](planning/issues/T15.md)、[T16](planning/issues/T16.md)、[T17](planning/issues/T17.md)：迁移 `0004`、`langgraph_ckpt` 隔离检查点、`jobs`/`inbox`/`outbox`、`sales_review` 跨进程中断恢复、E08 同事务入队与 `GET /v1/runs/{run_id}`）已通过验收，共完成 17/60 项（28.3%）。[角色及流程](docs/01-prd/02-业务模型.md) · [样例底稿](docs/07-testing/01-样例矩阵.md) · [接口说明](docs/04-api/README.md) · [持续集成](https://github.com/nieshengkang/opportunity-pilot/actions)

- 业务示例为三园区门禁合成样例（`fixtures/park.json`）。当前已落地双租户隔离底座与 E01–E09 本地确定性销售闭环：商机录入与客户历史、需求版本确认与缺项拦截（C03）、固定目录容量计算与 Decimal 逐行舍入定价、报价修订与超预算阻断（C02）、技术/财务本地双审与数据库 `clock_timestamp()` 同步懒过期（C04/CCR-T12）、一版一包 4 文件冻结交付渲染与 R6 实时授权下载（C01/C07），以及 W01–W13 Jinja2 SSR 页面。
- 商机写入、请求重放记录与审计同一事务提交。提供 JWT 校验与 Cookie+CSRF 双提交，未接入登录签发服务；价格、13% 模拟税率、折扣阈值与演示有效期均属合成演练规则（[OD-02](planning/OPEN_DECISIONS.md) 仍待财务签认）。
- P3 多角色 `Send` 隔离表单、回调去重与对账、SSE 与时间线页（`T18–T20`），以及结构化 Agent（P4）、文档检索与本体知识发布（P5–P6）、飞书协作（P7）、长期记忆（P8）和 PDF/S3/沙箱交付（P9）仍属后续阶段。

## 本地工程

确保 Docker Desktop 已启动，双击 [启动商机智航服务](scripts/启动商机智航服务.bat)，或在本目录打开 PowerShell 执行下方命令。

```powershell
python scripts/start_local.py
```

自动准备本地配置、安装锁定依赖、启动 PostgreSQL 16、升级 pgvector 并在 [本机 8000 端口](http://127.0.0.1:8000/docs) 提供 FastAPI 文档。首次运行需下载依赖和镜像。按 Ctrl+C 停止前台 API，运行 `docker compose stop db` 可暂停数据库并保留数据。

在项目目录另开终端，可以重复导入合成样例，或从空的临时数据库复演权限与审计测试。

```powershell
uv run --frozen pilot seed --fixture fixtures/park.json
uv run --frozen python -X utf8 scripts/verify_postgres.py
```

**研发全景**　双击 [启动研发全景控制台](scripts/启动研发全景控制台.bat)，或另开终端运行 `python scripts/canvas_panel.py`。全景独立于业务服务。正式进度取自 [ISSUE_CATALOG.csv](planning/ISSUE_CATALOG.csv)。离线手册中的勾选仅供个人学习，不会更改台账。

**用于协作**　先读 [AGENTS.md](AGENTS.md)、[项目基线](docs/00-ssot/01-SSOT-DRAFT.md)、[首批工作](planning/FIRST_WAVE.md)和[检查命令](docs/07-testing/README.md)。

## 复现计划

**先交付一张能算对、能驳回、能重审的报价单。** 第 18 个工作日演示完整的本地业务流程，第 35 个工作日让真实模型参与并支持重启恢复，第 55 个工作日证明知识变更可控，最后接通飞书、记忆、文件交付和评测。

[打开离线阅读版与任务清单](index.html) · [查看交互架构图](docs/figures/architecture.html) · [读取园区样例数据](fixtures/park.json)

| 先看什么 | 文档 | 直接回答的问题 |
| --- | --- | --- |
| 先动手 | [分阶段开发计划](docs/02-roadmap.md) | 每天做什么，任务依赖哪些模块，何时能够演示 |
| 做设计 | [详细技术方案](docs/01-design.md) | 如何划分职责、建表、定义接口、保存状态、接入企业知识 |
| 做验收 | [验收、部署与交付](docs/03-verification.md) | 怎样验证价格、证据、恢复、隔离与成本，如何判定完成 |

## 先选一个可交付版本

| 版本 | 累计人日 | 可以现场演示的结果 |
| --- | ---: | --- |
| V0.1 本地闭环 | 18 | 手工录入三园区需求，确定性计价，审批后下载报价 |
| V0.2 Agent 原型 | 35 | 口语提取、缺项追问、多人审批，停掉 Worker 后仍可继续 |
| V0.3 企业知识版 | 55 | 文档可定位、产品依赖可推理，本体变更经过审批且可回退 |
| V0.4 协作版 | 73 | 飞书多人反馈、分层记忆、受控文件交付 |
| V1.0 联调版 | 90 | 两条业务线、十个入口、故障演练与评测报告，列出所有模拟与实接差异 |

按一名熟悉 Python、SQL 与基本容器操作的开发者估算。每人日计 6 小时有效投入，每周 5 人日。基础排期 18 周，另留 18 人日联调和返工，建议预留 **108 个工作日，约 22 周**。若每周只投入 15 小时，含缓冲约 44 周。账号审批等待、从头学习基础技术和上线合规另计。

## 复现口径

依据用户提供的《商机智航 · 企业数据资产价值重塑》海报和上一轮讨论。目标是独立实现同类能力。海报列出的业务链、技术名和数量是参考事实。角色分工、入口定义、七项契约、技术版本、表结构、报价规则、验收阈值和工期均为本方案设计。现阶段以接口说明和首批验证记录为准。后续能力按开发计划分批实现。

先按一家公司试点，另建一个虚拟租户专测隔离。使用虚构的园区门禁产品和价格。大模型、飞书和外部服务在各自阶段实接。未取得必要账号或授权时可用替身推进开发，在验收记录中保留“未实接”状态。生产高可用、真实客户数据接入、正式合同签署、向外部收件人发送文件均需另行设计和授权。

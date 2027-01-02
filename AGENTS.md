# AGENTS.md — 商机智航

所有 AI Agent / Worker 开始任何任务前必须先读取本文件。

## 1. 资料权威优先级

```text
SSOT（docs/00-ssot/）
  > PRD 与已批准的人工裁决补充（docs/01-prd/）
    > 技术基线（docs/02-architecture/）
      > 数据库 Schema（docs/03-database/）
        > API / OpenAPI / Event 契约（docs/04-api/）
          > 测试矩阵与验收标准（docs/07-testing/）
            > 工程协作规范（docs/08-engineering/）
```

## 2. 通用红线（严禁违反）

- 不得自行修改已封板的产品规则或扩大 V1 范围；
- 发现规则缺失或冲突时，列为 `BLOCKER` 或提交 `CCR` 等待人工裁决，不得临场猜测；
- 不得擅自扩大当前任务/Issue Scope，不得顺手重构无关模块；
- 不得修改当前任务 `Forbidden Modules` 或未经授权的保护基线文件；
- 不得直接 `push` 到 `main` 或 `develop`；
- 不得在测试未通过时声称完成，不得把 Mock/Fixture 通过冒充真实联调或真机验收通过；
- 新增高风险或未完成全链验证的能力，默认开关应保持 `fail-closed`（默认关闭，需显式启用）。

## 3. 技术基线

- **后端技术栈**：`Python 3.12 + FastAPI + Pydantic v2 + SQLAlchemy 2`
- **前端/客户端技术栈**：`Jinja2 + 原生 JavaScript + SSE`
- **数据存储**：`PostgreSQL 16 + pgvector`
- **模块边界约束**：
  - `领域层保持纯 Python，API 与工作流只通过应用用例执行交易`
  - `参数化读写数据库，租户与身份从可信上下文获得，禁止记录凭据`
- **架构与质量检查命令**：
  - `uv run --frozen pytest -q，真实库设置 PILOT_TEST_POSTGRES=1`
  - `尚无产品界面。按 docs/05-ui-design/README.md 规划，设计与实测分开登记`
  - `python -I -B -X utf8 scripts/check_project.py`

## 4. 产品硬规则（W0 复现草案）

- `隔离租户、所有者和受派任务。模型不得代替人工审批`
- `数量按园区计算，金额由程序逐行舍入并校验预算和折扣`
- `批准绑定版本与轮次，驳回、过期、撤销或旧版本不得交付`
- 缺失关系只代表未知。证据要记录发布版本和访问范围。
- 已发布的知识变更须可审核、可重建、可回退。
- **V1 明确不做**：`正式合同签署、自动对外发送、接入真实客户数据和生产高可用`

## 5. Definition of Done（完成定义）

任一开发任务仅在同时满足以下条件时才可声明完成：
- Acceptance Criteria 逐条满足；
- 对应单元测试、集成测试与架构检查全部通过（给出精确命令与结果，不模糊表述）；
- 无未披露的 Contract / Schema / Event / 配置开关变更；
- PR 描述完整（范围、影响面、测试证据、回滚方案、遗留风险）；
- 若涉及 UI 或跨端主链，真实运行证据已归档至 `planning/progress/<YYYY-MM-DD>/<topic>/`。

## 6. 已批准的增量裁决索引

> 后续如有人工产品裁决，按时间顺序在此追加一行摘要与文档链接，不覆盖历史原稿。

- 2026-12-31：人工 CTO 批准 P2 范围与 7 项规则裁决（CCR-P2-01~06、CB-6，R1–R7）及 P2 共享契约包（CCR-P2-07~15，门禁 #3），见 [docs/01-prd/10-P2范围与规则人工裁决补充-v1.0.md](docs/01-prd/10-P2范围与规则人工裁决补充-v1.0.md)、[docs/03-database/02-P2-schema.md](docs/03-database/02-P2-schema.md)、[docs/04-api/02-P2-sales-loop.md](docs/04-api/02-P2-sales-loop.md)；P2 代码任务（T10–T14）待门禁 #4 另行授权。

- 2027-01-01：项目负责人批准 [CCR-T12 数据库时间判定](docs/01-prd/11-P2数据库时间判定人工裁决补充-v1.0.md)。有效期、超时和价表窗口按锁后 PostgreSQL `clock_timestamp()` 判定，报价有效期起算仍用事务时间 `now()`。

- 2027-01-02：人工 CTO 批准 P3 范围与 4 项规则裁决（CCR-P3-01~04，P3-R1–P3-R4，门禁 #1）及 P3 共享契约包（CCR-P3-05~12，门禁 #3），见 [docs/01-prd/12-P3范围与规则人工裁决补充-v1.0.md](docs/01-prd/12-P3范围与规则人工裁决补充-v1.0.md)、[docs/03-database/03-P3-schema.md](docs/03-database/03-P3-schema.md)、[docs/04-api/03-P3-workflow.md](docs/04-api/03-P3-workflow.md)；P3 代码任务（T15–T20）待门禁 #4 另行授权。

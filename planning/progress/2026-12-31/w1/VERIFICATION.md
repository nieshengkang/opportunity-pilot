# 首批验收记录 · 2026-12-31

[任务台账](../../../ISSUE_CATALOG.csv) · [分支交付说明](DELIVERY.md) · [复演步骤](../../../../docs/09-deployment/README.md) · [代码基线 CI](https://github.com/nieshengkang/opportunity-pilot/actions/runs/52934509150)

**结论**　P0 的四项业务建模任务和 P1 的五项工程任务均达到本地复现验收条件。代码基线为 `16fb2de`，开发分支为 `feat/w1-p0-p1`。Windows 本机合计 33 项测试通过，分为 20 项离线测试和 13 项 PostgreSQL 测试。另在独立 Linux 容器复验两组测试，结果相同。各环境重复执行的用例只计一次。

使用真实 PostgreSQL、pgvector、Alembic、FastAPI 和 Uvicorn。账号、价格、园区场景均为合成数据，测试令牌临时签发。本报告区分规则推演、程序测试与真实 HTTP 实测。

## T01

[业务模型](../../../../docs/01-prd/02-业务模型.md)覆盖销售交付与知识发布两条流程。按[操作路径](../../../../docs/05-ui-design/01-操作路径.md)对照 E01–E10，销售发起并申请交付，技术和财务分别审查，产品提出知识变更，知识管理员独立审核。另一租户销售不可查阅。P1 实测读权限见 T07，其余动作留作后续界面和业务测试。

## T02

[逐行计算与 C01–C10 验收矩阵](../../../../docs/07-testing/01-样例矩阵.md)逐项指定输入、预期与复核岗位。基于 [OP-001](../../../../fixtures/park.json) 的三个园区独立上取整，共 12 台控制器。原价未税 340,000.00 元，8% 折后 312,800.00 元，税额 40,664.00 元，含税 353,464.00 元，余量 6,536.00 元。5% 时超预算 4,990.00 元，10% 时含税 345,780.00 元。

`uv run --frozen pytest -q tests/unit/test_park_baseline.py` 的 9 项校核通过。此处确认可复现的样例预期。真实税费、折扣及审批政策仍待业务与财务签认，见 [OD-02](../../../OPEN_DECISIONS.md)。完整报价和双审在 P2 实现。

## T03

[依赖核对表](../../../../docs/09-deployment/01-依赖核对.md)列出实测版本、替代方案、责任岗位与建议复查日。使用 `uv --version`、`git --version`、`docker version`、`docker compose version` 及数据库版本查询核对开发环境。飞书、模型、GraphDB、文件存储及沙箱尚未实接。

## T04

依据[架构决策](../../../../docs/02-architecture/02-V0.1-decisions.md)逐项核对 E01–E09 的授权、重复操作、旧版本和前置条件。V0.1 计划在 P2 完成本地业务流程。P1 的可调用范围见[现行接口](../../../../docs/04-api/README.md)。未改动已确定的报价样例或将后续流程标记为可执行。

## T05

在没有 .env 和虚拟环境的独立检出中运行冻结安装和[静态检查与离线测试命令](../../../../docs/07-testing/README.md)。代码基线的 CI 在 Ubuntu 上完成治理检查及后端任务，含锁文件、Ruff、mypy、离线测试、迁移、重复导入与真实库测试。最初的私有仓库运行没有分配执行器，未计为通过。仓库按用户要求改为公开后，[本次运行](https://github.com/nieshengkang/opportunity-pilot/actions/runs/52934509150)两项任务均成功。后续提交的状态以[各自的运行结果](https://github.com/nieshengkang/opportunity-pilot/actions)为准。

## T06

`uv run --frozen python -X utf8 scripts/verify_postgres.py` 创建临时库，执行空库升级、从 0002 回退至 0001、重新升级及重复升级。`uv run --frozen alembic check` 未发现待生成变更。完成后清理本轮临时库，开发库停留在 `0002_tenant_foundation`。

连续执行两次 `uv run --frozen pilot seed --fixture fixtures/park.json`。空库首次新增 16 行，再次新增 0 行。开发库已有完整样例时返回 0。复跑保留已有编辑，跨租户关联由外键拒绝。详见[表结构](../../../../docs/03-database/README.md)与[种子测试](../../../../tests/integration/test_seed.py)。

## T07

以 `uv run --frozen uvicorn pilot.api.main:app --host 127.0.0.1 --port 8000` 对应的应用在回环地址临时启动服务。使用短期测试身份进行实际 HTTP 请求，结束后关闭服务。

| 输入 | 实测 |
| --- | --- |
| 匿名读取 OP-001 | 401 |
| t_demo 的 sales_1 读取 OP-001 | 200，归属 sales_1，含税预算 360,000.00 元 |
| t_other 的 sales_2 请求同一详情和列表，C07 | 404，列表 items 为空，未暴露客户或金额 |
| tech_1、fin_1、pm_1 和 curator_1 在没有指派时读取 OP-001 | 均为 404 |

[身份单测](../../../../tests/unit/test_identity.py)与[集成测试](../../../../tests/integration/test_foundation.py)另覆盖无效身份、受派技术和财务任务、成员停用、改岗撤权及同租户非所有者。文件取件授权留待交付阶段另验。

## T08

在真实数据库执行 `test_foundation.py`。同键同参重放返回相同业务对象，追踪编号独立。并发创建只落一条商机和一条成功审计。同键异参返回 409，写审计失败时商机和幂等记录均回滚。非法输入和未预期异常不回显原文，返回可追踪编号。重放前仍检查当前成员和权限。

## T09

按[Windows 操作说明](../../../../docs/09-deployment/README.md)复演。临时 PostgreSQL 容器使用独立本机端口，同一 Uvicorn 进程在数据库可用时 ready 为 200，停止该容器后 live 为 200、ready 为 503，重启容器后 ready 恢复 200。清理临时容器，项目专用开发库保持运行。

```powershell
uv run --frozen python -X utf8 scripts/verify_postgres.py
$env:PILOT_TEST_POSTGRES = '1'
uv run --frozen pytest -q --tb=short
python -I -B -X utf8 scripts/check_project.py --canvas
```

隔离库组 13 项通过，完整套件 33 项通过。全景根据正式台账同步，核对 12 个阶段、90 个人日、60 项任务和 8 条设计路线。首批 9 项完成，余下 51 项待排期。产品界面、真实客户、第三方联调和生产发布均不在本次验收范围。

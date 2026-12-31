# W0 本地工程验证 · 2026-12-31

范围为本地工作树。使用 Starter 2.0.0 的 cockpit 变体，端型为 admin-web 与 backend。该记录不是正式任务完成凭证。基线尚无提交和远端 CI。

| 范围 | 核查步骤 | 实际结果 |
| --- | --- | --- |
| 模板与项目 | 对照 F:\ai-canvas-workspace\starter-build\w0、工作树配置和引擎版本 | 采用合并主线 3b2b78a，独立 main。远端、局域网分享和登录自启关闭 |
| 本机构建 | uv lock --check、冻结同步、Ruff lint 与格式、mypy | 环境 Python 3.12，锁文件校验通过，14 个文件静态检查通过 |
| 数据库 | docker compose up、alembic upgrade head 连续两次、alembic current | PostgreSQL 16.16，扩展 vector 1.0.0，修订 0001_enable_vector。端口只绑定 127.0.0.1:55432 |
| 离线保护 | pytest -q -m "not postgres" | 3 项通过，检查未配置、数据库异常屏蔽与连接参数 |
| 真实数据库 | 显式启用 PILOT_TEST_POSTGRES=1 后 pytest -q | 合计 5 项通过，含真实 SQL 就绪检查和三维向量欧氏距离 5 |
| HTTP 冒烟 | 在 127.0.0.1:8000 临时启动 Uvicorn 并实际发请求 | /health/live、/health/ready、/openapi.json、/docs 均返回 200，完成后关闭测试进程 |
| 台账 | scripts/check_project.py | 12 阶段，60 个待排期任务，共 90 人日，8 条设计路线，依赖与原计划相符 |

## 补充验证

- 实际运行 python scripts/start_local.py，验证复用已有配置、升级迁移并启动服务。暂停本项目专属 db 后，存活接口仍返回 200，就绪接口返回 503 与固定失败文案。重启 db 后同一 API 进程恢复 200。验完关闭前台 API，数据库保留运行。
- 通过 Chromium 实际打开离线快照与本机监听页。两者均显示商机智航、W0 和 0/60，视口 1440×900 无横向溢出。控制台核对 11 项一致。唯一自检提示为 W0 对审核人、所有权和首批切片的例行提醒，不计入阻断队列。
- 基线检查命令为 python -I -B -X utf8 scripts/check_project.py --canvas。该命令检查计划、任务依赖、引用路径、UI 路线及全景状态。

## 复演与限制

[测试命令](../../../../docs/07-testing/README.md) · [运行和停止](../../../../docs/09-deployment/README.md) · [后续事项](../../../OPEN_DECISIONS.md)

本地凭据文件已被 Git 忽略。首次配置不会覆盖已存在的 .env。数据库当前只有初始化迁移和扩展，不含业务表。账号权限、重复播种、报价、审批、飞书、GraphDB、模型、文件交付与外部联调仍未验证。

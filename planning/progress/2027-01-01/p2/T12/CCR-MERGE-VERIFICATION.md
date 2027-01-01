# CCR-T12 合并后复验

2027-01-01 · [PR #5](https://github.com/nieshengkang/opportunity-pilot/pull/5) · [人工裁决](../../../../ccr/CCR-T12-db-clock.md)

集成分支 `feat/w1-p0-p1` 从 `b3f0d8d` 更新至 `9b4fc6ef22e60fb0950ee832df3ea5cc0901a84c`，与 [PR 头提交](https://github.com/nieshengkang/opportunity-pilot/commit/0026d480da35c95e2aef3c52ea846a1506b442de) 文件树一致。[分支 CI](https://github.com/nieshengkang/opportunity-pilot/actions/runs/53141044408) 和 [合入后 CI](https://github.com/nieshengkang/opportunity-pilot/actions/runs/53141175826) 均成功，已核对后者的 SHA、governance-check 和 backend。

## 合并提交

使用独立空库和合成数据。在合并提交的隔离工作区执行迁移、静态检查和全量测试，在同一提交的集成工作区核验全景。未读取生产数据。

```powershell
$env:PILOT_TEST_POSTGRES='1'
$env:PILOT_DB_NAME='pilot_merge_01a2d03a'
uv lock --check
uv run --frozen alembic upgrade head
uv run --frozen alembic check
uv run --frozen pytest -q
$targets='src','tests','migrations','scripts/init_local.py','scripts/start_local.py','scripts/check_project.py','scripts/verify_postgres.py'
uv run --frozen ruff check @targets
uv run --frozen ruff format --check @targets
uv run --frozen mypy @targets
python -I -B -X utf8 scripts/check_project.py
python -I -B -X utf8 scripts/check_project.py --canvas
git diff --check b3f0d8d 9b4fc6e
```

273 passed in 100.40s。空库升级成功，Alembic 无模型差异，锁文件、Ruff、格式及 mypy（66 个文件）、项目检查和全景一致性全部通过。3 个新增回归覆盖跨截止点的送审阻断、已批准报价先读取过期及修订触发过期两种路径。详见[初次复验](REVALIDATION.md)。

## T13 兼容性

`git merge-tree --write-tree 9b4fc6e b2f2b59` 无冲突。隔离副本的 src 和测试索引与该合并树一致，额外复制了当时 T13 QA 工作区的两份测试快照。未将 T13 代码或未提交用例纳入 PR，未改动三个开发工作区。

```powershell
$env:PILOT_DB_NAME='pilot_ccr_compat_01a2d03a'
uv run --frozen alembic upgrade head
uv run --frozen pytest -q tests/unit/test_p2_reviews_unit.py tests/integration/test_p2_reviews.py tests/integration/test_p2_web_t13.py tests/integration/test_p2_revisions.py --tb=short
```

82 passed in 83.41s。T13 Web 用例有 15 条 Starlette TestClient 逐请求传递 cookies 的弃用警告。与全量测试有重复，计数不相加。Web 测试使用 TestClient，不能替代 T13 在真实浏览器中的单独验收。

无 Schema、开关、事件或对外字段变更。仅在需要回滚时对合并提交按第一父提交创建回退 PR，无需回退数据库。回退会恢复跨截止点放行风险，应暂停依赖该判定的送审操作。

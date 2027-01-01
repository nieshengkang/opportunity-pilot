# T12 补充复验 · 2027-01-01

基线 `b3f0d8d`，本地候选 `fix/t12-revalidation`，代码提交 `d29dbe3`。本机复验通过。此记录不代表远端 CI、人工裁决或 T13 验收。

## 范围与影响

- 送审守卫在锁后读取 PostgreSQL 实时时钟，事务跨过截止时间时返回 409 quote_expired，持久化 EXPIRED 和一条审计，不创建审批轮次。报价有效期仍以 created_at 为起点。时间措辞见 [待裁决 CCR](../../../../ccr/CCR-T12-db-clock.md)。
- 比较接口仅在源版本为 SUPERSEDED 时检查历史批准或取消轮次。已过期的批准不会被归因为修订失效。分别验证先读取再修订、直接修订触发过期，两条路径均断言修订响应、审计及比较结果一致。
- 主工作区从 715b6e9 快进到 b3f0d8d，保留本地台账和验收资料。统计统一为 12/60，T13 仍在进行中。
- 无 Schema、迁移、API 字段、事件、配置开关或 UI 变化。审批前态由测试夹具构造，非完整人工审批或交付验收。

## 测试证据

Python 3.12.14，PostgreSQL 16.16，独立空库。加载本地连接设置后在进程中设置测试库名，凭据未归档。

```powershell
$env:PILOT_TEST_POSTGRES = '1'
$env:PILOT_DB_NAME = 'pilot_fix_01a2d03a'
uv run --frozen alembic upgrade head
uv run --frozen alembic check
uv run --frozen pytest -q tests/integration/test_p2_revisions.py -k "rechecks_expiry or expired_approval" --tb=short
uv run --frozen pytest -q
$targets='src','tests','migrations','scripts/init_local.py','scripts/start_local.py','scripts/check_project.py','scripts/verify_postgres.py'
uv run --frozen ruff check @targets
uv run --frozen ruff format --check @targets
uv run --frozen mypy @targets
python -I -B -X utf8 scripts/check_project.py
python -I -B -X utf8 scripts/canvas_panel.py build
python -I -B -X utf8 scripts/check_project.py --canvas
```

空库迁移成功，模型无差异。定向测试在基线加测试时 3 failed（守卫未抛异常，两个比较结果均为 True），修复后 3 passed。最终全量 273 passed in 98.12s。Ruff、格式、mypy 全部通过（66 文件）。项目校验和全景任务编号、状态一致性通过。

## T13 兼容性

在独立 detached worktree 检出 b2f2b59，执行 `git cherry-pick --no-commit d29dbe3` 无冲突，使用第二个空库。原开发分支和工作区未改动。

```powershell
$env:PILOT_DB_NAME = 'pilot_compat_01a2d03a'
uv run --frozen alembic upgrade head
uv run --frozen pytest -q tests/integration/test_p2_reviews.py tests/integration/test_p2_revisions.py --tb=short
uv run --frozen pytest -q tests/unit/test_p2_reviews_unit.py
```

55 项集成、18 项单元通过。未覆盖 T13 后续未提交改动。两套测试有重叠，不与 273 相加。

## 回滚与遗留风险

合入前可直接停用候选。合入后按实际集成提交回退代码，无需数据回退。回退会重新引入两处已复现问题，须阻止依赖该校验的审批放行。初次复验时判定语义待裁决。2027-01-01 项目负责人已批准 [CCR-T12](../../../../ccr/CCR-T12-db-clock.md)，合入时另行复验。

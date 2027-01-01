# P0 与 P1 检查命令

```powershell
uv lock --check
uv sync --frozen --group dev
uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
uv run --frozen pytest -q -m "not postgres"
python -I -B -X utf8 scripts/check_project.py
```

按[本机说明](../09-deployment/README.md)启动数据库并升级后，用专用 PowerShell 窗口运行真实集成测试。

```powershell
$env:PILOT_TEST_POSTGRES = '1'
uv run --frozen pytest -q
python -I -B -X utf8 scripts/check_project.py --canvas
```

未设置环境变量时跳过 PostgreSQL 组。--canvas 需要先生成本地快照，检查每个任务的状态是否一致。交付必须区分离线模拟、真实数据库测试和外部服务联调。[验收方案](../03-verification.md)列出后续交付目标，后续业务用例不得凭样例校核标记为已完成。

## 隔离库复演

`uv run --frozen python -X utf8 scripts/verify_postgres.py` 是优先推荐的回归路径。详见[Windows 运行说明](../09-deployment/README.md)和[验收记录](../../planning/progress/2026-12-31/w1/VERIFICATION.md)。[身份测试](../../tests/unit/test_identity.py)和[真实库 API 集成](../../tests/integration/test_foundation.py)只使用测试期的临时签名。CI 只在独立 PostgreSQL 服务中导入合成数据。

## P2 数据库时间回归

按 [CCR-T12](../01-prd/11-P2数据库时间判定人工裁决补充-v1.0.md)，设置 `PILOT_TEST_POSTGRES=1` 后运行 `uv run --frozen pytest -q tests/integration/test_p2_revisions.py -k "rechecks_expiry or expired_approval"`。验证事务开始后跨过截止点时送审返回 409，过期仅审计一次且不建轮次。已批准报价过期后，无论先读取还是修订时触发过期，修订响应、审计与比较结果均为 `approval_invalidated=false`。

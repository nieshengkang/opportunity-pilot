# T11-QA 盲审返工执行报告（任务 `task_3cac68189825`）

- 任务派发：`ctx_944854394a68`，执行会话：`orca_session_id:a2e6ec32-dffc-43fc-acd2-df7e64487287`
- 分支：`feat/p2-t11`（已推送 `origin/feat/p2-t11`）
- 返工提交：`b9746d0e0df73a30a3c7e1c80770ff70fe4eb95d` — `test(T11-QA): close blind-review H1/M1/M5 gaps on E06 permissions and audit rollback`（基于 `80bdc5d`）
- PR #3：https://github.com/nieshengkang/opportunity-pilot/pull/3 （`OPEN`，base `feat/w1-p0-p1`，head `feat/p2-t11`，PR 描述已通过 `gh pr edit 3 --body-file` 更新）
- 修改范围：仅 `tests/integration/test_p2_quoting.py` 与 `planning/progress/2027-01-01/p2/T11/VERIFICATION.md` 两个文件（UTF-8 无 BOM + LF）；未触碰 `src/**`、`migrations/**`、`pyproject.toml`、`uv.lock`、既有 P1/T10 测试、`docs/**`、`fixtures/**`、`scripts/**` 等禁止路径。

## 1. 修复清单逐项结果

### H1 · High（已修复）：E06 `POST /v1/opportunities/{id}/quotes` 直接权限/缺键/同键异参集成断言

在 `tests/integration/test_p2_quoting.py` 新增 `test_e06_quotes_create_permissions_missing_key_and_idempotency_conflict`，真实 PostgreSQL + 真实 FastAPI `TestClient` 覆盖：

- 未认证直接 `POST /v1/opportunities/{id}/quotes`（带 `Idempotency-Key`、无 `Authorization`）→ `401 unauthorized`，响应头 `WWW-Authenticate: Bearer`；
- `technician`、`accountant`、`manager` 及停用成员 `disabled` → `403 forbidden`，且 DB `quotes` 0 行、`quote_lines` 0 行、`quote.created` 审计 0、`quote.create` 幂等 0；
- 同租户非 owner 销售 `colleague` 与跨租户销售 `outsider`（C07）→ `404 not_found`，且 DB `quotes` 0 行；
- 缺失 `Idempotency-Key`（`with_key=False`）→ `422 invalid_request`，`field_errors == ["idempotency-key"]`；
- 首次合法创建 `201` 后，使用同一 `Idempotency-Key` 改 `discount_requested`（`0.08` → `0.10`）→ `409 idempotency_conflict`；断言冲突前后 `quotes`、`quote_lines`、`audit_events`、`idempotency_records` 行数完全不变，DB 仍仅 1 条 `rev=1` 报价、审计仍 1 条；随后同键同参仍可重放 `201` 返回同一对象且行数不变。

### M1 · Medium（已修复）：VERIFICATION 断链与计数/AC10 描述

- 修正 `planning/progress/2027-01-01/p2/T11/VERIFICATION.md` 顶部 4 处断链：`../../../../planning/...` 与 `../../../../docs/...` 全部改为 `../../../../../`（5 层上级，仓库根）。
- 使用 Python 脚本按文档所在目录解析全部 Markdown 相对链接：`total_links 9 broken 0`，9 条全部命中真实文件。
- 同步更新用例数与输出：集成测试 14→16、合计新增 65→67（51 单测 + 16 集成）；`pytest -q -m "not postgres"` → `148 passed, 61 deselected`；全量 `pytest -q` → `209 passed`；`verify_postgres.py` → `61 passed, 148 deselected`；隔离库计数 45→61；全量对比 142→209；边界说明 14→16 个场景；AC12 回归计数同步。
- 按实际断言重写 AC10 核验描述：逐项列出 E04/E05/E06 直接权限/缺键/重放/同键异参用例（含新增 E06 直接请求断言）、`GET /v1/quotes/{id}` 权限/revision 断言、幂等六列落库与按 key 查询核对字段、E04/E05/E06 审计故障注入回滚断言，删除与实际不符的笼统表述；并在 AC2/AC3 补充 E04/E05 审计故障回滚依据。

### M5 · Medium（已修复）：去重断言 + E04/E05 审计故障回滚

- 删除 `test_e04_matches_confirmation_version_permissions_and_idempotency` 幂等记录断言中重复的 `assert records[0]["actor_id"] == case.owner`（全文该断言计数由 4 降为 3，每个用例保留 1 处）。
- 新增 `test_e04_and_e05_audit_failure_rolls_back_rows_and_idempotency`：
  - E04：patch `pilot.application.audit.record_audit` 抛 `SQLAlchemyError("private-audit-detail")` 调用 `POST /matches` → `503 service_unavailable`（`retryable=true`、不回显内部错误），`product_matches`、`match.created` 审计、`idempotency_records` 全部回滚 0 行；移除故障后同键重试 `201` 成功，各行恢复 1。
  - E05：同法注入 `proposal.created` 审计故障调用 `POST /proposals` → `503`，`proposals`、`proposal.created` 审计、`idempotency_records` 全部回滚 0 行；移除故障后同键重试 `201` 成功，各行恢复 1。

### M2 · Medium（已修复）：PR #3 描述披露 `latest_quote_summary`

已用 `gh pr edit 3 --repo nieshengkang/opportunity-pilot --body-file` 更新 PR #3 描述，新增“契约与接口披露”章节，明确披露：`GET /v1/opportunities/{opportunity_id}` 在保留 P1 既有字段语义基础上向后兼容追加 `latest_quote_summary`（结构含 `quote_id/revision/status/gross_total/discount_rate/can_submit/valid_until`，无报价为 `null`），仅 `sales owner` 可见并返回摘要；同租户非 owner 销售、受派审批人（`technical`/`finance`）等其他可见主体读取时返回 `null`；并刷新最新提交 SHA（`b9746d0e0df73a30a3c7e1c80770ff70fe4eb95d`）、测试计数（148/209/61）、10 条命令精确输出与盲审返工说明。已回读 PR 描述校验 `latest_quote_summary=True`、`b9746d0=True`、`209 passed=True`、`148 passed, 61 deselected=True`。

## 2. 复跑全套 10 条必测命令（最终状态，退出码全部为 0）

执行前进程内加载 `F:\study\opportunity-pilot\.env` 的 `PILOT_*` 变量；第 8 条设置 `PILOT_TEST_POSTGRES=1`。实测：

```text
python -I -B -X utf8 scripts/check_project.py
  exit=0 → 校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项

uv lock --check
  exit=0 → Resolved 42 packages in 1ms

uv sync --frozen --group dev
  exit=0 → Checked 41 packages in 7ms

uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  exit=0 → All checks passed!

uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  exit=0 → 61 files already formatted

uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  exit=0 → Success: no issues found in 61 source files

uv run --frozen pytest -q -m "not postgres"
  exit=0 → 148 passed, 61 deselected in 1.74s

$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q
  exit=0 → 209 passed in 41.09s

uv run --frozen alembic check
  exit=0 → No new upgrade operations detected.

uv run --frozen python -X utf8 scripts/verify_postgres.py
  exit=0 → No new upgrade operations detected.
          新增 16 行，已有记录保持不变。
          新增 0 行，已有记录保持不变。
          61 passed, 148 deselected in 41.83s
          隔离验证完成，临时数据库已清理。
```

- 新增用例：`tests/integration/test_p2_quoting.py` 14→16 条（+H1、+M5 审计故障回滚）；测试总数 65→67（51 单测 + 16 集成）；全量 207→209 passed；隔离库 postgres 59→61 passed。
- 隔离清理核验：`pg_database` 无 `pilot_%` 临时库；业务库仅保留种子租户 `t_demo`/`t_other`，`quotes=0`、`product_matches=0`、`proposals=0`，无测试残留。

## 3. 分支与 PR 状态

- `feat/p2-t11` 相对 `origin/feat/w1-p0-p1` 仍为 20 个文件：T11-BE 14 个 + QA-T11 6 个；无迁移/锁文件/既有测试/实现改动。
- 已推送 `b9746d0` 到 `origin/feat/p2-t11`；PR #3 描述已刷新（披露 `latest_quote_summary`、最新 SHA 与计数）。
- 按任务要求**未合并 PR、未轮询远端 CI**；后续 PR 合并与 CI 结果观察待主控处理。

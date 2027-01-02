# T11-QA 执行报告（Wave 03 / P2 T11 QA 切片）

- 任务 ID：`task_06bc84f0c6d0`
- 执行会话：`orca_session_id:a2e6ec32-dffc-43fc-acd2-df7e64487287`
- 分支：`feat/p2-t11`（已推送 `origin/feat/p2-t11`），起点 `origin/feat/p2-t11-be` @ `9ccba506f34ee23230ae9fd6b109af1c491d4ae3`
- 提交：
  - `9ccba506f34ee23230ae9fd6b109af1c491d4ae3`（T11-BE，分支起点）
  - `80bdc5d7a8918a9197cd5ac513528b2a3f4738f1`（T11-QA：新增 5 个测试文件 + 1 个验收证据文档）
- T11 PR：https://github.com/nieshengkang/opportunity-pilot/pull/3 （`OPEN`，base `feat/w1-p0-p1` @ `939b5208`，head `feat/p2-t11`，标题 `feat(p2): complete T11 catalog, capacity, template proposal and Decimal pricing`）
- 终止状态：未合并 PR、未轮询远端 CI（按任务要求）。

## 1. 交付文件（全部在 QA-T11 白名单内）

1. `tests/unit/test_p2_pricing.py`（32 用例）
2. `tests/unit/test_p2_content_hash.py`（8 用例）
3. `tests/unit/test_p2_reference_data.py`（6 用例）
4. `tests/unit/test_p2_states.py`（5 用例）
5. `tests/integration/test_p2_quoting.py`（14 用例，`@pytest.mark.postgres`）
6. `planning/progress/2027-01-01/p2/T11/VERIFICATION.md`
7. 仓库外本报告：`C:\Users\Lenovo\AppData\Roaming\orca\chat-scratch\e7fd48bf8485648582adede7821d4427\p2-t11\out-t11-qa.md`

分支相对 `origin/feat/w1-p0-p1` 共 20 个变更文件：T11-BE 14 个 + QA-T11 6 个；零 `migrations/**`、零 `pyproject.toml`/`uv.lock`、零 `src/pilot/web/**`、零既有 P1/T10 测试改动、零 `docs/**`/`fixtures/**`/`scripts/**` 改动。全部新增文件 UTF-8 无 BOM + LF。

## 2. 期末验证摘要

- 新增测试：65 条（51 单测 + 14 真实 PostgreSQL 集成），全部通过；既有 P1/T10 用例零回归。
- 命名用例：`test_site_capacity_uses_independent_ceiling`、`test_quote_8_percent_matches_every_line` 存在并通过。
- 真实 PostgreSQL 数据库：`127.0.0.1:55432`（`0003_p2_sales_loop`），每测试独立随机租户隔离；测试后清理，业务库仅保留 `t_demo`/`t_other`（2 租户、1 商机、6 用户、0 报价），`pg_database` 无 `pilot_%` 临时库残留。
- 全套 10 条必测命令退出码均为 0（进程内加载 `F:\study\opportunity-pilot\.env` 的 `PILOT_*` 后执行；命令 8 设置 `PILOT_TEST_POSTGRES=1`）：

```text
python -I -B -X utf8 scripts/check_project.py
  exit=0 → 校验通过：12 阶段 / 90 人日 / 台账 60 项 / 设计路线 15 项

uv lock --check
  exit=0 → Resolved 42 packages in 2ms

uv sync --frozen --group dev
  exit=0 → Checked 41 packages in 9ms

uv run --frozen ruff check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  exit=0 → All checks passed!

uv run --frozen ruff format --check src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  exit=0 → 61 files already formatted

uv run --frozen mypy src tests migrations scripts/init_local.py scripts/start_local.py scripts/check_project.py scripts/verify_postgres.py
  exit=0 → Success: no issues found in 61 source files

uv run --frozen pytest -q -m "not postgres"
  exit=0 → 148 passed, 59 deselected in 1.84s

$env:PILOT_TEST_POSTGRES = '1'; uv run --frozen pytest -q
  exit=0 → 207 passed in 38.24s

uv run --frozen alembic check
  exit=0 → No new upgrade operations detected.

uv run --frozen python -X utf8 scripts/verify_postgres.py
  exit=0 → No new upgrade operations detected.
          新增 16 行，已有记录保持不变。
          新增 0 行，已有记录保持不变。
          59 passed, 148 deselected in 40.94s
          隔离验证完成，临时数据库已清理。
```

计数对比：非 PostgreSQL 97 → 148（+51）；全量 142 → 207（+65）；隔离库 postgres 45 → 59（+14）。

## 3. AC1–AC12 覆盖结论

- **AC1**：`test_site_capacity_uses_independent_ceiling` 覆盖 `[80,80,80]→[4,4,4]=12`、`[79,80,81]→[4,4,5]=13`（显式对比合并算法 12）、`[20]→1`、`[21]→2`、`[1]→1` 与非法输入拒绝；集成覆盖 C03 DRAFT 不进入 E04、`[79,80,81]`/`[80,80,80]` capacity_result 精确值。
- **AC2**：E04 权限（非销售 403，R1）、租户/owner 404、未认证 401、缺幂等键 422、额外字段 422、需求未确认 409、版本过期 412、首次 201、同键重放 201、同键异参 409、不同键 200 不增行/审计、`dependency_path`/`unknowns`/`items`/`match.created` 审计；未知 SKU 忽略与目录缺失 503 fail-closed。
- **AC3**：E05 仅 sales owner、固定模板 4 行（`line_no`/`basis`/`source_refs`）、`citations` 仅 `D1@2`/`D2@1` 且全文无 `D1@1`、`proposal.created` 含 `rev: 1`、同键重放 201/不同键 200、条件行省略且 `line_no` 连续、跨商机/不存在 match 404、过期 `requirement_rev` 412。
- **AC4**：`test_quote_8_percent_matches_every_line` 与 C01 集成逐行/汇总核对 `fixtures/park.json` 全部金额、角色、`ETag: "1"`、`content_hash` 向量 1、`valid_until > created_at`、审计 7 键白名单、商机摘要与非 owner `latest_quote_summary=null`。
- **AC5**：两行 `0.50`×13% 逐行 `0.07` 合计 `0.14`（并验整单先汇总错误得 `0.13`）、`ROUND_HALF_UP` 边界、固定格式无科学计数法/负零、折扣/税率/数量/单价/预算越界拒绝；DB `Decimal` 与 API 字符串精确核对。
- **AC6**：5%（预算 400000 仅 technical；预算 360000 超预算 4990/can_submit=false/blocker/仅 technical/向量 3/0 审批轮次）、5.01% 双审、8%、10%（345780/双审/向量 2）、0%、`0.1001` → 422 `discount_out_of_range` 不落库且同键改 `0.10` 重试成功。
- **AC7**：3 个固定 SHA-256 向量硬编码逐字节命中；8% 规范 JSON 逐字符比对；20 个契约字段逐项敏感度；citations/lines（带 `line_no`）重排哈希稳定；展示字段不进入摘要；API/DB/审计哈希一致；客户端额外传 `content_hash` 422 拦截。
- **AC8**：`PL-01` 窗口过去/未来均 409 `price_expired` 且 0 残留，恢复窗口同键重试 201；`valid_until - created_at = 30 days`；`quote_id` 稳定、`rev=1/base_rev=null/change_reason=null/row_version=1`；不同键二次创建 409 `quote_exists`；双线程并发仅 1 个 201、另 1 个 409，DB 仅 1 条 rev=1 报价与 4 行明细、1 条审计与 1 条幂等记录；`unit_price`/`tax_rate`/`lines` 额外字段 422 `["request"]`。
- **AC9**：`reference_data` 与 `fixtures/park.json` 逐字段一致（4 SKU 单价/单位/CTRL 容量 20、税率 0.13、K1 active_documents 仅 D1@2/D2@1、正文/页码/段落、依赖边、容量示例、审批策略）；拒绝 `D1@1`；防御性副本；报价创建后替换常量引用不使历史快照漂移。
- **AC10**：全端点权限/租户/审计/幂等；幂等 6 列作用域（tenant/actor/operation/route/resource_id/key）；`record_audit` 注入 `SQLAlchemyError` → 503 且 `quotes`、`quote_lines`、`idempotency_records` 全回滚 0 行；`GET /v1/quotes/{id}` owner 200+ETag、`?revision=1` 200、`?revision=2` 404、`?revision=0` 422；受派 technical/finance 403（不泄露摘要/金额），未受派 technical/finance、同租户非 owner 销售、跨租户 `sales_2`（C07）统一 404；停用成员 403。
- **AC11**：AST 扫描 `src/pilot/domain/*.py` 零导入 `fastapi/pydantic/sqlalchemy/psycopg/starlette`，仅标准库与领域内部；阈值仅存在策略模块；API 集成验证领域算法实际生效。
- **AC12**：无迁移/锁文件/既有测试/界面改动；`alembic check` 无差异；完整套件 207 passed 含既有 P1/T10 回归用例。

## 4. 发现与遗留

- **未发现 T11-BE 与冻结契约偏差**：3 个 `content_hash` 向量、C01/C02/C06 金额、容量边界、权限口径（含 R1 非销售 403）、R2 `10.01%` 422、R3 价表窗口与 30 天有效期、审计回滚均与 `T11.md` 及契约一致。
- 说明：`content_hash` 属于 `responses.py` 已知字段白名单，客户端额外提交 `content_hash` 时返回 `422 invalid_request` 且 `field_errors=["content_hash"]`；`unit_price`/`tax_rate`/`lines` 等未知额外字段回落 `field_errors=["request"]`。两者均拒绝入库，符合契约。
- 未验证/范围外：T12 修订与比较、T13 审批轮次/待办/决定/懒过期、T14 交付包与下载、P3 异步/SSE、P5/P6 真实知识发布与检索、真实身份供应商、OD-02 真实财务政策、D04/D05 页面、外部 `uvicorn`/网络压测。`PL-01`、`K1` 引用与演示有效期仍为合成受控常量/演示配置。
- 回滚：本分支无迁移与实现契约变更（实现为 T11-BE 原有提交），撤回 QA 提交 `80bdc5d` 或整分支 revert 即可；无需数据库回滚。

## 5. 实接 / 替身 / 待接入声明

- **实接**：真实 PostgreSQL 16（`0003_p2_sales_loop`）上的目录/价表/匹配/方案/报价/报价行/需求/商机/幂等/审计/审批任务/轮次表真实读写；真实 FastAPI ASGI 路由与 JWT 实时成员鉴权；真实 6 列幂等、白名单审计、事务回滚（含审计故障 503）；数据库 UTC `now()` 判定价表窗口与报价有效期；纯 Python 领域定价与 `content_hash` 固定向量。
- **替身**：`K1` 固定引用白名单/依赖/容量 20、`PL-01` 目录与价表、演示有效期（合成常量/演示数据，`fixtures/park.json` 镜像，OD-02 仍 OPEN）；测试 JWT 本地临时签发。
- **待接入**：T12、T13、T14、P3 异步与 SSE、P5/P6 真实知识发布/检索、OD-02 真实财务政策、D04/D05 前端页面、真实登录/身份供应商。

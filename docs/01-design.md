# 商机智航｜详细技术方案

## 01　用一笔真实形态的订单界定范围

**业务主线**　销售录入客户原话，系统梳理需求、匹配产品、给出有出处的方案和可复算的报价。技术和财务在各自职责范围内给意见。销售只能领取与已批准版本一致的交付包。

**知识治理线**　产品经理提出关系或规则变更。系统校验结构、推演影响并列出受影响方案。知识管理员审批后发布新版本，历史报价仍能还原当时的依据。

### 需求访谈与建模

按 FDE 的工作方式，先跟一次销售、售前和财务的真实操作，收集脱敏后的询价单、价目表、被驳回的报价和一次知识变更。没有真实客户时，用[园区合成样例](../fixtures/park.json)扮演各角色，每条未确认规则标记为假设。用业务方能核对的例子记录“谁能在什么条件下执行什么操作，产生什么凭证”。

| 访谈对象 | 需要确认的具体问题 | 输出与验收人 |
| --- | --- | --- |
| 销售 | 哪些字段缺失必须追问，预算含税吗，什么叫已交付 | 销售负责人确认字段字典和完成条件 |
| 售前 | 一台控制器接几个读头，平台能否复用，哪些材料可给客户 | 售前确认产品依赖、容量表、引用白名单 |
| 财务 | 折扣边界、舍入位置、价格有效期、是否允许超预算 | 财务用样例签认逐行金额和审批矩阵 |
| 知识管理员 | 谁能改关系，撤销后如何解释历史结论 | 管理员签认变更清单、影响报告和回退样例 |

### 样例 OP-001

> 三个园区共装 240 个读头，各园区 80 个，预算 36 万元含税。全新部署，需要统一平台和安装服务，申请打九二折。

演示假设为每台控制器最多接 20 个读头，按园区分别向上取整，共 12 台。整单使用人民币，统一模拟税率 13%，折扣 8%。实际业务必须由财务确定税目和舍入政策。模型不得从原话推断未提供的容量、价格或税率。

| SKU | 数量与未税单价 | 原价 | 折后未税 | 税额 | 含税 |
| --- | ---: | ---: | ---: | ---: | ---: |
| READER 读头 | 240 × 800 | 192,000 | 176,640 | 22,963.20 | 199,603.20 |
| CTRL 控制器 | 12 × 4,600 | 55,200 | 50,784 | 6,601.92 | 57,385.92 |
| PLATFORM 平台 | 1 × 68,000 | 68,000 | 62,560 | 8,132.80 | 70,692.80 |
| INSTALL 安装 | 1 × 24,800 | 24,800 | 22,816 | 2,966.08 | 25,782.08 |
| **全单** | | **340,000** | **312,800** | **40,664** | **353,464** |

- 数量或分园区分布缺失时，只保存需求草稿并列出待确认问题。不可假定三个园区均分。20、21 个读头的边界分别要 1、2 台控制器。
- 折扣范围为 0 至 10%，技术必须审，超过 5% 再由财务审。不能自审，两个岗位由不同账号承担。无人可审时阻断并提示管理员。
- 报价超过预算时禁止送审。按 5% 折扣计算为 364,990 元，超出 4,990 元，系统提示调整范围或申请新预算，不自行加大折扣。10% 时为 345,780 元，按双人审批。
- 生成交付包时同时冻结方案、报价、客户可见的引用清单和文件清单。内部审批意见、用户记忆和成本数据只对授权人员可见。V1 的交付完成指已生成且授权可取，客户签收另建事件。

## 02　运行架构与技术选型

[打开交互架构图](figures/architecture.html)　图中按业务职责拆分。审批和本体变更也经过公共鉴权与应用服务。箭头描述主要调用或数据方向，后台任务、审计和观测由各模块复用。

**采用模块化单体，启动 API 和 Worker 两个进程。** 二者共用 Python 包、领域对象、迁移和配置。API 处理权限、短事务与查询，Worker 处理图执行、模型调用、索引、发卡、交付和重试。审批等待不长期占用 HTTP 连接、数据库事务或 Worker。先用 PostgreSQL 任务表，积压指标证明有必要时再引入消息中间件。

| 责任 | 首选实现 | 选择依据与替换边界 |
| --- | --- | --- |
| 开发环境 | Python 3.12、uv、Ruff、mypy、pytest | 独立虚拟环境，兼容性验证后提交 uv.lock，避免与学习仓库共用环境 |
| HTTP 与工作台 | FastAPI、Pydantic v2、Jinja2、少量原生 JS、SSE | P2 本地同步执行，P3 增加队列、轮询与事件流，飞书复用相同用例 |
| 事务与迁移 | PostgreSQL 16、SQLAlchemy 2、Alembic、psycopg 3 | 业务表、任务表、文档索引同库分 schema，检查点独立 schema 和连接池 |
| 编排与持久化 | LangGraph 1.x、langgraph-checkpoint-postgres | 验证 interrupt、Command、Send、持久化及升级回放，异步路径配 AsyncPostgresSaver |
| 推理调用 | LiteLLM Proxy、结构化输出、Pydantic 二次校验 | 配置 chat、embedding、rerank 别名，先提供本地 FakeModel；重排接口单独适配 |
| 检索与图谱 | pgvector、中文分词、全文索引、RDFLib、owlrl、pySHACL、GraphDB | 先做本地回归，再用相同查询验证 GraphDB 的 OWL 2 RL 支持范围 |
| 人工介入 | 本地待办、飞书开放平台应用、官方 SDK | 两种渠道提交同一条决定命令，身份和审批轮次由服务端核验 |
| 成果 | Jinja2 渲染 HTML、PDF 渲染器、S3 兼容接口、OpenSandbox | 固定模板可在本地运行。用受限沙箱执行已登记的渲染任务，按授权查看或下载 |
| 治理 | Nacos、标准结构化日志、Langfuse、Docker Compose | 本地配置先行，后接配置中心、追踪、数据集回归与分组部署 |

### 建议的代码目录

```text
opportunity-pilot/
  pyproject.toml   uv.lock   compose.yaml   .env.example
  src/pilot/
    api/               HTTP、JWT 依赖、飞书回调、SSE
    web/               商机列表、需求编辑、报价差异、待审批、知识发布页
    domain/            纯 Python 的定价、审批策略、状态迁移、值对象
    application/       用例、事务边界、权限、端口协议
    workflows/         sales_graph、release_graph、状态、恢复与迁移
    agents/            五种角色、提示词版本、工具白名单、输出模型
    knowledge/         解析切片、检索、图查询模板、发布清单
    memory/            消息、提取、合并、撤销、上下文预算
    adapters/          数据库、模型、飞书、对象存储、沙箱、观测
    worker/            任务租约、发件箱、对账、重试与死信
  migrations/  ontology/  templates/  fixtures/  evals/  deploy/
  tests/{unit,contract,integration,e2e,evals}/
  docs/                方案、接口、决策记录、运行手册、演示脚本
```

领域层只依赖标准库和值对象。应用层依赖 `PricingPolicy`、`ModelPort`、`KnowledgePort`、`ReviewChannel`、`ArtifactStore` 等协议。FastAPI 路由与图节点调用同一用例，禁止分别实现权限和金额算法。所有外部适配器必须能替换为离线实现，并跑同一套契约用例。

### 页面与交互

| 页面 | 用户操作 | 关键反馈 |
| --- | --- | --- |
| 商机列表与详情 | 新建线索，按负责人、状态和日期过滤 | 显示当前版本、下一步和最近失败原因 |
| 需求与方案 | 原话与提取字段对照，逐条补充，点击引用 | 缺项、高亮证据、知识版本、无法确定的依赖 |
| 报价与差异 | 调整数量或折扣，对比前后单价、税额、总价 | 超预算差额、审批人、新版重审原因 |
| 待办与交付 | 按角色填表、退回、下载，查看时间线 | 过期表单只读、等待对象、失败后安全重试 |
| 知识发布 | 查看关系增删、受影响商机、校验和回归结果 | 当前生效版本、变更审批人、一键回退条件 |

## 03　业务数据与版本

### 数据归属

| 存储 | 保存的内容 | 冲突时怎么处理 |
| --- | --- | --- |
| PostgreSQL 业务表 | 客户授权、确认需求、已核价清单、审批决定、发布指针 | 当前交易事实的唯一依据。模型和记忆只能提出变更建议 |
| 图谱 | 可共享的产品语义、依赖、能力和场景 | 只认已发布快照，无法判定时返回未知。客户隐私和成交价不入共享图 |
| 文档索引 | 授权文本、表格、出处和嵌入向量 | 从版本化原件重建。与图谱或已确认要求冲突时生成待核实项 |
| 记忆 | 带来源的用户偏好与商机摘要 | 可过期、可撤销，不能决定折扣、权限或审批 |
| LangGraph 检查点 | 运行中的进度、引用 ID、等待点 | 重启和恢复使用，不能代替审批账或审计日志 |
| 文件存储 | 原件、渲染包、清单与摘要 | PostgreSQL 决定访问权限与正式版本，存储路径不直接对外暴露 |

### 核心表及约束

所有业务表至少带 `id / tenant_id / created_at`，时间使用 UTC。租户相关外键一并约束 tenant_id。可变聚合带 `row_version`，更新校验旧版本。敏感查询走统一的作用域过滤，可加 PostgreSQL RLS 作第二层防线。金额用 `numeric(18,2)`，比率用 `numeric(9,6)`，API 用十进制字符串。

| 表或聚合 | 关键字段 | 约束和索引 |
| --- | --- | --- |
| users / memberships / channel_identities | user_id、role、tenant_key、app_id、open_id | 外部身份按平台、应用与企业绑定，停用即时失效 |
| accounts / opportunities | owner_id、account_id、budget、currency、status、current_revision | 索引 (tenant_id, owner_id, status, updated_at)，预算含税口径必填 |
| requirements / proposals | opportunity_id、rev、fields、missing、source_refs、confirmed_by | 版本只追加；提取和人工确认分字段保存 |
| products / price_books / price_items | sku、version、unit_price、effective_from/to、tax_rate | 价表版本与 SKU 唯一。相同生效区间冲突时停止定价 |
| quotes / quote_lines | rev、requirement_rev、proposal_rev、price_version、release_id、amounts、content_hash、valid_until | 商机与版本唯一，提交后快照不可改；仅迁移审批状态 |
| workflow_runs / run_events | graph_version、thread_id、checkpoint_ref、interrupt_id、status、seq | thread_id 唯一，(run_id,seq) 唯一，按序恢复 SSE |
| review_rounds / review_tasks / decisions | subject_type、subject_id、subject_rev、round_no、assignee、digest、deadline、verdict | 轮次保存 outcome、resolved_at，每对象版本每轮唯一，每轮每岗位一项任务，每任务一条最终决定 |
| inbox / outbox / jobs | event_key、kind、payload_ref、attempt、lease_until、available_at | 对作用域内事件键去重，待处理时间建部分索引，超限转死信 |
| documents / doc_versions / chunks | acl、checksum、section、page、parent_id、embedding、tsvector | 原件版本和切片路径唯一，GIN 全文索引，向量按模型与维度隔离 |
| knowledge_releases / change_requests | ontology_ref、index_ref、schema_rev、base_release、validation_ref、status | 发布时校验基线未变；每个知识空间一个当前指针 |
| message_store / memory_items / memory_sources | owner、namespace、source_id、confidence、expires_at、revoked_at | 按租户和用户过滤，保留衍生关系，支持级联失效 |
| artifacts / audit_events | quote_rev、kind、object_key、digest、actor、trace_id | (tenant_id,quote_id,rev,kind,format) 唯一，方案和报价可分别出 PDF；审计追加写，敏感字段脱敏 |

实施时先建用户、商机、报价和审计，其他表按阶段迁移。LangGraph 自带检查点表由匹配版本的 saver 在部署迁移步骤初始化，业务代码不直接改这些表。迁移前保留上个版本样本，验证旧任务可读，无法兼容时保留旧 Worker 处理到结束。

### 定价和审批快照

```python
from decimal import Decimal as D, ROUND_HALF_UP

def money(x: D) -> D:
    return x.quantize(D("0.01"), rounding=ROUND_HALF_UP)

def price_line(qty: int, unit: D, discount: D, tax_rate: D):
    if type(qty) is not int or qty <= 0 or unit < 0:
        raise ValueError("数量或单价非法")
    if not (D("0") <= discount <= D("0.10") and D("0") <= tax_rate <= D("1")):
        raise ValueError("折扣或税率越界")
    net = money(unit * qty * (D("1") - discount))
    tax = money(net * tax_rate)
    return net, tax, net + tax
```

输入层只接受有限十进制数，数量需满足产品单位和库存约束。逐行舍入后求和，价格、税率和有效期只从冻结价表取。审批快照覆盖需求与方案版本、分行金额、折扣、税费、币种、预算、知识发布号、审批策略版本、交付模板版本。以规范化序列化后的摘要绑定每项决定。审批后修改任一项都要新建版本，旧文件保留审计只读权限，禁止当作当前版本发送。


## 04　五个 Agent 与十个业务入口

这里把“入口”定义为用户可单独发起的业务动作。同一动作可经工作台、HTTP 或飞书发起，渠道和基础查询接口不重复计数。先实现十个用例的路由和显式权限，再按需调用角色。一次流程可只调用一个 Agent。

| 编号及动作 | 调用方 | 执行者与输出 | 硬性边界 |
| --- | --- | --- | --- |
| E01 录入线索 | 销售 | A1 商机助手 → LeadDraft | 仅建议合并重复客户，不自动覆盖 |
| E02 提取需求 | 销售 | A2 需求分析 → RequirementDraft | 每项附原文位置，缺失用 null |
| E03 澄清并确认 | 销售、售前 | A2 生成 QuestionList，人工确认新需求版本 | 关键字段缺失时禁止进入报价 |
| E04 匹配产品 | 售前 | A3 方案设计 → ProductMatch | SKU 必须存在，依赖、冲突和容量再由程序核对 |
| E05 起草方案 | 售前 | A3 → ProposalDraft | 引用必须来自当次授权证据集合 |
| E06 编制报价 | 销售 | A4 报价助手 → LineSuggestion，定价服务返回 QuoteSnapshot | 只建议 SKU 和数量，价格、折扣审批规则归服务端 |
| E07 修订与比较 | 销售、财务 | 版本服务计算差异，A4 → DiffExplanation | 引用旧版与新版，金额变更须重审 |
| E08 送审与反馈 | 提交人、受派审批人 | 审批用例 → ReviewRound / Decision | 决定必须由有权限的人提交，禁止模型代签 |
| E09 生成交付包 | 销售 | 渲染与存储服务 → ArtifactManifest | 当前版本全审通过且有效，下载再次鉴权 |
| E10 申请本体变更 | 产品经理、知识管理员 | A5 知识治理 → ChangeProposal，复用审批引擎 | 模型只提交差异建议，人工批准后发布服务切换版本 |

### 工具、输入和输出

A1 只读受权客户摘要。A2 只读该商机原话和字段字典。A3 可查产品依赖和文档段落。A4 可调只读试算和版本比较。A5 可预览三元组差异、影响范围及校验报告。每个工具都接收应用注入的身份上下文，模型提供的参数只包含业务选择，禁止直接接受 SQL、SPARQL、文件路径或权限声明。

```json
{
  "schema_version": "1",
  "role": "A2",
  "result": {
    "site_readers": [80, 80, 80],
    "budget_gross": "360000.00",
    "discount_requested": "0.08",
    "existing_platform": false
  },
  "missing": [],
  "evidence": [
    {"id": "m-001", "field": "site_readers", "span": "各园区 80 个"},
    {"id": "m-001", "field": "budget_gross", "span": "预算 36 万元含税"},
    {"id": "m-001", "field": "discount_requested", "span": "申请打九二折"},
    {"id": "m-001", "field": "existing_platform", "span": "全新部署"}
  ],
  "needs_human": true
}
```

样例中的 technical 兼任售前，pm_1 申请变更，curator_1 审批。导入时把明确均分的 `readers_per_site` 按园区数展开成 `site_readers` 数组。未明确分布时该数组为 null。若同时给了总数则校验合计一致。79、80、81 三个园区分别需要 4、4、5 台，共 13 台。`budget_incl_tax` 与确认的 `discount_rate` 分别对应草稿中预算与折扣申请字段。

输出模型拒绝额外字段。校验来源、数值边界和当前实体归属后才写成草稿。无证据字段为空，矛盾内容保留双方来源交人处理。模型结构错误仅带校验错误修复一次，仍失败则转手工。单节点最多 2 次模型请求、每次最多 3 个只读工具调用，单次超时起点 30 秒。整次运行另设 token 和金额预算，网关与业务层仅一处负责重试。超预算保留进度并提示人工接管。

## 05　工作流、暂停和故障恢复

### 状态如何推进

| 对象 | 正常路径 | 分支与限制 |
| --- | --- | --- |
| 商机 | NEW → DISCOVERY → READY → QUOTED → WON | 可标记 LOST。文件生成不等于成交，WON 需销售另行确认 |
| 报价 | DRAFT → IN_REVIEW → APPROVED → DELIVERED | REJECTED、EXPIRED、SUPERSEDED、CANCELLED 都禁止新交付。返工新建草稿版本 |
| 运行 | QUEUED → RUNNING → WAITING → RUNNING → SUCCEEDED | 失败区分 RETRYABLE、FAILED。撤销后 CANCELLED，旧恢复事件无效 |
| 知识发布 | DRAFT → VALIDATED → IN_REVIEW → BUILDING → ACTIVE | REJECTED 或 FAILED 不动当前指针。回退时重新指向通过校验的历史版本 |

需求缺项保存为待补充状态，E03 补齐后再继续。商机、报价、执行实例保持独立，前端分别显示。每个送审轮次示例截止时间为 48 小时。驳回要求理由并关闭其他未决任务，超时退回提交人。相同内容超时重提可创建新轮次，内容改变必须新版本。

### 七项工作流契约

| 契约 | 必要字段或条件 | 在哪检查，失败怎么办 |
| --- | --- | --- |
| C1 身份与范围 | tenant_id、actor_id、owner_id、scopes | API 从可信身份取值，Worker 执行时重查，越权拒绝并审计 |
| C2 输入与输出 | action、schema_version、typed_payload | 入口和节点边界均验证，用户输入非法返回 422，模型无效降级 |
| C3 状态与并发 | run_id、thread_id、graph_version、expected_rev | 迁移表与条件更新拦截非法跳步、并发覆盖和旧部署误恢复 |
| C4 证据与版本 | release_id、source_refs、price_version、content_hash | 生成和交付前复核，版本不可读或授权撤销时停止并要求重新确认 |
| C5 外部操作 | event_key、idempotency_key、attempt、lease_until | 发件箱唯一约束、重试上限、出错对账，外部状态未知先查后补 |
| C6 人工决议 | round_id、task_id、assignee、deadline、interrupt_id | 轮次锁、验人验版本、去重，未集齐等待，首拒或超时终止 |
| C7 审计与评测 | trace_id、node、actor、model、prompt_rev、usage、elapsed_ms | 审批缺审计记录则事务回滚，观测服务故障时本地缓冲、可回补 |

### 一次审批从提交到恢复

1. API 校验当前报价和角色策略，事务内创建轮次、任务及运行启动事件，返回 202。每个运行实例生成唯一 `thread_id`，保存在业务表中。一个用户可同时处理多份报价。
2. Worker 领取有时限的任务租约，按运行串行推进。图状态只保留引用、版本、缺项和结果摘要。`Send` 按审批岗位并行准备表单，按 `task_id` 合并结果，重跑不追加重复任务。
3. 汇合后进入单一等待节点。`interrupt` 只接收可序列化的任务 ID 和轮次。检查点保存成功，Worker 再记录实际中断 ID，将待办置为可处理，在发件箱中写发卡事件。已暂停的任务不占用执行槽。
4. 本地决议或飞书回调经身份验证，先按事件键查重，再锁住轮次，检查受派人、轮次、快照摘要、有效时间和当前状态。写入决议与审计。所有必审人通过、第一人驳回或超时，才写一条唯一的恢复事件。
5. 消费者重新读取运行与检查点，核对 `interrupt_id` 后在同一线程恢复。恢复参数只带已终结的轮次引用，轮次记录保存汇总结果和时间，包括无人决定的超时，后续节点重新读取业务库。提交决议的 HTTP 请求无需等待模型或渲染器。
6. 审批结果落库后刷新卡片。E09 再次核实版本、权限和有效期，生成文件并归档。`delivery_count` 按正式交付包计数，一个包可包含多个文件。未通过时给出修改清单，保留旧轮次供审计。

```python
# 示意代码。等待与恢复发生在不同请求，检查点由持久化 saver 提供。
def wait_for_review(state):
    resolution = interrupt({"round_id": state["round_id"], "task_ids": state["task_ids"]})
    return {"resolved_round_id": resolution["round_id"]}

# 消费者已持有该运行的执行权，并核实 live_interrupt_id 与当前检查点一致。
config = {"configurable": {"thread_id": run.thread_id}}
await graph.ainvoke(
    Command(resume={live_interrupt_id: {"round_id": event.round_id}}),
    config=config,
)
```

**恢复时节点会从开头重新执行。** 等待节点前半段禁止发卡、上传或扣减库存。业务表与检查点即使在同一 PostgreSQL 实例也不会自动共享事务。任务带单调递增的 `claim_epoch`，续租失败即停止，提交时校验仍为当前持有者。对同一 thread_id 的每次图调用，通过专属 PostgreSQL 会话持有 advisory lock，锁内重读检查点，调用后释放，等待人工期间不持锁。对账任务每分钟扫描超时租约、孤立中断和已终结未恢复的轮次。若检查点已前进，只补业务状态。若检查点仍等待同一轮次，按原事件键补投。遇到不匹配的中断转人工排查。

### 飞书渠道

使用企业自建测试应用。P0 验证应用可见范围、卡片发送、回调渠道和可用账号。P7 用官方 SDK 验证请求、解密并处理平台校验，校验时间窗口、应用与企业标识。外部身份按企业、应用和 open_id 绑定内部账号。卡片仅带不透明任务引用、版本和一次交互标识，最终身份来自平台验证结果。

在平台时限内完成验签与耐久入库并按协议回应。业务处理异步执行。状态变化按序号节流更新卡片，旧序号不给新状态回写。模型生成文本仅流式呈现已审查的草稿区，决议、金额和正式下载只在确认后刷新。发卡成功而本地超时时先查渠道回执，无法确定则标记待核对并保留工作台待办。业务决定只生效一次，外部通知可能重复。


## 06　知识、检索和记忆

### 文档如何变成可引用的证据

1. **导入**　首批支持 Markdown 和有文字层的 PDF。原件存私有空间，计算校验和，提取标题、章节、页号、段落和可见范围。扫描页和未识别图片标为待人工补录，不在回答中冒充已识别。表格保留表头、单位、续页和行号。
2. **切片**　以标题树为父节点，按段落组织约 300 至 500 token 的子块。按实际分词器计数，必要时保留约 50 token 重叠。长表按行组切，重复表头。保存原件、父块和子块的双向定位。
3. **索引**　按发布号、租户、文档权限和生效时间限制候选。中文先分词，再用 PostgreSQL simple + tsvector 做关键词检索，SKU 另做精确匹配。pgvector 初期精确检索，量大后用 HNSW 并对高选择性过滤建立召回基线。向量维度改变要建新列或新索引表。
4. **检索**　关键词、向量各召回 20 条，按切片 ID 去重，融合得分为各路 `1 / (60 + 排名)` 之和，排名从 1 开始。对前 12 条重排，取前 5 条，再按预算展开父段落。父块、缓存和重排输入都执行同一权限过滤。缺重排服务时记录降级，返回融合排序。
5. **回答**　模型只能引用输入中的证据 ID。服务端把 ID 映射到资料名、版本、页码和段落并再查权限。命中旧版、权限不明或证据冲突时转澄清。D1@2 第 4 页第 2 段写明容量为 20，D1@1 中的 16 不得进入 K1 的上下文。

### 企业本体与关系推理

先写能力问题，再写 OWL。首批关心“读头直接依赖什么”“能否间接推出平台依赖”“旧关系撤销后还成立吗”。用 RDF 表达实体和关系，选 OWL 2 RL 的可验证子集，SPARQL 只执行经审核的查询模板。SHACL 校验输入形状，计价与容量计算留在应用层。

```turtle
@prefix p: <https://example.org/pilot/> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
p:Product a owl:Class .
p:dependsOn a owl:ObjectProperty, owl:TransitiveProperty .
p:READER a p:Product ; p:dependsOn p:CTRL .
p:CTRL a p:Product ; p:dependsOn p:PLATFORM .
p:PLATFORM a p:Product .
```

```sparql
PREFIX p: <https://example.org/pilot/>
ASK { p:READER p:dependsOn p:PLATFORM }
```

K1 启用推理后应返回 true。系统另保留显式边，沿原始边给出 READER → CTRL → PLATFORM 的解释路径。K2 撤销第二条边后，从干净快照重建推论，ASK 未命中表示**未知**，若没有其他已确认依据，须询问业务方是否还需平台。C09 只测图谱。OP-001 客户已明确需要统一平台，撤边不应删除这项需求，也无需向该客户重复提问。禁止把未命中直接当作“不需要”。可再增加 provides、requires、incompatibleWith，显式冲突优先交人工复核。依赖环、未知 SKU、重复标识与非正容量应在发布前拦截。

### 发布、版本同步和回退

- 把已批准的 TTL、SHACL、文档清单、分块参数、嵌入模型及维度、检索 Schema、查询模板版本写入不可变发布清单。PG 维护当前 `release_id`。历史原件、清单和证据摘要按保留期归档。
- E10 基于 K1 提交差异，做结构校验、试推理和受影响商机预览。申请人与审核人分离，审批绑定差异摘要。批准后在隔离位置构建候选索引、图和推理结果，验证通过再按旧指针条件更新。若 K1 已变，要求重做影响分析和审批。
- GraphDB 用独立暂存仓库和当前仓库验证版本隔离，勿假定命名图自动隔离所有推理。仓库数量有限时保留当前与候选，历史版由清单和版本化数据按需重建。离线 RDFLib 与 GraphDB 对约定问题运行同一测试，差异逐项登记。
- 新任务使用当前版本，进行中任务默认固定旧版。发布失败保持原指针，回退需校验目标快照仍完整。权限撤销、价格到期或关键规则纠错时，阻断旧版交付并发起重审。缓存键包含发布号和权限版本。

### 长期记忆与上下文预算

原话进入 `message_store`。后台按消息 ID 和提取器版本去重，提取有来源的候选，分为用户偏好、商机摘要和经审批的团队知识建议。只把前两类写进个人或商机命名空间，团队知识走 E10 或文档发布。低置信度候选先询问，用户本轮明确指令覆盖历史偏好，确认的业务字段只允许通过修订流程修改。

示例预算为 8,000 个输入 token，其中规则与工具 1,500，商机快照 1,500，证据 3,000，近期消息 1,200，长期记忆 800。最多取 5 条记忆，先裁剪低相关记忆和冗余段落，不截断权限规则或表格单位。删除原话时一并撤销派生项和向量、清理缓存并重算关联摘要，异步任务写入前再查撤销标记，防止删除后复活。审计中只保留法规和业务要求的最小记录。

## 07　接口与调用约定

下表描述 P3 以后的接口目标。P2 通过同步适配器在请求内调用本地用例，成功时直接返回 200 或 201 及结果。P3 将慢操作切换为队列，统一返回 202 并轮询或订阅进度。

API 前缀统一为 `/v1`。除平台回调外，写操作需携带授权令牌和 `Idempotency-Key`。更新使用 `If-Match` 传资源版本。幂等缓存按租户、操作者、路由、资源和键隔离，重放前仍需验权。同键不同请求体返回 409。异步操作返回 202、run_id 和查询地址。

| 方法与路径 | 对应入口与输入 | 返回或后续事件 |
| --- | --- | --- |
| POST /opportunities | E01，客户引用、客户原话、预算 | 201，opportunity_id、revision |
| POST /opportunities/{id}/extractions | E02，message_refs | 202，需求草稿与缺项事件 |
| PUT /opportunities/{id}/requirements | E03，字段、来源、confirm | 200，已确认版本或待澄清项 |
| POST /opportunities/{id}/matches | E04，requirement_rev | 202，产品、依赖路径与未知项 |
| POST /opportunities/{id}/proposals | E05，match_id、requirement_rev | 202，方案与可定位引用 |
| POST /opportunities/{id}/quotes | E06，proposal_rev、选型、折扣申请 | 201，含税总额、逐行快照与阻断原因 |
| POST /quotes/{id}/revisions | E07，base_rev、变更集、原因 | 201，新报价及差异，旧审批作废 |
| POST /quotes/{id}/reviews | E08，revision、content_hash | 202，round_id、run_id |
| POST /review-tasks/{id}/decisions | E08、E10，轮次、内容摘要、决定和理由 | 200，当前轮次状态，完成时异步恢复 |
| POST /quotes/{id}/artifacts | E09，revision、format | 202，任务与文件引用 |
| GET /artifacts/{id}/download | E09，当前授权用户 | 受控文件流，过期或撤权不可下载 |
| POST /knowledge/changes | E10，base_release、差异、理由 | 202，校验与影响报告 |
| POST /knowledge/changes/{id}/reviews | E10，差异摘要 | 202，复用审批，批准后构建并切换 |
| POST /knowledge/releases/{id}/rollback | 管理员，目标版本、原因、批准的变更号 | 202，恢复前校验及指针切换 |
| GET /runs/{id} 和 /runs/{id}/events | 工作台，状态轮询或 SSE 的 Last-Event-ID | 当前阶段、待处理项、按 seq 补发的脱敏事件 |
| POST /integrations/feishu/callback | 飞书，按官方协议处理验证与回调 | 平台协议响应，内部关联待办 |

### 一次可对接的请求与响应

```http
POST /v1/opportunities/OP-001/quotes
Content-Type: application/json
Authorization: Bearer <test-user-token>
Idempotency-Key: OP-001-quote-r1
If-Match: "3"

{"proposal_rev":1,"match_id":"M-01","discount_requested":"0.08"}
```

```json
{
  "quote_id": "Q-001", "revision": 1, "status": "DRAFT",
  "currency": "CNY", "net": "312800.00", "tax": "40664.00", "gross": "353464.00",
  "price_version": "PL-01", "release_id": "K1",
  "required_roles": ["technical", "finance"], "blockers": [],
  "content_hash": "<服务端生成的快照摘要>", "lines_url": "/v1/quotes/Q-001"
}
```

为详情页补 `GET /quotes/{id}`、`GET /opportunities/{id}`、`GET /review-tasks` 和按范围分页的列表。身份无效 401，已知资源但操作越权 403，跨租户或不可见对象 404，状态冲突 409，If-Match 不符 412，字段缺失或业务校验失败 422，依赖暂时不可用 503。错误体统一含 `code / message / trace_id / retryable / field_errors`，不要回传堆栈或原始模型请求。

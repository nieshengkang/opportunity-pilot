# Atlas 交互原型 · 2027-01-02 验证记录

[离线入口](../../../../design-system/atlas-prototype/商机智航-交互原型.html) · [流程操作说明](../../../../design-system/atlas-prototype/README.md) · [原型走查](journey.json) · [场景与控件检查](coverage.json) · [既有文件 SHA-256](baseline.txt)

## 实际检查

在项目根目录使用本机 Python、Playwright 和 Chrome，浏览器上下文为离线模式。下列记录仅对应本地原型，合成身份、金额、模拟审批与取件不能作为真实产品验收。

| 命令 | 结果 |
|---|---|
| `python -I -B -X utf8 design-system/atlas-prototype/build.py` | 完成单文件资源内嵌 |
| `python -I -B -X utf8 planning/progress/2027-01-02/atlas-prototype/check.py` | 通过。97 次记录的点击，另有输入、断言、刷新、下载与三份附件大小和 SHA-256 比对。原有 472 个文件哈希未变 |
| `python -I -B -X utf8 planning/progress/2027-01-02/atlas-prototype/coverage.py` | 129 个不同场景。触发 396 个按钮、标签与链接，未出现未处理提示或脚本异常，指定容器未检出溢出。另以 1366×768、1920×1080、1280×800 测试搜索及重试 |
| `python -I -B -X utf8 scripts/check_project.py` | 通过，12 阶段、90 人日、台账 60 项、原设计路线 93 项 |
| `uv run --frozen pytest -q` | 183 passed, 90 skipped in 2.49s。未启用真实 PostgreSQL 测试 |

## 覆盖与回退

- [工作台](home.png) → 新建项目 → 239 个读头合计错误 → 79、80、81 分布通过 → 13 台控制器 → 10.01% 被拦截 → 创建 10% 修订 → [双岗待办](review.png) → [全审通过](approved.png) → [申请结果未知](uncertain.png) → [文件取件](package.png)。
- [独立场景](exercises.png)包含[预算超支](trial.png)、空理由驳回、修订清除前轮决定、过期、生成失败重试、申请状态查询、5% 折扣仅技术审核、[K2 发布](release.png)并回退、断线后续读。另在主流程触发送审无人、决定断线、申请未知、文件撤权并返回原进度。
- 396 次为各预设的控件冒烟检查，具体业务结果以主路径断言为准。未覆盖所有多异常组合、真实授权服务、外部模型、数据库锁后时钟、并发、生产文件或移动端兼容。岗位切换、合成摘要和时效限制仅用于讲解。
- 仅新增 design-system/atlas-prototype 与本证据目录。未改产品代码、全局技能、三版设计、Schema、API、事件、配置开关及工程台账。回退时停止使用新入口，直接打开既有图册。

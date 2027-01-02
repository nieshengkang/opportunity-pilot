# 商机智航 · 销售到交付的岗位进度

桌面设计和离线交互复核。实际产品接口和数据库不属于此原型。演示使用合成数据，不记录真实客户资料。

从 [项目进度](../../../../design-system/pilot-desk/01-screens/D26.html) 体验在途双审，从 [新建商机](../../../../design-system/pilot-desk/01-screens/D17.html) 开始新交易。

## 交接范围

- [当前全景截图](compare.png) 保留原版 15 屏、15 组新旧对照，新版 26 个主屏和 52 个状态。UI 设计中心首行直达 D26 和 D17，原版筛选不显示新版快捷入口。
- D17 新建的商机可以独立完成需求确认、配置核验、报价试算、修订、单人或双人审批、交付、预览和下载。可从列表继续原商机，切换对象不复用别单的申请或文件。
- [项目进度](live-progress.png) 参考 Meeting Copilot 文件地图的画布与点选操作，按当前商机重绘 11 个节点、12 条连线。销售看本人进度，技术和财务仅看受派轮次、本人任务和相应裁剪快照，其余岗位看通用说明。演示者可明确切换身份，不能以销售身份提交审批决定。
- [双审待处理](new-review.png)　[交付下载后](new-delivered.png)　[窄屏财务](progress-mobile.png)　[自定义报价](custom-quote.png)　[自定义交付](custom-delivery.png)　[超预算 0.01 元](custom-budget.png)
- 未修改原版 admin-web、产品服务、数据库、API、事件、开关或任务状态。设计台账登记和全景模板属于设计入口。合成规则参照 P2 R1–R7、API §4.3 和 §8，[岗位核对表](../../../../design-system/pilot-desk/05-states/flows.md)记录可见性边界。

## 本机检查

在仓库根目录运行如下命令。原型使用 Chrome 159.0.8154.113，与生产产品验收分开记录。

| 命令 | 实际结果 |
|---|---|
| `python -I -B -X utf8 design-system/pilot-desk/06-prototype/build.py` | 生成 78 个入口及可独立复制的 pilot.html，重截后再次构建 |
| `python -I -B -X utf8 design-system/pilot-desk/06-prototype/check.py` | [QA](qa.json) 全部通过。1440 × 1000 截图，1280 与 390 宽复核，无浏览器脚本异常 |
| `python -I -B -X utf8 design-system/pilot-desk/06-prototype/check_deals.py` | [四笔商机](deals.json) 通过。逐行复算核对，优惠 5.0001% 双审，5% 和 4.9999% 单审，超支拒绝送审。含平台、安装的四种组合及 ZIP 隔离 |
| `python -I -B -X utf8 design-system/pilot-desk/06-prototype/check_progress.py` | [单文件岗位流转](progress.json) 通过。测连线条件、拖动、缩放、键盘、退回修订、换单、财务先审、版本清空、撤权与重试。桌面检查含 1024 宽 |
| `python -I -B -X utf8 design-system/pilot-desk/06-prototype/check_canvas.py` | [全景](canvas.json) 本机服务和本地 HTML 均通过。检查 15 组对照、93 个入口、两条直达演练和受限预览。批量导航曾在页面挂载前读取，改为等待主标题后全量复测通过 |
| `python -I -B -X utf8 design-system/pilot-desk/07-motion/record.py` | [操作实录](../../../../design-system/pilot-desk/07-motion/walkthrough.mp4) 60.20 秒、1,505 帧，H.264 无音轨。演示 OP-003 的 V2 送审到下载，技术先审 |
| `uv run --frozen pytest -q` | [183 通过，90 跳过](pytest.txt)，未设置 PILOT_TEST_POSTGRES |
| `python -I -B -X utf8 scripts/check_project.py --canvas` | [通过](project.txt)，93 条设计路线，研发全景本地任务编号和状态一致 |
| `.venv/Scripts/ruff.exe check --no-cache design-system/pilot-desk/06-prototype/check_progress.py design-system/pilot-desk/06-prototype/check_canvas.py design-system/pilot-desk/06-prototype/check_deals.py design-system/pilot-desk/06-prototype/check.py design-system/pilot-desk/07-motion/record.py` | 五份脚本通过 |

Hallmark 渲染检查在设计目录执行 `node "$h/scripts/sloplint.mjs" 06-prototype/index.html 01-screens/D26.html 01-screens/D17.html --scope app --genre modern-minimal --render`，其中 $h 是本机 Hallmark 目录。[主屏](hallmark.txt) 无失败和警告。人工保留一条尺寸提示，流程节点含标题和状态，整块均为点击区域，超过普通按钮建议高度。[图册及组件](supplement.txt) 同参数复核无提示。

## 使用边界与回退

离线合成演示只在当前文档内更新，刷新会丢失数据，多个真实账号之间没有同步。有效期通过演示动作触发，实际数据库时间、鉴权、并发、交付清单哈希、读屏软件和真实触屏设备均未验收。全景服务按原策略限制文件下载。用本机文件打开原型后可从头演练并生成 ZIP，清单标为 DEMO。无实际客户资料、外发或签约。

回退时保留原版 15 个入口，将新版设计目录、UI 路线台账、全景模板的进度入口及设计说明恢复到上轮对照版。历史记录见[上轮复核](../pilot-desk-sync/VERIFICATION.md)。服务监听本机目录，恢复后核对 15 组对照和旧入口。无需数据库迁移。

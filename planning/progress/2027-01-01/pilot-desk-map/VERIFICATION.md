# 商机智航 · 岗位进度图交互复核

在 [D26 项目进度](../../../../design-system/pilot-desk/01-screens/D26.html) 查看技术已同意、财务待审核的商机。在 [D17 新建商机](../../../../design-system/pilot-desk/01-screens/D17.html) 可以从销售建档开始操作。此轮只更新设计交付物和对应记录，数据均为合成样例。

## 交接范围

- 沿用销售、人工审批、交付三段布局。11 张卡、12 条线，技术和财务并行，驳回沿虚线回报价。参考用户提供的文件地图，采用点阵背景和紧凑彩色标题栏。每张卡常驻步骤、状态与一项摘要。
- 悬停或 Tab 聚焦出现本岗位可见的明细，移开或 Esc 关闭。点击卡片固定查看，窄屏和大图中打开详情弹窗。选择线可看流转条件。待办位置用状态文字、外圈和流动连线提示。可暂停或使用系统减弱动态设置。
- 销售查看本人商机的进展，受派人只看本轮任务和裁剪后的内容。模型不能替代人工审批。详见[岗位核对表](../../../../design-system/pilot-desk/05-states/flows.md)。
- 本轮没有改动原版 admin-web、产品服务、数据库、API、事件、配置开关或研发任务状态。全景继续提供原版 15 屏、新版 26 屏和 52 个状态。

[大图](expanded.png)　[悬停预览](hover-finance.png)　[窄屏](progress-mobile.png)　[动效](../../../../design-system/pilot-desk/07-motion/progress.gif)　[双审](new-review.png)　[完成下载](new-delivered.png)

## 本机验证

[全景双版对照](compare.png)　[从全景悬停查看财务明细](live-hover.png)　[新建商机后技术先审](live-progress.png)　[自定义报价](custom-quote.png)　[超预算 0.01 元](custom-budget.png)　[交付取件](custom-delivery.png)

下面的命令以仓库根目录为起点，Chrome 159.0.8154.113 使用模拟数据。脚本和截图对应本轮原型。

| 检查命令 | 结果 |
|---|---|
| `python -I -B -X utf8 design-system/pilot-desk/06-prototype/build.py` | 重建 78 个 HTML 入口、图册和离线单文件 |
| `python -I -B -X utf8 design-system/pilot-desk/06-prototype/check.py` | [全部通过](qa.json)。重新生成 1440 × 1000 截图，在 1280px 和 390px 下复查 78 个界面，验证原型操作与离线资源 |
| `python -I -B -X utf8 design-system/pilot-desk/06-prototype/check_progress.py` | [五组通过](progress.json)。验证岗位提示、虚线位移、暂停恢复、减弱动态、悬停、Esc、键盘、固定详情、大图、窄屏点按、审批隔离、修订重审、过期、换单及撤权 |
| `python -I -B -X utf8 design-system/pilot-desk/06-prototype/check_deals.py` | [四笔合成商机通过](deals.json)。5.0001% 双审，5% 和 4.9999% 单审，超预算阻止送审，核对逐行金额和交付文件 |
| `python -I -B -X utf8 design-system/pilot-desk/06-prototype/check_canvas.py` | [全景通过](canvas.json)。15 组双版对照、93 个入口及缩略图，快捷入口新建、悬停、审批、受限预览和本地全景快照均通过 |
| `python -I -B -X utf8 design-system/pilot-desk/07-motion/preview.py` | [悬停预览](../../../../design-system/pilot-desk/07-motion/progress.gif) 1010 × 690，浏览器实景采样 72 帧，循环 4.8 秒 |
| `python -I -B -X utf8 design-system/pilot-desk/07-motion/record.py` | [操作实录](../../../../design-system/pilot-desk/07-motion/walkthrough.mp4) 1440 × 1000，H.264 无音轨，1,534 帧，61.36 秒 |
| `uv run --frozen pytest -q` | [183 通过，90 跳过](pytest.txt)。未启用 PILOT_TEST_POSTGRES |
| `python -I -B -X utf8 scripts/check_project.py` 和 `python -I -B -X utf8 scripts/check_project.py --canvas` | [均通过](project.txt)，93 条设计路线，研发全景本地任务编号和状态一致 |
| `node --check design-system/pilot-desk/06-prototype/progress.js` 和 `node --check design-system/pilot-desk/06-prototype/actions.js` | 均通过 |
| `.venv/Scripts/ruff.exe check --no-cache design-system/pilot-desk/06-prototype/check_progress.py design-system/pilot-desk/06-prototype/check_canvas.py design-system/pilot-desk/06-prototype/check_deals.py design-system/pilot-desk/06-prototype/check.py design-system/pilot-desk/07-motion/record.py design-system/pilot-desk/07-motion/preview.py` | 六份脚本通过 |

另将进度入口的独立 HTML 复制到项目外，在 1500 × 940 的离线浏览器中遍历全部 11 张卡片。逐张核对浮层标题及屏幕边界，随后以受派财务同意、切回销售申请交付并下载。DEMO-OP-001-V1.zip 共四份文件，压缩包校验通过。

Hallmark 在设计目录运行 `node "$h/scripts/sloplint.mjs" 06-prototype/index.html 01-screens/D26.html 01-screens/D17.html --scope app --genre modern-minimal --render`，其中 $h 为本机 Hallmark 目录。[主屏](hallmark.txt) 零失败、零警告。人工确认并保留一项尺寸提示，77px 的流程卡含标题和摘要，可整块点击。[图册和组件](supplement.txt) 使用同参数检查 index.html 与 03-system/index.html，无提示。

复测时将连线检查从固定延时改为等待实际位移。全景在自动刷新过程中曾未能定位新版报价操作，检查改成每次按 D04 和明确的设计编号打开，再全量复测通过。

## 边界和回退

在同一浏览器文档内切换演示身份，刷新会清空操作。全景可预览文件，本机直接打开 HTML 可下载演示文件。未连接真实客户、数据库或多用户服务，未进行真实鉴权、并发审批、触屏真机或读屏器验收。实际有效期由服务端按已批准裁决判定。

保留[上一轮记录](../pilot-desk-flow/VERIFICATION.md)和上版 Pilot-Desk-Flow.zip。需要回退时可按上版交付包恢复新版设计目录，并将台账和 UI 说明中的证据链接改回上一轮。核对 15 组对照和两个快捷入口即可，无数据迁移。

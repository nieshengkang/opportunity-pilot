# 商机智航桌面工作台

[项目进度](01-screens/D26.html)　[悬停预览](07-motion/progress.gif)　[新建商机](01-screens/D17.html)　[图册与全部入口](index.html)　[独立单文件](pilot.html)　[一分钟操作演示](07-motion/walkthrough.mp4)

**先看项目进度**　D26 从技术已同意、待财务审核的项目开始。选择上方的销售、技术或财务，查看同一项目的当前状态和本人能做的事。待办卡片边缘会轻微亮起，虚线向待处理岗位流动。悬停或用 Tab 聚焦查看明细，点击卡片固定详情，点击连线查看流转条件。每次启动均为独立演示，刷新会清空操作。

**新建一笔走完全程**　从 D17 点「填入样例」和「创建商机」，填入需求样例并确认，生成部署方案、逐行核验、生成报价。可先试算再保存修订。提交后切换到受派岗位分别决定，再回到销售申请交付。随时可从左侧「项目进度」返回本单。离线单文件 pilot.html 仍从 8% 报价草稿打开。

| 阶段 | 直接查看 | 决策、复现及验收 |
|---|---|---|
| 01 主界面 | [26 屏总览](01-screens/overview.jpg)　[全宽长图](01-screens/long.jpg) | [主屏索引](01-screens/README.md) |
| 02 原创 IP | [阿航透明图](02-ip/pilot.png)　[三种底色](02-ip/proof.png) | [建模与 Alpha](02-ip/README.md) |
| 03 设计系统 | [组件与变量](03-system/index.html) | [交接规范](03-system/README.md) |
| 04 IP 扩展 | [四态图鉴](04-poses/atlas.png) | [姿态与应用](04-poses/README.md) |
| 05 二级状态 | [52 屏总览](05-states/overview.jpg)　[全宽长图](05-states/long.jpg) | [恢复入口](05-states/README.md)　[业务核对表](05-states/flows.md) |
| 06 交互原型 | [源文件入口](06-prototype/index.html) | [操作与测试](06-prototype/README.md) |
| 07 动效 | [播放 MP4](07-motion/walkthrough.mp4)　[代表帧](07-motion/frames.jpg) | [参数和录制](07-motion/README.md) |

## 两版对照与新增界面

本机研发全景的「当前研发 / UI 设计中心」默认打开 D04 对照。上方切换原版、新版主屏和状态，下方按 D01–D15 定位同一场景。全景只预览交付文件。要逐件下载或取得 ZIP，请从本地 [D17](01-screens/D17.html) 开始操作。只想看现成的交付文件，可直接打开 [D24](01-screens/D24.html)。

- W01–W07 对应 [商机列表](01-screens/D16.html)、[新建商机](01-screens/D17.html)、[客户历史](01-screens/D18.html)、[需求草稿](01-screens/D19.html) 和 D02、D03。新商机和 OP-001 各自保存方案、报价、审批与交付进度。
- W08–W14 对应 [受派待办](01-screens/D23.html)、[文件明细](01-screens/D24.html)、[错误恢复](01-screens/D25.html) 和 D06、D07。提交和下载类入口用现有界面上的实际操作承载。
- [D26 项目进度](01-screens/D26.html) 提供从销售到交付的全程视图。技术、财务只看受派版本和本人的审批记录。未受派者可查看通用流程说明。详见[岗位与状态](05-states/flows.md)。
- 知识和协作补充 [授权资料检索](01-screens/D20.html)、[变更影响](01-screens/D21.html)、[断线续传](01-screens/D22.html)。

## 交付边界

本次委托是独立桌面设计提案。按 app-ui-flow 七阶段组织文件，沿用项目 admin-web 的 D 编号和单独登记方式。平台仍为桌面浏览器，窄窗口为降级布局。现有 admin-web 和产品 /web 页面保持原样。设计负责人统一合并和浏览器复测，分工覆盖模型、规则对照、协作与知识页面、独立视觉评审。未改变工程任务状态。

保留合成项目 ACME / OP-001、分园区容量、PL-01 和 K1。根据批准的字段权限重新设计 D06，技术看数量和引用，财务看计价。D10、D14、D15 均为各自独立的演练，不能改动交易数据。实际运行监控的岗位授权待裁决，D15 只允许演示固定样例。原型只用内存，刷新重置，不接入真实数据、数据库、模型、消息或签约。所有决定均由演练者点击。

仓库中的[原始页面](../../docs/05-ui-design/README.md)、[路线台账](../../planning/UI_ROUTES.csv)与[验证记录](../../planning/progress/2027-01-01/pilot-desk-map/VERIFICATION.md)可供交接。单独解压时，这三个仓库链接需在项目中查看。

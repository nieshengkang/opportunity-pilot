# 商机智航 · 桌面工作台设计

[八项设计路线](../../planning/UI_ROUTES.csv) · [角色操作路径](01-操作路径.md) · [原型复核与复演](../../planning/progress/2026-12-31/ui/PROTOTYPE-REVIEW.md)

**打开方式**　[启动研发全景](../09-deployment/README.md#研发全景)，选择「当前研发 → UI 设计中心」。点击卡片缩略图或「打开交互稿」。也可在本地直接双击 [D08.html](../../design-system/admin-web/D08.html)。GitHub 文件页只展示源代码，下表可直接查看截图。

## 建议走查路径

1. 从 D03 的「模拟缺项」开始。三个园区分别输入 80，确认需求后进入 D04。切换 5% 和 8% 折扣，对比超预算提示与可送审状态。
2. 送审后，从 D06 的技术岗位提交同意，再切换到财务审核。试一次驳回，检查修订后审批人数是否归零。也可让两人同意，切换至销售视角。
3. 在 D07 确认交付包数仍为零。申请后核对一份样例包，再试「模拟撤权」。全程不会生成真实文件、对外发送或写数据库。

直接打开 D05、D06、D07 分别载入版本冲突、两人待审、两人已批准的独立样例。侧栏切换沿用当前演练状态。右上角「交互原型」可载入其他样例，重置按钮会清除当前输入和审批记录。

| D01 · 角色与权限 | D02 · 商机概览 |
| --- | --- |
| [![五个岗位的权限矩阵](../../design-system/admin-web/D01.png)](../../design-system/admin-web/D01.png) | [![项目预算和五个处理阶段](../../design-system/admin-web/D02.png)](../../design-system/admin-web/D02.png) |
| [切换身份与租户](../../design-system/admin-web/D01.html) | [查看商机各阶段](../../design-system/admin-web/D02.html) |
| **D03 · 需求确认** | **D04 · 方案报价** |
| [![园区分布与客户原话](../../design-system/admin-web/D03.png)](../../design-system/admin-web/D03.png) | [![行项、折扣、价税和预算](../../design-system/admin-web/D04.png)](../../design-system/admin-web/D04.png) |
| [核对分布与缺项](../../design-system/admin-web/D03.html) | [调整折扣并查看依据](../../design-system/admin-web/D04.html) |
| **D05 · 版本比较** | **D06 · 审批待办** |
| [![旧版本和新报价的差异](../../design-system/admin-web/D05.png)](../../design-system/admin-web/D05.png) | [![技术岗位的审批操作](../../design-system/admin-web/D06.png)](../../design-system/admin-web/D06.png) |
| [模拟过期回调和另建草稿](../../design-system/admin-web/D05.html) | [切换会签岗位](../../design-system/admin-web/D06.html) |
| **D07 · 交付中心** | **D08 · 销售工作台** |
| [![交付包申请与取件](../../design-system/admin-web/D07.png)](../../design-system/admin-web/D07.png) | [![十个业务入口的验收预演](../../design-system/admin-web/D08.png)](../../design-system/admin-web/D08.png) |
| [申请样例包和模拟取件](../../design-system/admin-web/D07.html) | [预演 E01–E10](../../design-system/admin-web/D08.html) |

## 设计交接

- [ui.css](../../design-system/admin-web/ui.css) 统一导航、字号、键盘焦点、弹窗、颜色和明暗主题。[scenes.css](../../design-system/admin-web/scenes.css) 定义矩阵、报价单和会签等布局。窄窗口折叠导航，表格保留横向滚动。
- [ui.js](../../design-system/admin-web/ui.js) 提供共享组件和内存里的合成数据。[scenes.js](../../design-system/admin-web/scenes.js) 描述八个视图，[events.js](../../design-system/admin-web/events.js) 负责交互和重置。原型金额按分演示，产品金额和授权需要由服务端重新计算、验证。
- 设计路线的 entry 指向交互稿，evidence 指向原型复核记录。code 留给实际产品组件。D08 的走查勾选不写入正式台账。产品联调、真实界面验收及文件下载按后续任务单独验证。

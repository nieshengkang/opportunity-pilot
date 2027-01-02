# 商机智航 · 桌面工作台

[原型复核与复演](../../planning/progress/2026-12-31/ui-agents/PROTOTYPE-REVIEW.md) · [设计路线与任务](../../planning/UI_ROUTES.csv) · [业务操作路径](01-操作路径.md)

打开[本机研发全景](../09-deployment/README.md#研发全景)，进入「当前研发 → UI 设计中心」。默认在「双版对照」左右展示 D04，使用下拉框、上一组、下一组或编号按钮切换 15 组场景。点左右缩略图或体验按钮，分别打开互不影响的原型。

| 版本 | 可直接打开的内容 |
|---|---|
| 原版 | [D09 智能工作台](../../design-system/admin-web/D09.html) 及下方 D01–D15 原有路径 |
| 新版主屏 | [26 屏交互图册](../../design-system/pilot-desk/index.html)　[主屏说明](../../design-system/pilot-desk/01-screens/README.md) |
| 新版状态 | [52 个状态与恢复入口](../../design-system/pilot-desk/05-states/README.md)，覆盖建档、拒答、审批、交付、知识和协作异常 |
| 岗位进度 | [销售到交付](../../design-system/pilot-desk/01-screens/D26.html)　[技术待审](../../design-system/pilot-desk/05-states/trackTech.html)　[财务待审](../../design-system/pilot-desk/05-states/trackFin.html)　[驳回重审](../../design-system/pilot-desk/05-states/trackRejected.html)　[待取件](../../design-system/pilot-desk/05-states/trackDelivered.html) |
| 新版操作 | [报价原型](../../design-system/pilot-desk/pilot.html)　[悬停预览](../../design-system/pilot-desk/07-motion/progress.gif)　[操作演示](../../design-system/pilot-desk/07-motion/walkthrough.mp4)　[全景复测记录](../../planning/progress/2027-01-01/pilot-desk-map/VERIFICATION.md) |

D26 沿用原有分支布局。每张卡只显示步骤、状态和一项摘要，待处理岗位会亮起。悬停或按 Tab 聚焦查看明细，点卡片固定，点连线看交接条件。窄屏直接点按查看。

从 [新版 D17](../../design-system/pilot-desk/01-screens/D17.html) 创建商机，确认需求、生成方案、逐行核验、试算与修订报价。送审后从「项目进度」切换销售、技术和财务。销售看本人项目进度，审核人看本轮受派任务。回到销售身份申请交付并取件。角色与流程的详细说明见[业务核对表](../../design-system/pilot-desk/05-states/flows.md)。

全景内可逐项预览文件。需要下载本单时，请在本机直接打开 D17 或单文件从头操作。各次打开独立，刷新清空进度。仅当前研发视角打开工作区文件，分支快照只列资料路径。两版均使用合成样例，实际产品验收单独记录。

## 原版交互说明

![报价单与试算侧栏](../../design-system/admin-web/D04.png)

## 把一笔需求做成报价草稿

1. 在 D09 点击「识别商机」，核对推荐的 OP-001，选择「确认关联，分析需求」。也可以先点「填入缺项样例」，在 D11 查看建议追问。
2. D11 点击字段右侧的原文依据，确认分布后写入需求。D03 选择「核对部署方案」进入 D12，逐项查看来源，核对四个行项后打开报价。
3. 在 D04 右栏输入「折扣改成 10% 呢？」。点击「查看计算依据 → 对比行项」，先看 D13 试算差异，再决定是否更新未送审的草稿。5% 会超出样例预算，无法应用。
4. 回到 D04 提交审批，切换到 D06 两个受派岗位依次确认。D07 需销售另行申请交付。撤权后不能模拟取件。

## 全部设计入口

| 编号 | 本地交互稿 | 可操作内容 | 预览 |
| --- | --- | --- | --- |
| D01 | [角色与权限](../../design-system/admin-web/D01.html) | 切换六个身份，检查岗位和租户边界 | [截图](../../design-system/admin-web/D01.png) |
| D02 | [商机概览](../../design-system/admin-web/D02.html) | 在五个商机阶段间切换，核对预算和项目资料 | [截图](../../design-system/admin-web/D02.png) |
| D03 | [需求确认](../../design-system/admin-web/D03.html) | 填写分园区数量，缺项时阻止报价 | [截图](../../design-system/admin-web/D03.png) |
| D04 | [方案报价](../../design-system/admin-web/D04.html) | 调整折扣（>10% 作为输入校验错误拦截），询问右侧助手，预览并送审 | [截图](../../design-system/admin-web/D04.png) |
| D05 | [版本比较](../../design-system/admin-web/D05.html) | 对照两个版本，体验旧回调和从旧版恢复草稿 | [截图](../../design-system/admin-web/D05.png) |
| D06 | [审批待办](../../design-system/admin-web/D06.html) | 技术、财务独立处理待办，体验驳回和修订 | [截图](../../design-system/admin-web/D06.png) |
| D07 | [交付中心](../../design-system/admin-web/D07.html) | 审批完成后由销售申请交付，模拟授权与撤权 | [截图](../../design-system/admin-web/D07.png) |
| D08 | [销售工作台](../../design-system/admin-web/D08.html) | 走查十个入口，记录本次检查进度 | [截图](../../design-system/admin-web/D08.png) |
| D09 | [智能工作台](../../design-system/admin-web/D09.html) | 模拟商机匹配、确认关联、查看本次会话 | [截图](../../design-system/admin-web/D09.png) |
| D10 | [多 Agent 协作](../../design-system/admin-web/D10.html) | 查看交接数据，暂停、模拟超时、人工接管和恢复 | [截图](../../design-system/admin-web/D10.png) |
| D11 | [智能需求分析](../../design-system/admin-web/D11.html) | 提取样例字段、定位原话、追问和确认草稿 | [截图](../../design-system/admin-web/D11.png) |
| D12 | [智能方案生成](../../design-system/admin-web/D12.html) | 逐行核对容量及来源，演练资料失效与恢复 | [截图](../../design-system/admin-web/D12.png) |
| D13 | [智能报价助手](../../design-system/admin-web/D13.html) | 对比折扣、逐行差额和预算，确认更新草稿 | [截图](../../design-system/admin-web/D13.png) |
| D14 | [企业知识库](../../design-system/admin-web/D14.html) | 查看 K1 依赖和 K2 预览，切换独立审核人 | [截图](../../design-system/admin-web/D14.png) |
| D15 | [运行与评测](../../design-system/admin-web/D15.html) | 筛选失败调用和评测，查看时间线、Token 和示例费用 | [截图](../../design-system/admin-web/D15.png) |

## 操作和交接

- 在桌面端用 Ctrl+K 搜索名称或编号。右上角可收起助手、切换主题或重置。窄窗口将左右两栏折叠为可打开的面板，长表格独立滚动。
- 切换页面保留本次工作区状态。D05 是独立的 C06 版本冲突样例，D10 是固定的协作回放。D14、D15 用独立的知识变更和运行记录演练。直接打开 D06、D07 可分别从双人待审、双审通过开始。刷新和重置会清空本次输入。
- [公共外壳](../../design-system/admin-web/ui.js)和[样式变量](../../design-system/admin-web/ui.css)统一导航、间距、身份、文字与颜色。[业务页面](../../design-system/admin-web/scenes.js)、[工作台和右栏](../../design-system/admin-web/workbench.js)、[需求与方案](../../design-system/admin-web/analysis.js)、[编排与知识评测](../../design-system/admin-web/ops.js)共用原生脚本，支持全景受限预览及离线打开。
- 以上均为交互原型。客户、模型响应、工作流、权限效果、交付和评测均使用合成样例。实际金额与审批权限须由产品后端验证。设计路线的 entry 指向页面，evidence 指向原型复核。code 保留给实际产品实现。
- **P2 范围与 D04 校验口径（2026-12-31 门禁 #1 R2 / 门禁 #3 CB-6 冻结）**：D04 中折扣 `>10%` 视为输入校验错误拦截，不输出正式行金额、不允许打开正式报价预览；`0%–10%` 内 8% `353,464`、5% 超预算 `4,990`、10% `345,780` 及 `>5%` 双审逻辑保持不变。P2 仅 T10/T13/T14 含 `src/pilot/web/**` 页面切片，T11/T12 仅后端服务，D04/D05 对应页面在 P2 延后或单列；D05 原型保持原样。

![Agent 协作交接](../../design-system/admin-web/D10.png)

# PRD 与 UI 覆盖检查

阶段 design，需求 12 项，页面 26 个，状态 129 个。

UI 需求已映射 12/12。
全部已列状态有本地文件的需求 12/12。

本地非空文件关联 129 项，外链待核 0 项。

| 需求 | 范围 | 已关联状态及文件检查 |
| --- | --- | --- |
| E01 | UI | D08（本地文件）、D16（本地文件）、D17（本地文件）、D18（本地文件）、D02（本地文件）、D19（本地文件）、acctError（本地文件）、acctEmpty（本地文件）、matched（本地文件）、requestConflict（本地文件） |
| E02 | UI | D09（本地文件）、D11（本地文件）、acctDraft（本地文件）、matched（本地文件）、clarification（本地文件）、requestDiscount（本地文件）、noMatch（本地文件）、analyzing（本地文件） |
| E03 | UI | D02（本地文件）、D19（本地文件）、D11（本地文件）、D03（本地文件）、acctDraft（本地文件）、missing（本地文件）、acctMismatch（本地文件）、clarification（本地文件）、draftConflict（本地文件）、uneven（本地文件）、requestDiscount（本地文件） |
| E04 | UI | D19（本地文件）、D12（本地文件）、D20（本地文件）、evidence（本地文件）、originalEvidence（本地文件）、noEvidence（本地文件）、uneven（本地文件）、unconfirmed（本地文件）、sourceConflict（本地文件）、sourceDenied（本地文件）、sourceMissing（本地文件）、unknown（本地文件） |
| E05 | UI | D12（本地文件）、D20（本地文件）、evidence（本地文件）、originalEvidence（本地文件）、noEvidence（本地文件）、sourceConflict（本地文件）、sourceDenied（本地文件）、sourceMissing（本地文件）、unknown（本地文件） |
| E06 | UI | D08（本地文件）、D04（本地文件）、D13（本地文件）、budget（本地文件）、invalid（本地文件）、quotePreview（本地文件）、oldPrice（本地文件）、blockedBudget（本地文件）、exists（本地文件）、quoteRange（本地文件） |
| E07 | UI | D13（本地文件）、D05（本地文件）、D25（本地文件）、reviseForm（本地文件）、blockedBudget（本地文件）、rejected（本地文件）、conflict（本地文件）、pastDue（本地文件）、trackRejected（本地文件）、noReason（本地文件）、locked（本地文件）、reviseRange（本地文件）、superseded（本地文件） |
| E08 | UI | D26（本地文件）、D23（本地文件）、D06（本地文件）、submitForm（本地文件）、noReviewer（本地文件）、oldPrice（本地文件）、pending（本地文件）、finList（本地文件）、finance（本地文件）、acceptForm（本地文件）、rejectForm（本地文件）、partial（本地文件）、reviewHistory（本地文件）、rejected（本地文件）、duplicateDecision（本地文件）、trackTech（本地文件）、trackFin（本地文件）、trackRejected（本地文件）、trackDelivered（本地文件）、repeated（本地文件）、self（本地文件）、reasonRequired（本地文件）、closed（本地文件）、roundExpired（本地文件）、hash（本地文件）、superseded（本地文件）、decisionUnknown（本地文件）、zero（本地文件）、withdrawn（本地文件） |
| E09 | UI | D26（本地文件）、D07（本地文件）、D24（本地文件）、deliveryForm（本地文件）、generationFailed（本地文件）、uncertain（本地文件）、completed（本地文件）、expired（本地文件）、revoked（本地文件）、quoteFile（本地文件）、proposalFile（本地文件）、citationFile（本地文件）、manifestFile（本地文件）、deniedFile（本地文件）、pastDue（本地文件）、trackDelivered（本地文件）、locked（本地文件）、waiting（本地文件）、rejectDelivery（本地文件）、obsolete（本地文件）、creating（本地文件）、fileMissing（本地文件）、filePrice（本地文件） |
| E10 | UI | D14（本地文件）、D21（本地文件）、kbPending（本地文件）、kbFailed（本地文件）、kbPublished（本地文件）、evalFailed（本地文件）、kbInvalid（本地文件）、kbSelf（本地文件）、kbRejected（本地文件）、kbBuild（本地文件）、kbBase（本地文件）、kbRollback（本地文件）、kbRollbackFailed（本地文件）、kbRolled（本地文件） |
| AUX | UI | D10（本地文件）、D22（本地文件）、D15（本地文件）、paused（本地文件）、timeout（本地文件）、disconnected（本地文件）、evalFailed（本地文件）、resumed（本地文件）、resync（本地文件）、takeover（本地文件）、evalEmpty（本地文件） |
| ACCESS | UI | D01（本地文件）、D25（本地文件）、other（本地文件）、revoked（本地文件）、deniedFile（本地文件）、unauthorized（本地文件）、forbidden（本地文件）、csrf（本地文件）、notFound（本地文件）、httpError（本地文件）、service（本地文件）、internal（本地文件） |

## 结构缺口与人工核对

- 本阶段结构检查通过。
- 需人工回查原文、未列分支、待裁决事项、图稿内容及交互。

## 对照结果与边界

- 依据 [需求拆解](01-PRD需求拆解.md) 复核 E01–E10，并单列公共身份 ACCESS 和辅助演练 AUX。后两项是设计索引。机器分母是已登记的 12 组需求，不能推断任意未定义业务组合。
- [信息架构](05-信息架构.md) 按 P2 $8.6 的 W01–W14 和 $2.4 的 26 类错误提供索引。[状态矩阵](07-页面状态矩阵.csv) 逐行给出触发、下一步、恢复办法和图稿。26 个主屏加 103 个分支共 129 张，分支也包含确认、成功、预览和岗位差异。
- [三版比较](compare.html) 中第一版对应 15 张，第二版对应 78 张。第三版新增 51 个场景，保留 D04 原图。没有同名历史稿时留空。
- 已查看整套缩略图、关键全尺寸画面和图册对照。修正进度图宽度、时间线与进度分支重复、角色信息和引用显示后再导出。逐图检查边界、无效文本与选定岗位敏感字样。D04 与原稿像素一致，129 张图的文件哈希互异，三版共 222 个有效入口在本地浏览器加载通过。
- 示例 3 个园区合计 240 台读卡器、12 台控制器。8% 折扣时含税 353,464 元，预算 360,000 元，结余 6,536 元。另看[超预算](index.html#budget)、[越界](index.html#quoteRange)、[审批决定待确认](index.html#decisionUnknown)、[交付失效](index.html#expired)和[回退失败](index.html#kbRollbackFailed)。技术与财务核对范围分开，销售只能查看自己的商机。
- 仅为设计交接。合成政策 OD-02 待签认，未裁定事项不作为真实业务规则。真实鉴权、读写、并发、审批、文件下载、辅助技术和真实数据库均未通过本次设计检查验证。

## 技能与产物

| 使用环节 | 对应产物 |
|---|---|
| prd-to-ui-flow | admin-web 路由、01–10 追溯与两阶段结构校验 |
| b2b-desktop-ui-flow、user-flows、information-architecture | 同一商机的岗位交接、权限、任务与恢复路径 |
| wireframes、high-fidelity-mockups、component-design、xiaoqi-ui | [线框](wireframes.html)、D04 排版基准、[组件](09-组件复用清单.md)及桌面分屏 |
| app-ui-flow 的 IP 素材流程 | [阿航姿态与透明检查](ip/README.md) |
| playwright、browser-visual-ab-review | [桌面总览](overview.jpg)、[对比截图](../../planning/progress/2027-01-02/atlas-suite/three-versions.png)和[检查记录](../../planning/progress/2027-01-02/atlas-suite/VERIFICATION.md) |

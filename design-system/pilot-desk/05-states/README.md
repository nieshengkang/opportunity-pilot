# 05　二级状态与恢复

[业务核对表](flows.md)　[组图](overview.jpg)　[长图](long.jpg)

从 D01–D26 现有路径、C01–C09 以及权限和时间裁决选择异常时刻。每个入口独立初始化，刷新恢复指定样例。下表是实际演示覆盖，业务核对表还包含未来工程测试项。

| 入口 | 恢复操作 | 分屏 |
|---|---|---|
| [分园区数量缺失](missing.html) | 填写三个正整数且合计 240，再逐行核验。 | [PNG](missing.png) |
| [选型依据失效](evidence.html) | 恢复资料，重新核验四行。 | [PNG](evidence.png) |
| [超出预算](budget.html) | 5% 超出 4,990 元，选择 8% 或还原。 | [PNG](budget.png) |
| [折扣越界](invalid.html) | 11% 不出试算，输入允许值后重新计算。 | [PNG](invalid.png) |
| [等待双审](pending.html) | 切换受派身份，分别作决定。 | [PNG](pending.png) |
| [财务核验](finance.html) | 核对金额，批准或说明驳回原因。 | [PNG](finance.png) |
| [驳回与修订](rejected.html) | 销售修订，填写原因并重新送审。 | [PNG](rejected.png) |
| [过期禁止交付](expired.html) | 当前版本禁止交付，需新修订。 | [PNG](expired.png) |
| [撤权禁止取件](revoked.html) | 演练恢复授权后再取件。 | [PNG](revoked.png) |
| [异租户空态](other.html) | 当前无可见项目，切换本人身份。 | [PNG](other.png) |
| [建档校验失败](acctError.html) | 修正预算和原话编号，或填入样例。 | [PNG](acctError.png) |
| [商机搜索无结果](acctEmpty.html) | 清除客户编号筛选。 | [PNG](acctEmpty.png) |
| [需求缺项草稿](acctDraft.html) | 补充分园区数量后确认。 | [PNG](acctDraft.png) |
| [分项合计错误](acctMismatch.html) | 改为 80、80、80 后确认。 | [PNG](acctMismatch.png) |
| [候选商机确认](matched.html) | 确认关联再分析。 | [PNG](matched.png) |
| [需求分析追问](clarification.html) | 进入需求确认后补齐分布。 | [PNG](clarification.png) |
| [引用原文定位](originalEvidence.html) | 查看页段与范围，关闭后核对。 | [PNG](originalEvidence.png) |
| [检索无依据](noEvidence.html) | 清空检索条件，查看授权依据。 | [PNG](noEvidence.png) |
| [报价预览](quotePreview.html) | Esc 关闭，返回报价。 | [PNG](quotePreview.png) |
| [修订原因](reviseForm.html) | 填写修订原因，不继承旧审批。 | [PNG](reviseForm.png) |
| [送审确认](submitForm.html) | 核对岗位后送审，取消不建任务。 | [PNG](submitForm.png) |
| [缺少合格受派人](noReviewer.html) | 模拟配置恢复后重新核对。 | [PNG](noReviewer.png) |
| [价表失效](oldPrice.html) | 模拟价表恢复并重查。 | [PNG](oldPrice.png) |
| [超支草稿禁止送审](blockedBudget.html) | 进入折扣试算，保存预算内的新版本。 | [PNG](blockedBudget.png) |
| [财务待办列表](finList.html) | 选择本人待处理任务。 | [PNG](finList.png) |
| [技术同意确认](acceptForm.html) | 人工确认后返回受派列表。 | [PNG](acceptForm.png) |
| [财务驳回表单](rejectForm.html) | 填写理由，驳回后切回销售。 | [PNG](rejectForm.png) |
| [技术已审待财务](partial.html) | 切换受派财务继续审批。 | [PNG](partial.png) |
| [已处理任务记录](reviewHistory.html) | 打开已同意的只读记录。 | [PNG](reviewHistory.png) |
| [交付申请确认](deliveryForm.html) | 核对批准版本后另行申请。 | [PNG](deliveryForm.png) |
| [生成失败重试](generationFailed.html) | 复用本次请求重试。 | [PNG](generationFailed.png) |
| [申请断线重查](uncertain.html) | 先查询原请求，避免重复生成。 | [PNG](uncertain.png) |
| [已生成演示包](completed.html) | 逐项查看文件，或演练撤权。 | [PNG](completed.png) |
| [报价单预览](quoteFile.html) | 核对单价、折扣与含税总额。 | [PNG](quoteFile.png) |
| [部署方案预览](proposalFile.html) | 核对分园区控制器台数。 | [PNG](proposalFile.png) |
| [引用清单预览](citationFile.html) | 核对文档版本、页码和段落。 | [PNG](citationFile.png) |
| [文件清单预览](manifestFile.html) | 核对合成清单的文件名和总额。 | [PNG](manifestFile.png) |
| [撤权禁止预览](deniedFile.html) | 返回交付中心恢复模拟授权。 | [PNG](deniedFile.png) |
| [版本冲突恢复](conflict.html) | 重新打开当前报价。 | [PNG](conflict.png) |
| [报价失效恢复](pastDue.html) | 核对并修订，不得直接交付。 | [PNG](pastDue.png) |
| [协作暂停](paused.html) | 继续协作回放。 | [PNG](paused.png) |
| [超时与人工接管](timeout.html) | 人工接管，核对后交还。 | [PNG](timeout.png) |
| [断线续传](disconnected.html) | 演练恢复失败并再试。 | [PNG](disconnected.png) |
| [独立审核待办](kbPending.html) | 由知识管理员独立审核。 | [PNG](kbPending.png) |
| [构建失败保留旧版](kbFailed.html) | 切换申请人，基于旧版重新预览。 | [PNG](kbFailed.png) |
| [已发布与回退](kbPublished.html) | 核对快照后授权回退。 | [PNG](kbPublished.png) |
| [评测失败复核](evalFailed.html) | 检查 C09 旧推理残留示例。 | [PNG](evalFailed.png) |
| [重复决定拦截](duplicateDecision.html) | 复查处理记录，重复回放不改变已记决定。 | [PNG](duplicateDecision.png) |
| [项目进度（技术待审）](trackTech.html) | 核对受派配置，决定或驳回。 | [PNG](trackTech.png) |
| [项目进度（财务待审）](trackFin.html) | 只看本人任务，核对价税和预算。 | [PNG](trackFin.png) |
| [项目进度（驳回重审）](trackRejected.html) | 沿回路线修订报价，重新申请审批。 | [PNG](trackRejected.png) |
| [项目进度（待取件）](trackDelivered.html) | 销售预览当前版本并离线取件。 | [PNG](trackDelivered.png) |

执行 06 的 check.py，从同一状态源生成 52 张 1440 × 1000 分屏和两种组图。与主屏一起覆盖 1280 和 390 宽视口。状态切换用内存，时间通过显式模拟触发。真实截止时间应由锁后数据库时间判定。

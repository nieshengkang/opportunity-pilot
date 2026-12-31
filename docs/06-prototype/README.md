# 原型、组件和验收的关联

主控在 planning/UI_ROUTES.csv 维护一行一个场景。初始端型行可在首次规划时细化。场景增加或改版需保留可追溯的编号。设计、开发、验收各自按事实登记。

| 字段 | 填写方式 |
|---|---|
| id | 不重复的交付编号 |
| platform、flow | 终端与选用的设计工作流 |
| feature、task | 功能分组、正式任务 issue_id，未登记时留空 |
| stage | 设计阶段，例如草稿、评审中、已定稿 |
| entry、code、evidence | 设计入口、真实组件、实测记录的仓库相对路径，每格一个文件 |

以下为示例行，不写入初始台账。

```csv
id,platform,flow,feature,task,stage,entry,code,evidence
UI-01,mobile,app-ui-flow,盘点,APP-01,评审中,design-system/mobile/count/index.html,,
UI-02,admin-web,b2b-desktop-ui-flow,盘点,WEB-01,已定稿,design-system/admin-web/check/index.html,frontend/src/Check.tsx,planning/progress/2030-01-02/check/VIS-OVERLAY.md
```

路径使用正斜杠。缺少产物时留空。首个原型跑通入口、处理中、结果、取消和失败恢复，标明模拟数据与真实依赖。原型含外部资源、动态模块或需要真实服务时，使用已批准的独立运行方式，全景预览受本机沙箱限制。

在“UI 设计中心”检查原型、任务、实现、验收四项。路径存在只能证明已收录。验收记录还应包含分支与提交、操作步骤、预期和结果、模拟与真实边界、问题和回退方式。

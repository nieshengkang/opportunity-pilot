# 工程检查和维护

- 入口为 [当前状态](../../WORK_STATE.md)和[首批任务](../../planning/FIRST_WAVE.md)。
- Python 与迁移、测试命令参见[测试说明](../07-testing/README.md)。CI 在针对 develop、main 的 PR，以及 develop、main、feat/** 分支推送时检查治理文件、计划与全景对账、冻结安装、静态检查、迁移、离线及真实库测试。远端运行结果见首批验证记录。
- [检查工具](../../scripts/check_project.py)使用标准库，比对 12 阶段计划和 60 个基础任务，检查任务依赖环、路径范围、设计关联和本地快照。新增任务可以独立登记。脚本不会修改状态。
- 使用本机 F:\ai-canvas-workspace 的 starter-build/w0 同源 Starter 2.0 控制台。新项目固定在本地已合并模板主线 3b2b78ae906ff1795ebea47f423aea8ac498bbd1。相对早期示例保留了控制台导航修正。未混用其他项目的预览、账号、进度或常驻进程。
- 个人学习进度保存在浏览器。正式台账来自 planning，不依赖浏览器存储。静态全景的生成与启动见[使用说明](../09-deployment/README.md)。

# D01–D08 交互原型复核

2026-12-31 · 商机智航 · admin-web · [设计说明与入口](../../../../docs/05-ui-design/README.md)

本轮在 Windows 上使用 Playwright 1.65.0 和 Chromium 149.0.7827.55 复核八个 HTML 设计稿。页面数据来自 OP-001 合成样例，角色、决定、下载和走查状态均在浏览器内存中演示。未调用业务服务，未验证登录、服务端权限、并发、审计、文件生成或真实 E01–E10 联调。T10–T14、T55 保持原状态。

## 验证结果

| 设计 | 验证动作与结果 |
| --- | --- |
| [D01](../../../../design-system/admin-web/D01.html) | 切换五个岗位并模拟访问。sales_2 只看到空列表，不出现客户、商机编号和预算。Esc 关闭模拟结果后焦点回到触发器。 |
| [D02](../../../../design-system/admin-web/D02.html) | 依次选中需求、选型、报价、审批、交付五个节点，操作区随当前节点切换。 |
| [D03](../../../../design-system/admin-web/D03.html) | 模拟缺项时确认按钮禁用，直接打开报价也被拦截。补入 79、80、81 后为 13 台，C 区为 5 台。 |
| [D04](../../../../design-system/admin-web/D04.html) | 8% 得 353,464.00 元，5% 得 364,990.00 元并阻断，10% 得 345,780.00 元，10.01% 禁止送审。可以查看 D1@2 和 D2@1。 |
| [D05](../../../../design-system/admin-web/D05.html) | 独立 C06 样例中，V1 回调被忽略。恢复旧内容仅创建 V3 草稿。 |
| [D06](../../../../design-system/admin-web/D06.html) | 技术通过后禁止重复决定和交付。财务驳回须填理由，修订为 V2 再提交时两岗重新待审。 |
| [D07](../../../../design-system/admin-web/D07.html) | 双审通过后仍为 0 份，取消申请保持 0，确认后为 1 份。四份清单可预览，撤权后申请和模拟取件受限。 |
| [D08](../../../../design-system/admin-web/D08.html) | 勾选一项后筛选未走查，剩 9 项。E10 展示知识变更职责，可回到产品经理视角。 |

## 复演

使用单独安装了 Playwright 的 Python，不向业务虚拟环境添加依赖。命令从仓库根执行。使用系统已安装的 Chromium 时，可通过 `--browser` 指定可执行文件路径。若使用 Playwright 配套浏览器，请先在测试环境执行 `python -m playwright install chromium`。

```powershell
python -I -B -X utf8 design-system/admin-web/verify.py
python scripts/canvas_panel.py status
python -I -B -X utf8 design-system/admin-web/verify.py --url http://127.0.0.1:64442
python -I -B -X utf8 scripts/check_project.py --canvas
```

第二次复演时将端口换成 status 的实际端口。本机使用 `--browser` 指定现有的 Chromium Headless Shell。离线和本机监听地址分别验证。每个入口都在 390×844、960×640、1280×720、1440×864 的明暗主题下检查页面宽度。窄屏允许表格区域内部滚动。设计复核以桌面操作为主。

## 设计中心联查

在本机监听页和离线快照分别进入 UI 设计中心。两个入口均显示 8 张实拍页面缩略图和 8 个交互稿链接。逐张点击缩略图共打开 16 次，核对链接目标、页面标题和当前导航，均指向对应场景。浏览器无脚本和控制台错误。

## 快照与恢复

`verify.py --capture` 用 1440×864 的明亮主题重新生成八张同名 PNG。全景仅从本地工作区内已收录的文件读取预览，缩略图与打开交互稿指向同一场景。刷新后可从 `#studio/design` 进入设计中心。

切换左侧场景保留当前演练。重置、载入独立样例或重新打开页面会清空内存状态。要回退设计改动，恢复本次的设计目录、路线表、全景模板和关联说明即可，无需数据库回退。

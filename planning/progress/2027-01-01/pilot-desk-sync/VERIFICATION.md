# 商机智航桌面原型与研发全景同步

[本地交付图册](../../../../design-system/pilot-desk/index.html)　[分屏索引](../../../../design-system/pilot-desk/06-prototype/catalog.json)　[原型实测记录](qa.json)

本次走查仅针对离线合成原型及本机研发全景。原版 D01–D15 保留，新版独立登记 25 个主屏和 48 个状态，实际产品实现列留空。台账、页面和截图按设计样例核对，不作为产品上线或后端验收依据。

## 范围和复核

- 修改 scripts/canvas/cockpit.html 中设计中心的对照、筛选、搜索定位和换版状态恢复，沿用工作区已有监听。没有改变端口、监听范围、文件白名单、沙箱、远端设置或快照隔离。保留全部原版资料。新增独立入口来自 [catalog.json](../../../../design-system/pilot-desk/06-prototype/catalog.json)，UI-PILOT- 路线仅绑定演练与本记录。
- [并排实拍](compare.png) 和 [全景检查](canvas.json) 覆盖 15 对场景、4 组状态筛选、全部 88 个入口与缩略图、原版 5% 试算、新版 10% 试算、人工双审、交付预览、下载限制、商机新建和本地文件快照。全景仍使用当前研发、已合并、正式版本三个独立视角。
- 本地离线脚本 15 组检查，25 个主屏、48 个状态统一渲染为 1440 × 1000。另以 [1280](quote-1280.png)、[390](quote-390.png) 宽度对全部场景检查页面溢出。核对四个单件下载、ZIP 内文件、只读历史、撤权、重复决定、预算越界及失效分支。
- [主入口检查](hallmark.txt)、[图册和组件检查](supplement.txt) 均为零失败、零未解决项和零警告。[项目检查](project.txt) 确认全景任务状态一致，88 条路线均可定位。[项目测试](pytest.txt) 183 通过、90 跳过。未设置 PILOT_TEST_POSTGRES。

## 复演

以下命令在本机研发全景监听中、仓库根目录执行。资料复现使用 Chrome、Python Playwright、Pillow、imageio-ffmpeg 与 Node 的 puppeteer-core。重新导出会替换新版演练图和本目录的运行证据。

```powershell
python scripts/canvas_panel.py status
uv run --frozen pytest -q
python -I -B -X utf8 scripts/check_project.py --canvas
Set-Location design-system/pilot-desk
python -X utf8 06-prototype/build.py
python -X utf8 06-prototype/check.py
python -X utf8 06-prototype/build.py
python -X utf8 06-prototype/check_canvas.py
python -X utf8 07-motion/record.py
$env:CHROME_PATH = "$env:LOCALAPPDATA/Google/Chrome/Application/chrome.exe"
$env:HALLMARK_PUPPETEER = "$env:TEMP/pilot-ui-deps"
node "$HOME/.codex/skills/hallmark/scripts/sloplint.mjs" 06-prototype/index.html --scope app --genre modern-minimal --render
node "$HOME/.codex/skills/hallmark/scripts/sloplint.mjs" index.html 03-system/index.html --scope app --genre modern-minimal --render
```

## 限制和回退

原型覆盖已明确的 E01–E10 业务路径、W01–W14 页面和相关操作。模型、会话、断线、有效期、身份和文件均为合成演练。建档详情以百分数录入优惠，8 表示 8%。任意新对象与 OP-001 交易隔离。D15 实际岗位授权仍待裁决。未验证实际数据库、多用户并发、终端设备、真实外部渠道与正式制品。无业务实现、数据库、事件、权限或配置开关变更。

回退时恢复本次变更前的 cockpit.html、设计索引、新版原型和 UI-PILOT- 行，撤下本次新增的独立演练与证据。无需还原任何其他在途开发、切换分支或重建数据库。

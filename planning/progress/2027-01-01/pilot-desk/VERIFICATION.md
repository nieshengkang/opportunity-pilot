# 商机智航离线设计验收记录

2027-01-01　[原型图册](../../../../design-system/pilot-desk/index.html)　[交付清单](../../../../design-system/pilot-desk/README.md)

## 范围与影响

本次请求授权独立设计 01–07。主控统一管理新增设计、证据与路线。业务对照、3D 模型、协作与治理页面、视觉复核分别由独立智能体处理。主控合并后用本机 Chrome 检查交互。基于用户指定的 app-ui-flow 记录，在 admin-web 下追加 UI-PILOT- 前缀的 25 条原型路线，原有 15 条保持不变。code 为空，evidence 仅指本原型记录。未更新研发全景快照、Issue 状态、已封板裁决、产品源文件、契约、Schema、事件或开关。

## 实测

| 检查 | 结果与证据 |
|---|---|
| 资产与组件 | 四个 1024px 方形 RGBA，透明边缘合格。[像素记录](../../../../design-system/pilot-desk/02-ip/alpha.json)与[组件样本](../../../../design-system/pilot-desk/03-system/components.png)。 |
| 主屏和恢复 | 1440 × 1000 下 25 个独立入口完成截图，检查图像解码和场景匹配。1280 和 390 宽逐场景检查页面宽度。见 [1280](quote-1280.png)、[390](quote-390.png)。 |
| 交互 | [qa.json](qa.json) 记录本机 Chrome 版本与 12 组检查，含离线单文件复制、双人裁剪、按行报价、超支、无效输入、驳回、新版本、过期、四个 ZIP 条目、撤权和知识回退。 |
| 视觉复核 | 独立评审发现 375px 当前步骤在屏外、金额截断、触控区过小。改成两行步骤、字段名与完整金额、窄屏顶栏及步骤 44px，重测通过。图册与规范的附加检查发现表单边界对比不足，改为独立描边变量后重测。见 [原型](hallmark.txt) 和 [图册与规范](supplement.txt)。 |
| 动效 | 原型录制转码 H.264，解码 926 帧，37.04 秒，25 fps，静音。[代表帧](../../../../design-system/pilot-desk/07-motion/frames.jpg)。 |
| 仓库 | [pytest](pytest.txt) 为 183 passed, 90 skipped。未启用 PILOT_TEST_POSTGRES。项目路线检查输出见 [project.txt](project.txt)。 |

在项目根目录运行下列命令。原型工具使用本机独立 Python、Playwright、Pillow 和 imageio-ffmpeg，项目测试使用锁定环境。

```powershell
uv run --frozen pytest -q
python -I -B -X utf8 scripts/check_project.py
Set-Location design-system/pilot-desk
$env:CHROME_PATH = "$env:LOCALAPPDATA/Google/Chrome/Application/chrome.exe"
$env:HALLMARK_PUPPETEER = "$env:TEMP/pilot-ui-deps"
python -X utf8 06-prototype/build.py
python -X utf8 06-prototype/check.py
python -X utf8 06-prototype/build.py
node "$HOME/.codex/skills/hallmark/scripts/sloplint.mjs" 06-prototype/index.html --scope app --genre modern-minimal --render
node "$HOME/.codex/skills/hallmark/scripts/sloplint.mjs" index.html 03-system/index.html --scope app --genre modern-minimal --render
python -X utf8 07-motion/record.py
```

## 限制与回退

真实工作仅指浏览器实际运行离线文件。商业数据、模型结果、时效、切岗、交付与授权均为演练。未验证 PostgreSQL、真实多租户、并发、SSE、正式制品、真实审批、模型服务或物理移动设备。D15 运行权限未定，生产接入列为 BLOCKER。旧 D06 技术审批截图包含金额，采用已批准 §4.3 的岗位裁剪。进一步核对见[业务场景表](../../../../design-system/pilot-desk/05-states/flows.md)。

如需回退，移除本次 UI-PILOT- 路线、新设计目录和本记录同目录的本次证据。保留 design-system/admin-web、其余路线及已有进度证据。无需数据库或服务回滚。

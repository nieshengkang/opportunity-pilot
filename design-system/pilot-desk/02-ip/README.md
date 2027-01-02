# 02　阿航透明主图

[透明原图](pilot.png)　[白底、深底与棋盘格对照](proof.png)　[四态图鉴](../04-poses/atlas.png)

## 用途与来源

在报价单、商机概览和助手入口，阿航提示用户下一步能做什么。人的审批意见、正文中的金额差额和权限信息仍由文字呈现。图片使用空替代文本，避免屏幕阅读器重复播报。

本次根据[工作台任务](../../../docs/05-ui-design/01-操作路径.md)和[原有报价原型](../../admin-web/D04.html)新增独立模型。头壳用圆角超椭球，面罩为深蓝反光材质，青色双眼、钴蓝短翼、琥珀色天线和胸前的航向符号在四态中保持一致。左上主光，右后轮廓光，机身和天线带近距离接触阴影。正交镜头以左转约 26° 的视角拍摄，视线朝向左侧工作区。完整轮廓优先，静态图无需加载渲染引擎。

## 引用与源稿

| 使用位置 | 模型入口 | 原点及宽高，单位 px | 页面引用 |
| --- | --- | --- | --- |
| D02、D08 下一步，D04 报价助手，D09 识别前 | [model.js](model.js) 的 `render('pilot',1024)` | 0, 0, 1024, 1024 | [pilot.png](pilot.png) |
| 信息核验、追问与生成演示包 | 同一场景的三个姿态 | 各 0, 0, 1024, 1024 | [04 的用途表](../04-poses/README.md) |

[页面脚本](../06-prototype/pages.js)调用 `tip`，再由[公共外壳](../06-prototype/desk.js)的 `pilot` 选择文件。每张图是独立 RGBA 渲染，保留全部透明留白，切片偏移量为零。界面按方形等比缩放。图鉴及验色页只供检查，网页直接读取四张 PNG。

## 复现

进入本目录，从独立的设计工具环境运行。实测 Windows、Python 3.13、Pillow 13.0.0、Playwright 1.65.0、已安装的 Chromium headless shell 1228、Three.js 0.182.0。打印图鉴使用系统的微软雅黑。只看静态图无需安装依赖。以下命令会重新生成四张图、图鉴和验色记录，修改前可复制本目录及相邻的 `04-poses`。

```powershell
npm install --prefix "$env:TEMP/ah-3d-engine" --no-save --ignore-scripts three@0.182.0
$env:CHROME_PATH = "$env:LOCALAPPDATA/ms-playwright/chromium_headless_shell-1228/chrome-headless-shell-win64/chrome-headless-shell.exe"
python -B render.py
python -B render.py --check
```

也可用 `--three` 指定 Three.js 的 build 目录，`--chrome` 指定本机 Chromium 可执行文件。脚本用 Playwright 截获所有页面请求，仅提供本地模型和引擎脚本。WebGL2 渲染 2048 × 2048，再以两倍采样输出 1024 × 1024。调姿态用 `tilt` 和 `torso`，改颜色用 `palette`，改照明用 `studio`。单独运行 `python -B render.py --pose pilot` 后需执行 `--check` 更新图鉴。

## 检查结果与边界

`python -B render.py` 成功渲染四张图。[实测记录](alpha.json)中主图非零 Alpha 区域为左上 (106, 41) 至右下 (918, 983)，右下端点不计入区域。透明像素 520,024，半透明像素 3,414，四边最大 Alpha 为 0。白底、深色底、棋盘格均已目检，轮廓、短翼及天线完整。另用 app-ui-flow 的 `check_ip.cjs` 验证四张方图，全部通过。

```powershell
$env:NODE_PATH = "$env:TEMP/ah-3d-pilot/node_modules"   # 需有 pngjs 7
node "$HOME/.codex/skills/app-ui-flow/scripts/check_ip.cjs" pilot.png ../04-poses/inspect.png ../04-poses/pause.png ../04-poses/ready.png --edge 4
```

源稿为 Three.js 参数模型。光照和反射采用棚拍近似，不同 GPU 与浏览器版本可能产生微小像素差异。此处仅验证设计资产，未涉及业务授权、后端或真机验收。

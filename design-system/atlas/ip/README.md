# 阿航 · 工作台、依据和交付

[姿态图鉴](poses.png) · [白底、深底和棋盘格](proof.png) · [像素记录](alpha.json)

保留 [Pilot Desk 原模型](../../pilot-desk/02-ip/model.js) 的白色圆角头壳、深蓝面罩、青色双眼、琥珀天线、钴蓝双翼、胸前航向标和原棚拍光源。独立的 [新模型](model.js) 调整头部、眼睛和短翼关节，在同一三维场景中构造道具。三张原图均为 1024 × 1024 透明 PNG，建议按完整方形在浅蓝底以 150–250 px 等比展示。

| 图像 | 姿态与道具 | 适用时刻 |
| --- | --- | --- |
| [欢迎](greet.png) | 眨眼、抬翼、两条招呼线 | 进入工作台，提示从何开始 |
| [检索](search.png) | 视线下移，档案夹、文件和放大镜 | 核对检索条件和证据来源 |
| [交付](deliver.png) | 笑眼、双翼前伸、蓝色封箱 | 已生成且允许查看的文件包 |

角色不代表审核通过、引用可信或已经外发。权限、金额和可操作结果靠正文展示。作装饰时用空替代文本。

## 本地复现

[渲染脚本](render.py) 用本机 Three.js 0.182.0、Playwright、Chromium headless shell 1228、Pillow 和 Windows 微软雅黑运行。三个模型均以 2048 × 2048 WebGL 原生绘制后用浏览器二倍采样输出。脚本通过路由拦截注入本地 JS，渲染时无需联网。若本机位置不同，可按实际情况传入 `--chrome` 与 `--three`。以下命令在本目录运行，首行重建全部图稿，其余只检查已输出图片和更新对照图。

```powershell
python -I -B -X utf8 render.py
python -I -B -X utf8 render.py --check
$env:NODE_PATH = "$env:TEMP/ah-3d-pilot/node_modules"
node "$HOME/.codex/skills/app-ui-flow/scripts/check_ip.cjs" greet.png search.png deliver.png --edge 4
```

三张图均已通过脚本的 RGBA、尺寸和边界检查，四边最大 Alpha 为 0，透明留白最窄 41 px。白底、深蓝底、棋盘格与浅蓝底均已目检。本次只验证静态素材，未验证任何真实业务操作。

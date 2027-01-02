# 商机智航 · Atlas 设计验证

2027-01-02。本次仅新增独立桌面设计和验证材料。[图册](../../../../design-system/atlas/index.html) · [需求覆盖](../../../../design-system/atlas/10-PRD与UI覆盖率检查.md) · [三版截图](three-versions.png) · [默认入口](gallery.png)

## 范围与可复现检查

在完整项目根目录运行以下命令。设计脚本需要 Python、Playwright、Pillow、Chrome、微软雅黑以及本地两版历史资料。压缩包以离线浏览为目的，完整历史基线校验在原项目内执行。

| 命令 | 本次结果 |
|---|---|
| `python -I -B -X utf8 "$HOME/.codex/skills/prd-to-ui-flow/scripts/route.py" --project . --stage design --existing` | 单端 admin-web，桌面工作台 |
| `python -I -B -X utf8 design-system/atlas/prepare.py` | 从原样稿和合成数据构建本地源稿、目录与清单，129 个场景 |
| `python -I -B -X utf8 "$HOME/.codex/skills/prd-to-ui-flow/scripts/check_coverage.py" design-system/atlas --stage plan` | 已映射 12/12 |
| `python -I -B -X utf8 design-system/atlas/render.py` | Chrome 159.0.8154.113，1600 × 1000，DPR 2，CSS 像素导出。[129 个场景检查](audit.json)无报告问题。D04 原稿像素一致 |
| `python -I -B -X utf8 design-system/atlas/proof.py` | [303 份既有文件](baseline.txt)哈希不变，129 张图片互异。[222 个版本入口](gallery-check.json)加载成功，异常为零。搜索、切换、三版入口和 390 px 宽图册抽查通过 |
| `python -I -B -X utf8 "$HOME/.codex/skills/prd-to-ui-flow/scripts/check_coverage.py" design-system/atlas --stage design` | 12/12，129 个文件关联，无待核外链 |
| `python -I -B -X utf8 scripts/check_project.py` | 通过，12 阶段、90 人日、台账 60 项、原设计路线 93 项 |
| `uv run --frozen pytest -q` | 183 passed, 90 skipped in 2.78s。未开启真实 PostgreSQL 测试 |

## 目检与限制

[01–24](contact-1.jpg) · [25–48](contact-2.jpg) · [49–72](contact-3.jpg) · [73–96](contact-4.jpg) · [97–120](contact-5.jpg) · [121–129](contact-6.jpg)

对照检查了桌面排版、遮挡、原样稿、任务进度和角色文本。修复进度分支溢出和重复图。图册与总览分别在两个页面中验证，避免生成缩略图时触发已卸载元素的窗口事件。岗位关键词筛查仅用于发现画面误展示。图册仅浏览静态设计。无后端操作、真实客户、生产数据、真实认证授权或真机业务验收。

不改工程代码、契约、Schema、事件、配置和发布状态。恢复原有工作方式时可直接使用旧图册。若撤回本次增量，保留 atlas/D04.html 与 atlas/D04.png，按新增清单单独归档其余本次图稿与本验证目录，勿整体移除历史资料。

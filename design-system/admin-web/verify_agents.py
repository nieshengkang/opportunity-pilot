"""Browser checks for the five agent review scenes with local fixture data."""

from playwright.sync_api import Locator, Page, expect


def exercise_agents(page: Page, base: str) -> None:
    """Verify the handoffs, evidence, approval boundaries and simulated traces."""
    workspace = page.locator("main")
    dialog = page.locator("dialog[open]")

    def visit(n: int, title: str) -> None:
        page.goto(f"{base}/D{n:02}.html")
        expect(workspace.locator("h1")).to_contain_text(title)

    def control(action: str) -> Locator:
        # The side assistant can offer the same shortcut. Only exercise the task itself.
        return page.locator(f':is(main, dialog[open]) [data-act="{action}"]')

    def click(*actions: str) -> None:
        for action in actions:
            control(action).click()

    def see(value: str) -> None:
        expect(workspace).to_contain_text(value)

    visit(10, "多 Agent 协作")
    click("ops-step:0")
    expect(workspace.locator(".op-detail")).to_contain_text("ACME")
    click("ops-pause")
    see("已暂停")
    expect(control("ops-next")).to_have_count(0)
    click("ops-resume", "ops-fail")
    see("当前步骤超时")
    click("ops-manual")
    see("人工接管")
    click("ops-resume", "ops-next")
    see("3 / 4 步已完成")
    click("ops-next")
    see("已生成草稿")
    see("353,464.00")
    click("ops-tab:1")
    expect(workspace.locator(".op-log")).to_contain_text("模拟调用超时")
    click("ops-restart")
    see("2 / 4 步已完成")

    visit(11, "智能需求分析")
    raw = page.locator("#ana-raw")
    original = raw.input_value()
    click("ana-source:2")
    assert raw.evaluate("el => el.value.slice(el.selectionStart,el.selectionEnd)") == "各园区 80 个"
    click("ana-sample")
    see("待补充 1 项")
    expect(control("ana-apply")).to_have_count(0)
    click("ana-ask")
    expect(dialog).to_contain_text("各需几个读头")
    click("ana-edit")
    raw.fill(original.replace("各园区 80 个", "分别为 79/80/82"))
    see("原话有改动")
    click("ana-parse")
    see("输入有冲突")
    expect(control("ana-apply")).to_be_disabled()
    raw.fill(original.replace("各园区 80 个", "分别为 79/80/81"))
    click("ana-parse", "ana-apply", "ana-confirm")
    expect(workspace.locator("#site2")).to_have_value("81")
    see("共需 13 台控制器")

    visit(12, "智能方案生成")
    see("12 台")
    expect(control("ana-quote")).to_be_disabled()
    for doc, location in enumerate(("第 4 页第 2 段", "第 2 页第 3 段")):
        citations = control(f"ana-paper:{doc}")
        assert citations.count() == (3 if doc == 0 else 2)
        for citation in citations.all():
            citation.click()
            expect(dialog).to_contain_text(location)
            page.keyboard.press("Escape")
    click("ana-check:0", "ana-stale")
    see("引用来源已失效")
    expect(control("ana-quote")).to_have_count(0)
    click("ana-restore")
    see("已核对 0 / 4 项")
    click("ana-check:0", "ana-generate", "ana-regenerate")
    see("方案草稿 V2")
    see("已核对 0 / 4 项")
    for index in range(4):
        click(f"ana-check:{index}")
    see("已核对 4 / 4 项")
    click("ana-quote")
    expect(workspace.locator("#rate")).to_have_value("8")
    see("353,464.00")

    visit(14, "企业知识库")
    see("间接依赖")
    click("ops-toggle")
    see("依赖未知")
    see("本项目仍保留该项")
    click("ops-doc:1")
    expect(workspace.locator(".op-quote")).to_contain_text("安装调试按整个项目计一次")
    click("ops-kb:2", "ops-request")
    see("不可自审")
    expect(control("ops-accept")).to_have_count(0)
    click("ops-role", "ops-deny", "ops-decide:deny")
    see("已驳回")
    click("ops-request", "ops-role", "ops-accept")
    page.keyboard.press("Escape")
    see("待审核")
    click("ops-accept", "ops-decide:accept")
    see("未发布 K2")
    see("K1 当前版本")

    visit(15, "运行与评测")
    rows = workspace.locator(".op-rows tbody tr")
    expect(rows).to_have_count(5)
    click("ops-trace:3")
    see("客户原话已隐藏")
    click("ops-filter")
    expect(rows).to_have_count(1)
    see("R-1046")
    see("未调用模型")
    click("ops-runs:1", "ops-eval:1")
    see("追问园区分布")
    click("ops-filter")
    expect(rows).to_have_count(1)
    expect(rows).to_contain_text("C09")
    see("仍然推断依赖")
    click("ops-inspect")
    expect(workspace.locator("h1")).to_contain_text("企业知识库")
    see("K2 预览 · 依赖未知")
    print("D10–D12 and D14–D15 interaction checks passed")

"""Exercise the eight review prototypes without starting the business API."""

import argparse
from pathlib import Path

from playwright.sync_api import Page, expect, sync_playwright

ROOT = Path(__file__).resolve().parent
SCENES = (
    "角色与权限",
    "三园区门禁项目",
    "需求确认",
    "方案报价",
    "版本比较",
    "审批待办",
    "交付中心",
    "销售工作台",
)


def exercise(page: Page, base: str) -> None:
    def visit(n: int) -> None:
        page.goto(f"{base}/D0{n}.html")
        expect(page.locator("h1")).to_contain_text(SCENES[n - 1])

    def control(action: str):
        return page.locator(f'[data-act="{action}"]').last

    def click(*actions: str) -> None:
        for action in actions:
            control(action).click()

    def see(text: str) -> None:
        expect(page.locator("body")).to_contain_text(text)

    visit(1)
    for role in range(5):
        click(f"role:{role}", "inspect")
        expect(page.locator("dialog")).to_contain_text("404" if role else "200")
        page.keyboard.press("Escape")
        expect(control("inspect")).to_be_focused()
    click("role:5")
    see("暂无可见商机")
    for field in ("ACME", "OP-001", "360,000.00"):
        expect(page.locator("body")).not_to_contain_text(field)

    visit(2)
    for stage in range(5):
        click(f"stage:{stage}")
        expect(control(f"stage:{stage}")).to_have_attribute("aria-pressed", "true")

    visit(3)
    click("missing")
    expect(control("confirm")).to_be_disabled()
    page.locator("nav [data-act='go:4']").click()
    see("需求尚未确认")
    click("go:3")
    for i, qty in enumerate(("79", "80", "81")):
        page.locator(f"#site{i}").fill(qty)
    see("共需 13 台控制器")
    click("confirm")
    see("C 区 5 台")

    visit(4)
    see("353,464.00")
    click("rate:5")
    see("364,990.00")
    expect(control("submit")).to_be_disabled()
    click("rate:10")
    see("345,780.00")
    page.locator("#rate").fill("10.01")
    expect(control("submit")).to_be_disabled()
    click("rate:8", "sources")
    see("D1@2")
    page.keyboard.press("Escape")
    click("submit", "send")
    see("技术审核")
    click("approve", "agree")
    expect(control("approve")).to_have_count(0)
    page.locator("nav [data-act='go:7']").click()
    see("当前版本不可交付")
    click("go:6")
    page.locator(".reviewer").nth(1).click()
    click("approve", "agree", "go:7")
    see("0 份交付包")
    click("pack")
    page.keyboard.press("Escape")
    see("0 份交付包")
    click("pack", "generate")
    see("1 份交付包")
    expect(control("pack")).to_have_count(0)
    click("revoke")
    expect(control("take")).to_be_disabled()
    click("revoke", "take")
    see("未下载实际文件")

    visit(5)
    click("stale")
    see("V1 与当前 V2 不一致")
    page.keyboard.press("Escape")
    click("restore", "doRestore")
    see("V3 · 报价草稿")

    visit(6)
    click("actor:1", "reject", "deny")
    see("请填写驳回理由")
    page.locator("#reason").fill("需调整折扣")
    click("deny")
    see("本轮已关闭")
    click("revise", "doRevise")
    see("V2 · 报价草稿")
    click("submit", "send")
    see("0 / 2")

    visit(7)
    for index in range(4):
        click(f"preview:{index}")
        see("仅展示样例内容")
        page.keyboard.press("Escape")
    click("revoke")
    expect(control("pack")).to_be_disabled()

    visit(8)
    click("check:0", "filter:todo")
    expect(page.locator(".check")).to_have_count(9)
    click("visit:9")
    see("未发布知识版本")
    click("roles")
    see("pm_1")
    expect(control("role:3")).to_have_attribute("aria-pressed", "true")
    print("D01–D08 interaction checks passed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", help="Optional path to Chromium")
    parser.add_argument("--url", help="Loopback URL of the project canvas")
    parser.add_argument("--capture", action="store_true", help="Refresh the eight PNG previews")
    args = parser.parse_args()
    base = ROOT.as_uri()
    if args.url:
        import re

        if not re.fullmatch(r"http://127\.0\.0\.1:\d{1,5}/?", args.url):
            parser.error("Only the local project canvas is supported")
        base = args.url.rstrip("/") + "/file/design-system/admin-web"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.browser, headless=True)
        print("Chromium", browser.version)
        page = browser.new_page()
        page.set_default_timeout(3500)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        for width, height in ((390, 844), (960, 640), (1280, 720), (1440, 864)):
            page.set_viewport_size({"width": width, "height": height})
            for i, title in enumerate(SCENES, 1):
                page.goto(f"{base}/D0{i}.html")
                expect(page.locator("h1")).to_contain_text(title)
                if args.capture and width == 1440:
                    assert page.evaluate("document.body.scrollHeight<=innerHeight")
                    page.screenshot(path=ROOT / f"D0{i}.png")
                for _ in range(2):
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), (
                        width,
                        title,
                    )
                    page.locator('[data-act="theme"]').click()
            print(width, "px, light and dark, 8 pages")
        exercise(page, base)
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    main()

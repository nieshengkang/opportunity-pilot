"""Verify the sales journey and role-specific projections using the portable HTML alone."""

import json
import os
import shutil
import tempfile
import zipfile
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parents[2] / "planning/progress/2027-01-01/pilot-desk-map"
CHROME = os.getenv(
    "CHROME_PATH", str(Path(os.environ["LOCALAPPDATA"]) / "Google/Chrome/Application/chrome.exe")
)


def verify(p, url):
    p.set_default_timeout(4200)
    failures = []
    passed = []
    p.on("pageerror", lambda e: failures.append(str(e)))
    p.on("request", lambda r: failures.append(r.url) if r.url.startswith("http") else None)

    def click(*keys):
        for k in keys:
            parent = "dialog " if p.locator("dialog[open]").count() else ""
            p.locator(f'{parent}[data-act="{k}"]:visible').first.click()

    def start(scene):
        p.goto(url + "?scene=" + scene)
        p.wait_for_selector("main h1")

    def body():
        return p.locator("body").inner_text()

    def current(text):
        assert text in p.locator(".trace-now").inner_text(), (text, body()[:400])

    def snap(name):
        p.screenshot(path=EVIDENCE / (name + ".png"), animations="disabled", full_page=True)

    def ok(name):
        assert not failures, failures
        passed.append(name)
        print("PASS", name, flush=True)

    def pending(*keys):
        assert p.locator(".stage.is-waiting").evaluate_all(
            "els=>els.map(el=>el.dataset.step)"
        ) == list(keys)

    def motions():
        return p.locator(".trace-map").evaluate(
            "el=>el.getAnimations({subtree:true}).map(a=>a.animationName).filter(Boolean).sort()"
        )

    start("D26")
    pending("fin")
    assert motions() == []
    p.emulate_media(reduced_motion="no-preference")
    assert motions() == ["routeFlow", "stageBeacon", "stageHalo"]
    first = p.locator(".path-light").evaluate("e=>getComputedStyle(e).strokeDashoffset")
    p.wait_for_function(
        "v => getComputedStyle(document.querySelector('.path-light')).strokeDashoffset !== v",
        arg=first,
        timeout=5000,
    )
    click("progress-motion")
    assert motions() == []
    click("progress-motion")
    assert "stageHalo" in motions()
    p.emulate_media(reduced_motion="reduce")
    assert motions() == []
    tip = p.locator("#stage-pop")
    p.locator("[data-step=fin]").hover()
    assert "353,464.00" in tip.inner_text() and "预算内" in tip.inner_text()
    snap("hover-finance")
    p.keyboard.press("Escape")
    assert not tip.is_visible()
    p.mouse.move(0, 0)
    p.locator("[data-step=register]").focus()
    p.keyboard.press("Tab")
    assert "读头总数" in tip.inner_text()
    p.keyboard.press("Escape")
    click("progress-node-plan")
    assert "知识版本" in p.locator("#stage-detail").inner_text()
    click("progress-board")
    p.set_viewport_size({"width": 1010, "height": 690})
    p.wait_for_timeout(250)
    assert p.locator(".board-mode").count() == 1
    p.mouse.move(0, 0)
    snap("expanded")
    click("progress-node-confirm")
    assert "读头总数" in p.locator("dialog").inner_text()
    p.mouse.move(0, 0)
    p.keyboard.press("Escape")
    p.keyboard.press("Escape")
    assert not p.locator(".board-mode").count()
    p.set_viewport_size({"width": 1440, "height": 1000})
    ok("Role pulse, moving link, pause, reduced motion, hover, keyboard, pin and large map")
    start("D26")
    current("等待财务审核")
    assert p.locator(".stage").count() == 11 and p.locator(".path").count() == 12
    # Horizontal SVG lines have a zero-height geometric box despite their wide stroke.
    edge = p.locator("g[data-act=progress-edge-1]").bounding_box()
    p.mouse.click(edge["x"] + edge["width"] / 2, edge["y"] + edge["height"] / 2)
    assert "必要字段" in body()
    p.locator("g[data-act=progress-edge-5]").press("Enter")
    assert "流转条件" in body() and "是否需要财务" in body()
    click("progress-filter", "progress-in", "progress-in")
    assert p.locator(".path.faded").count() > 0
    box = p.locator(".trace-viewport").bounding_box()
    p.mouse.move(box["x"] + 22, box["y"] + box["height"] * 0.72)
    p.mouse.down()
    p.mouse.move(box["x"] + 112, box["y"] + box["height"] * 0.72, steps=6)
    p.mouse.up()
    assert p.evaluate("progressView.x>0")
    click("progress-fit", "progress-locate")
    assert p.evaluate("progressView.x===0 && progressView.zoom===1")
    click("as-tech_1")
    current("本人已同意")
    pending("resolve")
    p.locator("[data-step=price]").hover()
    assert "353,464" not in tip.inner_text() and "预算内" not in tip.inner_text()
    assert all(k not in body() for k in ("353,464", "360,000", "客户原话"))
    click("as-fin_1")
    current("待我审核")
    pending("fin")
    p.locator("[data-step=plan]").hover()
    assert "读头总数" not in tip.inner_text() and "控制器" not in tip.inner_text()
    assert "已同意" not in body() and "D1@2" not in body()
    click("go6", "reject")
    p.locator("dialog textarea").fill("请按最新优惠重新核价")
    click("okReject", "go26", "as-sales_1")
    current("已驳回")
    pending("price")
    assert p.locator(".route-return.is-flowing").count() == 1
    assert "请按最新优惠重新核价" in body()
    click("progress-node-resolve", "go13", "trial10", "revise")
    p.locator("dialog textarea").fill("调整到优惠 10%")
    click("okRevise", "go26")
    current("待销售送审")
    assert "已同意" not in body() and "历史版本" in body()
    click("as-fin_1")
    current("暂无本轮受派任务")
    assert "OP-001" not in body() and "345,780" not in body()
    click("as-sales_1", "go4", "submit", "okSubmit", "go26")
    current("等待技术与财务审核")
    assert "已同意 0 / 2" in body()
    ok(
        "Click and keyboard paths, zoom, pan, local edges, "
        "reviewer privacy, rejection and V2 approval reset"
    )

    start("D17")
    click("acc-fill", "acc-create", "go26")
    current("待确认")
    click("go19", "acc-example", "acc-confirm", "go26")
    current("待生成")
    click("plan", "stale", "go26")
    current("依据失效")
    click("go12", "stale")
    for i in range(4):
        p.locator(f"[name=check{i}]").check()
    click("go26")
    current("待生成报价")
    click("go12", "createQuote", "trial10", "revise")
    p.locator("dialog textarea").fill("改用 10% 折扣")
    click("okRevise", "go4", "submit", "okSubmit", "go26")
    current("等待技术与财务审核")
    assert "OP-003" in body() and "报价 V2" in body()
    pending("tech", "fin")
    p.emulate_media(reduced_motion="no-preference")
    assert motions().count("stageHalo") == 2
    p.emulate_media(reduced_motion="reduce")
    snap("new-review")
    click("progress-node-fin", "progress-take-fin_1", "approve", "okApprove", "go26")
    current("本人已同意")
    click("as-sales_1")
    current("等待技术审核")
    pending("tech")
    p.select_option("[name=progressDeal]", "OP-001")
    current("待销售送审")
    p.select_option("[name=progressDeal]", "OP-003")
    current("等待技术审核")
    click("progress-take-tech_1", "approve", "okApprove", "go26")
    current("待销售申请")
    pending("apply")
    assert "345,780" not in body()
    click("as-sales_1", "go7", "deliver", "okDeliver", "go26")
    current("可取件")
    click("go24", "task-preview-1")
    assert "OP-003" in p.locator("dialog").inner_text()
    click("close")
    with p.expect_download() as download:
        click("download")
    assert download.value.suggested_filename == "DEMO-OP-003-V2.zip"
    with zipfile.ZipFile(download.value.path()) as z:
        assert json.loads(z.read("manifest.json"))["amount"] == "345,780.00"
    click("go26")
    current("已发起下载")
    pending()
    snap("new-delivered")
    click("go7", "revoke", "go26")
    current("权限已撤销")
    assert not p.locator("#stage-detail [data-act=go24]").count()
    click("as-fin_1")
    current("已交付")
    assert "权限已撤销" not in body() and "已发起下载" not in body()
    ok(
        "OP-003 creation to V2 ZIP, finance first, project switch, "
        "approval, preview, download and revoke"
    )

    start("D16")
    click("acc-progress-OP-002")
    current("待确认")
    click("go16", "acc-progress-OP-001")
    current("待销售送审")
    click("as-tech_1")
    current("暂无本轮受派任务")
    assert "OP-001" not in body()
    for role in ("pm_1", "curator_1", "sales_2"):
        click("roles", "as-" + role)
        current("流程说明")
        assert "OP-00" not in body() and "ACME" not in body()
    start("expired")
    click("go26")
    current("已过期")
    start("generationFailed")
    click("go26")
    current("生成失败")
    click("go7", "retryPackage", "go26")
    current("可取件")
    ok("Account progress links, unassigned and cross-tenant users, expiry and retry")

    start("trackFin")
    for w, h in ((1440, 1000), (1280, 800), (1024, 768), (390, 844)):
        p.set_viewport_size({"width": w, "height": h})
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if w > 900:
            assert p.evaluate("""() => {
                const a=document.querySelector('.trace-viewport').getBoundingClientRect();
                return [...document.querySelectorAll('.stage')].every(el=>{
                    const b=el.getBoundingClientRect();
                    return b.left>=a.left && b.right<=a.right && b.top>=a.top && b.bottom<=a.bottom
                })
            }""")
        else:
            click("progress-node-fin")
            assert "含税金额" in p.locator("dialog").inner_text()
            snap("progress-mobile")
            click("go6")
            assert "含税总额" in body() and "D1@2" not in body()
    ok("Chart fits three desktop sizes, phone task navigation and no external requests")
    return {
        "browser": p.context.browser.version,
        "mode": "offline portable synthetic data",
        "passed": passed,
        "errors": failures,
    }


if __name__ == "__main__":
    EVIDENCE.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as driver:
        file = Path(tmp) / "pilot.html"
        shutil.copy(HERE.parent / "pilot.html", file)
        browser = driver.chromium.launch(executable_path=CHROME)
        page = browser.new_page(
            viewport={"width": 1440, "height": 1000}, offline=True, reduced_motion="reduce"
        )
        result = verify(page, file.as_uri())
        browser.close()
    (EVIDENCE / "progress.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False), "utf-8"
    )

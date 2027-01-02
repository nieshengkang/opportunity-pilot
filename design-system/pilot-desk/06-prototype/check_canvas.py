"""Exercise the real loopback design center without changing its browser sandbox."""

import csv
import json
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[3]
HERE = ROOT / "planning/progress/2027-01-01/pilot-desk-map"
CHROME = os.getenv(
    "CHROME_PATH", str(Path(os.environ["LOCALAPPDATA"]) / "Google/Chrome/Application/chrome.exe")
)
status = json.loads(
    subprocess.check_output([sys.executable, "scripts/canvas_panel.py", "status"], cwd=ROOT)
)
assert status["active"] and urlparse(status["url"]).hostname == "127.0.0.1"
url = status["url"] + "#studio/design"
rows = list(csv.DictReader((ROOT / "planning/UI_ROUTES.csv").open(encoding="utf-8-sig")))
issues = []
captures = {}


def watch(p):
    p.on("pageerror", lambda e: issues.append(str(e)))
    p.on(
        "response",
        lambda r: issues.append(str(r.status) + " " + r.url) if r.status >= 400 else None,
    )


def click(p, *actions):
    for a in actions:
        scope = "dialog " if p.locator("dialog[open]").count() else ""
        p.locator(scope + '[data-act="' + a + '"]:visible').first.click()


with sync_playwright() as w:
    b = w.chromium.launch(executable_path=CHROME)
    c = b.new_context(viewport={"width": 1440, "height": 1050}, reduced_motion="reduce")
    c.set_default_timeout(6000)
    c.on("page", watch)
    p = c.new_page()
    p.goto(url)
    p.wait_for_selector("#designSelect")
    assert p.locator("#designSelect option").count() == 15
    for i in range(1, 16):
        key = f"D{i:02d}"
        p.select_option("#designSelect", key)
        assert p.locator("article").evaluate_all("els=>els.map(el=>el.dataset.route)") == [
            "UI-" + key,
            "UI-PILOT-" + key,
        ]
    p.select_option("#designSelect", "D04")
    p.evaluate("async()=>Promise.all([...document.images].map(i=>i.decode()))")
    p.locator("#view").scroll_into_view_if_needed()
    p.evaluate("scrollTo(0,document.querySelector('#view').getBoundingClientRect().top+scrollY-76)")
    captures["compare.png"] = p.screenshot()
    for entry in ("track", "start"):
        with p.expect_popup() as tab:
            p.locator("[data-design-" + entry + "]").click()
        x = tab.value
        x.wait_for_selector("main .wrap h1")
        if entry == "track":
            assert "等待财务审核" in x.locator(".trace-now").inner_text()
            assert x.locator(".stage").count() == 11
            x.locator("[data-step=fin]").hover()
            x.locator("#stage-pop").wait_for()
            assert "预算内" in x.locator("#stage-pop").inner_text()
            captures["live-hover.png"] = x.screenshot(animations="disabled")
            x.mouse.move(0, 0)
            x.keyboard.press("Escape")
            click(x, "as-tech_1")
            assert "本人已同意" in x.locator(".trace-now").inner_text()
            assert "353,464" not in x.locator("body").inner_text()
            click(x, "as-fin_1", "go6", "approve", "okApprove", "go26", "as-sales_1")
            assert "待销售申请" in x.locator(".trace-now").inner_text()
        else:
            click(x, "acc-fill", "acc-create", "acc-example", "acc-confirm", "plan")
            for j in range(4):
                x.locator("[name=check" + str(j) + "]").check()
            click(
                x,
                "createQuote",
                "submit",
                "okSubmit",
                "go26",
                "progress-take-tech_1",
                "approve",
                "okApprove",
                "go26",
                "as-sales_1",
            )
            assert "OP-003" in x.locator(".subtitle").inner_text()
            assert "等待财务审核" in x.locator(".trace-now").inner_text()
            captures["live-progress.png"] = x.screenshot(animations="disabled")
            click(
                x,
                "progress-take-fin_1",
                "approve",
                "okApprove",
                "as-sales_1",
                "deliver",
                "okDeliver",
                "go24",
                "task-preview-0",
            )
            assert "OP-003" in x.locator("dialog").inner_text()
            click(x, "close", "download")
            assert "受限预览" in x.locator("dialog").inner_text()
        x.close()
    print("PASS progress and new-deal entry, three roles, restricted file preview", flush=True)
    for i, route in enumerate(("UI-D04", "UI-PILOT-D04")):
        # The live watcher can refresh the design center between exercises.
        p.select_option("#designSelect", "D04")
        with p.expect_popup() as tab:
            p.locator(f'article[data-route="{route}"] .design-launch').click()
        x = tab.value
        x.wait_for_load_state()
        if not i:
            click(x, "rates", "rate:5")
            assert "364,990" in x.locator("body").inner_text()
        else:
            click(x, "trial10")
            assert "345,780" in x.locator("body").inner_text()
            click(
                x,
                "go4",
                "submit",
                "okSubmit",
                "roles",
                "as-tech_1",
                "approve",
                "okApprove",
                "roles",
                "as-fin_1",
                "approve",
                "okApprove",
                "roles",
                "as-sales_1",
                "deliver",
                "okDeliver",
                "go24",
                "task-preview-0",
            )
            assert "353,464" in x.locator("dialog").inner_text()
            click(x, "close", "download")
            assert "受限预览" in x.locator("dialog").inner_text()
        x.close()
    print("PASS 15 paired routes, both popups and approval chain", flush=True)
    for edition, count in [("old", 15), ("new", 26), ("states", 52), ("all", len(rows))]:
        p.click('[data-design-edition="' + edition + '"]')
        assert p.locator("article").count() == count
        if edition == "new":
            p.fill("#textFilter", "D17")
            assert p.locator("article").count() == 1
            p.fill("#textFilter", "")
        if edition == "states":
            counts = []
            for group in ("sales", "review", "delivery", "agent"):
                p.click('[data-design-group="' + group + '"]')
                counts.append(p.locator("article").count())
            assert min(counts) > 0 and sum(counts) == 52
    p.evaluate("async()=>Promise.all([...document.images].map(i=>i.decode()))")
    cards = p.locator("article").evaluate_all(
        "els=>els.map(el=>[el.dataset.route,el.querySelector('.design-launch').href,el.querySelector('img').naturalWidth])"
    )
    assert all(x[2] > 0 for x in cards)
    assert {x[0] for x in cards} == {r["id"] for r in rows}
    print("PASS filters, route IDs and loaded thumbnails", len(cards), flush=True)
    x = c.new_page()
    x.on("requestfailed", lambda r: print("Failed resource", r.url, r.failure, flush=True))
    for code, href, _width in cards:
        resp = x.goto(href)
        assert resp.ok and "sandbox allow-scripts" in resp.headers["content-security-policy"], code
        if code.startswith("UI-PILOT-"):
            x.wait_for_selector("main .wrap h1", state="attached")
        x.evaluate("async()=>Promise.all([...document.images].map(i=>i.decode()))")
        if code.startswith("UI-PILOT-"):
            assert x.evaluate("window.sceneReady && !window.sceneError"), (
                code,
                issues[:4],
                x.locator("body").inner_text()[:200],
            )
            assert x.evaluate("scene.toUpperCase()") == code[9:], code
        else:
            assert len(x.locator("body").inner_text()) > 80, code
        if code == "UI-PILOT-D15":
            click(x, "op-tests", "op-filter")
            assert "C09" in x.locator("body").inner_text()
        if code == "UI-PILOT-D16":
            click(x, "go17", "acc-fill", "acc-create", "acc-example", "acc-save", "acc-confirm")
            assert "已确认" in x.locator("body").inner_text()
        assert not issues, (code, issues[:3])
    print("PASS live routes", len(cards), flush=True)
    x.goto((ROOT / "docs/diagram/研发全景.html").as_uri() + "#studio/design")
    assert x.locator("article").count() == 2
    x.click("[data-design-edition=new]")
    assert x.locator("article").count() == 26
    assert not issues, issues
    b.close()
for path, blob in captures.items():
    (HERE / path).write_bytes(blob)
(HERE / "canvas.json").write_text(
    json.dumps(
        dict(
            pairs=15,
            original=15,
            primary=26,
            states=52,
            loaded=len(cards),
            errors=issues,
            context="local watcher and file snapshot, synthetic data",
        ),
        indent=2,
    ),
    "utf-8",
)

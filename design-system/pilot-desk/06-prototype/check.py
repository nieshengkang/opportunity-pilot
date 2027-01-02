"""Offline QA and same-source captures. Run from any directory with Python and Playwright."""

import io
import json
import os
import shutil
import tempfile
import zipfile
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT.parents[1] / "planning/progress/2027-01-01/pilot-desk-map"
EVIDENCE.mkdir(exist_ok=True, parents=True)
CHROME = os.getenv(
    "CHROME_PATH", str(Path(os.environ["LOCALAPPDATA"]) / "Google/Chrome/Application/chrome.exe")
)
catalog = json.loads((ROOT / "06-prototype/catalog.json").read_text("utf-8"))
MAIN = [x[0] for x in catalog["primary"]]
STATES = [x[0] for x in catalog["states"]]
URL = (ROOT / "06-prototype/index.html").as_uri()


def capture(p, dest):
    p.evaluate(
        "async()=>{await document.fonts.ready;"
        "await Promise.all([...document.images].map(x=>x.decode()))}"
    )
    p.screenshot(path=str(dest), animations="disabled", full_page=False)
    assert Image.open(dest).size == (1440, 1000)


def board(folder, scenes, cols, width, filename):
    height = round(width * 1000 / 1440)
    gap = 18
    out = Image.new(
        "RGB",
        ((width + gap) * cols + gap, (height + gap) * ((len(scenes) + cols - 1) // cols) + gap),
        "#dbe2ef",
    )
    for i, name in enumerate(scenes):
        with Image.open(folder / (name + ".png")) as shot:
            out.paste(
                shot.resize((width, height), Image.Resampling.LANCZOS),
                (gap + i % cols * (width + gap), gap + i // cols * (height + gap)),
            )
    out.save(folder / filename, quality=94, subsampling=0)


def exercise(p, dest):
    p.set_default_timeout(3800)
    report = []
    errors = []
    p.on("pageerror", lambda err: errors.append(str(err)))
    p.on("request", lambda r: errors.append(r.url[:40]) if r.url.startswith("http") else None)

    def open_scene(scene):
        p.goto(URL + "?scene=" + scene)
        p.wait_for_function("window.sceneReady")
        assert not p.evaluate("window.sceneError")

    def click(*actions):
        for a in actions:
            p.locator('[data-act="' + a + '"]:visible').first.click()

    def role(r):
        click("roles")
        p.locator(f'dialog [data-act="as-{r}"]').click()

    def body():
        return p.locator("body").inner_text()

    def has(*terms):
        for t in terms:
            assert t in body(), (p.url, t, body()[:600])

    def check(label):
        assert not errors, errors
        print("PASS", label, flush=True)
        report.append(label)

    p.goto((ROOT / "03-system/index.html").as_uri())
    assert p.locator(".samples > div").count() == 8
    p.screenshot(path=ROOT / "03-system/components.png", full_page=True)
    check("component preview with 8 states")
    dimensions = {}
    for name, scenes in [("01-screens", MAIN), ("05-states", STATES)]:
        folder = ROOT / name
        for scene in scenes:
            is_map = scene == "D26" or scene.startswith("track")
            p.emulate_media(reduced_motion="no-preference" if is_map else "reduce")
            p.goto((folder / (scene + ".html")).as_uri())
            p.wait_for_function("window.sceneReady")
            assert p.evaluate("scene") == scene
            assert not p.evaluate("window.sceneError"), scene
            if scene in MAIN:
                assert p.evaluate("page") == int(scene[1:])
            capture(p, folder / (scene + ".png"))
            dimensions[scene] = p.evaluate("[document.body.scrollWidth,document.body.scrollHeight]")
        board(folder, scenes, 5 if name.startswith("01") else 4, 420, "overview.jpg")
        board(folder, scenes, 1, 1440, "long.jpg")
        check(name + " " + str(len(scenes)) + " scenes @1440x1000")
    p.emulate_media(reduced_motion="reduce")
    open_scene("D09")
    click("match", "cancelMatch")
    assert not p.locator('[data-act="go11"]').count()
    click("match", "go11", "go3", "confirmReq", "go4")
    has("353,464.00", "6,536.00", "40,664.00")
    click("preview")
    p.keyboard.press("Escape")
    assert p.evaluate("document.activeElement.dataset.act") == "preview"
    click("submit", "okSubmit")
    has("待审批", "技术审核", "财务审核")
    role("tech_1")
    has("D1@2", "控制器合计")
    assert all(k not in body() for k in ["353,464", "含税", "折扣", "预算", "客户原话"])
    click("approve", "okApprove")
    assert not p.locator('[data-act="approve"]').count()
    role("sales_1")
    click("go7")
    has("0 个")
    assert not p.locator('[data-act="deliver"]').count()
    role("fin_1")
    has("353,464", "40,664")
    assert all(k not in body() for k in ["园区 A", "D1@2", "容量", "客户原话"])
    click("approve", "okApprove")
    role("sales_1")
    has("已批准", "0 个")
    click("deliver", "okDeliver")
    has("已交付", "1 个")
    with p.expect_download() as download:
        click("download")
    with zipfile.ZipFile(io.BytesIO(download.value.path().read_bytes())) as z:
        assert sorted(z.namelist()) == [
            "citations.csv",
            "manifest.json",
            "proposal.html",
            "quote.html",
        ]
        assert b"353,464.00" in z.read("quote.html")
        assert json.loads(z.read("manifest.json"))["amount"] == "353,464.00"
        assert b"D1@2" in z.read("citations.csv")
        assert all(b"tech_1" not in z.read(n) for n in z.namelist())
    click("revoke")
    assert p.locator('[data-act="download"]').is_disabled()
    click("revoke")
    assert p.locator('[data-act="download"]').is_enabled()
    check(
        "D09 to dual manual review, field isolation, "
        "one local ZIP / four entries, revoke and restore"
    )
    open_scene("missing")
    click("confirmReq")
    has("不可假设均分")
    for i, n in enumerate([79, 80, 81]):
        p.locator("[name=site" + str(i) + "]").fill(str(n))
    has("13 台")
    click("confirmReq")
    assert p.locator('[data-act="go4"].primary').is_disabled()
    for i in range(4):
        p.locator("[name=check" + str(i) + "]").check()
    click("go4")
    has("13 台", "358,246.16")
    open_scene("evidence")
    click("stale")
    has("0 / 4")
    check("C03 missing, uneven 79/80/81 capacity, restore evidence and recheck")
    open_scene("D13")
    has("345,780.00")
    click("trial5")
    has("364,990.00", "4,990.00")
    click("revise")
    p.locator("textarea").fill("预算检查")
    click("okRevise", "go4")
    assert p.locator('[data-act="submit"]').is_disabled()
    click("go13")
    p.locator('[name="trial"]').fill("10.01")
    click("recalc")
    has("未生成报价")
    assert not p.locator("table").count()
    click("undo")
    has("364,990.00")
    check("5% over budget blocked, 8% and 10% math, 10.01% no quote, undo")
    open_scene("D06")
    click("approve", "okApprove")
    role("fin_1")
    click("reject", "okReject")
    has("请填写")
    p.locator("textarea").fill("需调整折扣")
    click("okReject")
    role("sales_1")
    has("需调整折扣")
    click("go13", "trial10", "revise")
    p.locator("textarea").fill("调整折扣")
    click("okRevise", "late")
    has("旧回调已拦截")
    click("close", "go4")
    has("V2 草稿", "345,780.00")
    click("submit", "okSubmit")
    role("tech_1")
    click("expire")
    role("sales_1")
    click("go7")
    has("已过期")
    assert not p.locator('[data-act="deliver"]').count()
    role("sales_2")
    has("未找到可见商机")
    assert all(k not in body() for k in ["OP-001", "ACME", "353,464", "园区", "审批人"])
    p.keyboard.press("Control+k")
    p.locator("[name=query]").fill("D04")
    has("未找到匹配页面")
    click("clear")
    p.keyboard.press("Escape")
    check("C04, C06, C07 reject, V2 reset, stale event, expiry, tenant and search isolation")
    open_scene("D16")
    click("go17", "acc-create")
    has("填写错误")
    click("acc-fill", "acc-create")
    has("OP-003")
    click("acc-example", "acc-save", "acc-confirm")
    has("已确认")
    assert p.locator('[name="acc-discount_requested"]').input_value() == "8"
    click("acc-history", "go2")
    has("OP-001")
    open_scene("acctEmpty")
    click("acc-clear")
    has("OP-001")
    check("W01-W07 account, form validation, history, draft and confirmation")
    open_scene("D20")
    click("op-absent", "op-all", "op-hit1", "op-source")
    has("D2@1")
    click("close", "go12")
    open_scene("D21")
    click("op-unknown", "op-known", "op-review")
    has("企业知识库")
    open_scene("D22")
    click("op-disconnect", "op-retryFail", "op-reconnect", "op-duplicate")
    has("已恢复", "4 条", "2 条")
    check("D20-D22 authorized sources, impact preview, disconnect and replay")
    open_scene("D23")
    click("go6", "approve", "okApprove", "task-duplicate", "task-filter-ALL", "task-history-1")
    has("仅供查阅", "无法再次决定")
    click("close")
    has("重复决定已忽略")
    for initial in ["generationFailed", "uncertain"]:
        open_scene(initial)
        click("retryPackage", "go24")
        has("已生成 4 件")
    for i, filename in enumerate(["quote.html", "proposal.html", "citations.csv", "manifest.json"]):
        click("task-preview-" + str(i))
        assert filename in p.locator("dialog").inner_text()
        with p.expect_download() as item:
            p.locator("dialog [data-act^=task-download]").click()
        assert item.value.suggested_filename == filename
        assert item.value.path().stat().st_size > 0
    open_scene("deniedFile")
    assert not p.locator("[data-act^=task-download]").count()
    open_scene("D25")
    click("task-error-version_mismatch")
    has("版本已变化")
    click("task-error-quote_expired")
    has("报价已过有效期")
    check("D23-D25 duplicate callback, read-only history, retry, files, access and errors")
    open_scene("D10")
    click("op-timeout", "op-manual", "op-resume", "op-next", "op-next", "op-reset")
    open_scene("D14")
    click("op-k2", "op-validate", "op-request")
    role("curator_1")
    click("op-accept", "op-build", "op-tested", "op-release", "op-verify", "op-rollback")
    has("K1")
    open_scene("D15")
    click("op-filter")
    has("R-1046")
    click("op-tests", "op-filter")
    has("C09")
    p.reload()
    has("C09", "显示全部")
    check("D10 timeout recovery, D14 separate review and rollback, D15 filtered URL reload")
    for width in [1280, 390]:
        p.set_viewport_size({"width": width, "height": 840})
        for scene in MAIN + STATES:
            open_scene(scene)
            assert p.evaluate("document.documentElement.scrollWidth<=innerWidth"), (scene, width)
            if scene == "D04":
                assert p.evaluate(
                    "document.querySelector('.steps .chosen')"
                    ".getBoundingClientRect().right<=innerWidth"
                )
                assert p.evaluate(
                    "document.querySelector('.money').parentElement.scrollWidth<=document.querySelector('.money').parentElement.clientWidth"
                )
                p.screenshot(path=dest / f"quote-{width}.png", full_page=True)
        check(f"{width}px / {len(MAIN + STATES)} scenes, page width and quote columns")
    open_scene("D04")
    click("help")
    assert p.evaluate("getComputedStyle(document.querySelector('dialog')).animationName") == "none"
    click("close", "menu", "go3")
    has("园区 A")
    check("reduced motion, narrow menu")
    p.set_viewport_size({"width": 1440, "height": 1000})
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "pilot.html"
        shutil.copy(ROOT / "pilot.html", f)
        p.goto(f.as_uri())
        has("353,464.00")
        assert p.evaluate("[...document.images].every(x=>x.complete&&x.naturalWidth)")
        click("trial10", "trial5")
        has("4,990.00")
        check("single file copied alone, offline assets, trial")
    return {
        "browser": p.context.browser.version,
        "scope": "local synthetic prototype, offline, no product endpoints",
        "passed": report,
        "bodySize": dimensions,
        "errors": errors,
    }


if __name__ == "__main__":
    with sync_playwright() as w:
        browser = w.chromium.launch(executable_path=CHROME)
        page = browser.new_page(
            viewport={"width": 1440, "height": 1000}, offline=True, reduced_motion="reduce"
        )
        result = exercise(page, EVIDENCE)
        (EVIDENCE / "qa.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), "utf-8")
        browser.close()

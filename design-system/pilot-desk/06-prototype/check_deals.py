"""Exercise newly entered deals through the offline UI. No product API or database."""

import json
import os
import re
import zipfile
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parents[2] / "planning/progress/2027-01-01/pilot-desk-map"
CHROME = os.getenv("CHROME_PATH") or str(
    Path(os.environ["LOCALAPPDATA"]) / "Google/Chrome/Application/chrome.exe"
)
URL = (HERE / "index.html").as_uri() + "?scene=D17"
CENT = Decimal("0.01")


def rounded(value):
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def money(value):
    return format(value, ",.2f")


@dataclass(frozen=True)
class Deal:
    title: str
    sites: tuple[int, ...]
    rate: str
    budget: str
    platform: bool
    install: bool

    @property
    def finance(self):
        return Decimal(self.rate) > 5

    @property
    def rows(self):
        quantities = [
            sum(self.sites),
            sum((n + 19) // 20 for n in self.sites),
            int(self.platform),
            int(self.install),
        ]
        prices = [800, 4600, 68000, 24800]
        names = ["门禁读头", "控制器", "统一管理平台", "安装调试"]
        units = ["个", "台", "套", "项"]
        rows = []
        for index, count in enumerate(quantities):
            if not count:
                continue
            net = rounded(prices[index] * count * (1 - Decimal(self.rate) / 100))
            tax = rounded(net * Decimal("0.13"))
            rows.append(
                {
                    "name": names[index],
                    "qty": f"{count} {units[index]}",
                    "unit_price": money(prices[index]),
                    "net": money(net),
                    "tax": money(tax),
                    "gross": money(net + tax),
                }
            )
        return rows

    @property
    def total(self):
        return sum(Decimal(row["gross"].replace(",", "")) for row in self.rows)


# These totals differ from rounding the entire order in one pass in cases 1 and 4.
CASES = [
    Deal("北岸四园区读头扩容", (19, 21, 22, 1), "5.0001", "156730.83", True, False),
    Deal("西区仓储出入口改造", (1, 21, 39), "5", "103700.11", False, True),
    Deal("双园区设备补充", (21, 39), "4.9999", "79000.00", False, False),
    Deal("东区研发园区新装", (45, 40), "6.2357", "194742.80", True, True),
]


def exercise(p):
    p.set_default_timeout(4500)
    errors, records, shots = [], [], []
    p.on("pageerror", lambda exc: errors.append(str(exc)))
    p.on(
        "request",
        lambda req: errors.append("network attempted") if req.url.startswith("http") else None,
    )

    def control(key):
        return p.locator(f'[data-act="{key}"]:visible').first

    def click(*keys):
        for key in keys:
            assert not errors, errors
            control(key).click()

    def role(name):
        click("roles")
        p.locator(f'dialog [data-act="as-{name}"]').click()

    def text():
        return p.locator("main").inner_text()

    def has(*values):
        current = text()
        for value in values:
            assert value in current, (p.url, value, current[:800])

    def excludes(*values):
        current = text()
        for value in values:
            assert value not in current, (p.url, value, current[:800])

    def capture(name):
        p.locator("#toast:empty").wait_for(state="attached")
        p.evaluate(
            "async()=>{await document.fonts.ready;"
            "await Promise.all([...document.images].map(i=>i.decode()))}"
        )
        p.screenshot(path=EVIDENCE / name, animations="disabled")
        shots.append(name)

    def field(key):
        return p.locator(f'[name="acc-{key}"]')

    def create(deal):
        raw = "合成需求，园区读头分别为 " + "、".join(map(str, deal.sites)) + " 个。"
        field("account_id").fill("ACME")
        field("title").fill(deal.title)
        field("budget_incl_tax").fill(deal.budget)
        field("raw_request").fill(raw)
        click("acc-create")
        has(deal.title, raw)
        match = re.search(r"OP-\d+", text())
        assert match and match[0] not in {"OP-001", *(r["id"] for r in records)}, text()
        key = match[0]
        field("site_readers").fill("，".join(map(str, deal.sites)))
        field("readers_total").fill(str(sum(deal.sites)))
        field("needs_platform").select_option(str(deal.platform).lower())
        field("needs_install").select_option(str(deal.install).lower())
        field("discount_requested").fill(deal.rate)
        click("acc-confirm")
        has("已确认", key)
        click("plan")
        has(key, deal.title, deal.rows[1]["qty"])
        checks = p.locator('input[name^="check"]')
        assert checks.count() == len(deal.rows)
        for i in range(checks.count()):
            assert control("createQuote").is_disabled()
            checks.nth(i).check()
        click("createQuote")
        return key

    def verify_quote(deal, key):
        has(deal.title, key, money(Decimal(deal.budget)), money(deal.total), deal.rate + "%")
        rows = p.locator("table.money tbody tr")
        assert rows.count() == len(deal.rows)
        for i, expected in enumerate(deal.rows):
            values = [v.strip() for v in rows.nth(i).locator("td").all_inner_texts()]
            assert expected["name"] in values[0], values
            assert values[1:] == list(expected.values())[1:], (key, values, expected)

    def switch_back(key):
        click("go16")
        p.locator('[data-origin="OP-001"] [data-act="go2"]').click()
        has("OP-001", "353,464.00")
        excludes(key)
        click("go16", "acc-next-" + key)

    def verify_archive(deal, key):
        with p.expect_download() as item:
            click("download")
        download = item.value
        assert key in download.suggested_filename, download.suggested_filename
        with zipfile.ZipFile(download.path()) as bundle:
            assert bundle.testzip() is None
            assert sorted(bundle.namelist()) == [
                "citations.csv",
                "manifest.json",
                "proposal.html",
                "quote.html",
            ]
            files = {name: bundle.read(name).decode("utf-8-sig") for name in bundle.namelist()}
        manifest = json.loads(files["manifest.json"])
        assert manifest["amount"] == money(deal.total), manifest
        assert manifest["opportunity_id"] == key, manifest
        assert key in files["quote.html"] and key in files["proposal.html"]
        assert "D1@2" in files["citations.csv"]
        assert ("D2@1" in files["citations.csv"]) == (deal.platform or deal.install)
        for row in deal.rows:
            for field_name in ("name", "net", "tax", "gross"):
                assert row[field_name] in files["quote.html"], (key, row)
        for optional, present in [("统一管理平台", deal.platform), ("安装调试", deal.install)]:
            assert (optional in files["quote.html"]) == present
        for value in files.values():
            assert set(re.findall(r"OP-\d+", value)) <= {key}
            assert all(token not in value for token in ("tech_1", "fin_1", "合成需求"))
        return {
            "filename": download.suggested_filename,
            "entries": sorted(files),
            "size": download.path().stat().st_size,
        }

    def approve_and_deliver(deal, key):
        click("submit")
        dialog = p.locator("dialog").inner_text()
        assert "技术审核" in dialog and ("财务审核" in dialog) == deal.finance, dialog
        click("okSubmit")
        has(key, "待审批")
        assert not control("approve").count()
        if not deal.finance:
            role("fin_1")
            click("task-filter-ALL")
            excludes(key, deal.title, money(deal.total), "合成需求")
            click("go6")
            excludes(key, deal.title, money(deal.total), "合成需求")
            assert not control("approve").count()
        role("tech_1")
        has(key, "D1@2", deal.rows[1]["qty"])
        excludes("合成需求", "含税", "预算", "折扣", money(deal.total))
        click("approve", "okApprove")
        assert not control("approve").count()
        if deal.finance:
            role("sales_1")
            click("go7")
            has("0 个", "待审批")
            assert not control("deliver").count()
            role("fin_1")
            has(key, money(deal.total), deal.rate + "%")
            excludes("园区 A", "D1@2", "容量", "合成需求")
            click("approve", "okApprove")
        role("sales_1")
        has("已批准", key, "0 个")
        click("deliver", "okDeliver")
        has("已交付", key, "1 个")
        assert not control("deliver").count()
        archive = verify_archive(deal, key)
        click("revoke")
        assert control("download").is_disabled()
        click("revoke")
        assert control("download").is_enabled()
        if records:
            origin = records[0]["id"]
            click("go24", "task-files-" + origin)
            verify_archive(CASES[0], origin)
            click("task-files-" + key)
            verify_archive(deal, key)
            archive["switched_from"] = origin
        return archive

    p.goto(URL)
    p.wait_for_function("window.sceneReady")
    assert not p.evaluate("window.sceneError")
    for index, case in enumerate(CASES):
        if index:
            click("go16", "go17")
        key = create(case)
        verify_quote(case, key)
        if not index:
            switch_back(key)
            verify_quote(case, key)
            capture("custom-quote.png")
        remaining = Decimal(case.budget) - case.total
        report = {
            "id": key,
            "title": case.title,
            "sites": case.sites,
            "discount": case.rate,
            "budget": case.budget,
            "rows": case.rows,
            "verified_seed_round_trip": not index,
            "platform": case.platform,
            "installation": case.install,
            "total": money(case.total),
            "remaining": money(remaining),
        }
        if remaining < 0:
            has("超出", money(-remaining))
            assert control("submit").is_disabled()
            capture("custom-budget.png")
            for actor in ("tech_1", "fin_1", "sales_2"):
                role(actor)
                excludes(key, case.title, money(case.total), "合成需求")
                assert not control("approve").count()
            report["outcome"] = "over budget, blocked, not assigned"
        else:
            assert control("submit").is_enabled()
            report["archive"] = approve_and_deliver(case, key)
            report["outcome"] = "technical + finance" if case.finance else "technical only"
            if not index:
                capture("custom-delivery.png")
        assert not errors, errors
        records.append(report)
        print("PASS", key, report["outcome"], report["total"], flush=True)
    return {
        "browser": p.context.browser.version,
        "scope": "Chrome offline prototype, synthetic inputs only",
        "source": "06-prototype/index.html?scene=D17",
        "oracle": "Decimal ROUND_HALF_UP per discounted net row and per 13% tax row",
        "screenshots": shots,
        "checks": records,
        "errors": errors,
    }


if __name__ == "__main__":
    EVIDENCE.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path=CHROME)
        page = browser.new_page(
            viewport={"width": 1440, "height": 1000}, offline=True, reduced_motion="reduce"
        )
        result = exercise(page)
        browser.close()
    (EVIDENCE / "deals.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )

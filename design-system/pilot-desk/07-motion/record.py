"""Record the synthetic approval flow in the actual local HTML, without any external services."""

import os
import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
chrome = os.getenv(
    "CHROME_PATH", str(Path(os.environ["LOCALAPPDATA"]) / "Google/Chrome/Application/chrome.exe")
)
size = {"width": 1440, "height": 1000}
ff = imageio_ffmpeg.get_ffmpeg_exe()
with tempfile.TemporaryDirectory() as tmp, sync_playwright() as w:
    browser = w.chromium.launch(executable_path=chrome)
    context = browser.new_context(
        viewport=size, record_video_dir=tmp, record_video_size=size, offline=True
    )
    p = context.new_page()
    p.set_default_timeout(5000)
    p.goto((HERE.parent / "01-screens/D17.html").as_uri())
    p.wait_for_function("window.sceneReady")
    p.wait_for_timeout(1500)
    # Use actual project controls, including the separate confirmation for each reviewer.
    actions = [
        ("acc-fill", 1100),
        ("acc-create", 1300),
        ("acc-example", 1000),
        ("acc-confirm", 1300),
        ("plan", 1100),
        ("check0", 330),
        ("check1", 330),
        ("check2", 330),
        ("check3", 800),
        ("createQuote", 1500),
        ("trial10", 1650),
        ("revise", 500),
        ("okRevise", 1300),
        ("go4", 1300),
        ("submit", 1100),
        ("okSubmit", 1350),
        ("go26", 2100),
        ("progress-take-tech_1", 1450),
        ("approve", 970),
        ("okApprove", 1050),
        ("go26", 1700),
        ("as-sales_1", 1700),
        ("progress-take-fin_1", 1500),
        ("approve", 940),
        ("okApprove", 1000),
        ("go26", 1100),
        ("as-sales_1", 1800),
        ("go7", 1150),
        ("deliver", 980),
        ("okDeliver", 1300),
        ("go26", 1450),
        ("go24", 1260),
        ("task-preview-0", 1700),
        ("close", 680),
        ("download", 750),
        ("go26", 1900),
    ]
    for key, delay in actions:
        if key == "okRevise":
            p.locator("dialog textarea").fill("客户确认本次优惠调整为 10%")
            p.wait_for_timeout(640)
        if key.startswith("check"):
            target = p.locator('[name="' + key + '"]')
        else:
            scope = "dialog " if p.locator("dialog[open]").count() else ""
            target = p.locator(scope + '[data-act="' + key + '"]:visible').first
        target.focus()
        target.hover()
        p.wait_for_timeout(330)
        target.click()
        p.wait_for_timeout(delay)
    assert "已发起下载" in p.locator(".trace-now").inner_text()
    assert (
        "OP-003" in p.locator(".subtitle").inner_text()
        and "V2" in p.locator(".subtitle").inner_text()
    )
    video = p.video
    context.close()
    browser.close()
    dest = HERE / "walkthrough.mp4"
    subprocess.run(
        [
            ff,
            "-v",
            "error",
            "-y",
            "-ss",
            "0.65",
            "-i",
            str(video.path()),
            "-map",
            "0:v",
            "-an",
            "-vf",
            "fps=25",
            "-pix_fmt",
            "yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "17",
            "-movflags",
            "+faststart",
            str(dest),
        ],
        check=True,
    )
    count, seconds = imageio_ffmpeg.count_frames_and_secs(str(dest))
    assert seconds > 25
    marks = "+".join(
        f"eq(n\\,{round(count * x)})" for x in (0.035, 0.172, 0.421, 0.573, 0.902, 0.975)
    )
    subprocess.run(
        [
            ff,
            "-v",
            "error",
            "-y",
            "-i",
            str(dest),
            "-vf",
            f"select={marks},scale=432:300,tile=3x2",
            "-frames:v",
            "1",
            str(HERE / "frames.jpg"),
        ],
        check=True,
    )
    print("H.264 silent 1440x1000", count, seconds)

"""Record one complete CSS animation cycle of D26 in offline Chrome, including hover."""

import os
import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg
from PIL import Image
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
CHROME = os.getenv(
    "CHROME_PATH", str(Path(os.environ["LOCALAPPDATA"]) / "Google/Chrome/Application/chrome.exe")
)
FPS = 15
FRAMES = 72
OUT = HERE / "progress.gif"

with tempfile.TemporaryDirectory() as tmp:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=CHROME)
        p = browser.new_page(
            viewport={"width": 1010, "height": 690}, offline=True, reduced_motion="no-preference"
        )
        p.goto((HERE.parent / "01-screens/D26.html").as_uri())
        p.locator('[data-act="progress-board"]').click()
        p.mouse.move(0, 0)
        p.wait_for_timeout(270)
        card = p.locator(".stage.is-waiting")
        assert card.get_attribute("data-step") == "fin"
        names = p.locator(".trace-map").evaluate(
            """el=>{
                window.tracks=el.getAnimations({subtree:true}).filter(a=>a.animationName)
                tracks.forEach(a=>a.pause())
                return tracks.map(a=>a.animationName).sort()
            }"""
        )
        assert names == ["routeFlow", "stageBeacon", "stageHalo"]
        for frame in range(FRAMES):
            if frame == 21:
                card.hover()
                p.locator("#stage-pop").wait_for()
                p.wait_for_timeout(180)
                assert "预算内" in p.locator("#stage-pop").inner_text()
            if frame == 57:
                p.mouse.move(0, 0)
                p.locator("#stage-pop").wait_for(state="hidden")
            p.evaluate("ms=>window.tracks.forEach(a=>a.currentTime=ms)", frame * 1000 / FPS)
            p.screenshot(path=Path(tmp) / f"{frame:03d}.png")
        browser.close()
    subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-v",
            "error",
            "-y",
            "-framerate",
            str(FPS),
            "-i",
            str(Path(tmp) / "%03d.png"),
            "-filter_complex",
            "[0:v]split[a][b];[a]palettegen=stats_mode=full[p];"
            "[b][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle",
            "-loop",
            "0",
            str(OUT),
        ],
        check=True,
    )
with Image.open(OUT) as preview:
    assert preview.size == (1010, 690) and preview.n_frames == FRAMES
    print(OUT.name, preview.size, preview.n_frames, OUT.stat().st_size, "bytes")

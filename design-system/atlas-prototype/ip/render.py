"""Local 3D rendering and alpha checks. See README for tool versions."""

import argparse
import base64
import json
import os
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
CASES = {
    'greet': (HERE / 'greet.png', '欢迎', '工作台'),
    'search': (HERE / 'search.png', '检索', '核对来源'),
    'deliver': (HERE / 'deliver.png', '交付', '文件领取'),
}


def render(args):
    from playwright.sync_api import sync_playwright

    assets = {
        "/model.js": HERE / "model.js",
        "/three.module.js": args.three / "three.module.js",
        "/three.core.js": args.three / "three.core.js",
    }
    for path in assets.values():
        if not path.is_file():
            raise FileNotFoundError(path)

    def serve(route):
        path = urlparse(route.request.url).path
        if path == "/":
            route.fulfill(content_type="text/html", body="<!doctype html><body></body>")
        elif path in assets:
            route.fulfill(content_type="text/javascript", path=assets[path])
        else:
            route.abort()

    with sync_playwright() as api:
        browser = api.chromium.launch(
            executable_path=args.chrome, args=["--enable-unsafe-swiftshader"]
        )
        page = browser.new_page()
        page.on("pageerror", lambda e: print(e))
        page.route("**/*", serve)
        page.goto("https://local.invalid/")
        for pose in args.pose or CASES:
            url = page.evaluate(
                """async ([pose, size]) => {
                    const module = await import('/model.js');
                    return module.render(pose, size);
                }""",
                [pose, args.size],
            )
            CASES[pose][0].write_bytes(base64.b64decode(url.split(",")[1]))
            print("Rendered", pose, flush=True)
        browser.close()


def verify():
    info = {}
    for pose, (path, _, _) in CASES.items():
        with Image.open(path) as img:
            assert img.mode == "RGBA" and img.size == (1024, 1024)
            alpha = img.getchannel("A")
            hist = alpha.histogram()
            x0, y0, x1, y1 = alpha.getbbox()
            assert min(x0, y0, 1024 - x1, 1024 - y1) >= 12
            assert hist[0] and sum(hist[1:255]) and hist[255]
            info[pose] = dict(
                size=img.size,
                alpha_bounds_exclusive=[x0, y0, x1, y1],
                transparent=hist[0],
                translucent=sum(hist[1:255]),
                opaque=hist[255],
                edge_max_alpha=0,
            )
    result = json.dumps(info, indent=2)
    print(result)
    (HERE / "alpha.json").write_text(result + "\n", encoding="utf-8")


def sheet():
    # Contact sheet only. The model outputs are written straight from WebGL.
    atlas = Image.new("RGB", (1350, 620), "#edf5ff")
    draw = ImageDraw.Draw(atlas)
    fonts = Path(os.getenv("WINDIR", "C:/Windows")) / "Fonts"
    bold = ImageFont.truetype(str(fonts / "msyhbd.ttc"), 40)
    small = ImageFont.truetype(str(fonts / "msyh.ttc"), 26)
    draw.text((55, 40), "商机智航   /   阿航", "#10274e", bold)
    draw.line((55, 125, 1295, 125), "#bccbe8", 2)
    preview = Image.new("RGB", (900, 900), "white")
    test = ImageDraw.Draw(preview)
    test.rectangle((0, 300, 900, 600), fill="#14223d")
    for y in range(600, 900, 15):
        for x in range(0, 900, 15):
            if (x + y) % 30 == 0:
                test.rectangle((x, y, x + 14, y + 14), fill="#b9c4d4")
    for idx, (path, title, action) in enumerate(CASES.values()):
        x = 240 + idx * 440
        with Image.open(path) as img:
            thumb = img.resize((350, 350), Image.Resampling.LANCZOS)
            atlas.paste(thumb, (x - 175, 140), thumb)
            draw.text((x, 520), title, "#14223d", bold, anchor="mm")
            draw.text((x, 572), action, "#3e5882", small, anchor="mm")
            ref = img.resize((300, 300), Image.Resampling.LANCZOS)
            for y in (0, 300, 600):
                preview.paste(ref, (300 * idx, y), ref)
    atlas.save(HERE / "poses.png")
    preview.save(HERE / "proof.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--pose", choices=CASES.keys(), action="append")
    parser.add_argument("--chrome", default=os.getenv("CHROME_PATH", str(Path(os.environ["LOCALAPPDATA"]) / "ms-playwright/chromium_headless_shell-1228/chrome-headless-shell-win64/chrome-headless-shell.exe")))
    parser.add_argument("--size", type=int, default=1024)
    parser.add_argument(
        "--three",
        type=Path,
        default=Path(tempfile.gettempdir()) / "ah-3d-engine/node_modules/three/build",
    )
    args = parser.parse_args()
    if not args.check:
        render(args)
    if not args.pose:
        verify()
        sheet()

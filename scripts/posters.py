#!/usr/bin/env python3
"""Photograph each 3D scene with motion paused, for readers without 3D.

    npm run build && python3 scripts/posters.py     # then build again to copy them

Needs Playwright with Chromium, and Pillow. Serves dist/ itself on a local port.
"""
import functools
import http.server
import io
import json
import threading
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def main():
    content = json.loads((ROOT / "content/site.json").read_text())
    tools = [t for g in content["groups"] for t in g["tools"]]
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT / "dist")))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}/"
    out = ROOT / "src/posters"
    out.mkdir(parents=True, exist_ok=True)
    # The drawing is stretched to the picture's 4:3 shape; bypass_csp lets this script add that style.
    frame = (".bar,.intro,.body,.pager,.foot,.tools,.switches{visibility:hidden}"
             ".screen{position:fixed!important;left:0;top:0;z-index:100;width:960px!important;height:720px!important}")
    click_pause = "document.querySelector('.pause').click()"
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        page = browser.new_page(viewport={"width": 960, "height": 720}, device_scale_factor=1, bypass_csp=True)
        page.add_init_script("try{localStorage.setItem('maak-3d','on')}catch(e){}")

        def open_page(path):
            page.goto(base + path)
            page.wait_for_selector("html.scene-ready", timeout=60000)
            page.add_style_tag(content=frame)

        def save(name):
            page.evaluate(click_pause)
            page.wait_for_timeout(700)
            shot = page.screenshot(clip={"x": 0, "y": 0, "width": 960, "height": 720})
            page.evaluate(click_pause)
            image = Image.open(io.BytesIO(shot)).convert("RGB")
            image.save(out / f"{name}.webp", "WEBP", quality=82, method=6)
            print(f"{name}.webp {(out / (name + '.webp')).stat().st_size // 1024} KB")

        open_page("index.html")
        for name in ("sealed", "cut"):
            page.evaluate("n => document.querySelector('canvas').dataset.hold = n", name)
            page.wait_for_timeout(4500)  # long enough for the guide to finish waving
            save(name)
        for name in tools:
            open_page(f"tools/{name}.html")
            page.wait_for_timeout(1200)
            save(name)
        # Share image for link previews, 1200x630, cropped from the opened block.
        cut = Image.open(out / "cut.webp").resize((1200, 900))
        cut.crop((0, 135, 1200, 765)).save(out / "share.jpg", "JPEG", quality=85, optimize=True)
        browser.close()
    server.shutdown()


if __name__ == "__main__":
    main()

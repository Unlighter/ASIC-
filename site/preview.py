# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Render the README die views with the actual interactive camera.

"""Run from the root after making the Pages directory. No video player required."""
from base64 import b64decode
from io import BytesIO
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import shutil

from PIL import Image
from playwright.sync_api import sync_playwright


def canvas(page, cmd):
    data = page.evaluate("() => { "+cmd+"; return canvas.toDataURL().split(',')[1] }")
    return b64decode(data)


def export(browser, url):
    page = browser.new_page(viewport={"width":1100, "height":1000})
    page.goto(url)
    page.wait_for_selector("#chip[data-ready]")
    page.evaluate("""() => {
        document.querySelector("#chip").style.cssText="width:1024px;height:536px";
        resize();
    }""")
    page.wait_for_timeout(150)
    # Hold both ends long enough to inspect the label and the separated stack.
    times = [i/100 for i in range(13,47)] + [i/100 for i in range(57,93)]
    frames, durations = [], []
    for i,t in enumerate(times):
        data = canvas(page, f"sample({t})")
        frames.append(Image.open(BytesIO(data)).convert("RGB"))
        durations.append(1600 if i in (0,34) else 65)
    frames[0].save("docs/signum-explode.webp", save_all=True, append_images=frames[1:],
                   quality=78, method=3, duration=durations, loop=0)
    data = canvas(page, """
        canvas.width=2304; canvas.height=1050; $("labels").checked=false;
        cam={...initial(),tilt:0,az:0}; render()
    """)
    Path("docs/signum-layout.png").write_bytes(data)
    page.close()
    with Image.open("docs/signum-explode.webp") as animation:
        assert animation.is_animated and animation.n_frames >= 66
        print(animation.size, animation.n_frames, "frames")


if __name__ == "__main__":
    handler = partial(SimpleHTTPRequestHandler, directory="build/pages")
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        engine = pw.chromium.launch(executable_path=shutil.which("chromium") or shutil.which("google-chrome"))
        export(engine, f"http://127.0.0.1:{server.server_port}/stack.html")
        engine.close()

# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Browser checks for navigation and interactive examples.

"""Exercise the static site, including links to the offline simulator."""
from pathlib import Path
import json
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from threading import Thread
import shutil
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

root = Path("build/pages").resolve()
errors = []


class Site(SimpleHTTPRequestHandler):
    def copyfile(self, source, outputfile):
        # A deep-link navigation can cancel an in-flight lazy image request.
        try:
            super().copyfile(source, outputfile)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, *args):
        pass


with ThreadingHTTPServer(("127.0.0.1",0), partial(Site, directory=root)) as server, sync_playwright() as pw:
    Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}/"
    browser = pw.chromium.launch(executable_path=shutil.which("chromium") or shutil.which("google-chrome"))
    page = browser.new_page()
    page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(15000)
    page.goto(base)
    assert page.locator("h1").inner_text() == "Signum"
    assert page.locator('a[href="https://github.com/Unlighter/Signum"]').count() > 0
    assert page.locator('a[download][href="Signum-Map.zip"]').count() == 1
    for size in (320, 393, 768, 900, 1440):
        page.set_viewport_size(dict(width=size, height=880))
        assert page.evaluate("document.documentElement.scrollWidth") <= size
        if size <= 768:
            page.click("#menu")
            page.click('a[href="#layout"]')
            assert not page.is_visible("#sections")
        page.evaluate("window.scrollTo(0,0)")
    for link in page.locator("a").evaluate_all("links => links.map(a => a.getAttribute('href'))"):
        target = urlsplit(link)
        if target.scheme == "https":
            continue
        if target.path:
            assert (root/target.path).is_file(), link
        else:
            assert page.locator("#"+target.fragment).count() == 1, link
    hero = page.frame_locator("#model iframe")
    hero.locator("#chip[data-ready]").wait_for()
    hero.locator("#explode").click()
    hero.get_by_role("button", name="Stack", exact=True).wait_for()
    hero.locator("#reset").click()
    hero.get_by_role("button", name="Explode", exact=True).wait_for()
    assert hero.locator(".compact").get_attribute("href")=="stack.html"
    viewer = browser.new_page()
    viewer.on("pageerror",lambda e:errors.append(str(e)))
    viewer.set_default_timeout(60000)
    viewer.goto(base+"stack.html")
    viewer.wait_for_selector("#chip[data-ready]")
    for w in (320, 390, 768, 1280):
        viewer.set_viewport_size(dict(width=w,height=860))
        assert viewer.evaluate("document.documentElement.scrollWidth") <= w
    assert viewer.locator("#layers input:checked").count()==13
    assert viewer.evaluate("geometry.sram.length === 4 && geometry.gate.length === 2")
    assert viewer.evaluate("layers.every(l=>l.color.slice(1,3).repeat(3)===l.color.slice(1))")
    assert not viewer.is_checked("#labels")
    viewer.check("#labels")
    viewer.click("#explode")
    viewer.wait_for_function("cam.gap > 80")
    viewer.click("#wiring")
    viewer.wait_for_function("cam.gap===0 && cam.tilt===0 && cam.zoom>2")
    assert viewer.evaluate("Array.from(visible, l=>l.key)") == ["metal2"]
    viewer.click("#all")
    viewer.get_by_role("button",name="Only Metal 2",exact=True).click()
    assert viewer.locator("#layers input:checked").count()==1
    viewer.click("#reset")
    assert viewer.locator("#layers input:checked").count()==13
    assert not viewer.is_checked("#labels")
    viewer.goto(base+"stack.html#wiring")
    viewer.wait_for_function("visible.size===1 && [...visible][0].key==='metal2'")
    viewer.goto(base+"stack.html#original")
    viewer.wait_for_function("visible.size===13 && cam.tilt===0 && cam.zoom===1")
    viewer.locator("#chip").press("ArrowRight")
    viewer.click("#plus")
    viewer.wait_for_function("cam.zoom>1 && cam.az!==initial().az")
    viewer.click("#play")
    viewer.wait_for_function("moving && cam.gap > 0")
    viewer.click("#play")
    viewer.click("#logic")
    viewer.wait_for_function("detailed && cam.zoom===88 && visible.size===5")
    assert viewer.evaluate("layers.every(l=>l.rects.length===l.count*4)")
    with viewer.expect_download() as download:
        viewer.click("#png")
    assert download.value.path().read_bytes().startswith(b"\x89PNG")
    viewer.close()
    for p, skew, expected in [(40,20,"Accepted"),(40,21,"Rejected"),(38,0,"Rejected"),(39,0,"Accepted")]:
        page.fill("#period",str(p))
        page.fill("#skew",str(skew))
        assert page.locator("#result").inner_text() == expected
    examples = []
    for name, run in json.loads(Path("evidence/trial.json").read_text()).items():
        page.select_option("#protocol", name)
        assert run["fields"][0].strip() in page.inner_text("#decode")
        page.fill("#zoom","2")
        page.fill("#position","620")
        url = page.locator("#rerun").get_attribute("href")
        for control in ["spi", "trace", "project"]:
            assert (root/page.locator("#"+control).get_attribute("href")).is_file()
        examples.append((url,run))
    # Navigate from the project page each time to test hash handling on load.
    for link, run in examples:
        page.goto(base)
        page.goto(base+link)
        page.wait_for_function("n=>document.querySelector('#status').innerText==='Clock '+n",
                               arg=run["samples"]-1)
        assert page.evaluate("trace.length") == run["samples"]
    page.goto(base)
    for index, hz in [(20, 60_000_000), (21, 65_000_000)]:
        page.goto(base+f"studio.html#{index}")
        assert page.title() == "Signum Studio"
        page.wait_for_function("hz => Number(document.querySelector('#hz').value) === hz && "
                               "document.querySelector('#status').innerText === 'Clock 801'", arg=hz)
        assert page.locator("#presets").input_value() == str(index)
        pins = page.evaluate("trace.map(x=>(x.uo<<16)|(x.out<<8)|x.oe)")
        assert pins[:2] == [0x200000]*2
        assert pins[2:] == [0x200055 | (k//40%2*0x5500) for k in range(800)]
    page.goto(base+"layout.html")
    page.wait_for_function("document.getElementById('total').innerText.includes('rectangles')",timeout=60000)
    page.click("#plan")
    page.goto(base+"signum65.html")
    page.wait_for_function("document.getElementById('total').textContent.includes('4,595,599')")
    assert page.get_by_text("Portrait", exact=True).count() == 0
    for viewer in ("portrait.html", "portrait65.html"):
        page.goto(base+viewer)
        page.wait_for_function("document.getElementById('total').innerText.includes('rectangles')",timeout=60000)
        if viewer == "portrait65.html":
            assert "4,464,378" in page.inner_text("#total")
        assert page.locator("#sites button[aria-pressed=true]").inner_text() == "Portrait"
        assert page.locator("#layers input:checked").count() == 1
        page.get_by_role("button", name="SRAM edge").click()
        assert page.locator("#layers input:checked").count() == 7
    page.goto(base+"artwork.html")
    assert "1837" in page.inner_text("#layers")
    page.click("#plan")
    page.goto(base+"map.html#checks")
    page.wait_for_selector('#canvas [data-sheet="checks"]')
    assert page.locator('#sheet').input_value() == 'checks'
    page.locator('[data-node="gates"]').click()
    assert page.locator("#detail li").count() == 33
    for name in ("station", "boot", "bridge", "chip"):
        page.goto(base+"map.html#"+name)
        page.wait_for_selector(f'#canvas [data-sheet="{name}"]')
        assert page.locator("#sheet").input_value() == name
    assert not errors, errors
    browser.close()
    server.shutdown()
    print("Site navigation, chip controls, margins, ten captures, simulator links, layout and map passed.")

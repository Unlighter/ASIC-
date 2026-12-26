"""Optional end-to-end checks against installed Chromium and the offline bundle."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from pathlib import Path
from shutil import which
import sys
sys.path.insert(0,str(Path("tools").resolve()))
from host import packet


def check_upload(page,key,lanes):
    with page.expect_download() as save:
        page.click("#routeLoad")
    frames = []
    def words(data):
        return [int.from_bytes(data[i:i+2],"big") for i in range(0,len(data),2)]
    for i,name in enumerate(lanes):
        raw = Path("build",name+".bin").read_bytes()
        frames.append(packet(128*i+1,0))
        frames.extend(packet(128*i+2,w) for w in words(raw[1:]))
        frames.append(packet(128*i+3,raw[0]))
    frames.append(packet(32,0))
    frames.extend(packet(33,w) for w in words(Path("build",key+".relay").read_bytes()))
    frames.extend([packet(48,3),packet(0,0)])
    assert save.value.path().read_text().splitlines() == [f.hex() for f in frames]

from playwright.sync_api import sync_playwright


def exercise(browser, width, path):
    page = browser.new_page(viewport={"width": width, "height": 940})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(f"http://127.0.0.1:{server.server_port}/{path}")
    page.click("#showStudio")
    assert not errors, errors
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    assert "RX a6" in page.inner_text("#registers")
    for name in ["saveCode", "image", "upload", "exportVcd", "saveProject"]:
        with page.expect_download() as download:
            page.click("#"+name)
        data = download.value.path().read_bytes()
        if name == "image":
            assert data == Path("build/uart40_tx.bin").read_bytes()
        if name == "upload":
            assert len(data.splitlines()) == 35
        if name == "saveProject":
            project = download.value.path()
        assert len(data) > 40
    page.click("#buildBoth")
    page.locator("#listing button").nth(1).click()
    page.click("#runBoth")
    assert "Break" in page.inner_text("#buildStatus")
    page.click("#single")
    page.click("#laneB")
    page.fill("#editor", "gate tx zzzz\nbad\nend")
    page.click("#buildBoth")
    assert "Line 2" in page.inner_text("#buildStatus")
    page.reload()
    page.click("#showStudio")
    assert "bad" in page.input_value("#editor")
    page.set_input_files("#projectInput", project)
    page.wait_for_function("document.querySelector('#buildStatus').textContent.includes('Built')")
    page.click("#runBoth")
    page.wait_for_function("document.querySelector('#registers').textContent.includes('RX a6')")
    page.click("#laneB")
    page.click("#pop")
    assert "a6" in page.inner_text("#popped")
    page.click("#service")
    assert page.inner_text("#registers").count("saved 07") == 2
    assert "SPI + UART" in page.inner_text("#buildStatus")
    page.click("#showTrace")
    for scene,used in (("8",45),("9",63)):
        page.select_option("#scene",scene)
        assert page.inner_text("#memory")==f"{used} / 64 rows"
        old = page.input_value("#res")
        page.fill("#responseByte","00")
        page.click("#compileReply")
        assert page.input_value("#res")!=old
        page.click("#flip")
        assert "Mismatch" in page.inner_text("#status")
    page.select_option("#scene","0")
    assert page.inner_text("#status") == "Reply at t=9"
    page.click("#showTeach")
    page.click("#early")
    assert "fault 7" in page.inner_text("#verdict")
    page.click("#showRelay")
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    assert page.inner_text("#routeOut") == page.inner_text("#wireOut") == "43 b2"
    assert "R4  01" in page.inner_text("#routeRegs")
    check_upload(page,"bridge",["uart40_rx","spi0"])
    page.click("#routeZoom")
    assert page.locator("#routeWave path").count() == 8
    page.fill("#routeData", "01 02 03 04 05 01")
    page.click("#routeRun")
    assert page.inner_text("#wireOut") == "03 09"
    page.select_option("#routeList","hysteresis")
    page.click("#routeRun")
    assert page.inner_text("#wireOut")==page.inner_text("#routeOut")
    assert len(page.inner_text("#wireOut").split()) > 4
    check_upload(page,"hysteresis",["uart40_rx","spi0_write"])
    assert page.input_value("#routeCode") == Path("programs/hysteresis.rpy").read_text()
    page.fill("#routeCode", "while True:\n    x = recv_a()\n    send_b(x ^ 0xff)")
    page.select_option("#routeMode", "queue")
    page.fill("#routeBudget", "100")
    page.fill("#routeData", "00 55 ff")
    page.click("#routeBuild")
    page.click("#routeDebug summary")
    page.click("#routeListing button:nth-child(2)")
    page.click("#routeRun")
    assert "Stopped before PC 01" in page.inner_text("#routeStatus")
    assert "Line 3" in page.inner_text("#routeLine")
    assert page.inner_text("#routeOut") == "—"
    page.click("#routeRun")
    assert page.inner_text("#routeOut") == "ff"
    page.click("#routeClear")
    page.click("#routeRun")
    assert page.inner_text("#routeOut") == "ff aa 00"
    with page.expect_download() as save:
        page.click("#routeAsm")
    from structured import compile_source
    assert save.value.path().read_text() == compile_source(page.input_value("#routeCode"))
    page.fill("#routeCode", "x = 256")
    page.click("#routeRun")
    assert "Line 1" in page.inner_text("#routeStatus")
    page.click("#routeDebug summary")
    for image, expected in (("modbus_rtu", "00 ff"), ("i2c_register", "ac"),
                            ("can_monitor", "00"), ("sht3x", "b1"), ("reverse_path", "—")):
        page.select_option("#routeList", image)
        page.click("#routeRun")
        assert page.inner_text("#routeOut") == expected, image
        assert page.locator("#routeWave path").count() == 9
    assert page.inner_text("#routeAOut") == "b1"
    check_upload(page,"reverse_path",[])
    with page.expect_download() as save:
        page.click("#routeDump")
    assert " P4 $end" in save.value.path().read_text()
    with page.expect_download() as save:
        page.click("#routeImage")
    assert len(save.value.path().read_bytes()) == 128
    page.fill("#routeCode", "jump missing")
    page.click("#routeBuild")
    assert "Unknown label" in page.inner_text("#routeStatus")
    page.click("#wireDemo")
    page.click("#showPins")
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    assert "2,200" in page.inner_text("#caption")
    for index in range(14):
        page.select_option("#captureList", str(index))
        page.click("#pinPlus")
        page.click("#nextEdge")
        page.click("#pinReset")
        if index == 1:
            assert "200 ns" in page.inner_text("#delta")
            with page.expect_download() as download:
                page.click("#pinVcd")
            vcd = download.value.path().read_text()
            assert "#1300000" in vcd and "Reply" in vcd
    assert not errors, errors
    page.close()
    print(path, width, "passed")


with ThreadingHTTPServer(("127.0.0.1", 0), SimpleHTTPRequestHandler) as server, sync_playwright() as playwright:
    Thread(target=server.serve_forever, daemon=True).start()
    chrome = which("google-chrome") or which("chromium")
    browser = playwright.chromium.launch(executable_path=chrome)
    exercise(browser, 1370, "build/Rivet.html")
    exercise(browser, 380, "lab/index.html")
    browser.close()
    server.shutdown()

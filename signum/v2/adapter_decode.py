# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Independent checks of the serial bridge captures.

"""Decode the closed-loop adapter captures without consulting the station model."""
from hashlib import sha256
import json
import re
import shutil
from pathlib import Path

import decode

work = decode.work
hz = 50_000_000


def check(mode):
    tag = f"adapter-{mode}"
    project = json.loads((work/(tag+".json")).read_text())
    capture = (work/(tag+".txt")).read_bytes()
    if mode == 2:
        expected = json.loads(Path("evidence/captures.json").read_text())["bridge"]
        assert sha256(capture).hexdigest() == expected
    trace = [int(s,16) for s in capture.splitlines()]
    changes = {int(t):int(p,16) for t,p,_ in
               (s.split() for s in project["stim"].splitlines())}
    data = bytearray()
    for t,word in enumerate(trace):
        if t in changes:
            pins = changes[t]
        levels = ((word>>8)&word) | (pins&~word)
        data.append((levels&0xfd)|((word>>17)&2))
    # RX, active-high select, MOSI, SCK, MISO, TX, SDA and SCL.
    spi = f"spi:clk=3:cs=1:cs_polarity=active-high:cpol={mode//2}:cpha={mode%2}"

    def report(name, decoder, annotations=None):
        return decode.sigrok(tag+"-"+name,bytes(data),hz,decoder,annotations)

    def octets(name, decoder, expected, annotations=None):
        lines = report(name,decoder,annotations)
        got = [s for s in lines if re.fullmatch("[0-9A-F]{2}",s)]
        assert got==expected,(name,got,lines[:24])

    octets("request",spi+":mosi=2",["35","81","0F"],"spi=mosi-data")
    octets("response",spi+":miso=4",["C2","55","8E"],"spi=miso-data")
    octets("uart","uart:rx=5:baudrate="+str(project["baud"]),["C2","55","8E"])
    bus = report("bus","i2c:sda=6:scl=7")
    events = [s for s in bus if len(s)>1]
    address = ["Start","Write","Address write: 52"]
    assert events == (address+["ACK","Data write: C2","ACK","Stop"]+
                      address+["NACK","Stop"]+
                      address+["ACK","Data write: 8E","ACK","Stop"]), events
    print("SPI mode", mode, "both directions, UART and I²C decoded",flush=True)
    return trace


def compare_browser(browser,mode,expected):
    page = browser.new_page()
    page.set_content(Path("lab/Signum.html").read_text())
    page.wait_for_function("document.getElementById('status').textContent==='Clock 535'")
    page.set_input_files("#file",work/f"adapter-{mode}.json")
    page.wait_for_function("trace.length===1")
    remaining = len(expected)-1
    while remaining:
        count = min(32768,remaining)
        page.fill("#amount",str(count))
        page.click("#run")
        remaining -= count
    samples = page.evaluate("trace.map(s=>(s.uo<<16)|(s.out<<8)|s.oe)")
    assert len(samples)==len(expected),page.locator("#status").inner_text()
    assert samples==expected,next((i,x,y) for i,(x,y) in enumerate(zip(samples,expected)) if x!=y)
    print("SPI mode",mode,len(samples),"matching studio samples")
    page.close()


if __name__=="__main__":
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium") or shutil.which("google-chrome"))
        for mode in range(4):
            trace = check(mode)
            compare_browser(browser,mode,trace)
        browser.close()

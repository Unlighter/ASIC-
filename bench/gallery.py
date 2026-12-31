# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Browser replay of measured pin traces.

"""Add the measured programs to the existing studio and check its pin stream offline."""
import json
from pathlib import Path
import shutil

from trial import experiment, RESULT
from modbus import FILE, HZ, stations, stimulus
from rig import check, fingerprint, upload


def presets():
    records = json.loads(RESULT.read_text())
    for name, _, data, case, project in experiment():
        record = records[name]
        check(record["payload"] == data.hex(), "stale draw")
        project["note"] += " Original sigrok decode · " + " / ".join(record["fields"])
        yield project, record["sha256"]

    for row in json.loads(FILE.read_text()):
        request = bytes.fromhex(row["request"])
        pins = stimulus(request)
        edges = [f"{i} {v:02x} 00" for i,v in enumerate(pins) if i == 0 or v != pins[i-1]]
        yield dict(title="Modbus · read "+request[2:4].hex().upper(), code=stations(),
                   cycles=len(pins), hz=HZ, stim="\n".join(edges),
                   note="Station A receives two requests on UIO0. B rejects the first CRC. "
                        "C calculates the value and checksum. D replies on UIO6. "
                        "The original libmodbus response was "+row["reply"]+"."), row["sha256"]


def verify(path):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium") or shutil.which("google-chrome"))
        page = browser.new_page(offline=True)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.set_content(path.read_text())
        page.wait_for_function("document.getElementById('status').textContent==='Clock 535'")
        for project, expected in presets():
            page.select_option("#presets", label=project["title"])
            page.click("#run")
            check(page.locator("#status").inner_text() == f"Clock {project['cycles']}",
                  project["title"]+" did not complete")
            trace = page.evaluate("trace.map(x=>(x.uo<<16)|(x.out<<8)|x.oe)")
            check(fingerprint(trace) == expected, "studio pin mismatch "+project["title"])
            with page.expect_download() as export:
                page.click("#spi")
            check(export.value.path().read_bytes() == upload(project["code"]), "SPI export mismatch")
            print(project["title"], len(trace), "matching samples and SPI export", flush=True)
        check(not errors, str(errors))
        browser.close()


if __name__ == "__main__":
    verify(Path("lab/Signum.html"))

# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Navigation, diagram geometry and pin replay tests.

"""Check the extracted, network-independent map and its real bridge trace."""
from hashlib import sha256
import json
import re
import shutil
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from playwright.sync_api import sync_playwright

from diagrams import SHEETS
from build import ASSET, OUTPUT, ROOT, EVIDENCE, build


def anchors(doc):
    # GitHub keeps letters and decimal digits, but drops the superscript in I²C.
    headings = re.findall(r"^#+ (.*)$", doc.read_text(), re.M)
    return {"".join(c for c in h.lower() if c.isalpha() or c.isdecimal() or c in " _-")
            .replace(" ", "-") for h in headings}


def links():
    guides = sorted(ROOT.glob("*/README.md"))
    for doc in (ROOT / "README.md", *guides, *sorted((ROOT / "docs").glob("*.md"))):
        for link in re.findall(r"\]\(([^)]+)\)", doc.read_text()):
            if link.startswith("https://"):
                continue
            path, _, anchor = link.partition("#")
            target = doc.parent / path if path else doc
            assert target.exists(), (doc, link)
            if anchor:
                assert anchor in anchors(target), (doc, link)
    print("Local links and headings OK")


def inspect_sheets(page):
    geometry = """svg => {
        const errors = [];
        const boxes = [...svg.querySelectorAll('[data-node] rect')].map(rect=>rect.getBBox());
        const paths = [...svg.querySelectorAll('[data-from]')];
        const touches = (a,b) => a.x < b.x+b.width && a.x+a.width > b.x &&
                                 a.y < b.y+b.height && a.y+a.height > b.y;
        for (const [i,g] of [...svg.querySelectorAll('[data-node]')].entries()) {
            const rect=boxes[i];
            if (boxes.some(b => b!==rect && touches(b,rect))) errors.push(g.dataset.node);
            for (const text of g.querySelectorAll('text')) {
                const t=text.getBBox();
                if (t.x<rect.x+3 || t.x+t.width>rect.x+rect.width-3 ||
                    t.y<rect.y || t.y+t.height>rect.y+rect.height) errors.push(text.textContent);
            }
        }
        for (const t of svg.querySelectorAll(':scope > text')) {
            if(boxes.some(box=>touches(box,t.getBBox()))) errors.push(t.textContent);
        }
        for (const p of paths) {
            const length = p.getTotalLength();
            for(let i=0; i<=length; i+=3) {
                const pt = p.getPointAtLength(i);
                if(boxes.some(b=>pt.x>=b.x && pt.x<=b.x+b.width && pt.y>=b.y && pt.y<=b.y+b.height)) {
                    errors.push(p.dataset.from+" to "+p.dataset.to);
                    break;
                }
            }
        }
        return errors;
    }"""
    checked = 0
    for name in SHEETS:
        page.select_option("#sheet", name)
        svg = page.locator("#canvas svg")
        problems = svg.evaluate(geometry)
        assert not problems, (name, problems)
        assert svg.get_attribute("data-sheet") == name
        original = svg.get_attribute("viewBox")
        keys = svg.locator("[data-node]").evaluate_all("els => els.map(el=>el.dataset.node)")
        assert set(keys) == set(SHEETS[name][1])
        doc = "isa.md" if name == "station" else "architecture.md"
        for i, key in enumerate(keys):
            page.select_option("#jump", str(i))
            assert page.locator(f'[data-node="{key}"]').get_attribute("aria-pressed") == "true"
            assert page.locator(".connected").count() > 0
            assert page.inner_text("#detail").strip() not in ("", "undefined")
            url, fragment = page.locator("#reference").get_attribute("href").split("#")
            if name == "checks":
                doc = "qualification.md" if key in {"sim","cases","gates"} else "65mhz.md"
            if name == "checks" and key == "proof":
                doc = "verification.md"
            targets = anchors(ROOT / "docs" / doc)
            assert url == "https://github.com/Unlighter/Signum/blob/main/docs/" + doc
            assert fragment in targets, (key, fragment)
        checked += len(keys)
        page.click("#focus")
        with page.expect_download() as download:
            page.click("#svg")
        root = ET.parse(download.value.path()).getroot()
        assert root.attrib["viewBox"] == original
        assert sum("data-node" in el.attrib for el in root.iter()) == len(keys)
    print(f"Checked {checked} blocks, all guide links, SVG exports and wire clearances")


def exercise(page):
    with ZipFile(ASSET) as z:
        page.set_content(z.read(OUTPUT.name).decode())
    canvas = page.locator("#canvas")
    inspect_sheets(page)
    page.click("#fit")
    assert page.locator("#workflow").get_attribute("href").endswith("/runs/53157859921")
    for key, count in (("gates",33), ("precheck",10), ("timing",3), ("layout",6), ("limits",3)):
        page.locator(f'[data-node="{key}"]').click()
        assert page.locator("#detail li, #detail tbody tr").count() == count, key
        assert page.locator("#inspect").is_hidden()
        if key == "timing":
            assert "+1.299" in page.inner_text("#detail") and "+0.128" in page.inner_text("#detail")
        if key == "limits":
            assert "0.75 ns" in page.inner_text("#detail")
            cells = page.locator("#detail td").all_text_contents()
            assert [cells[i:i+3] for i in (1,5,9)] == [['0', '0', '0'], ['0', '0', '0'], ['0', '0', '0']]
    page.select_option("#sheet","chip")
    page.locator('[data-node="b"]').press("Enter")
    assert "Station B" in page.inner_text("#title")
    page.click("#focus")
    assert page.inner_text("#scale") == "310%"
    box = canvas.bounding_box()
    x, y = box["x"] + box["width"]/2, box["y"] + box["height"]/2
    def origin():
        return page.eval_on_selector("#canvas svg", "el => el.viewBox.baseVal.x")
    before = origin()
    page.mouse.move(x,y)
    page.mouse.down()
    page.mouse.move(x-90,y,steps=5)
    page.mouse.up()
    assert origin() > before and "Station B" in page.inner_text("#title")
    canvas.press("ArrowLeft")
    assert origin() < before + 1
    canvas.press("0")
    assert page.inner_text("#scale") == "100%"
    page.click("#plus")
    assert page.inner_text("#scale") == "135%"
    page.click("#minus")
    assert page.inner_text("#scale") == "100%"
    page.click("#plus")
    current = origin()
    page.click("#left")
    assert origin() < current
    page.click("#right")
    page.click("#fit")
    assert page.inner_text("#action") == "Run the bridge"
    page.click("#action")
    studio = page.frame_locator("#studio")
    studio.get_by_text("Clock 27039",exact=True).wait_for()
    studio.locator("#pc").filter(has_text="Station D").wait_for()
    state = studio.locator("#stats .reg b").all_text_contents()
    assert state[5:7] == ["02","01"], state
    stream = studio.locator("body").evaluate("""() =>
        trace.map(s=>[s.uo,s.out,s.oe].map(b=>b.toString(16).padStart(2,"0")).join("")).join("\\n")+"\\n"
    """)
    expected = json.loads((EVIDENCE / "captures.json").read_text())["bridge"]
    assert sha256(stream.encode()).hexdigest() == expected
    print("Embedded bridge matches all 27,040 RTL samples")

    original = studio.locator("#code").input_value()
    studio.locator("#code").fill(original+"\n# unsaved edit")
    page.click("#show-map")
    page.click('[data-node="a"]')
    page.click("#inspect")
    assert "Station A" in studio.locator("#pc").inner_text()
    studio.locator('[data-index="3"]').click()
    assert studio.locator("#code").input_value().endswith("# unsaved edit")
    presets = studio.locator("#presets option").all_text_contents()
    assert len(set(presets)) == len(presets) == 22
    assert sum(s.startswith("Draw · ") for s in presets) == 4
    assert sum(s.startswith("Extra · ") for s in presets) == 6
    assert sum(s.startswith("Modbus · ") for s in presets) == 2
    page.click("#show-map")

    for w in (320,390,768,980,990,1024,1360):
        page.set_viewport_size(dict(width=w,height=820))
        for sheet in SHEETS:
            page.select_option("#sheet",sheet)
            issues = page.evaluate("""() => {
                const chart = document.getElementById("canvas").getBoundingClientRect();
                const controls = document.getElementById("controls").getBoundingClientRect();
                if (controls.left < chart.right && controls.top < chart.bottom) return "covered";
                const selector = document.getElementById("jump");
                for(let i=0;i<selector.options.length;i++) {
                    selector.selectedIndex=i;
                    selector.dispatchEvent(new Event("change"));
                    if(document.documentElement.scrollWidth>innerWidth) return "overflow at "+i;
                }
                return null;
            }""")
            assert not issues, (sheet,w,issues)
    page.set_viewport_size(dict(width=390,height=820))
    page.select_option("#sheet","bridge")
    page.locator('[data-node="d"]').tap()
    assert "D · I²C" in page.inner_text("#title") and page.inner_text("#scale")!="100%"
    page.click("#next")
    assert "SDA / SCL" in page.inner_text("#title")
    page.click("#previous")
    assert "I²C write" in page.inner_text("#title")
    page.click("#show-studio")
    assert studio.locator("body").evaluate("()=>document.documentElement.scrollWidth<=innerWidth")
    studio.locator("#presets").select_option(label="65 MHz · Four UART senders")
    assert studio.locator("#hz").input_value() == "65000000"
    studio.locator("#run").click()
    studio.get_by_text("Clock 801", exact=True).wait_for()
    pins = studio.locator("body").evaluate("()=>trace.map(x=>(x.uo<<16)|(x.out<<8)|x.oe)")
    assert pins == [0x200000]*2 + [0x200055 | (k//40%2*0x5500) for k in range(800)]
    print("All 802 pin samples matched for the 65 MHz preset")
    print("Pan, zoom, keyboard, touch, SVG export and edit preservation OK")


if __name__=="__main__":
    build(check=True)
    links()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium") or shutil.which("google-chrome"))
        page = browser.new_page(viewport=dict(width=1360,height=900),has_touch=True,offline=True)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("request", lambda req: errors.append(req.url) if req.url.startswith("http") else None)
        exercise(page)
        assert not errors, errors
        browser.close()

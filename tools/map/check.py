"""Check the extracted, network-independent map and its real bridge trace."""
from hashlib import sha256
import json
import re
import shutil
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from playwright.sync_api import sync_playwright

from build import ASSET, OUTPUT, ROOT, V2, build


def anchors(doc):
    # GitHub keeps letters and decimal digits, but drops the superscript in I²C.
    headings = re.findall(r"^#+ (.*)$", doc.read_text(), re.M)
    return {"".join(c for c in h.lower() if c.isalpha() or c.isdecimal() or c in " _-")
            .replace(" ", "-") for h in headings}


def links():
    for doc in (ROOT / "README.md", ROOT / "docs/experiments.md"):
        for link in re.findall(r"\]\(([^)]+)\)", doc.read_text()):
            if link.startswith("https://"):
                continue
            path, _, anchor = link.partition("#")
            target = doc.parent / path if path else doc
            assert target.exists(), (doc, link)
            if anchor:
                assert anchor in anchors(target), (doc, link)
    print("Local links and headings OK")


def exercise(page):
    with ZipFile(ASSET) as z:
        page.set_content(z.read(OUTPUT.name).decode())
    canvas = page.locator("#canvas")
    assert page.locator("[data-node]").count() == 11
    for key, count in (("gates",13), ("precheck",10), ("timing",3), ("layout",7)):
        page.locator(f'[data-node="{key}"]').click()
        assert page.locator("#detail li, #detail tbody tr").count() == count, key
        assert page.locator("#action").is_hidden()
    targets = anchors(ROOT / "docs/weave2.md")
    for i in range(11):
        page.select_option("#jump", str(i))
        url, fragment = page.locator("#reference").get_attribute("href").split("#")
        assert url == "https://github.com/Unlighter/ASIC-/blob/main/docs/weave2.md"
        assert fragment in targets, (i, fragment)
    page.select_option("#jump","4")
    assert "Transmit SPI" in page.inner_text("#title")
    page.click("#focus")
    assert page.inner_text("#scale") == "310%"
    with page.expect_download() as download:
        page.click("#svg")
    root = ET.parse(download.value.path()).getroot()
    assert root.attrib["viewBox"] == "0 0 1120 746"
    assert sum("data-node" in el.attrib for el in root.iter()) == 11

    box = canvas.bounding_box()
    x, y = box["x"] + box["width"]/2, box["y"] + box["height"]/2
    def origin():
        return page.eval_on_selector("#canvas svg", "el => el.viewBox.baseVal.x")
    before = origin()
    page.mouse.move(x,y)
    page.mouse.down()
    page.mouse.move(x-90,y,steps=5)
    page.mouse.up()
    assert origin() > before and page.input_value("#jump") == "4"
    canvas.press("ArrowLeft")
    assert origin() < before + 1
    canvas.press("0")
    assert page.inner_text("#scale") == "100%"
    page.click("#plus")
    assert page.inner_text("#scale") == "135%"
    page.click("#minus")
    assert page.inner_text("#scale") == "100%"
    page.locator('[data-node="studio"]').press("Enter")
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
    expected = json.loads((V2 / "captures.json").read_text())["bridge"]
    assert sha256(stream.encode()).hexdigest() == expected
    print("Embedded bridge matches all 27,040 RTL samples")

    original = studio.locator("#code").input_value()
    studio.locator("#code").fill(original+"\n# unsaved edit")
    page.click("#show-map")
    page.click('[data-node="a"]')
    page.click("#action")
    assert "Station A" in studio.locator("#pc").inner_text()
    studio.locator('[data-index="3"]').click()
    assert studio.locator("#code").input_value().endswith("# unsaved edit")
    assert studio.locator("#presets option").count() == 9
    page.click("#show-map")

    for w in (320,390,768,1024):
        page.set_viewport_size(dict(width=w,height=820))
        for i in range(11):
            page.select_option("#jump",str(i))
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), (w,i)
        if page.is_enabled("#fit"):
            page.click("#fit")
    page.set_viewport_size(dict(width=390,height=820))
    page.locator('[data-node="d"]').tap()
    assert page.input_value("#jump") == "6" and page.inner_text("#scale")!="100%"
    page.click("#next")
    assert "Timing" in page.inner_text("#title")
    page.click("#previous")
    assert "Write over" in page.inner_text("#title")
    page.click("#show-studio")
    assert studio.locator("body").evaluate("()=>document.documentElement.scrollWidth<=innerWidth")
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

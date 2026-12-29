"""Cross-check the workbench against the Python tools and Icarus, clock by clock."""
from pathlib import Path
from hashlib import sha256
import json
import shutil
import subprocess
import sys

from playwright.sync_api import sync_playwright
from bundle import examples, work
from patterns import configure
sys.path[:0] = ["tools","boot"]
from asm import assemble, Program
from driver import load
from host import packet
from slots import pair, slot


def expected(sources):
    programs = [assemble(s) for s in sources]
    data = b"".join(packet(*row) for i,p in enumerate(programs) for row in load(i,p))
    return programs,data+packet(64,15)


def check_trace(page, project, index):
    page.select_option("#presets",str(index))
    page.click("#run")
    assert not page.locator("#status.bad").count(), page.locator("#status").inner_text()
    samples = page.evaluate("trace")
    programs = page.evaluate("images")
    source = project["code"][:]
    if index==5:
        # Independent 50/3 schedule with nearest-cycle boundaries.
        source[0] = "drive z1\ndelay 16\ndrive z0\ndelay 15\ndrive z1\ndelay 16\ndrive z0\ndelay 16\ndrive zz\nhalt"
    p, data = expected(source)
    for a,b in zip(p,programs):
        assert a==Program(tuple(b["words"]),b["entry"],b["vector"])
    assert len(samples)==1+project["cycles"]
    if index==0:
        for name,raw in [("spi",data),("flash",pair(slot(2,data),slot(2,data)))]:
            with page.expect_download() as item:
                page.click("#"+name)
            assert item.value.path().read_bytes()==raw
        assert page.evaluate("cpu.read(cpu.stations[0]['regs[1]'])")==91
    writes = bytearray()
    rx = project.get("receiver",{})
    for i,word in enumerate(rx.get("rows",[])):
        writes.extend(packet(128+i,word))
    for i,name in ((81,"limit"),(82,"offset"),(83,"pattern"),(84,"injury"),(80,"mode")):
        if name in rx:
            writes.extend(packet(i,rx[name]))
    writes.extend(data)
    if rx:
        expected_stream = b"".join(packet(*row) for row in configure(rx))+data
        with page.expect_download() as item:
            page.click("#spi")
        assert item.value.path().read_bytes()==expected_stream
        page.select_option("#startup","spi")
        page.click("#run")
        assert page.evaluate("trace")==samples
    (work/"image.txt").write_text(writes.hex("\n",4)+"\n")
    (work/"stim.txt").write_text(f'{samples[0]["input"]:02x}\n'+"".join(
        f'{s["ui"]:02x}{s["input"]:02x}\n' for s in samples[1:]))
    result = subprocess.run(["vvp","lab-replay"],cwd=work,check=True,capture_output=True,text=True)
    lines = [x for x in result.stdout.splitlines() if len(x)==6]
    assert len(lines)==len(samples), result.stdout[-120:]
    for cycle,(s,line) in enumerate(zip(samples,lines)):
        wanted = f'{s["uo"]:02x}{s["out"]:02x}{s["oe"]:02x}'
        assert line==wanted,(index,cycle,line,wanted)
    (work/f"capture{index}.txt").write_text("\n".join(lines)+"\n")
    digest = sha256((work/f"capture{index}.txt").read_bytes()).hexdigest()
    assert digest==json.loads(Path("weave/v2/captures.json").read_text())[str(index)]
    print(project["title"],len(samples),"matching pin observations",flush=True)
    return samples


def exercise(browser,path):
    errors = []
    page = browser.new_page(viewport={"width":1200,"height":960})
    page.on("pageerror",lambda err: errors.append(str(err)))
    page.set_content(path.read_text())
    page.wait_for_function("document.getElementById('status').textContent==='Clock 535'")
    for i,p in enumerate(examples()):
        check_trace(page,p,i)
    page.select_option("#presets","5")
    for mode in ("spi","flash"):
        page.select_option("#startup",mode)
        page.click("#run")
        assert page.evaluate("trace[1].oe===1 && trace[1].out===1 && trace[18].out===0")
    page.select_option("#startup","debug")
    page.fill("#code",".rate 50000000\ndelay 10\n.end 1")
    page.click("#reset")
    assert "Missed deadline by 9" in page.inner_text("#status")
    page.fill("#code","li r0 7\naddi r0 1\nhalt")
    page.fill("#break","1")
    page.click("#run")
    assert page.evaluate("trace.length===2 && trace[1].pc[0]===1")
    page.click("#step")
    assert page.evaluate("cpu.read(cpu.stations[0]['regs[0]'])===8")
    with page.expect_download() as save:
        page.click("#save")
    page.set_input_files("#file",save.value.path())
    page.wait_for_function("trace.length===1")
    assert page.input_value("#code").startswith("li r0 7")
    page.click("#step")
    with page.expect_download() as vcd:
        page.click("#vcd")
    assert "#20000\n" in vcd.value.path().read_text()
    page.set_viewport_size({"width":390,"height":810})
    assert page.evaluate("document.documentElement.scrollWidth<=390")
    assert not errors,errors
    page.close()


if __name__=="__main__":
    subprocess.run(["iverilog","-g2012","-s","replay","-o",work/"lab-replay",
                    "weave/v2/replay.v",*work.glob("[a-z]*.v")],check=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium") or shutil.which("google-chrome"))
        exercise(browser,Path(sys.argv[1]) if len(sys.argv)>1 else work/"Weave.html")
        browser.close()

# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Static site assembly from layout and replay results.

"""Build a self-contained GitHub Pages directory from checked layout and pin data."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
from zipfile import ZipFile
import sys

import gdstk
import numpy as np
from PIL import Image

sys.path.insert(0, "bench")
from rig import check, fingerprint, resolved
from trial import NAMES

ROOT = Path("build/pages")
LAYOUT = Path("build/layout/clean65")
TRACE = Path("build/bench/replay-rtl")
# Color is a legend, not material reflectance. The alpha channel shows
# the local density of each drawing layer in an orthographic projection.
COLORS = ["#579bea", "#a2d1ff", "#47e1cf", "#baf4ee", "#ed884c", "#ffcf8c", "#ffc051"]


def render():
    sys.path.insert(0,"tools")
    from clean65 import GDS as digest
    check(sha256((LAYOUT/"chip.gds").read_bytes()).hexdigest() == digest, "unknown layout")
    # Count occupied subpixels via four corner differences per rectangle.
    # This keeps all 4.46 million rectangles in the overview without requiring
    # the browser to hold 4.46 million separate objects at startup.
    w, h, factor = 1536, 633, 3
    with np.load(LAYOUT/"layers.npz") as arrays:
        check(len(arrays.files) == 7, "missing layers")
        for i, (name, color) in enumerate(zip(arrays.files, COLORS)):
            boxes = arrays[name].astype(np.float64)
            boxes *= np.array([w/1724160, h/710640]*2) * factor
            x, y = np.floor(boxes[:, :2]).astype(int).T
            u, v = np.ceil(boxes[:, 2:]).astype(int).T
            grid = np.zeros((h*factor+1, w*factor+1), dtype=np.int32)
            for a, b, n in ((x,y,1), (u,v,1), (x,v,-1), (u,y,-1)):
                np.add.at(grid, (b,a), n)
            for axis in (0,1):
                np.cumsum(grid, axis=axis, dtype=grid.dtype, out=grid)
            density = (grid[:-1,:-1] > 0).reshape(h,factor,w,factor).sum((1,3))
            image = Image.fromarray(density[::-1].astype("uint8"))
            image.putpalette(bytes.fromhex(color[1:]) * 10)
            image.save(ROOT/f"level{i}.png", transparency=bytes(round(255*x/9) for x in range(10)))
    shutil.copy(LAYOUT/"Portrait65-Clean-Layout.html", ROOT/"portrait65.html")
    shutil.copy("evidence/65mhz-clean/Signum.oas", ROOT/"portrait65.oas")
    shutil.copy("build/layout/portrait/Portrait-Layout.html", ROOT/"portrait.html")
    shutil.copy("evidence/60mhz/Signum.oas", ROOT/"portrait.oas")
    shutil.copy("build/layout/signum/Signum-Layout.html", ROOT/"layout.html")


def portrait():
    # Independent macro from the experimental floorplan. Do not merge its
    # geometry into the signed-off baseline overview.
    src = Path("site/geometry/portrait.gds")
    check(sha256(src.read_bytes()).hexdigest() ==
          "d38650656f1e85bd8568cfb17868f8c04abf15c03490710f0d45dcb02bfa0de5",
          "experimental macro changed")
    block, = gdstk.read_gds(src).top_level()
    paths, metal = [], []
    for shape in block.get_polygons(layer=10, datatype=0):
        (x, y), (u, v) = shape.bounding_box()
        metal.extend(round(a * 1000) for a in (x, y, u, v))
        paths.append(f"M{x:.2f} {y:.2f}H{u:.2f}V{v:.2f}H{x:.2f}Z")
    check(len(paths) == 1837, "unexpected Metal2 geometry")
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 177.6 264.6">'
           '<path transform="translate(0 264.6) scale(1 -1)" fill="#ffce77" d="'
           + ''.join(paths) + '"/></svg>')
    (ROOT/"portrait.svg").write_text(svg)
    shutil.copy(src, ROOT)
    data = dict(digest=sha256(src.read_bytes()).hexdigest(),
                regions=[dict(name="Portrait", x=0, y=0, w=177.6, h=264.6,
                              layers=[[],[],metal,[],[],[],[]])])
    viewer = Path("lab/die-view.html").read_text()
    viewer = viewer.replace("/*GDS*/null", json.dumps(data)).replace("data.regions[1]", "data.regions[0]")
    viewer = viewer.replace("Inside the interconnect", "Portrait · Metal2 macro")
    viewer = viewer.replace("These are three windows from the verified Signum layout.",
                            "Standalone experimental macro, with local coordinates.")
    viewer = viewer.replace("Projected metal layers from the routed Signum layout",
                            "Metal2 artwork geometry in the pinless block")
    viewer = viewer.replace("8 × 4 &nbsp; / &nbsp; ROUTED GEOMETRY", "STANDALONE MACRO")
    viewer = viewer.replace("lower left of the die", "lower left of the block")
    viewer = viewer.replace("for(let i=6;i>=0;i--){", "for(let i=2;i>=2;i--){")
    viewer = viewer.replace('<label>Layer spacing', '<label style="display:none">Layer spacing')
    viewer = viewer.replace("value=29;", "value=62;")
    viewer = viewer.replace('value=-24;', 'value=-10;')
    (ROOT/"artwork.html").write_text(viewer)


def lab():
    traces = {}
    studio = Path("lab/Signum.html").read_text()
    from timing import PROGRAM
    before, rest = studio.split("const DEMOS=", 1)
    demos, end = json.JSONDecoder().raw_decode(rest)
    check(len(demos) == 20, "update replay links for new studio programs")
    for mhz, baud in [(60, "1.5"), (65, "1.625")]:
        demos.append(dict(title=f"{mhz} MHz · Four UART senders", hz=mhz*1_000_000, cycles=801,
                          stim="0 ff 00", code=[PROGRAM]*4,
                          note="Each station drives two 0x55 characters on its even pad. "
                               f"40 clocks per bit at {mhz} MHz gives {baud} Mbaud. "
                               "The studio models logic. The slow-corner replay measures delay separately."))
    studio = before+"const DEMOS="+json.dumps(demos)+rest[end:]
    titles = [p["title"] for p in demos]
    for name, record in json.loads(Path("evidence/trial.json").read_text()).items():
        src = TRACE / (name+".trace")
        words = [int(row, 16) for row in src.read_text().splitlines()]
        check(len(words) == record["samples"] and fingerprint(words) == record["sha256"], name)
        pins = [resolved(word) for word in words[1:-2]]
        changes = [[k,v] for k,v in enumerate(pins) if not k or v != pins[k-1]]
        labels = {"i2s":["SD","SCK","WS"], "ps2":["Data","Clock"],
                  "mdio":["MDIO","MDC"]}.get(name, ["Data"])
        title = ("Draw · " if record["drawn"] else "Extra · ") + NAMES[name]
        traces[name] = dict(record, title=NAMES[name], labels=labels, count=len(pins),
                            preset=titles.index(title), changes=changes)
        for ext in [".trace", ".bin", ".json"]:
            shutil.copy(TRACE/(name+ext), ROOT)
    margin = json.loads(Path("evidence/margin.json").read_text())
    data = dict(traces=traces, margin=margin, colors=COLORS)
    (ROOT/"data.js").write_text("const evidence = "+json.dumps(data,ensure_ascii=False)+";\n")
    # Supply deep links without changing the archived simulator or its defaults.
    start = "loadProject(DEMOS[0]);advance(project.cycles);"
    check(studio.count(start) == 1, "studio startup changed")
    (ROOT/"studio.html").write_text(studio.replace(start, """
    function loadExample() {
        const choice = Number(location.hash.slice(1));
        const index = Number.isInteger(choice) && DEMOS[choice] ? choice : 0;
        $("presets").selectedIndex = index;
        loadProject(DEMOS[index]);
        advance(project.cycles);
    }
    window.addEventListener("hashchange", loadExample);
    loadExample();"""))
    with ZipFile("lab/Signum-Map.zip") as archive:
        (ROOT/"map.html").write_bytes(archive.read("Signum-Map.html"))
    for path in ["lab/Signum-Map.zip", "evidence/Signum.oas", "evidence/receipt.json",
                 "docs/signum-sram.jpg", "docs/uart-margin.svg"]:
        shutil.copy(path, ROOT)


if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=True)
    render()
    portrait()
    lab()
    for source in ("index.html", "screen.css", "explore.js", "logo.svg"):
        shutil.copy(Path("site")/source, ROOT)
    (ROOT/".nojekyll").touch()

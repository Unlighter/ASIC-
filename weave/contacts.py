"""Physically cross-check the CMOS5L shuttle interface and SRAM contacts.

Run from the repository root after installing gdstk. This is independent
of the OpenROAD power grid report and does not replace LVS or precheck.
"""
import argparse
from collections import Counter
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import gdstk


def require(ok, message):
    if not ok:
        raise ValueError(message)


def contacts(top, columns):
    counts = Counter()
    macros = [r for r in top.references if r.cell_name == "RM_IHPSG13_1P_256x32_c2_bm_bist"]
    require(len(macros) == 4, "expected four SRAM instances")
    routing = top.get_polygons(depth=0, layer=50, datatype=0)
    for cell in macros:
        # Read transformed pin markers, text and conductor polygons directly
        # from the macro GDS, including the two reflected instances.
        pads = cell.get_polygons(layer=50, datatype=2)
        labels = cell.get_labels(layer=50, texttype=25)
        require(len(pads) == len(labels) == 104, "unexpected SRAM layout")
        shared = gdstk.boolean(routing, cell.get_polygons(layer=50, datatype=0), "and")
        for pad in pads:
            label, = [item for item in labels if pad.contain(item.origin)]
            rail = {"VSS!":"VGND", "VDD!":"VPWR", "VDDARRAY!":"VPWR"}[label.text]
            x = round(label.origin[0]*1000)
            require(columns[x] == rail, f"wrong rail at {label.origin}")
            # A 2.1 x 4 um bridge gives at least 8.4 square microns.
            overlap = sum(p.area() for p in gdstk.boolean(shared, pad, "and"))
            require(overlap >= 8.399, f"short contact at {label.origin}: {overlap}")
            counts[label.text] += 1
    require(counts == {"VSS!":144, "VDD!":144, "VDDARRAY!":128}, "supply port count")
    print("SRAM Metal4 contacts", dict(counts))


def interface(top, lef, columns):
    drawing = top.get_polygons(depth=0, layer=50, datatype=0)
    markers = top.get_polygons(depth=0, layer=50, datatype=2)
    ports = []
    for rail in ("VGND", "VPWR"):
        body = lef.split("PIN "+rail+"\n")[1].split("END "+rail)[0]
        require(set(re.findall(r"LAYER (\w+)", body)) == {"Metal4"}, rail+" layer")
        xs = set()
        for rect in re.findall(r"RECT ([0-9. ]+);", body):
            x1, y1, x2, y2 = [float(v) for v in rect.split()]
            x = round((x1+x2)*500)
            require(columns[x] == rail and x not in xs, f"unexpected {rail} port at {x}")
            require(0 <= y1 <= 10 and 700.64 <= y2 <= 710.64 and x2-x1 >= 2.099,
                    f"short {rail} port at {x}")
            xs.add(x)
            ports.append(gdstk.rectangle((x1,y1), (x2,y2)))
        require(len(xs) == 18, f"missing {rail} trunks")
    require(not gdstk.boolean(ports, drawing, "not"), "LEF extends beyond drawn Metal4")
    # Signal I/O uses short, narrow Metal4 rectangles on the top edge.
    supply = [p for p in markers if p.area() > 10]
    require(not gdstk.boolean(ports, supply, "xor"), "LEF and GDS supply markers differ")
    print("36 continuous LEF ports backed by Metal4 and GDS pin markers")


def inspect(path):
    with ZipFile(path) as bundle, TemporaryDirectory() as tmp:
        stem = "tt_submission/tt_um_unlighter_weave"
        gds = Path(tmp)/"tile.gds"
        gds.write_bytes(bundle.read(stem+".gds"))
        top, = gdstk.read_gds(gds).top_level()
        require(top.name == "tt_um_unlighter_weave", "unexpected layout")
        require(top.bounding_box() == ((0.,0.),(1724.16,710.64)), "tile boundary")
        grid = bundle.read("src/supply.tcl").decode()
        columns = {int(x):net for net,x in re.findall(r"^    (VPWR|VGND) (\d+)$", grid, re.M)}
        require(len(columns) == 180, "unexpected stripe count")
        contacts(top, columns)
        interface(top, bundle.read(stem+".lef").decode(), columns)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", nargs="?", default="weave/Weave-CMOS5L.zip")
    inspect(parser.parse_args().archive)

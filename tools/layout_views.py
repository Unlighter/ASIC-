# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Inspect the routed die and one of its two-input XOR cells in KLayout.

"""Read OASIS or GDS without writing mask data. Requires the klayout Python package."""
import argparse
from hashlib import sha256
from pathlib import Path

import klayout.db as db
import klayout.lay as lay

# IHP SG13CMOS5L drawing purposes. Each entry gives the legend name,
# the display color and the KLayout stipple index for the cell view.
DEVICES = {
    31: ("N-well", 0x265B58, 11),
    14: ("p implant", 0x673F74, 15),
    1: ("Active", 0x24B982, 7),
    5: ("Gate poly", 0xFB8852, 9),
    6: ("Contact", 0xFFEFB3, 0),
    8: ("Metal 1", 0x4DBFF8, 5),
}
ROUTE = {
    8: ("Metal 1", 0x362264, 1),
    19: ("Via 1", 0xA977FA, 0),
    10: ("Metal 2", 0x6936BD, 1),
    29: ("Via 2", 0xFAC6FE, 0),
    30: ("Metal 3", 0xC187F5, 1),
    49: ("Via 3", 0xFBD588, 0),
    50: ("Metal 4", 0x58AADD, 1),
}
MONO = {k: (name, shade*0x010101, pattern)
        for (k,(name,_,pattern)),shade in zip(ROUTE.items(), (69,90,116,132,151,192,226))}
GATE = "sg13cmos5l_xor2_1"


def palette(view, spec):
    # Keep drawing shapes separate from text, label, pin and blockage purposes.
    for layer in view.each_layer():
        key = layer.source_layer
        layer.visible = key in spec and layer.source_datatype == 0
        if layer.visible:
            name, rgb, stipple = spec[key]
            layer.name = f"{name} ({key}/0)"
            layer.frame_color = layer.fill_color = rgb
            layer.dither_pattern = stipple
            layer.transparent = False


def locate(top):
    # An OASIS repetition can place distant copies of the same cell.
    # Use each member's transform, not the bounding box of the entire array.
    locations = []
    center = top.dbbox().center()
    for inst in top.each_inst():
        if inst.cell.name != GATE:
            continue
        for tr in inst.dcell_inst.each_trans():
            if tr.is_mirror() or tr.angle != 0:
                continue
            pt = inst.cell.dbbox().transformed(tr).center()
            locations.append((pt.distance(center),pt.x,pt.y))
    if not locations:
        raise ValueError(f"No unrotated {GATE} in {top.name}")
    _, x, y = min(locations)
    return x, y


def render(path, out):
    out.mkdir(exist_ok=True,parents=True)
    view = lay.LayoutView()
    view.load_layout(str(path), 0)
    design = view.cellview(0).layout()
    top, = design.top_cells()
    if any("portrait" in c.name.lower() for c in design.each_cell()):
        raise ValueError("This view requires the four-SRAM layout without artwork")
    if top.dbbox() != db.DBox(0,0,1724.16,710.64):
        raise ValueError("Unexpected tile bounds")
    memories = sum(sum(1 for _ in inst.dcell_inst.each_trans())
                   for inst in top.each_inst() if inst.cell.name.startswith("RM_IHP"))
    if memories != 4:
        raise ValueError(f"Expected four memories, found {memories}")
    x, y = locate(top)
    print(f"{path}   SHA-256 {sha256(path.read_bytes()).hexdigest()}")
    print(f"{top.name}   {GATE} centered at ({x:.3f}, {y:.3f}) µm")
    for option,value in [("background-color","#050811"),("text-visible","false"),
                         ("grid-visible","false"),("show-cell-borders","false")]:
        view.set_config(option,value)
    view.max_hier()
    for name, spec in [("mono",MONO), ("routing",ROUTE)]:
        view.set_config("background-color", "#080808" if spec is MONO else "#050811")
        palette(view,spec)
        view.zoom_box(top.dbbox().enlarged(14,14))
        view.save_image(str(out/f"{name}.png"), 2400, 1024)
        view.save_layer_props(str(out/f"{name}.lyp"))
    palette(view,DEVICES)
    view.save_layer_props(str(out/"cells.lyp"))
    view.zoom_box(db.DBox(x-15,y-8.5,x+15,y+8.5))
    view.save_image(str(out/"rows.png"), 1500, 850)
    view.cellview(0).cell_name = GATE
    view.max_hier()
    view.zoom_box(design.cell(GATE).dbbox().enlarged(.15,.15))
    view.save_image(str(out/"xor.png"), 850, 850)


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("layout", type=Path, nargs="?", default=Path("evidence/signum65/Signum.oas"))
    cli.add_argument("--out",type=Path,default=Path("build/klayout"))
    opts=cli.parse_args()
    render(opts.layout,opts.out)

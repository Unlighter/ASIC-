# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Build the layer atlas and zoom data from the checked 65 MHz layout.

"""Build after tools/layout.py --plain65. No changes to GDS or OASIS."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import zlib

import gdstk
import numpy as np
from PIL import Image

sys.path[:0] = ["tools", "bench"]
from plain65 import GDS, TOP
from die import rectangles

SOURCE = Path("build/layout/signum65")
OUT = Path("build/pages")
WIDTH, HEIGHT = 1724160, 710640  # nm


def boxes(polygons):
    for poly in polygons:
        if poly.size == 4:
            (x, y), (u, v) = poly.bounding_box()
            yield round(x*1000), round(y*1000), round(u*1000), round(v*1000)
        else:
            yield from rectangles(poly)


def drawing(top, number, purpose=0):
    items = top.get_polygons(layer=number, datatype=purpose)
    return np.array(list(boxes(items)), dtype=np.int32)


def coverage(rects, color, output):
    # Paint on a subpixel grid via the four corners of each rectangle.
    # A small amount of widening keeps contacts visible at fit-to-die scale.
    w, h, s = 2304, 950, 3
    scale = np.array([w*s/WIDTH, h*s/HEIGHT]*2)
    xy = rects * scale
    xy[:, ::2] = xy[:, ::2].clip(0, w*s)
    xy[:, 1::2] = xy[:, 1::2].clip(0, h*s)
    x, y, u, v = np.rint(xy).astype(np.int32).T
    u = np.maximum(u, np.minimum(w*s, x+1))
    v = np.maximum(v, np.minimum(h*s, y+1))
    if output.stem == "cells":
        # GDS 189/4 also includes the full die boundary. Render the edges
        # alone or that one large rectangle would hide all the footprints.
        x, y, u, v = (np.concatenate(parts) for parts in [
            (x, u-1, x, x), (y, y, y, v-1), (x+1, u, u, u), (v, v, y+1, v)])
    diff = np.zeros((h*s+1, w*s+1), np.int32)
    for index, sign in [((y,x),1), ((v,x),-1), ((y,u),-1), ((v,u),1)]:
        np.add.at(diff, index, sign)
    for axis in (0, 1):
        np.cumsum(diff, axis, out=diff)
    level = (diff[:-1,:-1] > 0).reshape(h,s,w,s).sum(axis=(1,3))
    image = Image.fromarray(level[::-1].astype(np.uint8))
    image.putpalette(list(bytes.fromhex(color))*10)
    image.save(output, transparency=bytes((0,46,79,109,152,189,219,240,250,255)), bits=4)


def generate():
    chip = SOURCE/"chip.gds"
    if sha256(chip.read_bytes()).hexdigest() != GDS:
        raise ValueError("Unexpected GDS, rebuild the 65 MHz layout first")
    top, = gdstk.read_gds(chip).top_level()
    memories = [r.bounding_box() for r in top.references if r.cell_name.startswith("RM_IHP")]
    assert len(memories) == 4
    assert top.name == TOP and not any("portrait" in r.cell_name for r in top.references)
    # Pick the same unrotated XOR as the KLayout cell view, using GDS coordinates.
    gates = [r.bounding_box() for r in top.references
             if r.cell_name == "sg13cmos5l_xor2_1" and not r.x_reflection and not r.rotation]
    centers = [((a+c)/2, (b+d)/2) for (a,b),(c,d) in gates]
    gate = min(centers, key=lambda p: (p[0]-WIDTH/2000)**2 + (p[1]-HEIGHT/2000)**2)
    print("XOR center (µm)", gate)
    specs = []
    OUT.mkdir(exist_ok=True, parents=True)

    def plane(key, title, layer, color, weight, data):
        assert len(data) > 0 and np.all(data[:,2:] > data[:,:2])
        print(title, len(data), flush=True)
        coverage(data, color, OUT/(key+".png"))
        # The detailed stream is loaded only when zoomed. Each record has
        # signed delta x,y and positive width,height, all integer nanometres.
        if np.any(data[1:,0] < data[:-1,0]):
            data = data[np.lexsort((data[:,1],data[:,0]))]
        packed = data.astype("<i4", copy=True)
        packed[:,2:] -= packed[:,:2]
        packed[1:,:2] -= packed[:-1,:2].copy()
        (OUT/(key+".bin")).write_bytes(zlib.compress(packed.tobytes(), 6))
        specs.append(dict(key=key, name=title, layer=layer, color="#"+color,
                          alpha=weight, count=len(data)))

    bounds = drawing(top, 189, 4)
    plane("cells", "Cell outlines", "189/4", "bdbdbd", .14, bounds)
    for number, key, title, color, weight in [
        (1, "active", "Active", "737373", .65),
        (5, "poly", "Gate poly", "999999", .63),
        (6, "contact", "Contacts", "e8e8e8", .88),
    ]:
        plane(key, title, f"{number}/0", color, weight, drawing(top, number))

    with np.load(SOURCE/"layers.npz") as layers:
        assert sum(len(layers[k]) for k in layers.files) == 4595599
        numbers = [8,19,10,29,30,49,50]
        colors = ["585858","808080","707070","bdbdbd","969696","dedede","efefef"]
        for i, key in enumerate(layers.files):
            kind = "Via" if i%2 else "Metal"
            data = layers[key]
            if i == 6:
                # Check the top-level supply rails against the flattened drawing.
                rails = np.array([b for b in boxes(p for p in top.polygons if (p.layer,p.datatype)==(50,0))
                                  if b[3]-b[1] > 700000 and b[2]-b[0] == 2100])
                mask = (data[:,3]-data[:,1] > 700000) & (data[:,2]-data[:,0] == 2100)
                assert mask.sum() == 36 and set(map(tuple,rails)) == set(map(tuple,data[mask]))
                rails, data = data[mask], data[~mask]
            plane(kind.lower()+str(i//2+1), kind+" "+str(i//2+1), str(numbers[i])+"/0",
                  colors[i], [.96, .96, .76, .96, .97, .95, .96][i], data)
    plane("rails", "Supply rails", "50/0", "fafafa", .95, rails)
    pins = [p for p in top.polygons if (p.layer,p.datatype)==(50,2)]
    plane("pads", "Pin shapes", "50/2", "ffffff", 1., np.array(list(boxes(pins))))
    meta = dict(sha=GDS, width=WIDTH/1000, height=HEIGHT/1000, layers=specs,
                sram=sorted(memories), gate=gate)
    (OUT/"stack-data.js").write_text("const geometry = "+json.dumps(meta)+";\n")


if __name__ == "__main__":
    generate()

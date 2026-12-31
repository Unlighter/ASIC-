# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Draw the placed cell rows and a single inverter at higher scale.

"""Crop GDS polygons directly. Coordinates are in micrometres."""
from hashlib import sha256
from pathlib import Path
import sys
import gdstk

sys.path.insert(0,"bench")
from clean65 import GDS

# Drawing purpose 0, except for the 189/4 instance boundary.
PALETTE = {189:"#8c9cb5", 1:"#67ea88", 5:"#ff6856", 8:"#3bafff", 6:"#ffda68"}
CX, CY = 605.52, 364.685


def draw():
    path = Path("build/layout/clean65/chip.gds")
    assert sha256(path.read_bytes()).hexdigest()==GDS
    top, = gdstk.read_gds(path).top_level()
    nearby = [r for r in top.references if r.cell_name.startswith("sg13cmos5l_")
              and abs(r.origin[0]-CX)<40 and abs(r.origin[1]-CY)<18]
    inv, = [r for r in nearby if r.cell_name=="sg13cmos5l_inv_1"
            and abs(r.origin[0]-604.8)<.001 and abs(r.origin[1]-366.66)<.001]
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="540" viewBox="0 0 1200 540">',
           '<title>Signum logic rows and the highlighted IHP inverter at 605.52 µm, 364.685 µm</title>',
           '<defs>']
    for i, (k,color) in enumerate(PALETTE.items()):
        svg.append(f'<pattern id="h{k}" width="5" height="5" patternUnits="userSpaceOnUse" '
                   f'patternTransform="rotate({[0,45,75,-45,0][i]})"><rect width="5" height="5" '
                   f'fill="{color}" opacity=".09"/><path d="M0 0V5" stroke="{color}" opacity=".7" stroke-width="1.45"/></pattern>')
    svg.extend(['<clipPath id="rows"><rect x="22" y="61" width="790" height="402"/></clipPath>',
                '</defs><rect width="1200" height="540" rx="9" fill="#081321"/>',
                '<g font-family="DejaVu Sans Mono, monospace" fill="#eff7ff" font-size="19">',
                '<text x="22" y="37">Standard cells   /   GDS #23</text>',
                '<text x="846" y="37">Inverter   /   inv_1</text>'])
    def section(refs, x, y, scale):
        groups = {k:[] for k in PALETTE}
        for ref in refs:
            for poly in ref.get_polygons():
                layer = poly.layer
                if layer not in groups or poly.datatype != (4 if layer==189 else 0):
                    continue
                (a,b),(c,d)=poly.bounding_box()
                if a>CX+16 or c<CX-16 or b>CY+8.2 or d<CY-8.2:
                    continue
                pts = " ".join(f"{x+(u-CX)*scale:.2f},{y-(v-CY)*scale:.2f}" for u,v in poly.points)
                groups[layer].append(f'<polygon points="{pts}"/>')
        for k,items in groups.items():
            assert items
            fill = "none" if k==189 else f"url(#h{k})"
            svg.append(f'<g stroke="{PALETTE[k]}" stroke-width="{.5 if scale<30 else 1.2}" fill="{fill}">')
            svg.extend(items)
            svg.append('</g>')

    svg.append('<g clip-path="url(#rows)">')
    section(nearby,417,262,25)
    (x0,y0),(x1,y1) = inv.bounding_box()
    assert abs((x0+x1)/2-CX)<.001 and abs((y0+y1)/2-CY)<.001
    svg.append(f'<rect x="{417+(x0-CX)*25-3:.2f}" y="{262-(y1-CY)*25-3:.2f}" width="54" height="115.75" '
               'fill="none" stroke="#fff" stroke-width="2.4"/></g>')
    svg.append('<rect x="838" y="61" width="340" height="402" fill="#050e1c" stroke="#345067"/>')
    section([inv],1008,262,85)
    for pin in inv.get_labels():
        if pin.text not in {"A","Y"}:
            continue
        x,y = pin.origin
        left = pin.text=="A"
        at, direction = (887,1) if left else (1129,-1)
        px,py = 1008+(x-CX)*85,262-(y-CY)*85
        svg.append(f'<path d="M{at+direction*14} {py:.2f}H{px:.2f}" stroke="#ecfaff"/>'
                   f'<circle cx="{px:.2f}" cy="{py:.2f}" r="3" fill="#fff"/>'
                   f'<text text-anchor="middle" x="{at}" y="{py+7:.2f}">{pin.text}</text>')
    for x,k,label in [(22,1,"Active"),(170,5,"Gate poly"),(353,6,"Contact"),(516,8,"Metal 1"),(677,189,"Boundary")]:
        svg.append(f'<rect x="{x}" y="494" width="16" height="16" fill="{PALETTE[k]}"/>'
                   f'<text x="{x+27}" y="509">{label}</text>')
    svg.append('<path d="M939 494v10m0-5h85m0-5v10" stroke="#fff" stroke-width="2"/>'
               '<text x="1042" y="506">1 µm</text></g></svg>\n')
    return "\n".join(svg)


if __name__=="__main__":
    fig = draw()
    dest = Path("docs/signum-cells.svg")
    if "--check" in sys.argv:
        assert dest.read_text()==fig
    else:
        dest.write_text(fig)

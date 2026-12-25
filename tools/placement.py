"""Plot placement from the archived GDS. Optional dependency: gdstk."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import gdstk

groups = {
    "Logic": "#466380",
    "Clock and data buffers": "#49b1d1",
    "Delay cells": "#f5aa67",
    "Flip-flops": "#84f1be",
}


def classify(name):
    if not name.startswith("sg13cmos5l_"):
        return None
    kind = name.split("_")[1]
    if kind.startswith(("fill", "decap", "tie", "antenna")):
        return None
    if kind.startswith("df"):
        return "Flip-flops"
    if kind.startswith("dly"):
        return "Delay cells"
    if kind.startswith("buf"):
        return "Clock and data buffers"
    return "Logic"


def plot(top):
    # One mark per instance at the center of its transformed cell bounds.
    # File coordinates are in microns, Y increases upwards in GDS.
    (x0, y0), (x1, y1) = top.bounding_box()
    width, height = x1 - x0, y1 - y0
    cells = {name: [] for name in groups}
    for ref in top.references:
        name = classify(ref.cell.name)
        if name:
            (l, b), (r, t) = ref.bounding_box()
            x = round(30 + (l + r)/2 - x0)
            y = round(80 + y1 - (b + t)/2)
            cells[name].append(f"M{x} {y}h1")
    print({k: len(v) for k, v in cells.items()})
    page = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width+60} {height+170}" font-family="sans-serif">',
            '<title>Rivet standard cell placement, one mark per selected instance</title>',
            '<rect width="100%" height="100%" fill="#0a1219"/>',
            '<text x="30" y="50" font-size="30" fill="white">Rivet   /   Cell placement</text>',
            f'<text x="{width+30}" y="50" text-anchor="end" font-size="24" fill="#b5c8d2">{width:,.2f} × {height:,.2f} µm</text>',
            f'<rect x="30" y="80" width="{width}" height="{height}" stroke="#415366" fill="#071015"/>']
    left = 30
    for name, color in groups.items():
        d = "".join(sorted(cells[name]))
        page.append(f'<path d="{d}" stroke="{color}" stroke-width="3" stroke-linecap="round"/>')
        page.append(f'<circle cx="{left+7}" cy="{height+126}" r="7" fill="{color}"/>')
        page.append(f'<text x="{left+26}" y="{height+134}" fill="white" font-size="22">{name}  {len(cells[name]):,}</text>')
        left += width * (0.32 if name.startswith("Clock") else 0.21)
    return "\n".join(page + ["</svg>", ""])


if __name__ == "__main__":
    with TemporaryDirectory() as folder, ZipFile("evidence/Rivet-CMOS5L.zip") as z:
        layout = Path(folder) / "chip.gds"
        layout.write_bytes(z.read("tt_submission/tt_submission/tt_um_unlighter_rivet.gds"))
        top, = gdstk.read_gds(layout).top_level()
        assert top.name == "tt_um_unlighter_rivet"
        Path("docs/placement.svg").write_text(plot(top))

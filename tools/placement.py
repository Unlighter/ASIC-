"""Plot the top-level cell footprints of the two published Signum layouts."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import gdstk
from PIL import Image, ImageDraw, ImageFont, PngImagePlugin

from frozen import RELEASE_TOP

BUILDS = {
    "65": ("signum65/tt_submission.zip", "tt_um_unlighter_signum",
           "28138362f0a18a701263160894dd3ddee6a353e6a8b94eb0c4a59e78137a47fd"),
    "50": ("Signum-CMOS5L.zip", RELEASE_TOP,
           "e16ffe514e1e5ca9270cb6102e7eb9c1e933795ce38dcae6f45ac1449a533da1"),
}
PALETTE = {
    "SRAM": "#40ebe3", "Registers": "#ff649d", "Logic": "#8292ff",
    "Buffers": "#ff913f", "Delay": "#ffda70", "Ties": "#c5e7ff",
    "Physical": "#23324c",
}
WIDTH, HEIGHT = 1724160, 710640  # nanometres


def group(name):
    if name.startswith("RM_IHP"):
        return "SRAM"
    if not name.startswith("sg13cmos5l_"):
        raise ValueError(name)
    kind = name.removeprefix("sg13cmos5l_").split("_")[0]
    if kind.startswith("dlygate"):
        return "Delay"
    return {"buf": "Buffers", "dfrbpq": "Registers", "tiehi": "Ties", "tielo": "Ties",
            "fill": "Physical", "decap": "Physical", "antennanp": "Physical"}.get(kind, "Logic")


def placement(mhz):
    archive, module, digest = BUILDS[mhz]
    with ZipFile(Path("evidence") / archive) as z:
        gds = z.read("tt_submission/" + module + ".gds")
        config = json.loads(z.read("src/config.json"))
    if sha256(gds).hexdigest() != digest:
        raise ValueError("GDS differs from the released layout")
    with TemporaryDirectory() as work:
        path = Path(work) / "die.gds"
        path.write_bytes(gds)
        top, = gdstk.read_gds(path).top_level()
    assert top.name == module and top.bounding_box() == ((0., 0.), (WIDTH/1000, HEIGHT/1000))
    memory, = config["MACROS"].values()
    positions = {tuple(round(v*1000) for v in memory["instances"][f"stations[{i}].core.store.mem"]["location"]): tag
                 for i, tag in enumerate("ABCD")}
    cells, memories = [], {}
    for ref in top.references:
        if ref.cell_name.startswith("VIA_"):
            continue
        # The 189/4 outline is the placement boundary. Metal and implants may
        # overhang it. Depth zero keeps a memory's internal cells inside its macro.
        shape, = ref.get_polygons(depth=0, layer=189, datatype=4)
        assert shape.size == 4
        box = tuple(round(v*1000) for pt in shape.bounding_box() for v in pt)
        x, y, u, v = box
        assert 0 <= x < u <= WIDTH and 0 <= y < v <= HEIGHT
        kind = group(ref.cell_name)
        cells.append((kind, box))
        if kind == "SRAM":
            station = positions.pop((x, y))
            memories[station] = (box, ref.get_polygons(layer=50, datatype=0))
    assert not positions and len(memories) == 4
    return sorted(cells), memories


def plot(mhz, output, check=False):
    cells, memories = placement(mhz)
    counts = Counter(kind for kind, _ in cells)
    width, margin = 3200, 24
    scale = width / WIDTH
    height = round(HEIGHT * scale)
    ink = "#0b101b"
    image = Image.new("RGB", (width + margin*2, height + margin*2 + 112), ink)
    draw = ImageDraw.Draw(image)

    def project(box):
        x, y, u, v = box
        return (margin + round(x*scale), margin + round((HEIGHT-v)*scale),
                margin + round(u*scale), margin + round((HEIGHT-y)*scale))

    for kind, box in cells:
        x, y, u, v = project(box)
        draw.rectangle((x, y, max(u-2, x), v-2), fill=PALETTE[kind])
    label = ImageFont.truetype("DejaVuSans-Bold.ttf", 40)
    for station, (box, metal) in memories.items():
        x, y, u, v = project(box)
        draw.rectangle((x, y, u-1, v-1), fill="#096b79", outline=PALETTE["SRAM"], width=4)
        for poly in metal:
            draw.polygon([(margin + round(a*1000*scale), margin + round((HEIGHT-b*1000)*scale))
                          for a, b in poly.points], fill=PALETTE["SRAM"])
        cx, cy = (x+u)//2, (y+v)//2
        draw.rectangle((cx-110, cy-34, cx+110, cy+34), fill=ink)
        draw.text((cx, cy), "SRAM " + station, font=label, anchor="mm", fill="#ffffff")

    y = margin + height + 65
    draw.text((margin, y), f"Signum  /  {mhz} MHz", font=label, anchor="lm", fill="white")
    font = ImageFont.truetype("DejaVuSans.ttf", 38)
    x = margin + 550
    space = (width - 550 - sum(52 + round(draw.textlength(k, font=font)) for k in PALETTE)) // (len(PALETTE)-1)
    for kind, color in PALETTE.items():
        draw.rectangle((x, y-18, x+36, y+18), fill=color)
        draw.text((x+52, y), kind, font=font, fill="#edf1f9", anchor="lm")
        x += round(draw.textlength(kind, font=font)) + 52 + space
    assert x - space <= width + margin
    info = PngImagePlugin.PngInfo()
    info.add_text("GDS-SHA256", BUILDS[mhz][2])
    info.add_text("Counts", json.dumps(counts, sort_keys=True))
    if check:
        with Image.open(output) as saved:
            # Rasterized fonts can differ across systems. Compare the entire
            # die, excluding only the text tags over the four memories.
            assert saved.size == image.size and saved.mode == image.mode
            assert saved.info["GDS-SHA256"] == BUILDS[mhz][2]
            assert json.loads(saved.info["Counts"]) == counts
            area = (margin, margin, margin + width, margin + height)
            regions = [pic.crop(area) for pic in (image, saved)]
            for pic in regions:
                for box, _ in memories.values():
                    x, y, u, v = project(box)
                    cx, cy = (x+u)//2-margin, (y+v)//2-margin
                    ImageDraw.Draw(pic).rectangle((cx-110, cy-34, cx+110, cy+34), fill=ink)
            assert regions[0].tobytes() == regions[1].tobytes(), f"stale placement at {mhz} MHz"
        print(mhz, "MHz", len(cells), "placements verified")
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output, pnginfo=info)
    print(mhz, "MHz", len(cells), "placements", dict(counts))


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("build/placement"))
    cli.add_argument("--check", action="store_true", help="verify both published die images")
    args = cli.parse_args()
    for frequency in BUILDS:
        plot(frequency, (Path("docs") if args.check else args.out) / f"placement-{frequency}.png", args.check)

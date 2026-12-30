"""Convert a portrait stencil to a reproducible pinless IHP Metal2 block."""
from datetime import datetime
from pathlib import Path
from argparse import ArgumentParser
import re
import gdstk

WIDTH, HEIGHT = 177600, 264600  # nm, 370 placement sites by 70 rows
PITCH, END = 1080, 240
COLS, ROWS = 160, 240
NAME = "rivet_portrait"
OUT = Path("src/art")


def sample(stencil):
    # Integrate black area per physical bin. The input is a 2:3 stencil.
    from PIL import Image
    with Image.open(stencil) as src:
        if src.width * 3 != src.height * 2:
            raise ValueError("use a 2:3 stencil")
        mask = src.convert("L").resize((COLS, ROWS), Image.Resampling.BOX)
        return ["".join("1" if mask.getpixel((x,y)) < 156 else "0"
                        for x in range(COLS)) for y in range(ROWS)]


def build(bits):
    if len(bits) != ROWS or not all(re.fullmatch("[01]{160}", line) for line in bits):
        raise ValueError("expected 160 x 240 mask")
    lib = gdstk.Library(name="Rivet",unit=1e-6,precision=1e-9)
    cell = lib.new_cell(NAME)
    def box(a,b,c,d, layer, datatype=0):
        cell.add(gdstk.rectangle((a/1000,b/1000),(c/1000,d/1000),
                                 layer=layer,datatype=datatype))
    box(0,0,WIDTH,HEIGHT,189,4)
    left = (WIDTH - PITCH * COLS)//2
    base = (HEIGHT - PITCH * ROWS)//2
    # Adjacent scan lines overlap. Even diagonal contacts have a 480 nm
    # bridge and a single blank position leaves a 600 nm opening.
    for row, line in enumerate(reversed(bits)):
        y = base + row * PITCH
        for r in re.finditer("1+",line):
            x1, x2 = left+r.start()*PITCH-END, left+r.end()*PITCH+END
            box(x1,y-END,x2,y+PITCH+END,10)
    width, height = WIDTH/1000, HEIGHT/1000
    lib.write_gds(OUT/(NAME+".gds"), timestamp=datetime(2026,1,1))
    (OUT/(NAME+".lef")).write_text(f"""VERSION 5.8 ;
BUSBITCHARS "[]" ;
DIVIDERCHAR "/" ;
MACRO {NAME}
  CLASS BLOCK ;
  ORIGIN 0 0 ;
  FOREIGN {NAME} 0 0 ;
  SIZE {width:.3f} BY {height:.3f} ;
  SYMMETRY X Y ;
  OBS
    LAYER Metal1 ;
      RECT 0 0 {width:.3f} {height:.3f} ;
    LAYER Metal2 ;
      RECT 0 0 {width:.3f} {height:.3f} ;
  END
END {NAME}
END LIBRARY
""")
    restored, = gdstk.read_gds(OUT/(NAME+".gds")).top_level()
    assert restored.bounding_box() == ((0.,0.), (width,height))
    polys = restored.get_polygons(layer=10,datatype=0)
    assert all(p.size == 4 and p.area() > 2.4 for p in polys)
    area = sum(p.area() for p in gdstk.boolean(polys, [], "or"))
    print(f"{len(polys)} M2 rectangles, {area:.2f} square micrometres of metal")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--stencil", type=Path, help="replace the committed source mask")
    args = cli.parse_args()
    src = Path("art/portrait.bits")
    if args.stencil:
        src.write_text("\n".join(sample(args.stencil))+"\n")
    build(src.read_text().splitlines())

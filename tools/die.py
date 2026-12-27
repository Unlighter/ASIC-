"""Extract rectilinear Metal1–4 and Via1–3 drawing geometry from Rivet GDS."""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import gdstk

layers = [8,19,10,29,30,49,50]
windows = [
    ("Clock pin", 171, 687, 32, 23),
    ("Power rails", 846, 339, 36, 24),
    ("Signal routes", 525, 415, 30, 22),
]


def rectangles(polygon):
    # Partition an orthogonal polygon into horizontal strips. Pair the
    # vertical edges crossing the middle of each strip using even-odd fill.
    points = [(round(x*1000),round(y*1000)) for x,y in polygon.points]
    ys = sorted({y for x,y in points})
    edges = defaultdict(list)
    for (x,y),(u,v) in zip(points,points[1:]+points[:1]):
        if y == v:
            continue
        if x != u:
            raise ValueError("non-orthogonal boundary")
        for level in ys:
            if min(y,v) <= level < max(y,v):
                edges[level].append(x)
    for y,v in zip(ys,ys[1:]):
        xs = sorted(edges[y])
        assert len(xs)%2==0
        for x,u in zip(xs[::2],xs[1::2]):
            if u>x:
                yield x,y,u,v


def region(top, name, x, y, width, height):
    shapes = []
    def touches(box):
        (a,b),(c,d) = box
        return a < x+width and c > x and b < y+height and d > y
    for p in top.polygons:
        if p.layer in layers and p.datatype==0 and touches(p.bounding_box()):
            shapes.append(p)
    for path in top.paths:
        for p in path.to_polygons():
            if touches(p.bounding_box()):
                shapes.append(p)
    for ref in top.references:
        if touches(ref.bounding_box()):
            shapes.extend(ref.get_polygons())
    result = []
    for layer in layers:
        boxes = set()
        for p in shapes:
            if p.layer != layer or p.datatype or not touches(p.bounding_box()):
                continue
            for a,b,c,d in rectangles(p):
                left,bottom = max(0,a-x*1000),max(0,b-y*1000)
                right,upper = min(width*1000,c-x*1000),min(height*1000,d-y*1000)
                if left<right and bottom<upper:
                    boxes.add((left,bottom,right,upper))
        result.append([v for box in sorted(boxes) for v in box])
    print(name, [len(a)//4 for a in result])
    return dict(name=name,x=x,y=y,w=width,h=height,layers=result)


def main():
    with ZipFile("evidence/Rivet-CMOS5L.zip") as z, TemporaryDirectory() as tmp:
        p = Path(tmp)/"rivet.gds"
        p.write_bytes(z.read("tt_submission/tt_submission/tt_um_unlighter_rivet.gds"))
        digest = sha256(p.read_bytes()).hexdigest()
        assert digest==json.loads(Path("evidence/selected.json").read_text())["gds_sha256"]
        top, = gdstk.read_gds(p).top_level()
        data = dict(digest=digest, regions=[region(top,*w) for w in windows])
        text = Path("lab/die-view.html").read_text()
        marker = "/*GDS*/null"
        assert text.count(marker)==1
        Path("build").mkdir(exist_ok=True)
        Path("build/Die.html").write_text(text.replace(marker,json.dumps(data,separators=(",",":"))))


if __name__=="__main__":
    main()

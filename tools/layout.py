# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Complete routed layout export to HTML and GLB.

"""Extract all metal and via drawing layers from the archived Signum layout."""
from base64 import b64encode
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import struct
import sys
import zlib
import json
from zipfile import ZipFile
import gdstk
import numpy as np
from die import layers, rectangles
from frozen import RELEASE_TOP

out = Path("build/layout/signum")
out.mkdir(exist_ok=True,parents=True)
names = ["Metal1","Via1","Metal2","Via2","Metal3","Via3","Metal4"]
colors = ["34618b","8bbde3","1cb29b","97ecdd","d7723f","ffd29e","edb642"]


def extract(artwork=False, faster=False, clean65=False, plain65=False):
    filename = "evidence/Signum-CMOS5L.zip"
    member = f"tt_submission/{RELEASE_TOP}.gds"
    if plain65:
        sys.path.insert(0, "bench")
        from plain65 import ARCHIVE, GDS, TOP
        filename, expected = ARCHIVE, GDS
        member = f"tt_submission/{TOP}.gds"
    elif faster or clean65:
        sys.path.insert(0, "bench")
        if clean65:
            from clean65 import ARCHIVE, GDS
        else:
            from clock65 import ARCHIVE, GDS
        filename, expected = ARCHIVE, GDS
    elif artwork:
        from portrait import ARCHIVE, GDS
        filename, expected = ARCHIVE, GDS
    else:
        expected = json.loads(Path("evidence/receipt.json").read_text())["files"][member]
    with ZipFile(filename) as z:
        data = z.read(member)
    digest = sha256(data).hexdigest()
    assert digest==expected
    (out/"chip.gds").write_bytes(data)
    top, = gdstk.read_gds(out/"chip.gds").top_level()
    assert top.bounding_box()==((0.,0.),(1724.16,710.64))
    result = []
    for name,layer in zip(names,layers):
        polygons = top.get_polygons(layer=layer,datatype=0)
        boxes = set()
        for poly in polygons:
            if poly.size==4:
                (a,b),(c,d)=poly.bounding_box()
                assert abs((c-a)*(d-b)-poly.area())<1e-6
                boxes.add(tuple(round(v*1000) for v in (a,b,c,d)))
            else:
                boxes.update(rectangles(poly))
        # Lexicographic order allows a small delta stream with exact nm coordinates.
        array = np.array(sorted(boxes),dtype="<i4")
        assert np.all(array[:,:2]<array[:,2:])
        result.append(array)
        print(name,len(polygons),len(array),flush=True)
    np.savez(out/"layers.npz",*result)
    return digest,result


def archive(digest,arrays,name="Signum"):
    slices = []
    for boxes in arrays:
        a = boxes.copy()
        a[:,2:] -= a[:,:2]
        a[1:,:2] -= a[:-1,:2].copy()
        slices.append(a.tobytes())
    compressed = zlib.compress(b"".join(slices),7)
    payload = dict(colors=colors,names=names,count=list(map(len,arrays)),sha=digest,
                   boxes=b64encode(compressed).decode("ascii"))
    base = Path("lab/die-view.html").read_text()
    page, script = base.split("<script>")
    page = page.replace("Inside the interconnect","Explore the full die").replace(
        "These are three windows from the verified Signum layout.",
        "This movable window covers a 1724.16 × 710.64 µm die. The map widens thin lines for visibility.")
    page = page.replace("<main>", """<section id="strip">
      <canvas id="map" aria-label="Choose a location on the complete die"></canvas>
      <div><strong>1.72 × 0.71 mm</strong><p id="total">Decoding the seven drawing layers…</p>
      <button id="save">Save section PNG</button></div>
    </section><main>""")
    page = page.replace("</style>","""
#strip{display:flex;align-items:center;gap:24px;margin:18px 0;color:#a3bcc7}
#map{width:min(100%,485px);min-height:0;height:auto;cursor:crosshair;border:1px solid #37515a}
@media(max-width:720px){#strip{display:block}#strip div{margin-top:10px}}
</style>""")
    projection = "const $="+script.split("const $=",1)[1].split("</script>")[0]
    projection = projection.replace("region=r;","region=r;locator(r);")
    viewer = Path("lab/layout-map.js").read_text().replace("/*PROJECTION*/",projection)
    page = page.replace("Explore the full die","Explore the SRAM tile")
    viewer = viewer.replace('windowAt("Clock input",187,698,32,23)', 'windowAt("Clock input",187,699.14,32,23)')
    viewer = viewer.replace('windowAt("Rails",864,351)', 'windowAt("Supply trunks",866,351)')
    viewer = viewer.replace('windowAt("Signal paths",540,426)', 'windowAt("Array power",392,673)')
    viewer = viewer.replace('windowAt("Corner",1640,630)', 'windowAt("SRAM edge",1190,153)')
    if name == "Signum65":
        page = page.replace("Explore the SRAM tile", "Signum · 65 MHz · Four SRAMs")
    if name in ("Portrait", "Portrait65", "Portrait65-Clean"):
        mhz = 60 if name == "Portrait" else 65
        if name == "Portrait65-Clean":
            page = page.replace("Signum", "Signum · GDS #23")
        page = page.replace("Explore the SRAM tile", f"{mhz} MHz · Center artwork")
        page = page.replace("This movable window", "The Portrait view isolates Metal2. This movable window")
        viewer = viewer.replace('windowAt("Supply trunks",866,351)',
                                'windowAt("Portrait",862.08,355.32,198,285),windowAt("Supply trunks",866,351)')
        viewer = viewer.replace("region=r;locator(r);", """
  if (r.name==="Portrait" || region?.name==="Portrait") {
    shown.fill(r.name!=="Portrait");
    shown[2]=true;
  }
  region=r;locator(r);""")
        viewer = viewer.replace("  center();", """  center();
  if (r.name==="Portrait") { $("rot").value=0; $("elev").value=90; draw(); }""")
        viewer = viewer.replace('link.download="signum-', 'link.download="portrait-')
    template = page+"<script>\n"+viewer+"\n</script></html>\n"

    assert template.count("/*LAYOUT*/null")==1
    (out/(name+"-Layout.html")).write_text(template.replace("/*LAYOUT*/null",json.dumps(payload)))


def glb(digest,arrays,name="Signum"):
    # One reusable outward-facing unit cube. glTF meters are display units.
    doc = {"asset":{"version":"2.0","generator":"Signum","extras":{"sha256":digest}},
           "scene":0,"scenes":[{"nodes":list(range(7))}],"nodes":[],"meshes":[],
           "materials":[],"accessors":[],"bufferViews":[],
           "extensionsUsed":["EXT_mesh_gpu_instancing"],
           "extensionsRequired":["EXT_mesh_gpu_instancing"]}
    binary = bytearray()

    def accessor(a):
        index = len(doc["accessors"])
        doc["bufferViews"].append(dict(buffer=0,byteOffset=len(binary),byteLength=a.nbytes,target=34962))
        doc["accessors"].append(dict(bufferView=index,componentType=5126,count=len(a),type="VEC3",
                                     min=a.min(axis=0).tolist(),max=a.max(axis=0).tolist()))
        binary.extend(a.tobytes())
        return index

    vertices,normals = [],[]
    for axis in range(3):
        for sign in (-1,1):
            for k in ([0,1,3,0,3,2] if sign==1 else [0,3,1,0,2,3]):
                p = [0.,0.,0.]
                p[axis] = sign*.5
                normals.append([v*2 for v in p])
                p[(axis+1)%3]=(k&1)-.5
                p[(axis+2)%3]=(k>>1)-.5
                vertices.append(p)
    xyz = accessor(np.array(vertices,dtype="<f4"))
    normal = accessor(np.array(normals,dtype="<f4"))
    for i,boxes in enumerate(arrays):
        rgb = [(b/255)**2.2 for b in bytes.fromhex(colors[i])]
        doc["materials"].append(dict(name=names[i],pbrMetallicRoughness=dict(
            baseColorFactor=rgb+[1],metallicFactor=.18,roughnessFactor=.6)))
        doc["meshes"].append(dict(primitives=[dict(attributes=dict(POSITION=xyz,NORMAL=normal),material=i)]))
        a,b,c,d = boxes.T
        # Y is up. X and -Z span the wafer. Stretch Z-stack depth for inspection.
        centers = np.column_stack(((a+c)/2-862080,np.full(len(a),i*450),355320-(b+d)/2))
        size = np.column_stack((c-a,np.full(len(a),600 if i%2 else 300),d-b))
        attrs = dict(TRANSLATION=accessor((centers/1e6).astype("<f4")),
                     SCALE=accessor((size/1e6).astype("<f4")))
        doc["nodes"].append(dict(name=names[i],mesh=i,
            extensions={"EXT_mesh_gpu_instancing":{"attributes":attrs}}))
    doc["buffers"]=[dict(byteLength=len(binary))]
    desc = json.dumps(doc,separators=(",",":")).encode()
    desc += b" "*(-len(desc)%4)
    header = struct.pack("<4sIIII",b"glTF",2,len(desc)+len(binary)+28,len(desc),0x4e4f534a)
    with (out/(name+".glb")).open("wb") as f:
        f.write(header)
        f.write(desc)
        f.write(struct.pack("<I4s",len(binary),b"BIN\0"))
        f.write(binary)


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    build = cli.add_mutually_exclusive_group()
    build.add_argument("--portrait", action="store_true", help="extract the 60 MHz artwork build")
    build.add_argument("--65mhz", dest="faster", action="store_true", help="extract 65 MHz layout A")
    build.add_argument("--clean65", action="store_true", help="extract 65 MHz build #23")
    build.add_argument("--plain65", action="store_true", help="extract 65 MHz Signum without artwork")
    args = cli.parse_args()
    if args.plain65:
        out, variant = Path("build/layout/signum65"), "Signum65"
        colors = ["585858","808080","707070","bdbdbd","969696","dedede","efefef"]
    elif args.clean65:
        out, variant = Path("build/layout/clean65"), "Portrait65-Clean"
    elif args.faster:
        out, variant = Path("build/layout/portrait65"), "Portrait65"
    elif args.portrait:
        out, variant = Path("build/layout/portrait"), "Portrait"
    else:
        variant = "Signum"
    out.mkdir(parents=True, exist_ok=True)
    digest, arrays = extract(args.portrait, args.faster, args.clean65, args.plain65)
    glb(digest, arrays, variant)
    archive(digest, arrays, variant)

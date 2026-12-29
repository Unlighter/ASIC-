"""Extract all metal and via drawing layers from the archived Rivet layout."""
from base64 import b64encode
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import struct
import zlib
import json
from zipfile import ZipFile
import gdstk
import numpy as np
from die import layers, rectangles

out = Path("build/layout")
out.mkdir(exist_ok=True,parents=True)
names = ["Metal1","Via1","Metal2","Via2","Metal3","Via3","Metal4"]
colors = ["34618b","8bbde3","1cb29b","97ecdd","d7723f","ffd29e","edb642"]


def extract(weave=False, weave2=False):
    if weave2:
        filename = "weave/v2/Weave2-CMOS5L.zip"
        member = "tt_submission/tt_um_unlighter_weave2.gds"
        expected = json.loads(Path("weave/v2/receipt.json").read_text())["files"][member]
    elif weave:
        filename = "weave/Weave-CMOS5L.zip"
        member = "tt_submission/tt_um_unlighter_weave.gds"
        expected = json.loads(Path("weave/receipt.json").read_text())["files"][member]
    else:
        filename = "evidence/Rivet-CMOS5L.zip"
        member = "tt_submission/tt_submission/tt_um_unlighter_rivet.gds"
        expected = json.loads(Path("evidence/selected.json").read_text())["gds_sha256"]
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


def archive(digest,arrays,name="Rivet"):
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
        "These are three windows from the verified Rivet layout.",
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
    if name in ("Weave","Weave2"):
        page = page.replace("Rivet", "Rivet Weave").replace("Explore the full die","Explore the SRAM tile")
        viewer = viewer.replace('windowAt("Clock input",187,698,32,23)', 'windowAt("Clock input",187,699.14,32,23)')
        viewer = viewer.replace('windowAt("Rails",864,351)', 'windowAt("Supply trunks",866,351)')
        viewer = viewer.replace('windowAt("Signal paths",540,426)', 'windowAt("Array power",392,673)')
        viewer = viewer.replace('windowAt("Corner",1640,630)', 'windowAt("SRAM edge",1190,153)')
        viewer = viewer.replace('link.download="rivet-', 'link.download="weave-')
    if name == "Weave2":
        page = page.replace("Rivet Weave","Rivet Weave 2")
        viewer = viewer.replace('link.download="weave-', 'link.download="weave2-')
    template = page+"<script>\n"+viewer+"\n</script></html>\n"

    assert template.count("/*LAYOUT*/null")==1
    (out/(name+"-Layout.html")).write_text(template.replace("/*LAYOUT*/null",json.dumps(payload)))


def glb(digest,arrays,name="Rivet"):
    # One reusable outward-facing unit cube. glTF meters are display units.
    doc = {"asset":{"version":"2.0","generator":"Rivet","extras":{"sha256":digest}},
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
    variant = cli.add_mutually_exclusive_group()
    variant.add_argument("--weave2", action="store_true", help="inspect the flash-capable layout")
    variant.add_argument("--weave", action="store_true", help="inspect the separate four-SRAM layout")
    args = cli.parse_args()
    name = "Weave2" if args.weave2 else "Weave" if args.weave else "Rivet"
    if args.weave or args.weave2:
        out = out/name.lower()
        out.mkdir(exist_ok=True)
    digest,arrays = extract(args.weave,args.weave2)
    glb(digest,arrays,name)
    archive(digest,arrays,name)

"""Generate the offline Ethernet workbench from Yosys simple gates."""
from pathlib import Path
from hashlib import sha256
import json
import subprocess

root = Path(__file__).resolve().parents[1]


def model():
    path = root/"build/eth.json"
    path.parent.mkdir(exist_ok=True)
    source = root/"src/ethernet.v"
    script = ("read_verilog src/ethernet.v; hierarchy -top rivet_ethernet; proc; "
              "flatten; opt -full; techmap; opt -full; dffunmap; simplemap; "
              "opt_clean; check -assert; write_json build/eth.json")
    subprocess.run(["yosys","-qp",script],cwd=root,check=True)
    module = json.loads(path.read_text())["modules"]["rivet_ethernet"]
    nets = module["netnames"]
    def bus(name):
        return nets[name]["bits"]

    def bit(w):
        if w in ("0","1"):
            return int(w)
        assert isinstance(w,int) and w>=2, w
        return w

    inputs = {name:bus(name) for name,p in module["ports"].items()
              if p["direction"]=="input" and name!="clk"}
    outputs = {name:list(map(bit,bus(name))) for name in "pads crc number reason field observed gap locked malformed count".split()}
    ready = {0,1}.union(*inputs.values())
    cells, flops = {}, []
    for c in module["cells"].values():
        if c["type"] == "$scopeinfo":
            continue
        assert all(len(v)==1 for v in c["connections"].values())
        p = {k:bit(v[0]) for k,v in c["connections"].items()}
        if c["type"]=="$_DFF_P_":
            assert p["C"]==bus("clk")[0]
            flops += [p["Q"],p["D"]]
            ready.add(p["Q"])
        else:
            code = ["$_NOT_","$_AND_","$_OR_","$_XOR_","$_MUX_"].index(c["type"])
            cells[p["Y"]] = [code,p["A"],p.get("B",0),p.get("S",0)]
    assert len(flops)==296
    assert set(outputs["pads"][:3]) <= ready
    outputs["pads"] = outputs["pads"][:3]
    assert set().union(*outputs.values()) <= ready, {k:set(v)-ready for k,v in outputs.items()}
    logic = []
    while cells:
        count = len(cells)
        for y,args in list(cells.items()):
            if set(args[1:])<=ready:
                logic.extend([y]+args)
                ready.add(y)
                del cells[y]
        assert len(cells)<count
    assert set(flops)<=ready
    return dict(inputs=inputs,outputs=outputs,gates=logic,flops=flops,
                size=max(ready)+1,sha=sha256(source.read_bytes()).hexdigest())


if __name__=="__main__":
    data = json.dumps(model(),separators=(",",":"))
    script = (root/"lab/ether.js").read_text().replace("/*MODEL*/null",data)
    html = (root/"lab/frame-view.html").read_text().replace("/*SIMULATOR*/",script)
    (root/"lab/Frame.html").write_text(html)
    (root/"build/ether.cjs").write_text(script+"\nmodule.exports=simulate;\n")

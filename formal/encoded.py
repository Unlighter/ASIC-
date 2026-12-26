"""Check the encoded state via observable selector predicates, including aliases."""
from pathlib import Path
import json
import subprocess

b = Path("build")
top = "tt_um_unlighter_rivet"
script = Path("formal/synthesis.ys").read_text().split("design -save")[0]
script += f"""write_json build/before.json
synth -encfile build/encodings.txt -top {top} -flatten
check -assert
write_json build/after.json
"""
(b/"variant.ys").write_text(script)
subprocess.run(["yosys","-ql",b/"recode.log","build/variant.ys"],check=True)

fsm = "device_port.source"
encoding = {}
others = []
active = False
for row in (b/"encodings.txt").read_text().splitlines():
    if row.startswith(".fsm "):
        active = row == f".fsm {top} {fsm}"
    if active and row.startswith(".map"):
        _, old, new = row.split()
        assert new.count("1")==1
        encoding[int(old,2)] = new[::-1].index("1")
    if not active:
        others.append(row)
assert set(encoding)==set(range(9)),encoding
(b/"other.txt").write_text("\n".join(others)+"\n")

# Track every distinguishable octet source. The one-hot synthesizer
# can remove both NONE and STATUS because both select constant zero.
# Only add outputs. Preserve the original fanout in each netlist.
for name,key in [("gold","before"),("gate","after")]:
    m = json.loads((b/f"{key}.json").read_text())["modules"][top]
    signals = m["netnames"]
    bits = signals.pop(fsm)["bits"]
    select = []
    for n in (1,2,3,4,6,7,8):
        if key=="before":
            bit = max(i for cell in m["cells"].values() for port in cell["connections"].values() for i in port if type(i) is int)+1
            wires = dict(A=bits,B=list(f"{n:04b}"[::-1]),Y=[bit])
            m["cells"][f"decode_{n}"] = dict(hide_name=0,type="$eq",attributes={},
                parameters=dict(A_WIDTH=4,B_WIDTH=4,Y_WIDTH=1,A_SIGNED=0,B_SIGNED=0),
                port_directions=dict(A="input",B="input",Y="output"),connections=wires)
            signals[f"probe_{n}"] = dict(hide_name=0,bits=[bit],attributes={})
        else:
            bit = bits[encoding[n]]
        select.append(bit)
    m["ports"]["selected_bytes"] = dict(direction="output",bits=select)
    signals["selected_bytes"] = dict(hide_name=0,bits=select,attributes={})
    (b/f"{name}.json").write_text(json.dumps(dict(modules={name:m})))
script = """read_json build/gold.json
read_json build/gate.json
equiv_make -encfile build/other.txt gold gate comparison
""" + "hierarchy -top comparison\n" + Path("formal/synthesis.ys").read_text().split("hierarchy -top comparison\n")[1]
(b/"compare.ys").write_text(script)
subprocess.run(["yosys","-ql",b/"encoded.log",b/"compare.ys"],check=True)

"""Translate every Relay D pin and observable output to a Lean bit vector."""
import json
from pathlib import Path
import subprocess
import sys

source = Path(sys.argv[1]) if len(sys.argv)>1 else Path("src/relay.v")
dest = Path("build/processor.json")
subprocess.run(["yosys","-qp",f"read_verilog {source}; hierarchy -check -top rivet_relay; "
                "proc; memory_map; flatten; opt -full; techmap; opt -full; dffunmap; "
                f"simplemap; opt_clean; check -assert; write_json {dest}"],check=True)
m = json.loads(dest.read_text())["modules"]["rivet_relay"]


def bus(names):
    return [bit for name in names for bit in m["netnames"][name]["bits"]]


inputs = "response busy ready failed pins probe word host reset inspect".split()
state = [f"regs[{i}]" for i in range(8)]+"ticks ir delay halted execute pc pads".split()
outputs = "payload send_byte lane transfer debug_byte status pc pads".split()
for names, direction in [(inputs+["clk"],"input"),(outputs,"output")]:
    assert set(names)=={k for k,v in m["ports"].items() if v["direction"]==direction}
    assert all(bus([n])==m["ports"][n]["bits"] for n in names)

drivers, flops = {}, {}
for cell in m["cells"].values():
    gate = cell["type"]
    if gate=="$scopeinfo":
        continue
    wires = {n:v[0] for n,v in cell["connections"].items()}
    assert all(len(v)==1 for v in cell["connections"].values())
    if gate=="$_DFF_P_":
        assert wires["C"]==bus(["clk"])[0] and wires["Q"] not in flops
        flops[wires["Q"]] = wires["D"]
    else:
        assert wires["Y"] not in drivers
        drivers[wires["Y"]] = gate,wires
assert set(flops)==set(bus(state)) and len(flops)==len(bus(state))==120
known = {"0":"false","1":"true"}
for names,arg,width in [(inputs,"u",56),(state,"s",120)]:
    assert len(bus(names))==width
    for i,bit in enumerate(bus(names)):
        assert isinstance(bit,int) and bit not in known and bit not in drivers
        known[bit] = f"({arg}.getLsbD {i})"


def emit(name, bits):
    wires = known.copy()
    def expr(bit):
        if bit in wires:
            return wires[bit]
        gate,ports = drivers[bit]
        def pin(p):
            return expr(ports[p])
        ops = {"$_AND_":"&&","$_OR_":"||","$_XOR_":"^^"}
        if gate in ops:
            term = f"{pin('A')} {ops[gate]} {pin('B')}"
        elif gate=="$_NOT_":
            term = "!"+pin("A")
        elif gate=="$_MUX_":
            term = f"if {pin('S')} then {pin('B')} else {pin('A')}"
        else:
            raise ValueError((bit,gate))
        print(f"  let w{bit} := {term}")
        wires[bit] = f"w{bit}"
        return wires[bit]

    print(f"def {name} (s : BitVec 120) (u : BitVec 56) : BitVec {len(bits)} :=")
    terms = [f"BitVec.ofBool {expr(x)}" for x in reversed(bits)]
    print("  "+" ++ ".join(terms)+"\n")


print("import Std\nnamespace Processor\nnoncomputable section\nset_option maxRecDepth 16384\nset_option maxHeartbeats 160000000")
alu = Path("formal/Relay.lean").read_text().split("def action ",1)[1].split("theorem aluExact")[0]
print("def action "+alu)
emit("outputs",bus(outputs))
next_bits = [flops[bit] for bit in bus(state)]
emit("control",next_bits[64:])
# Slice the write ports into bytes so the decision procedure never needs
# to normalize a 64-bit adder-sized mux forest in a single invocation.
spec, trace = Path("formal/Processor.lean").read_text().split("-- Register lanes")
print(spec)
for i in range(8):
    emit(f"byte{i}", next_bits[8*i:8*i+8])
    print(f"""theorem reg{i} (s : State) (u : Input) :
    byte{i} s u = (writeback s u).extractLsb' {i*8} 8 := by
  unfold byte{i} writeback action retire retry readByte instruction
  bv_decide
""")
print(trace)

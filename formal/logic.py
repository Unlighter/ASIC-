"""Cut every flop at D/Q, compare all next-state and output functions."""
import json
from pathlib import Path
import subprocess

top = "tt_um_unlighter_rivet"
def yosys(script):
    subprocess.run(["yosys","-ql","build/logic.log","-p",script],check=True)

yosys(f"read_verilog src/*.v; hierarchy -check -top {top}; proc; flatten; "
      "memory_map; async2sync; opt_clean; techmap; opt -full; dffunmap; "
      "simplemap; opt_clean; setundef -zero; check -assert; write_json build/flops.json")
design = json.loads(Path("build/flops.json").read_text())
module = design["modules"][top]
state, updates = [], []
for name, cell in list(module["cells"].items()):
    if cell["type"] == "$_DFF_P_":
        w = cell["connections"]
        assert w["C"] == module["ports"]["clk"]["bits"]
        state.extend(w["Q"])
        updates.extend(w["D"])
        del module["cells"][name]
assert len(set(state)) == len(updates) == len(state) > 4000
for name, bits, way in [("current_state",state,"input"), ("next_state",updates,"output")]:
    module["ports"][name] = dict(direction=way, bits=bits)
    module["netnames"][name] = dict(hide_name=0, bits=bits, attributes={})
Path("build/cut.json").write_text(json.dumps(design))
print(f"Checking {len(state)} state bits and 24 external outputs",flush=True)
yosys(f"read_json build/cut.json; hierarchy -top {top}; check -assert; "
      "select -assert-none t:*DFF* t:*dff* t:*latch* t:*LATCH* t:*mem*; "
      "design -save before; synth -flatten -top "+top+"; check -assert; "
      "design -stash after; design -copy-from before -as gold "+top+"; "
      "design -copy-from after -as gate "+top+"; "
      "equiv_make gold gate comparison; hierarchy -top comparison; "
      "opt_clean; equiv_simple -short; equiv_simple; equiv_status -assert")

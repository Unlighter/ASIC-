"""Prove reset and single-step preservation. Require real failures on mutants."""
from pathlib import Path
import subprocess

out = Path("build/weave")
read = lambda name: (out/(name+".v")).read_text()
base = read("primitives")
alu = base[base.index("module rivet_register_op"):]
abstract = """module rivet_bank(input clk,we,input [7:0] addr,input [31:0] data,
                             output [31:0] q);
    assign q=$anyseq;
endmodule
"""


def instrument(name):
    return read(name).rsplit("endmodule", 1)[0]+Path("weave",name+".vh").read_text()+"\nendmodule\n"


def check(top, source, mutation=None):
    name = top
    if mutation:
        name, pattern, edit = mutation
        assert source.count(pattern) == 1, pattern
        source = source.replace(pattern, edit)
    path = out/(name+".sv")
    path.write_text(source)
    log = path.with_suffix(".log")
    script = (f"read_verilog -formal -sv {path}; prep -top weave_{top} -flatten; "
              "memory_map; opt; async2sync; chformal -lower; sat -seq 3 -set-assumes "
              "-prove-asserts -prove-skip 2 -verify -show-ports")
    run = subprocess.run(["yosys","-ql",log,"-p",script],capture_output=True)
    expected = "model found: FAIL!" if mutation else "no model found: SUCCESS!"
    if expected not in log.read_text() or bool(run.returncode)!=bool(mutation):
        raise RuntimeError(f"unexpected result, see {log}\n"+run.stderr.decode()[-500:])
    print(name, "counterexample" if mutation else "proved")


ctrl = read("control")
engine = ctrl + alu + instrument("engine")
station = ctrl + alu + read("engine") + abstract + instrument("station")
check("engine",engine)
check("station",station)
for edit in [
    ("late","age >= limit","age > limit"),
    ("reenter","faulted && !handling","faulted"),
    ("hold_pins","!running || faulted","!running"),
    ("stale_epc","epc <= pc;","epc <= next_pc;"),
    ("wrap","if (errors!=255)","if (1)"),
    ("spurious_send","retire && op == 13","op == 13"),
    ("no_rearm","retire && recover","1'b0"),
    ("skip_delay","pause - 1'b1","pause - 2'd2")]:
    check("engine",engine,edit)
for edit in [
    ("partial","length==grant && loaded","length<=grant && loaded"),
    ("unbounded","length<grant;","length<=grant;"),
    ("takeover","!active && grant==0","!active"),
    ("torn","open && half && length<256","open && length<256"),
    ("swap","{value,low}","{low,value}"),
    ("cancel","(stop && grant!=0)","1'b0")]:
    check("station",station,edit)

top = read("top").rsplit("endmodule",1)[0]+Path("weave/ring.vh").read_text()+"\nendmodule\n"
ring = station.split("module weave_station")[0]+read("station")+top.replace("tt_um_unlighter_weave","weave_ring").replace("tt_um_unlighter_rivet","weave_ring")
check("ring",ring)
for edit in [
    ("echo","outgoing[PREV],full[n]","outgoing[n],full[n]"),
    ("short_spi","bits == 32","bits == 31"),
    ("bad_mask","(ready & mask)==mask","|(ready & mask)"),
    ("bad_crc","8'h07 : 8'h00);","8'h03 : 8'h00);")]:
    check("ring",ring,edit)

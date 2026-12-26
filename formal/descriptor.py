"""Induction on USB endpoint, transmitter and actual receiver with arbitrary pins."""
from pathlib import Path
import subprocess

source = Path("src/usb.v").read_text()
for old, new in [
    ("output wire [1:0] pair\n);","output wire [1:0] pair, output wire [2:0] phase_out\n);"),
    ("assign drive = state", "assign phase_out = state;\n    assign drive = state"),
    ("rivet_usb_tx transmitter", "wire [2:0] tx_phase;\n    rivet_usb_tx transmitter"),
    ("index,drive,pair);", "index,drive,pair,tx_phase);")]:
    assert source.count(old)==1,old
    source = source.replace(old,new)
prefix, end = source.rsplit("endmodule",1)
assert not end.strip()
proof = prefix + Path("formal/descriptor.vh").read_text() + "\nendmodule\n"
for name, text in [("descriptor",proof),("oversize",proof.replace("size = 18;", "size = 19;")),
                   ("bad_index",proof.replace("pos + 6'd18", "pos + 6'd19"))]:
    path = Path("build",name+".v")
    path.write_text(text)
    log = path.with_suffix(".log")
    script = (f"read_verilog -formal -sv {path}; prep -top rivet_usb -flatten; "
              "memory_map; opt; chformal -lower; sat -seq 2 -prove-asserts "
              "-prove-skip 1 -verify -show-ports")
    run = subprocess.run(["yosys","-ql",log,"-p",script],capture_output=True)
    passing = name=="descriptor"
    expected = "no model found: SUCCESS!" if passing else "model found: FAIL!"
    if (run.returncode==0)!=passing or expected not in log.read_text():
        raise RuntimeError(f"unexpected {name} result, see {log}\n{run.stderr.decode()[-500:]}")
    print(name, "proved" if passing else "counterexample")

"""One-step induction over the candidate RTL with an unconstrained memory output."""
import subprocess
from pathlib import Path

out = Path("build")
out.mkdir(exist_ok=True)


def check(name, source, top, negative=False):
    path = out/(name+".sv")
    path.write_text(source)
    log = path.with_suffix(".log")
    script = (f"read_verilog -formal -sv {path}; prep -top {top} -flatten; "
              "memory_map; opt; async2sync; chformal -lower; sat -seq 3 -set-assumes "
              "-prove-asserts -prove-skip 2 -verify -show-ports")
    result = subprocess.run(["yosys","-ql",log,"-p",script],capture_output=True)
    message = "model found: FAIL!" if negative else "no model found: SUCCESS!"
    if message not in log.read_text() or (result.returncode!=0)!=negative:
        raise RuntimeError(f"unexpected result, see {log}\n"+result.stderr.decode()[-500:])
    print(name, "counterexample" if negative else "proved")


def inject(module, extra):
    source = Path("reach",module+".v").read_text()
    head, tail = source.rsplit("endmodule",1)
    assert not tail.strip()
    return head+Path("reach",module+".vh").read_text()+"\nendmodule\n"+extra


bank = """module rivet_bank(input clk,we,input [7:0] addr,input [31:0] data,
                             output [31:0] q);
    assign q=$anyseq;
endmodule
"""
core = inject("core",Path("src/relay.v").read_text())
core = bank+core[core.index("module rivet_reach"):]
link = inject("rmii","")
check("reach_store",core,"rivet_reach")
check("reach_frame",link,"rivet_rmii")
for name, text, top, pattern, edit in [
    ("overread",core,"rivet_reach","data < {5'd0,count}","data <= {5'd0,count}"),
    ("short_jump",core,"rivet_reach","? ins[25:16]","? {4'b0,ins[21:16]}"),
    ("bad_fcs",link,"rivet_rmii","crc == 32'hdebb20e3","crc != 32'hdebb20e3"),
    ("bypass_policy",link,"rivet_rmii","if (queued || (pending && approve))","if (queued || pending)")]:
    assert text.count(pattern)==1
    check(name,text.replace(pattern,edit),top,True)

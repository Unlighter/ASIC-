"""Expose internal nets without changing any expression in the datapath."""
from pathlib import Path
import subprocess

out = Path("build")
def attach(text, old, new):
    assert text.count(old)==1,old
    return text.replace(old,new)

witness = Path("src/witness.v").read_text().split("`ifdef FORMAL")[0]
witness = attach(witness,"output reg [3:0] wave", """output reg [3:0] wave,
    output wire [6:0] live_size, output wire writing, quiescent, recording, starting, legal_mode""")
witness += """
    assign live_size = size;
    assign writing = flush || append;
    assign quiescent = idle;
    assign recording = phase == RECORD;
    assign legal_mode = mode != CAPTURE || phase <= RECORD;
    assign starting = mode==CAPTURE && (phase==LOW || phase==ARMED);
endmodule
"""
(out/"store.v").write_text(witness)
project = Path("src/project.v").read_text()
project = attach(project,"    rivet_witness observer (","""    wire [6:0] live_size;
    wire writing, quiescent, recording, starting, legal_mode;
    rivet_witness observer (
        .live_size(live_size), .writing(writing), .quiescent(quiescent), .recording(recording), .starting(starting), .legal_mode(legal_mode),""")
project = attach(project,"endmodule",Path("formal/fabric.vh").read_text()+"\nendmodule")
(out/"fabric.v").write_text(project)
script = ("read_verilog -formal -sv build/fabric.v build/store.v src/relay.v src/usb.v "
          "src/ethernet.v; read_verilog -sv src/lane.v; "
          "prep -top tt_um_unlighter_rivet -flatten; async2sync; memory_map; "
          "opt_clean; chformal -lower; sat -seq 2 -set-assumes -prove-asserts "
          "-prove-skip 1 -verify -show-ports")
subprocess.run(["yosys","-ql",out/"fabric.log","-p",script],check=True)
if "no model found: SUCCESS!" not in (out/"fabric.log").read_text():
    raise RuntimeError("no SAT proof")
print("Fabric ownership and host arbitration proved")

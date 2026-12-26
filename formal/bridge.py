"""Inductive stream contract with ROM words from the actual assembler."""
from pathlib import Path
import subprocess
from relay import assemble

fw = Path("relay/bridge.rr").read_text()
monitor = Path("formal/bridge.vh").read_text()
source = Path("src/relay.v").read_text()
for name, text in [("bridge",fw), ("bad_filter",fw.replace("jnz","jz")),
                   ("bad_sum",fw.replace("add r0","sub r0")),
                   ("bad_route",fw.replace("send r0 b","send r0 a"))]:
    words = assemble(text)
    rom = "function [15:0] rom; input [5:0] addr; begin case(addr)\n"
    rom += "".join(f"6'd{i}: rom=16'h{w:04x};\n" for i,w in enumerate(words))
    rom += "default: rom=0; endcase end endfunction\n"
    path = Path("build/stream.sv")
    path.write_text(source.replace("endmodule",rom+monitor+"\nendmodule",1))
    log = Path("build",name+".log")
    script = (f"read_verilog -formal -sv {path}; prep -top rivet_relay -flatten; "
              "memory_map; opt; chformal -lower; sat -seq 2 -set-assumes "
              "-prove-asserts -prove-skip 1 -verify -show-ports")
    run = subprocess.run(["yosys","-ql",log,"-p",script],capture_output=True)
    passing = name=="bridge"
    expected = "no model found: SUCCESS!" if passing else "model found: FAIL!"
    if (run.returncode==0)!=passing or expected not in log.read_text():
        raise RuntimeError(f"unexpected {name} result, see {log}\n{run.stderr.decode()[-500:]}")
    print(name, "proved" if passing else "counterexample")

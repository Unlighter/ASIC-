"""Check the compiled policy on both RTL pipelines with synchronous ROM."""
from pathlib import Path
import subprocess

from language import assemble, bound, compile_source

root = Path("reach")
policy = (root/"even.rpy").read_text()
words = assemble(compile_source(policy,policy=True))
assert [bound(words,n) for n in (2,3)] == [28,42]
assert bound(assemble((root/"filter.rr").read_text()),3)==33
assert len(assemble(compile_source("x = 0\n"+"x += 1\n"*1022)))==1024
for bad in [policy+"x = 2", policy.replace("low = fieldlo()", "low = low"),
            policy.replace("fieldlo()", "recv_a()"), policy.replace("publish", "approve"),
            policy.replace("approve", "low = low + 1\nlow = low + 1\napprove")]:
    try:
        compile_source(bad,policy=True)
    except ValueError:
        continue
    raise AssertionError(bad)


def check(name, image, negative=False, pipeline=False):
    # The decision body and both loops fit entirely in bank zero.
    assert len(image) < 256
    rom = """module rivet_bank(input clk, we, input [7:0] addr, input [31:0] data,
                             output reg [31:0] q);
    always @(posedge clk)
        case(addr)
"""
    rom += "".join(f"            8'd{i}: q <= 32'h{w:08x};\n" for i,w in enumerate(image))
    rom += """            default: q <= 0;
        endcase
endmodule
"""
    source = (Path("build/reach-fpga/core.v") if pipeline else root/"core.v").read_text()
    core = source[source.index("module rivet_reach"):source.rindex("endmodule")]
    # Freeze only the external field. Check the combinational decision on
    # the last execute edge, before the MAC consumes it. Registers start free.
    end = """
    (* anyconst *) reg [15:0] captured;
    always @* assume(field == captured);
    (* keep *) wire correct = execute && pc == LAST && !fault && !halted &&
        publication == (captured[15:8] ^ captured[7:0]) &&
        approve == !captured[0] && !transfer;
endmodule
""".replace("LAST",str(len(image)-5))
    path = Path("build",name+".sv")
    path.write_text(rom+core+end+Path("src/relay.v").read_text())
    log = path.with_suffix(".log")
    # Start at the fetch of the successful poll. Count 2 or 3 clocks
    # per word. A signal that just missed the prior read adds two instruction periods.
    clocks = 3 if pipeline else 2
    n = clocks*(len(image)-4)
    initial = "-set-at 1 fetched 0" if pipeline else ""
    assert n+2*clocks==bound(image,clocks)
    script = (f"read_verilog -formal -sv {path}; prep -top rivet_reach -flatten; "
              "memory_map; opt; chformal -lower; "
              f"sat -seq {n} {initial} -set-assumes -set reset 0 -set host 0 -set command 0 "
              "-set pending 1 -set configured 0 -set-at 1 pc 0 -set-at 1 execute 0 "
              "-set-at 1 delay 0 -set-at 1 fault 0 -set-at 1 halted 0 "
              f"-set-at 1 active 1 -set-at 1 count {len(image)} "
              f"-prove correct 1 -prove-skip {n-1} -verify -show field -show pc -show publication -show approve")
    result = subprocess.run(["yosys","-ql",log,"-p",script],capture_output=True)
    expected = "model found: FAIL!" if negative else "no model found: SUCCESS!"
    if expected not in log.read_text() or (result.returncode!=0)!=negative:
        raise RuntimeError(result.stderr.decode()[-500:])
    print(name, "counterexample" if negative else "proved")


check("even_field",words)
inverted = words.copy()
inverted[-6] ^= 1
check("wrong_parity",inverted,True)
check("even_registered",words,pipeline=True)

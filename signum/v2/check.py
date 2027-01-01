# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Formal checks of the synthesized next-state logic.

"""Prove next-edge assertions from arbitrary state or a station invariant.

An unconstrained SRAM read overapproximates every possible firmware.
Each mutation must produce an actual model violating an assertion.
"""
from pathlib import Path
import subprocess

out = Path("build/signum")
src = Path("formal")


def read(name):
    return (out/(name+".v")).read_text()


def add(name, properties=None):
    assertions = (src/((properties or name)+".vh")).read_text()
    return read(name).rsplit("endmodule",1)[0] + assertions+"\nendmodule\n"


def proof(top, rtl, mutations):
    for label, before, after in [("baseline",None,None)] + mutations:
        design = rtl
        if before:
            assert rtl.count(before)==1, before
            design = rtl.replace(before,after)
        path = out/(top+"-"+label+".sv")
        path.write_text(design)
        log = path.with_suffix(".log")
        script = (f"read_verilog -formal -sv {path}; prep -top {top} -flatten; "
                  "memory_map; opt; async2sync; chformal -lower; sat -seq 3 -set-assumes "
                  "-prove-asserts -prove-skip 2 -verify -show-ports")
        p = subprocess.run(["yosys","-ql",log,"-p",script],capture_output=True)
        match = "model found: FAIL!" if before else "no model found: SUCCESS!"
        if match not in log.read_text() or bool(p.returncode)!=bool(before):
            raise RuntimeError(f"see {log}\n"+p.stderr.decode()[-500:])
        print(top, label, "counterexample" if before else "proved", flush=True)


abstract = """module signum_bank(input clk,we,input [7:0] addr,input [31:0] data,
                             output [31:0] q);
    assign q=$anyseq;
endmodule
"""
common = read("control") + read("engine") + abstract + "module signum_register_op" + read("primitives").split("module signum_register_op")[1]
engine = read("control") + "module signum_register_op" + read("primitives").split("module signum_register_op")[1]
proof("signum_engine", engine + add("engine"), [
    ("late","age >= limit","age > limit"),
    ("reenter","faulted && !handling","faulted"),
    ("hold_pins","!running || faulted","!running"),
    ("stale_epc","epc <= pc;","epc <= next_pc;"),
    ("wrap","if (errors!=255)","if (1)"),
    ("spurious_send","retire && op == 13","op == 13"),
    ("no_rearm","retire && recover","1'b0"),
    ("skip_delay","pause - 1'b1","pause - 2'd2"),
])
proof("signum_station", common+add("station"), [
    ("early","group_start || (pending_start && !stop)","group_start || (peer_launch && can_launch)"),
    ("swap","{value,low}","{low,value}"),
    ("alias","pending_address <= length[7:0]","pending_address <= length[7:0]+1"),
    ("torn","open && half && length<256","open && length<256"),
    ("unbounded","length<grant;","length<=grant;"),
    ("cancel","(stop && grant!=0)","1'b0"),
])
proof("signum_wire", add("wire"), [
    ("tap","POLY = 32'hedb88320","POLY = 32'he1b88320"),
    ("order","crc[0]^pair[0]","crc[0]^pair[1]"),
    ("header","if (!preamble) crc","if (1) crc"),
    ("reject","&count,mode[4] && step[5]","&count,1'b0"),
    ("wrap","if (!(&count))","if (1)"),
    ("stall","state <= mode[4]","state <= 1'b0"),
    ("truncate","remaining!=0),","1'b0),"),
    ("overwrite","table_command && !enabled","table_command"),
    ("flip","count==injury[13:0] && !errors","count!=injury[13:0] && !errors"),
    ("last","last_crc <= crc;","last_crc <= folded;"),
    ("saturate","hits!=255","1'b1"),
    ("clear","errors <= errors |","errors <= 0 |"),
])
ring = common+read("station")+read("flash")+read("wire")+add("top","ring")
proof("tt_um_unlighter_signum", ring, [
    ("echo","outgoing[PREV],full[n]","outgoing[n],full[n]"),
    ("short","bits == 32","bits == 31"),
    ("pair","{{2{!enabled}},6'h3f}","8'hff"),
    ("mix","owns ? boot_op :","!owns ? boot_op :"),
    ("mask","(ready & mask)==mask","|(ready & mask)"),
    ("crc","feedback ? 8'h07","feedback ? 8'h03"),
])

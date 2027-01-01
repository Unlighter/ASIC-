# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Lean extraction for boot and receive logic.

"""Translate the Yosys D pins of the loader and the parallel CRC cone to Lean."""
from pathlib import Path
import json
import subprocess


def extract(module, path, inputs, regs, outputs):
    json_file = f"build/signum/{module}.json"
    script = (f"read_verilog src/{path}.v; prep -top {module}; "
              "opt -full; techmap; opt -full; dffunmap; simplemap; opt_clean; "
              f"check -assert; write_json {json_file}")
    subprocess.run(["yosys", "-qp", script], check=True)
    m = json.loads(Path(json_file).read_text())["modules"][module]

    def bits(fields):
        return [b for f in fields.split() for b in m["netnames"][f]["bits"]]

    assert set(m["ports"]) == set((inputs+" "+outputs).split()) | ({"clk"} if regs else set())
    ff, drivers = {}, {}
    for c in m["cells"].values():
        typ = c["type"]
        assert all(len(port)==1 for port in c["connections"].values())
        wires = {k:v[0] for k,v in c["connections"].items()}
        if typ=="$_DFF_P_":
            assert wires["C"]==bits("clk")[0] and wires["Q"] not in ff
            ff[wires["Q"]] = wires["D"]
        else:
            assert wires["Y"] not in drivers
            drivers[wires["Y"]] = typ,wires
    assert len(ff)==len(bits(regs)) and set(ff)==set(bits(regs))
    names = {"0":"false", "1":"true"}
    for fields, arg in ((inputs,"u"),(regs,"s")):
        for i,b in enumerate(bits(fields)):
            assert isinstance(b,int) and b not in names and b not in drivers
            names[b] = f"({arg}.getLsbD {i})"

    def emit(name, result):
        known = names.copy()

        def expr(bit):
            if bit in known:
                return known[bit]
            op, wires = drivers[bit]
            args = {pin:expr(w) for pin,w in wires.items() if pin!="Y"}
            term = {
                "$_AND_":"{A} && {B}", "$_OR_":"{A} || {B}", "$_XOR_":"{A} ^^ {B}",
                "$_NOT_":"!{A}", "$_MUX_":"if {S} then {B} else {A}",
            }[op].format(**args)
            print(f"  let w{bit} := {term}")
            known[bit] = f"w{bit}"
            return known[bit]

        args = f"(s : BitVec {len(ff)})" if regs else f"(u : BitVec {len(bits(inputs))})"
        if name=="nextD":
            args += f" (u : BitVec {len(bits(inputs))})"
        print(f"def {name} {args} : BitVec {len(result)} :=")
        print("  "+" ++ ".join(f"BitVec.ofBool {expr(b)}" for b in reversed(result))+"\n")

    if regs:
        emit("nextD", [ff[b] for b in bits(regs)])
    emit("pins" if regs else "parallel", bits(outputs))


print("import Std\nnamespace Boot\nset_option maxRecDepth 16000\nset_option maxHeartbeats 80000000\nnoncomputable section")
extract("signum_crc2", "wire", "crc pair", "", "folded")
extract("signum_flash", "flash", "reset strap miso rejected",
        "state idle phase index left shift crc residue mask write sck fault backup used",
        "owns clear select_n mosi sck fault backup used commit command value")
print(Path("formal/Boot.lean").read_text())

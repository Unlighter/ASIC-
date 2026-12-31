# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - S/PDIF silence frame generator.

"""Build a 48 kHz S/PDIF digital silence test block at 24.576 MHz.

Each half bit occupies four clocks. Use the three spare issue slots for
branching, register updates and deadlines without varying line timing.
"""
from asm import assemble


def source():
    lines = []
    def cell(level,*ops):
        used = sum(int(op.split()[1]) if op.startswith("delay ") else 1 for op in ops)
        if used>3:
            raise ValueError("too much work for this half bit")
        lines.extend([f"drive z{level}",*ops])
        if used<3:
            lines.append(f"delay {3-used}")

    # The B, M and W violations assume a low preceding level.
    for name,pattern in [("B","11101000"),("M","11100010"),("W","11100100")]:
        lines.append(name+":")
        cell(pattern[0],"li r1 "+str(int(name=="W")))
        cell(pattern[1],*(["li r0 192"] if name=="B" else []))
        cell(pattern[2],"mov r2 r0")
        cell(pattern[3],"xori r2 167")  # frame 25, status frequency code 0010
        cell(pattern[4],"li r3 13")
        cell(pattern[5])
        cell(pattern[6])
        cell(pattern[7],"delay 2","jump body")
    # 24 sample bits, validity and user all zero. Two zeros per iteration.
    lines.append("body:")
    cell(1)
    cell(1)
    cell(0)
    cell(0,"delay 2","djnz r3 body")
    # C = P for even parity. Share the last half bit of the two paths.
    cell(1,"delay 2","jz r2 set")
    cell(1)
    cell(0,"delay 2","jump finish")
    lines.append("set:")
    cell(0)
    cell(1,"delay 2","jump finish")
    lines.extend(["finish: drive z0","jnz r1 right_done","delay 1","jump W",
                  "right_done: djnz r0 more","jump B","more: jump M"])
    result = "\n".join(lines)+"\n"
    assemble(result)
    return result


if __name__=="__main__":
    print(source(),end="")

# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Binary state machine compiler for the Relay target.

"""Compile binary streaming machines into ordinary 64-word Relay programs.

Each row has a zero edge and a one edge. Each edge is [next, symbols].
The empty string consumes without output. A bang raises the error pin.
"""
import argparse
import json
from pathlib import Path

from relay import assemble, image

NAMES = ("manchester", "differential", "mark", "space", "cmi", "nrzi", "stuff5")


def pair(name):
    if name == "stuff5":
        tx = [[(0,"0"), (i+1,"1") if i<4 else (0,"10")] for i in range(5)]
        rx = [[(0,"0"), (i+1,"1")] for i in range(5)] + [[(0,""),(0,"!")]]
        return tx, rx
    if name == "nrzi":
        # Zero changes the level. A one preserves it.
        return ([[(1-p,str(1-p)), (p,str(p))] for p in range(2)],
                [[(b,str(int(b==p))) for b in range(2)] for p in range(2)])

    def encode(p, b):
        if name=="manchester":
            return 0, "10" if b else "01"
        if name=="cmi":
            return (1-p,str(1-p)*2) if b else (p,"01")
        if name=="differential":
            a = p if b else 1-p
            return 1-a, f"{a}{1-a}"
        if name not in ("mark","space"):
            raise ValueError(name)
        a = 1-p
        last = p if b==int(name=="mark") else a
        return last, f"{a}{last}"

    count = 1 if name=="manchester" else 2
    tx = [[encode(p,b) for b in range(2)] for p in range(count)]
    # Consume the entire pair before reporting an error. Recovery then
    # starts at the next pair boundary with the initial line convention.
    rx = [[(count+2*p,""), (count+2*p+1,"")] for p in range(count)]
    for row in tx:
        known = {seq:(state,str(bit)) for bit,(state,seq) in enumerate(row)}
        for first in "01":
            rx.append([known.get(first+last,(0,"!")) for last in "01"])
    return tx,rx


def validate(table):
    if not isinstance(table,list) or not 1<=len(table)<=12:
        raise ValueError("expected 1 to 12 rows")
    for row in table:
        if not isinstance(row,list) or len(row)!=2:
            raise ValueError("need both input edges")
        for edge in row:
            if not isinstance(edge,(list,tuple)) or len(edge)!=2:
                raise ValueError("expected a target and a symbol string")
            target, bits = edge
            if type(target)!=int or not 0<=target<len(table):
                raise ValueError("bad destination")
            if bits not in ("","0","1","00","01","10","11","!"):
                raise ValueError("expected zero to two bits or !")


def compile_table(table, half=16):
    validate(table)
    if type(half)!=int or not 6<=half<=4099:
        raise ValueError("invalid output strobe interval")
    blocks = {}
    lines = []
    for i,row in enumerate(table):
        zero,one = [blocks.setdefault(tuple(edge),f"emit{len(blocks)}") for edge in row]
        lines.extend([f"s{i}: wait 0 0","wait 0 1","read r0 probe",
                      f"bit r0 1 {one}", f"jump {zero}"])
    for (target,bits),label in blocks.items():
        lines.append(label+":")
        if bits in ("","!"):
            lines.append(f"set {4 if bits else 0} 7")
        else:
            for i,b in enumerate(bits):
                if i:
                    lines.append(f"delay {half-2}")
                lines += [f"set {1+2*int(b)} 7", f"delay {half-2}", "set 0 1"]
        lines.append(f"jump s{target}")
    source = "\n".join(lines)+"\n"
    assemble(source)  # Reject oversize images. Never wrap or truncate them.
    return source


def counterexample(tx,rx):
    """Breadth-first check of all reachable boundary states, including lag."""
    validate(tx)
    validate(rx)
    queue = [(0,0,"")]
    seen = {(0,0)}
    for a,b,word in queue:
        for bit,(dest,wire) in enumerate(tx[a]):
            state, decoded = b,""
            if wire=="!":
                return word+str(bit), len(seen)
            for level in wire:
                state,part = rx[state][int(level)]
                decoded += part
            if decoded!=str(bit):
                return word+str(bit), len(seen)
            if (dest,state) not in seen:
                seen.add((dest,state))
                queue.append((dest,state,word+str(bit)))
    return None,len(seen)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--code",choices=NAMES)
    src.add_argument("--table",type=Path,help="JSON array of binary transition rows")
    parser.add_argument("--rx",action="store_true")
    parser.add_argument("--half",type=int,default=16)
    parser.add_argument("--binary",type=Path)
    parser.add_argument("--dump",action="store_true",help="print JSON instead of assembly")
    args = parser.parse_args()
    if args.table and args.rx:
        parser.error("a custom table already specifies its direction")
    table = json.loads(args.table.read_text()) if args.table else pair(args.code)[args.rx]
    program = compile_table(table,args.half)
    if args.binary:
        args.binary.write_bytes(image(program))
    print(json.dumps(table) if args.dump else program,end="\n" if args.dump else "")

# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Four-station UART filter pipeline.

"""Connect a byte-stream filter to two UARTs and an independent activity counter.

Accept the single-route subset of Relay assembly, a structured byte
program, or a compiled record rule. Never execute the program on the host.
"""
import argparse
import json
from pathlib import Path

from asm import assemble
from driver import load
from host import packet
from record import compile_record
from structured import compile_source

UNARY = {"shr","shl","swap","rol","ror","reverse","not"}
LOCAL = {"mov","add","sub","xor","and","or","lt","eq","fold","li","addi","xori","andi",
         "jz","jnz","djnz","bit","jump","halt"}
OBSERVE = """# D counts completed UART bytes from C's marker on input 4.
idle: fork 4 idle count
count: addi r0 1
busy: fork 4 idle busy
"""


def parser(text):
    source, destination = set(),set()
    rows = []
    for n,raw in enumerate(text.splitlines(),1):
        t = raw.split("#")[0].replace(","," ").split()
        if t and t[0].endswith(":"):
            rows.append(t.pop(0))
        if not t:
            continue
        op,*args = t
        if op in UNARY:
            a, = args
            args = [a,a]
        elif op in ("recv","send"):
            a,port = args
            (source if op=="recv" else destination).add(port)
            args = [a,"4096"]
        elif op=="out":
            # Relay's four diagnostic pins do not exist on the parser.
            # Preserve a visible update as a station marker pulse instead.
            if len(args)!=2:
                raise ValueError("malformed diagnostic output")
            rows.extend(["mark 1","mark 0"])
            continue
        elif op not in LOCAL:
            raise ValueError(f"line {n}: {op} is outside the stream subset")
        rows.append(" ".join([op,*args]))
    if len(source)!=1 or len(destination)!=1 or source|destination!={"a","b"}:
        raise ValueError("expected a single direction between two byte ports")
    result = "\n".join(rows)+"\n"
    assemble(result)
    return result


def uart_rx():
    # Pin transitions, not a fixed sampling epoch, restart each byte.
    rows = [".trap resync","idle: fork 0 idle listen","listen: fork 0 start listen","start: delay 59"]
    for i in range(8):
        rows.append("msb r0 0")
        if i!=7:
            rows.append("delay 39")
    rows += ["reverse r0 r0","delay 38","expect 0 1","send r0 4096","jump idle",
             "resync: read r7 cause","wait 0 1 4096","recover listen"]
    return "\n".join(rows)+"\n"


def uart_tx():
    rows = ["drive z1","idle: fork 5 idle take","take: recv r0 10","reverse r0 r0",
            "load_shift r0","mark 1","drive z0","delay 39"]
    for i in range(8):
        rows.extend([f"shiftout 7 z0 z1 b{i} b{i}", f"b{i}: delay 39"])
    rows += ["drive z1","delay 39","mark 0","jump idle"]
    return "\n".join(rows)+"\n"


def compile_ring(text):
    return [uart_rx(),parser(text),uart_tx(),OBSERVE]


def image(code):
    raw = b"".join(packet(*cmd) for i,text in enumerate(code) for cmd in load(i,assemble(text)))
    return raw+packet(64,15)


def stimulus(data):
    yield 0,255
    for i,b in enumerate(data):
        start = 24+480*i
        yield start,254
        for k in range(8):
            yield start+40*(k+1),254|(b>>k&1)
        yield start+360,255


def project(title,code,data):
    return dict(title=title,hz=40000000,cycles=min(32768,480*len(data)+1200),code=code,
                note="A decodes 8N1. B runs the parser. C drives TX on UIO4 and D counts completed replies.",
                stim="\n".join(f"{i} {pins:02x} 00" for i,pins in stimulus(data)))


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source",type=Path)
    cli.add_argument("--data",type=bytes.fromhex,default=b"")
    cli.add_argument("--json",action="store_true",help="studio project instead of SPI stream")
    cli.add_argument("-o",required=True,type=Path)
    args = cli.parse_args()
    text = args.source.read_text()
    if args.source.suffix==".rpy":
        text = compile_source(text)
    elif args.source.suffix==".json":
        text = compile_record(json.loads(text))
    code = compile_ring(text)
    if args.json:
        if len(args.data)*480+1200>65536:
            cli.error("input exceeds the studio trace limit")
        args.o.write_text(json.dumps(project(args.source.stem,code,args.data),indent=2)+"\n")
    else:
        args.o.write_bytes(image(code))

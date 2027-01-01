# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Fault injection for flash and receive logic.

"""Exhaust the shared operator catalogue on both new peripheral RTL files.

The oracle is a cycle-level differential trace at the public module
boundaries. A difference is observable, not proof of protocol conformance.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import random
import subprocess
import sys

sys.path[:0] = ["test","tools","boot","signum"]
from host import packet
from mutations import candidates
from patterns import table
from rmii import ethernet, symbols
from slots import slot

evidence = Path("evidence")
out = Path("build/signum/mutations")
out.mkdir(exist_ok=True,parents=True)


def boot():
    # Strap, MISO, reject and reset are independent of the DUT outputs.
    valid = b"".join(packet(op,v) for op,v in [(1,0),(4,65280),(2,1337),(3,1),(64,1)])
    normal = slot(2,valid)
    payload = slot(2,packet(49,0)+packet(64,8))
    corrupt = bytearray(normal)
    corrupt[17] ^= 64
    bad = [corrupt, normal[:-1]+bytes([normal[-1]^1]), slot(1,valid),
           slot(2,packet(64,1)),slot(2,packet(0,0)+valid),slot(2,packet(5,0)+valid),
           slot(2,packet(65,0)+valid),slot(2,valid[:-4]+packet(64,0)),
           slot(2,valid[:-4]+packet(64,16)),slot(2,valid[:-4]+packet(32,1)),
           normal[:4]+bytes.fromhex("00001001")]
    yield from [8,0,0,0]
    for first,second,reject in [(normal,b"",0),(normal,normal,1),
                                (bad[1],bad[1],0)]+[(x,payload,0) for x in bad]:
        yield 8
        yield 4
        for index,data in enumerate((first,second)):
            if not data:
                break
            if index:
                yield 0  # FAIL
            yield from [0]*(64+256)
            end = 12 if reject and not index else 4 if data[:4]!=normal[:4] else len(data)
            if data[:4]==normal[:4] and not 2<=int.from_bytes(data[4:8],"big")<=4096:
                end = 8
            elif data in (bad[4],bad[5],bad[6]):
                end = 12
            elif data==corrupt:
                end = 20
            elif data in (bad[7],bad[8],bad[9]):
                end = len(data)-4
            for b in data[:end]:
                for i in reversed(range(8)):
                    yield from [2*((b>>i)&1)]*8
            if reject and not index:
                yield 1
        yield from [0]*8


def wire():
    def put(op,val):
        return (1<<27)|(op<<16)|val

    def query():
        for op in range(0x55,0x5b):
            yield op<<16

    def send(data):
        for pair in data:
            yield (1<<26)|(pair<<24)
        yield 0
        yield from query()

    yield 1<<28
    rng = random.Random(73017)
    packet = symbols(ethernet(bytes.fromhex("020000000001"),bytes.fromhex("020000000002"),0x88b5,bytes(range(46))))
    for op in range(80,85):
        yield put(op,65535)
    yield put(128,64)
    for i,row in enumerate(table(["0112","121","31"],["0230","032","3"])):
        yield put(128+i,row)
    for mask in (0,1,2,3,13,15,17,31,47,63):
        yield put(80,0)
        for op,n in ((81,288),(82,80),(83,0xb588),(84,0x4052),(80,mask)):
            yield put(op,n)
        for op in (81,82,83,84,128):
            yield put(op,1)
        for end in (1,31,32,35,80,81,87,88,287,288,289):
            yield from send((packet+[1])[:end])
        yield from send([rng.randrange(4) for _ in packet])
        yield from send([0]+packet[1:])
        yield from send(packet[:-1]+[0])
        yield from send(packet[:80]+[1]+packet[81:])
        yield from send(packet)
        yield (1<<26)|put(80,9)
        yield (1<<26)|put(80,9)
        yield put(80,3)
        yield from query()
    yield put(80,0)
    yield put(81,0)
    # A high bit must turn off under XOR. A stuck valid pin must not
    # leave busy high after an emergency disable.
    yield put(84,0x8051)
    yield put(80,47)
    yield from send(packet)
    yield (1<<26)
    yield (1<<26)|put(80,0)
    yield 0x56<<16
    yield put(80,1)
    yield from send([1]*16385)
    for _ in range(257):
        yield from send([0])
    yield put(80,5)
    for _ in range(257):
        yield from send([0])


def bench(name,stream):
    if name=="flash":
        io = """wire owns,clear,cs,mosi,sck,fault,backup,used,commit;
    wire [7:0] cmd;
    wire [15:0] arg;
    signum_flash dut(clk,v[3],v[2],v[1],v[0],owns,clear,cs,mosi,sck,
                    fault,backup,used,commit,cmd,arg);
    wire [32:0] observation={owns,clear,cs,mosi,sck,fault,backup,used,
                            commit,commit?{cmd,arg}:24'b0};"""
    else:
        io = """wire enabled;
    wire [3:0] events;
    wire [15:0] reply;
    signum_wire dut(clk,v[28],v[27],v[26],v[25:24],v[23:16],v[15:0],enabled,events,reply);
    wire [20:0] observation={enabled,events,reply};"""
    data = list(stream)
    (out/"stim.hex").write_text("".join(f"{v:08x}\n" for v in data))
    (out/"bench.v").write_text(f"""module bench;
    reg clk=0;
    reg [31:0] v,stim[0:{len(data)-1}];
    integer i;
    {io}
    initial begin
        $readmemh("stim.hex",stim);
        for(i=0;i<{len(data)};i=i+1) begin
            v=stim[i]; #1;
            if(i>0) $display("%h",observation);
            clk=1; #1; clk=0;
        end
    end
endmodule
""")


def simulate(text):
    (out/"mutant.v").write_text(text)
    subprocess.run(["iverilog","-g2012","-s","bench","-o","sim","mutant.v","bench.v"],
                   cwd=out,check=True,capture_output=True,timeout=15)
    run = subprocess.run(["vvp","sim"],cwd=out,check=True,capture_output=True,timeout=30)
    return run.stdout.splitlines()


def campaign(name,stream):
    bench(name,stream)
    # The published mutation indices refer to the pre-header RTL.
    rtl = Path(f"src/{name}.v").read_text()
    header, end, source = rtl.partition(" */\n\n")
    if not end or not header.startswith("/*\n * Copyright"):
        raise ValueError(f"unrecognized RTL header in {name}")
    reference = simulate(source)
    assert reference and not any(b"x" in row or b"z" in row for row in reference)
    results = []
    for line,column,old,new in candidates(source):
        rows = source.splitlines(keepends=True)
        s = rows[line-1]
        # Do not mutate structural unrolling bounds or loop induction.
        if s.lstrip().startswith("for ("):
            continue
        assert s[column:column+len(old)]==old
        rows[line-1] = s[:column]+new+s[column+len(old):]
        observed = simulate("".join(rows))
        assert len(observed)==len(reference)
        changed = next((i+1 for i,(a,b) in enumerate(zip(reference,observed)) if a!=b),None)
        results.append(dict(line=line,column=column+1,before=old,after=new,difference=changed))
    print(name,Counter("detected" if r["difference"] else "survived" for r in results),flush=True)
    return results


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check",action="store_true")
    args = cli.parse_args()
    results = {name:campaign(name,gen()) for name,gen in [("flash",boot),("wire",wire)]}
    path = evidence/"mutations.json"
    if args.check:
        assert results==json.loads(path.read_text())
    else:
        (out/"results.json").write_text(json.dumps(results,indent=2)+"\n")

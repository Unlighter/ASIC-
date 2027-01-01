# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Two-state WebAssembly model from the Yosys netlist.

"""Lower the four-station Yosys netlist to a two-state WebAssembly simulator.

Each bit occupies one byte. State updates are simultaneous. The four
black-box synchronous memories have an explicit read-hold-on-write model.
"""
import base64
import gzip
import json
from pathlib import Path
import subprocess
import sys

work = Path("build/signum")
dest = work/"net.json"


def integer(n):
    assert n >= 0
    return bytes([n]) if n<128 else bytes([128 | (n&127)])+integer(n>>7)


def const(n):
    # i32.const takes a signed LEB128 immediate.
    b = integer(n)
    return b"\x41"+(b[:-1]+bytes([b[-1]|128,0]) if b[-1]&64 else b)


def block(b):
    return integer(len(b))+b


def get(n):
    if n in ("x","0","1"):
        return const(int(n=="1"))
    return const(0)+b"\x2d\x00"+integer(n)


def put(n,expr):
    assert 0<=n<32768
    return const(0)+expr+b"\x3a\x00"+integer(n)


def memory(row, ports):
    # Local zero holds the selected byte address (32 unpacked bits per word).
    code = const(32768+8192*row)
    for i,bit in enumerate(ports["address"]):
        code += get(bit)+const(i+5)+b"\x74\x72"
    code += b"\x21\x00"+get(ports["write"][0])+b"\x04\x40"
    for i,bit in enumerate(ports["data"]):
        code += b"\x20\x00"+get(bit)+b"\x3a\x00"+integer(i)
    code += b"\x05"
    for i,bit in enumerate(ports["result"]):
        code += put(bit,b"\x20\x00\x2d\x00"+integer(i))
    return code+b"\x0b"


def compile_net(m):
    def bits(name):
        return m["netnames"][name]["bits"]

    roots = {b for p in m["ports"].values() if p["direction"]=="input" for b in p["bits"]}
    roots.update(["0","1","x"])
    drivers, flop, banks = {}, {}, {}
    for name,c in m["cells"].items():
        op = c["type"]
        pins = c["connections"]
        if op=="$scopeinfo":
            continue
        if op=="signum_bank":
            assert pins["clk"]==bits("clk")
            banks[name] = pins
            roots.update(pins["result"])
            continue
        assert all(len(v)==1 for v in pins.values())
        p = {key:vec[0] for key,vec in pins.items()}
        if op=="$_DFF_P_":
            assert pins["C"]==bits("clk")
            flop[p["Q"]] = p["D"]
            roots.add(p["Q"])
        else:
            drivers[p.pop("Y")] = op,p
    assert len(banks)==4
    assert max(b for b in list(roots)+list(drivers) if isinstance(b,int))<24000
    assert len(flop)<8000
    logic = bytearray()
    visiting = set()

    def wire(b):
        if b in roots:
            return
        assert b not in visiting
        visiting.add(b)
        op,p = drivers[b]
        for src in p.values():
            wire(src)
        a = get(p["A"])
        if op=="$_NOT_":
            value = a+const(1)+b"\x73"
        elif op=="$_MUX_":
            value = get(p["B"])+a+get(p["S"])+b"\x1b"
        else:
            value = a+get(p["B"])+{"$_XOR_":b"\x73","$_AND_":b"\x71","$_OR_":b"\x72"}[op]
        logic.extend(put(b,value))
        visiting.remove(b)
        roots.add(b)
    for b in drivers:
        wire(b)
    edge = bytearray()
    for i,d in enumerate(flop.values()):
        edge.extend(put(24000+i,get(d)))
    for i in range(4):
        edge.extend(memory(i,banks[f"stations[{i}].core.store"]))
    for i,q in enumerate(flop):
        edge.extend(put(q,get(24000+i)))
    wasm = (b"\0asm\1\0\0\0" + b"\1"+block(b"\1\x60\0\0") +
            b"\3"+block(b"\2\0\0") + b"\5"+block(b"\1\0\1") +
            b"\7"+block(b"\3"+block(b"memory")+b"\2\0"+block(b"eval")+b"\0\0"+
                        block(b"edge")+b"\0\1") +
            b"\x0a"+block(b"\2"+block(b"\0"+logic+b"\x0b")+block(b"\1\1\x7f"+edge+b"\x0b")))
    fields = ("ui_in uio_in uo_out uio_oe uio_out ena rst_n active ready marker full "
              "receiver.state receiver.last_count receiver.last_crc receiver.reason receiver.hits "
              "receiver.misses receiver.mode receiver.limit receiver.offset receiver.pattern "
              "receiver.injury events loader.state").split()
    stations = []
    for i in range(4):
        prefix = f"stations[{i}].core."
        inspect = "pc cause epc errors age pause handling pads crc shift".split()+[f"regs[{k}]" for k in range(8)]
        info = {name:bits(prefix+"engine."+name) for name in inspect}
        for name in ("length","entry","vector"):
            info[name] = bits(prefix+name)
            assert set(info[name])<=set(flop)
        stations.append(info)
    fields += [f"receiver.rows[{i}]" for i in range(64)]
    return dict(wasm=base64.b64encode(gzip.compress(wasm,mtime=0)).decode(),
                nets={name:bits(name) for name in fields}, stations=stations,
                gates=len(drivers), flops=len(flop))


def build(reuse):
    if not reuse:
        subprocess.run([sys.executable,"signum/v2/build.py"],check=True)
        subprocess.run(["yosys","-qp",
            "read_verilog build/signum/[a-z]*.v; blackbox signum_bank; "
            "hierarchy -top tt_um_unlighter_signum; proc; flatten; memory_map; opt -full; "
            "async2sync; techmap; opt -full; dffunmap; simplemap; opt_clean; check -assert; "
            f"write_json {dest}"],check=True)
    design = compile_net(json.loads(dest.read_text())["modules"]["tt_um_unlighter_signum"])
    (work/"model.json").write_text(json.dumps(design,separators=(",",":")))
    print(design["gates"],"gates,",design["flops"],"flip-flops")


if __name__=="__main__":
    build("--reuse" in sys.argv)

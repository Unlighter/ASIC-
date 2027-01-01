# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Slow-corner delay replay.

"""Replay pin traffic with a reduced slow-corner propagation model.

This diagnostic uses a simplified model. The maximum rise and fall times
of each output replace its conditional IOPATHs. Each routed sink gets its
own additional rise and fall delay. Icarus models both as inertial delays.
"""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

from rig import BASE, OUT, check, fingerprint, replay, upload
from gates import models_for
from frozen import RELEASE_ART

RELEASE_SDF = "87b744e0bc871ad9a9354bf8a15682aa446337510de7d08760cdf0072b6b8492"
REDUCED_SHA = "3415db8565f485f18ea0030a482dac57d86c5a500d62c10e0848bc32c931f278"
ART_SDF = "c8372f57d14b97aeb8415ceb348bbb0817ebe5331f4b8f1563294f4240a06a9f"
ART_SHA = "71d38b819480cfe8a3b0d5f54a8fc39e3e222cdf20bb7ac2b06c2e24e8cd4e1f"
F65_SDF = "e6deb24f78c607ca688bae8fa3658bc41ee921e21be32b692a47ce2651278910"
F65_SHA = "76659f3a9a79a08fd07d3c5ddfda7d9947264b0040c53b3ce6d93f034dca85b9"
CLEAN65_SDF = "4bdc658ac3873f6b0730bd6ae5a8765878f1f761c242ddd4b61240407e728f6e"
CLEAN65_SHA = "247ed946b1c3949627488808d0fe3691b98faaea1478497b97bdcd932059fa14"
WORK = (OUT/"slow").resolve()
ARC = re.compile(r"\((INTERCONNECT|IOPATH) (\S+) (\S+) \(([^()]*)\)(?: \(([^()]*)\))?\)")
CELL = re.compile(r"^ (\w+) (\S+) +\(([^;]*)\);", re.M)
PORT = re.compile(r"\.(\w+)\(([^()]*)\)")


PROGRAM = """li r0 10
again: drive z0
       delay 39
       drive z1
       delay 38
       djnz r0 again
       halt"""


def maximum(v):
    # The exported SDF has 1 ns units with 3 decimals. Preserve ps precision.
    if v == "":
        return 0
    value = v.split(":")[-1]
    check(re.fullmatch(r"[0-9]+\.[0-9]{3}",value), "invalid delay "+value)
    return int(value.replace(".",""))


def reduce_sdf(data):
    text = data.decode("ascii")
    check("(TIMESCALE 1ns)" in text, "wrong units")
    outputs, wires, types = {}, {}, {}
    count = Counter()
    for block in text.split(" (CELL\n")[1:]:
        cell = re.search(r'\(CELLTYPE "([^"]+)"', block)[1]
        instance = re.search(r"\(INSTANCE (\S*)\)", block)
        name = instance[1].replace("\\","") if instance else ""
        if name:
            check(name not in types, "duplicate cell")
            types[name] = cell
        for kind, source, sink, rise, fall in ARC.findall(block):
            count[kind] += 1
            pair = (maximum(rise), maximum(fall or rise))
            if kind == "INTERCONNECT":
                key = sink.replace("\\","")
                check(key not in wires, "duplicate sink")
                wires[key] = [source.replace("\\",""),*pair]
            else:
                key = name+"."+sink
                outputs[key] = list(map(max, pair, outputs.get(key, [0,0])))
    for kind in ("IOPATH","INTERCONNECT"):
        check(count[kind] == text.count("("+kind+" ") > 0, "missed "+kind)
    return dict(sha256=sha256(data).hexdigest(), types=types, outputs=outputs, wires=wires,
                arcs=count["IOPATH"])


def annotate(netlist, model):
    # Match every path to a typed instance and every sink to the same net as
    # its SDF driver. Reject any unsupported syntax instead of dropping paths.
    outputs, wires, types = (model[x].copy() for x in ("outputs","wires","types"))
    signals, assigns = {}, []
    def segment(old, pair, output):
        local = f"rv_delay_{len(assigns)}"
        to, source = (old,local) if output else (local,old)
        assigns.append(f"wire {local}; assign #({pair[0]},{pair[1]}) {to} = {source};")
        return local

    def rewrite(cell):
        kind, instance, ports = cell.groups()
        name = instance.lstrip("\\")
        if name in types:
            check(types.pop(name) == kind, "type mismatch "+name)
        def connect(m):
            port, value = m.groups()
            vector = value.startswith("{")
            bits = value.strip("{}").split(",")
            for pos, bit in enumerate(bits):
                field = port+(f"[{len(bits)-1-pos}]" if vector else "")
                pin = name+"."+field
                original = bit.strip()
                signals[pin] = original
                net = original + (" " if original.startswith("\\") else "")
                if pin in outputs:
                    if original in wires:
                        source, *delay = wires.pop(original)
                        check(source == pin, "wrong output driver")
                        net = segment(net,delay,True)
                    bits[pos] = segment(net,outputs.pop(pin),True)
                elif pin in wires:
                    bits[pos] = segment(net,wires.pop(pin)[1:],False)
            packed = ",".join(bits)
            return "."+port+"("+("{"+packed+"}" if vector else packed)+")"
        return f" {kind} {instance} ({PORT.sub(connect,ports)});"
    chip = CELL.sub(rewrite,netlist)
    # CTS inserts capacitive loads with deliberately unconnected outputs.
    drivers = {wire[0] for wire in model["wires"].values()}
    for pin in list(outputs):
        if re.fullmatch(r"clkload[0-9]+\.[XY]", pin) and pin not in drivers:
            del outputs[pin]
    for label, rest in [("cells",types),("outputs",outputs),("wires",wires)]:
        check(not rest, f"unmatched {label} {len(rest)} {list(rest)[:2]}")
    for sink, (src, *_) in model["wires"].items():
        check(signals.get(sink,sink) == signals.get(src,src), "net mismatch "+src+" => "+sink)
    print(f'{len(model["types"])} cells, {model["arcs"]} arcs, {len(assigns)} assigned delays', flush=True)
    return "`timescale 1ps/1ps\n" + chip.replace("endmodule","\n".join(assigns)+"\nendmodule")


def run(archive, model, hz, bounds):
    WORK.mkdir(parents=True,exist_ok=True)
    models = models_for(archive, WORK)
    chip = WORK/"chip.v"
    chip.write_text(annotate(chip.read_text(),model))
    if RELEASE_ART in chip.read_text() and not any(x.name=="tb.v" for x in models):
        stub = WORK/"art.v"
        stub.write_text(f"module {RELEASE_ART}(); endmodule\n")
        models.append(stub)
    # Observe nonzero propagation at the outputs, independent of text matching.
    fixture = Path("signum/v2/replay.v").read_text()
    watcher = """
    realtime launch;
    integer edges=0;
    integer log_fd;
    initial log_fd=$fopen("edges.txt","w");
    always @(posedge clk) launch=$realtime;
    always @(drive[0]) if (rst_n && uo[5] && oe[0]) begin
        if ($realtime <= launch) $fatal(1, "zero delay");
        edges=edges+1;
        $fdisplay(log_fd, "%0.3f", $realtime-launch);
    end
"""
    tb = WORK/"watch.v"
    tb.write_text(fixture.replace("    task tick;",watcher+"    task tick;")
                  .replace('$finish;', 'if (edges<18) $fatal(1,"missing edges"); $finish;'))
    subprocess.run(["iverilog","-g2012","-DFUNCTIONAL","-DSIM","-DGL_TEST","-s","replay",
                    "-o",WORK/"run",*models,tb], check=True)
    trace = replay(WORK, upload([PROGRAM]*4), hz, b"\xff"*801)
    check(len(trace)==802 and trace[:2] == [0x200000]*2, "unexpected launch")
    for k, word in enumerate(trace[2:]):
        check(word == 0x200055 | ((k//40 % 2)*0x5500), f"wrong level at cycle {k}")
    edges = [float(d) for d in (WORK/"edges.txt").read_text().splitlines()]
    check(len(edges) == 19 and min(edges) > 0 and max(edges) < 5e8/hz, "unexpected edges")
    check((min(edges),max(edges)) == bounds, "changed UIO0 propagation")
    print("UIO0 delay in ns", len(edges), min(edges), max(edges))
    print(hz, len(trace), "samples verified", fingerprint(trace))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--sdf", type=Path, help="original slow-corner SDF")
    build = cli.add_mutually_exclusive_group()
    build.add_argument("--65mhz", dest="faster", action="store_true", help="test 65 MHz layout A")
    build.add_argument("--clean65", action="store_true", help="test 65 MHz build #23")
    build.add_argument("--portrait", action="store_true", help="test the archived 60 MHz artwork build")
    args = cli.parse_args()
    if args.clean65:
        from clean65 import ARCHIVE, SUBMISSION
        archive, digest = ARCHIVE, SUBMISSION
        source, reduced = CLEAN65_SDF, CLEAN65_SHA
        WORK = (OUT/"clean65-slow").resolve()
        hz, bounds = 65_000_000, (4.475, 4.543)
    elif args.faster:
        from clock65 import ARCHIVE, SUBMISSION
        archive, digest = ARCHIVE, SUBMISSION
        source, reduced = F65_SDF, F65_SHA
        WORK = (OUT/"65mhz-slow").resolve()
        hz, bounds = 65_000_000, (4.667, 4.720)
    elif args.portrait:
        hz, bounds = 60_000_000, (4.192, 4.248)
        from portrait import ARCHIVE, SUBMISSION
        archive, digest = ARCHIVE, SUBMISSION
        source, reduced = ART_SDF, ART_SHA
        WORK = (OUT/"portrait-slow").resolve()
    else:
        hz, bounds = 50_000_000, (3.999, 4.061)
        archive = Path(BASE)
        digest = json.loads(Path("evidence/receipt.json").read_text())["sha256"]
        source, reduced = RELEASE_SDF, REDUCED_SHA
    check(sha256(archive.read_bytes()).hexdigest() == digest, "wrong build")
    table = archive.with_name("slow.json.gz")
    if args.sdf:
        data = args.sdf.read_bytes()
        check(sha256(data).hexdigest() == source, "unknown SDF")
        raw = json.dumps(reduce_sdf(data), separators=(",",":")).encode()
        check(sha256(raw).hexdigest() == reduced, "unexpected reduction")
        table.write_bytes(gzip.compress(raw,mtime=0))
    decoded = gzip.decompress(table.read_bytes())
    check(sha256(decoded).hexdigest() == reduced, "changed delay model")
    model = json.loads(decoded)
    check(model["sha256"] == source, "unknown data")
    run(archive, model, hz, bounds)

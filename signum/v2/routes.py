# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - End-to-end UART filter replay.

"""Run real SPI uploads, then independently decode every physical TX byte."""
import json
from pathlib import Path
import subprocess

from pipeline import compile_ring, image, project, stimulus
from record import records
from structured import programs
from decode import sigrok

work = Path("build/signum")
compiled = {**records(), **programs()}


def run(name, source, data, output):
    code = compile_ring(source)
    raw = image(code)
    (work/"image.txt").write_text(raw.hex("\n",4)+"\n")
    changes = dict(stimulus(data))
    duration = 480*len(data)+480*len(output)+600
    with (work/"stim.txt").open("w") as f:
        f.write("ff\n")
        for i in range(duration):
            if i in changes:
                line = f"04{changes[i]:02x}\n"
            f.write(line)
    p = subprocess.run(["vvp","lab-replay"],cwd=work,check=True,text=True,capture_output=True)
    trace = [int(s,16) for s in p.stdout.splitlines() if len(s)==6]
    assert len(trace)==duration+1
    assert all((w&255)==16 and w&0x200000 for w in trace[1:]),name
    signal = bytes((w>>12)&1 if w&16 else 1 for w in trace)
    key = "route-"+name
    rows = sigrok(key,signal,40000000,"uart:rx=0:baudrate=1000000")
    want = [f"{x:02X}" for x in output]
    got = [x for x in rows if len(x)==2 and all(c in "0123456789ABCDEF" for c in x)]
    assert got==want, (name,got,want,rows[:12])
    # Also check framing and byte count independently of decoder annotations.
    rises = sum(not (a&0x80000) and bool(b&0x80000) for a,b in zip(trace,trace[1:]))
    assert rises==len(want)
    if duration<65536:
        demo = project(name,code,data)
        demo["cycles"] = min(duration,32768)
        (work/(key+".json")).write_text(json.dumps(demo,indent=2)+"\n")
    print(name,len(data),"in",len(output),"out",flush=True)
    return dict(input=len(data),output=list(output),clocks=len(trace),spi_bytes=len(raw))


if __name__=="__main__":
    subprocess.run(["iverilog","-g2012","-s","replay","-o",work/"lab-replay",
                    "signum/v2/replay.v",*work.glob("[a-z]*.v")],check=True)
    results = {}
    for group in ("packets","structured","records"):
        for name,case in json.loads(Path("build",group+".json").read_text()).items():
            data = sum(case["input"],[])
            output = sum(case["output"],[])
            source = compiled[name] if name in compiled else Path("examples/filters",name+".rr").read_text()
            assert data and output and name not in results
            results[name] = run(name,source,data,output)
    assert len(results)==31
    (work/"routes.json").write_text(json.dumps(results,indent=2)+"\n")
    print(len(results),"assembled four-station programs")

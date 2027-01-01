# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Studio replay against the routed netlist.

"""Compare all studio examples against the archived functional netlist."""
import json
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZipFile

from bundle import examples, reference_code
from patterns import configure
from release import bundle, digest, project, require, verify


sys.path.insert(0,"tools")
from host import packet
from pipeline import image
import decode


def run_capture(work,case,i,sha):
    setup = configure(case["receiver"]) if "receiver" in case else []
    data = b"".join(packet(*x) for x in setup)+image(reference_code(case,i))
    (work/"image.txt").write_text(data.hex("\n",4)+"\n")
    changes = {}
    for line in case["stim"].splitlines():
        t,pins,probes = line.split()
        changes[int(t)] = ((int(probes,16)|4)<<8)|int(pins,16)
    with (work/"stim.txt").open("w") as writer:
        writer.write(f"{changes[0]&255:02x}\n")
        for tick in range(case["cycles"]):
            if tick in changes:
                word = changes[tick]
            writer.write(f"{word:04x}\n")
    half_period = 5e8 / case["hz"]
    result = subprocess.run(["vvp","reply",f"+half={half_period:.6f}"],
                            cwd=work,check=True,capture_output=True,text=True)
    trace = [s for s in result.stdout.splitlines() if re.fullmatch("[0-9a-f]{6}",s)]
    require(len(trace)==case["cycles"]+1,"missing or unknown sample")
    data = ("\n".join(trace)+"\n").encode()
    (work/f"capture{i}.txt").write_bytes(data)
    require(digest(data)==sha, case["title"]+" routed pins and RTL differ")
    print(case["title"],len(trace),digest(data),flush=True)


def models_for(path, work):
    work.mkdir(exist_ok=True, parents=True)
    with ZipFile(path) as archive:
        pdk = json.loads(archive.read("tt_submission/pdk.json"))["PDK_VERSION"]
        # Connect the current testbench to the older top without touching
        # any gate instance, signal name or archived submission file.
        netlist = archive.read(f"tt_submission/{project}.v")
        old = b"module " + project.encode() + b" "
        require(netlist.count(old)==1, "unexpected archived top declaration")
        (work/"chip.v").write_bytes(netlist.replace(old,b"module tt_um_unlighter_signum ",1))
    models = []
    for part, sha in [
        ("udp", "5491a3edf7468792b5222e7abe057e0583a407c01b2086d4fd44a55b6cf88055"),
        ("stdcell", "485945f1b167daa68354548f46c95bdbff7d931516fc5b4edd47f2e2cd555735"),
    ]:
        name = f"sg13cmos5l_{part}.v"
        url = (f"https://raw.githubusercontent.com/IHP-GmbH/IHP-Open-PDK/{pdk}/"
               f"ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog/{name}")
        model = work/name
        if not model.exists():
            subprocess.run(["curl","-fsSL","--retry","4",url,"-o",model],check=True)
        require(digest(model.read_bytes()) == sha, "changed cell library")
        if part == "stdcell":
            # Icarus leaves specify timing-check arguments undriven.
            cells = re.sub(r"\bspecify\b.*?\bendspecify\b", "", model.read_text(), flags=re.S)
            model = work/"functional.v"
            model.write_text(re.sub(r"wire delayed_[^;]+;", "", cells).replace("delayed_", ""))
        models.append(model)
    models.extend(sorted(Path("test").resolve().glob("RM_*.v")))
    models.append(work/"chip.v")
    return models


def replay(path):
    work = Path("build/signum/routed").resolve()
    models = models_for(path, work)
    tb = Path("signum/v2/replay.v").read_text()
    (work/"tb.v").write_text(tb)
    models.append(work/"tb.v")
    subprocess.run(["iverilog","-g2012","-DFUNCTIONAL","-DSIM","-DGL_TEST","-s","replay",
                    "-o",work/"reply",*models],check=True)
    expected = json.loads(Path("evidence/captures.json").read_text())
    cases = list(examples())
    require(set(expected) == {"bridge"} | {str(i) for i in range(len(cases))}, "capture list")
    for i,case in enumerate(cases):
        run_capture(work,case,i,expected[str(i)])
    bridge = json.loads(Path("examples/signum-bridge.json").read_text())
    run_capture(work,bridge,"bridge",expected["bridge"])
    decode.work = work
    decode.check_spi()
    decode.check_ethernet()
    decode.check_usb(3,"full",48000000,1,"DATA0 [ FF ]")
    decode.check_usb(4,"low",24000000,2,"NAK")
    decode.check_table()


if __name__ == "__main__":
    verify()
    replay(bundle)

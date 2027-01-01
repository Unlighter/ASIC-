# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Independent post-route static timing analysis.

"""Recheck the submitted netlist and nominal SPEF with a pinned OpenROAD release."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
from zipfile import ZipFile

from clean65 import ARCHIVE, ROOT, SUBMISSION, project, require
from transition import RAM, STD, corners, library
from frozen import RELEASE_ART

WORK = Path("build/sta65")
VERSION = "26Q4-5157-gb9ea992711"
BINARY = "cfbc68eb1989f4a3c4b6620cfba31acff000568ba5aaf0a479fc88d3e15fd095"
STD_PATH = "ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lef/"
LEFS = {
    STD_PATH+"sg13cmos5l_tech.lef": "d16bb609a966ce4463e18c30a7bcd44c925d793a51ab47a259b5acc0ba49ed47",
    STD_PATH+"sg13cmos5l_stdcell.lef": "c47c436758ae87288324aa1f5a84fcc8faf813bf19df1a400b32258fff4e1219",
    "ihp-sg13g2/libs.ref/sg13g2_sram/lef/"+RAM[:-1]+".lef":
        "2f1e886f5c363d743da550c5d255b9f31dd62569dda1405a64e2c90b2278127f",
}


def prepare(archive, revision, binary):
    require(sha256(binary.read_bytes()).hexdigest() == BINARY, "wrong OpenROAD binary")
    WORK.mkdir(parents=True, exist_ok=True)
    for path, digest in LEFS.items():
        dest = WORK/Path(path).name
        if not dest.exists():
            url = f"https://raw.githubusercontent.com/IHP-GmbH/IHP-Open-PDK/{revision}/{path}"
            subprocess.run(["curl", "-fsSL", "--retry", "3", url, "-o", dest], check=True)
        require(sha256(dest.read_bytes()).hexdigest() == digest, path)
    for ext in (".v", ".nom.spef"):
        (WORK/("chip"+ext)).write_bytes(archive.read("tt_submission/"+project+ext))
    (WORK/f"{RELEASE_ART}.lef").write_bytes(archive.read(f"src/art/{RELEASE_ART}.lef"))
    (WORK/"portrait.sdc").write_bytes((ROOT/"resolved.sdc").read_bytes())


def run(binary, revision, corner):
    std = library(revision, STD+corner, WORK)
    ram = library(revision, RAM+corner.replace("m40C", "m55C"), WORK)
    script = WORK/(corner+".tcl")
    script.write_text("".join(f"read_lef {Path(p).name}\n" for p in LEFS)+f"""read_lef {RELEASE_ART}.lef
read_liberty {std}
read_liberty {ram}
read_verilog chip.v
link_design {project}
read_spef chip.nom.spef
read_sdc portrait.sdc
report_parasitic_annotation -report_unannotated
report_check_types -max_slew -max_capacitance -max_fanout -digits 6 -no_line_splits
report_worst_slack -max -digits 6
report_worst_slack -min -digits 6
puts "-- violations --"
report_check_types -max_slew -max_capacitance -max_fanout -violators -no_line_splits -digits 6
puts "-- end --"
exit
""")
    report = WORK/(corner+".rpt")
    with report.open("w") as out:
        subprocess.run([binary.resolve(), "-no_init", "-exit", script.name], cwd=WORK,
                       stdout=out, stderr=subprocess.STDOUT, check=True)
    return report


def verify(text, stats, corner, loads):
    require(text.startswith("OpenROAD "+VERSION), "unexpected tool")
    warnings = re.findall(r"^\[WARNING .*", text, re.M)
    require(warnings == [f"[WARNING ORD-2011] LEF master {RELEASE_ART} has no liberty cell."],
            "unexpected warning")
    require("Found 0 partially unannotated drivers." in text and
            "Found 95 unannotated drivers." in text, "SPEF annotations")
    missing = set(re.findall(r"^ (clkload\d+/[XY])$", text, re.M))
    require(len(missing) == 95 and missing == loads, "unexpected unannotated pin")
    for mode, kind in (("max", "setup"), ("min", "hold")):
        ref = float(stats[f"timing__{kind}__ws__corner:nom_{corner}"])
        actual, = re.findall(rf"^worst slack {mode} ([-.0-9]+)$", text, re.M)
        require(float(actual) > 0 and abs(float(actual)-ref) < 0.000002, kind)
    require("-- violations --\n-- end --" in text and "(VIOLATED)" not in text,
            "electrical failure")
    for label in ("slew", "fanout", "capacitance"):
        block = text.split("max "+label+"\n")[1].strip().split("\n\n")[0]
        pin, limit, value, slack, result = block.splitlines()[-1].split()
        require(result == "(MET)" and 0 < float(value) <= float(limit) and float(slack) >= 0,
                label+" "+pin)
        if label == "slew":
            require(float(limit) <= 0.75, "relaxed slew limit")
            print(corner, pin, value, "ns, slew margin", slack, "ns")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--openroad", type=Path, help="rerun STA with this Linux x86-64 executable")
    binary = cli.parse_args().openroad
    require(sha256(ARCHIVE.read_bytes()).hexdigest() == SUBMISSION, "wrong build")
    with ZipFile(ARCHIVE) as z:
        stats = dict(csv.reader(z.read("tt_submission/stats/metrics.csv").decode().splitlines()))
        netlist = z.read("tt_submission/"+project+".v").decode()
        # Clock-tree balancing loads have one connected input and no output net.
        cells = re.findall(r"^ sg13cmos5l_(buf_8|inv_[12]) (clkload\d+) \(\.A\(\w+\)\);$",
                           netlist, re.M)
        loads = {name + ("/X" if cell == "buf_8" else "/Y") for cell, name in cells}
        revision = json.loads(z.read("tt_submission/pdk.json"))["PDK_VERSION"]
        if binary:
            prepare(z, revision, binary)
    for c in corners:
        path = run(binary, revision, c) if binary else ROOT/f"openroad-{c}.rpt"
        verify(path.read_text(), stats, c, loads)

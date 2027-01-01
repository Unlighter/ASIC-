# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Build 23 buffer and netlist comparison.

"""Check the five physical repairs and the full 65 MHz acceptance criteria offline."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

import accept65
from clock65 import audit, project, require

ROOT = Path("evidence/65mhz-clean")
ARCHIVE = ROOT/"tt_submission.zip"
SUBMISSION = "a6ffd63f314747e0426ca07d8e3b1ddfdaa93a03bd7fbca8537cb5a375414406"
GDS = "1fcc1da09a5335545af31deb1fbe5008993975c058a76edd417de5c8783db530"
BEFORE = "6ce30e654678e2a8f5ef3fb0763eed46034c0e8ab481442598ff9b2765b2ac32"
COMMIT = "af05833730e8fecdb517eb91329c4edd82a98581"
RUN = "https://github.com/Unlighter/ASIC-/actions/runs/52841619754"


def logic(netlist):
    """Remove only outputless physical cells from these two OpenROAD exports."""
    return re.sub(r"^ sg13cmos5l_(?:(?:fill|decap)_\d+ FILLER_\d+_\d+ \(\)"
                  r"|antennanp ANTENNA_\d+ \(\.A\(\w+\)\));\n", "", netlist, flags=re.M)


def check_buffers(netlist, targets):
    """Undo only the five specified identity gates, then compare the whole netlist."""
    before = gzip.decompress((ROOT/"before.v.gz").read_bytes())
    require(sha256(before).hexdigest() == BEFORE, "wrong netlist for build #22")
    verify_buffers(netlist, before, targets, [4]*5)
    print("Five non-inverting buffers verified, remaining logical netlists identical")


def verify_buffers(netlist, before, targets, strengths):
    """Check only the specified non-inverting repeaters and preserve every other connection."""
    require(len(targets) == len(strengths), "unexpected ECO count")
    for i, target in enumerate(targets):
        driver, pin = target["target"].split("/")
        name = f"eco_buffer_{i}"
        cell = target["buffer"]
        require(cell == f"sg13cmos5l_buf_{strengths[i]}", "unexpected ECO cell")
        upstream = re.search(rf" \w+ {driver} \(([^;]*)\);", netlist)
        require(upstream and f".{pin}({name}_net)" in upstream[1], driver)
        # Accept the exact pin pattern in this export. An extra sink, an
        # inverted buffer or any unrelated wiring change must fail the check.
        # OpenROAD exports named ports in library order. The stronger
        # repeater lists A before X. Accept either order, once per pin.
        pins = (rf"\.X\((\w+)\),\s+\.A\({name}_net\)" if strengths[i] == 4 else
                rf"\.A\({name}_net\),\s+\.X\((\w+)\)")
        gate = re.search(rf"^ {cell} {name} \({pins}\);\n", netlist, flags=re.M)
        require(gate and netlist.count(name+"_net") == 3, name)
        netlist = netlist.replace(gate[0], "").replace(f" wire {name}_net;\n", "")
        netlist = netlist.replace(f".{pin}({name}_net)", f".{pin}({gate[1]})")
    require(logic(netlist) == logic(before.decode()), "logic differs from the pre-repair route")


def main():
    require(audit(ROOT, SUBMISSION, COMMIT, RUN, GDS) == 0, "open slew violations")
    with ZipFile(ARCHIVE) as archive:
        stats = accept65.signoff(archive)
        targets = json.loads(archive.read("src/config.json"))["INSERT_ECO_BUFFERS"]
        check_buffers(archive.read("tt_submission/"+project+".v").decode(), targets)
    original, current = (accept65.constraints((root/"resolved.sdc").read_bytes())
                         for root in (accept65.ROOT, ROOT))
    require(original == current, "changed signoff constraints")
    _, failures = accept65.violations(stats)
    require(not failures, "unresolved checks " + ", ".join(failures))
    print("65 MHz, unchanged constraints, zero slew, fanout and capacitance violations")


if __name__ == "__main__":
    main()

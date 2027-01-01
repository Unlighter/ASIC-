# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Original 65 MHz routing audit.

"""Audit the archived 65 MHz Tiny Tapeout run, including its open slew violations."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import tempfile
from xml.etree import ElementTree
from zipfile import ZipFile

import gdstk

from qualify import verify_tests
from portrait import MACRO, checks, compare, corners, inspect, project, require
from frozen import RELEASE_ART

ROOT = Path("evidence/65mhz")
ARCHIVE = ROOT/"tt_submission.zip"
SUBMISSION = "654ba162d224abc3ae905b187201b972a425e9f08f066fafd8cfa64ff8f9492f"
GDS = "e6531b1db2b0484198e4fe6a71346a176ce959f2bf9a5de2f9973033ebd7bc87"
COMMIT = "9431e8e3bfde1cb3569b394851a5877eef501f1c"
RUN = "https://github.com/Unlighter/ASIC-/actions/runs/52744175786"


def reports(root, submission):
    names = set()
    for line in (root/"SHA256SUMS").read_text().splitlines():
        digest, name = line.split()
        require(Path(name).name == name and name not in names, "invalid checksum entry")
        names.add(name)
        require(sha256((root/name).read_bytes()).hexdigest() == digest, name)
    require(names == {p.name for p in root.iterdir() if p.name != "SHA256SUMS"},
            "incomplete checksum list")
    origin = json.loads((root/"origin.json").read_text())
    require(origin["artifacts"]["tt_submission"]["digest"] == "sha256:"+submission,
            "wrong GitHub artifact")
    xml = ElementTree.parse(root/"precheck.xml")
    cases = list(xml.iter("testcase"))
    require(len(cases) == len(checks) and {c.get("name") for c in cases} == checks,
            "incomplete precheck")
    for tag in ("error", "failure", "skipped"):
        require(not list(xml.iter(tag)), "precheck "+tag)
    print(len(cases), "prechecks passed")
    verify_tests(root/"gates.xml")
    pins = [x for x in (root/"full_disconnected_pins_table.txt").read_text().splitlines()
            if "│" in x]
    require(len(pins) == 1 and "portrait" in pins[0] and "<ANY POWER PIN>" in pins[0],
            "unexpected pin report")
    sdc = (root/"resolved.sdc").read_text().splitlines()
    for line in ("create_clock -name clk -period 15.3840 [get_ports {clk}]",
                 "set_clock_uncertainty 0.2500 clk", "set_max_transition 0.7500 [current_design]",
                 "set_max_fanout 10.0000 [current_design]"):
        require(line in sdc, "missing constraint "+line)


def timing(stats, root):
    for key in ("klayout__drc_error__count", "design__lvs_error__count",
                "route__drc_errors", "route__antenna_violation__count",
                "design__power_grid_violation__count", "flow__errors__count",
                "design__critical_disconnected_pin__count", "timing__unannotated_net_filtered__count",
                "timing__setup_vio__count", "timing__hold_vio__count",
                "design__max_fanout_violation__count", "design__max_cap_violation__count"):
        require(float(stats[key]) == 0, key)
    require(stats["design__instance__count__macros"] == "5" and
            stats["design__disconnected_pin__count"] == "1", "unexpected macro or pin count")
    # The aggregate is the worst corner. Never add pin counts across PVT corners.
    counts = []
    for corner in corners:
        suffix = "__corner:nom_"+corner
        setup, hold = (float(stats["timing__"+kind+"__ws"+suffix]) for kind in ("setup","hold"))
        require(setup > 0 and hold > 0.045402, "timing regression "+corner)
        rpt = (root/f"nom_{corner}-checks.rpt").read_text()
        for kind in ("slew","fanout","cap"):
            count = int(stats[f"design__max_{kind}_violation__count"+suffix])
            require(f"max {kind} violation count {count}" in rpt.splitlines(), corner+" "+kind)
            if kind == "slew":
                counts.append(count)
            else:
                require(count == 0, corner+" "+kind)
        rows = [line.split() for line in rpt.splitlines() if "(VIOLATED)" in line]
        require(len(rows) == counts[-1], "unaccounted violations "+corner)
        local = 0
        for pin, limit, actual, slack, flag in rows:
            require(0 < float(limit) <= .75 and float(actual) > float(limit)
                    and float(slack) < 0 and flag == "(VIOLATED)", pin)
            local += float(limit) < .75
        print(f"{corner}  setup {setup:+.4f} ns  hold {hold:+.4f} ns  "
              f"slew violations {len(rows)} ({local} with tighter library limits)")
    require(max(counts) == int(stats["design__max_slew_violation__count"]), "slew aggregate")
    return max(counts)


def audit(root=ROOT, submission=SUBMISSION, commit=COMMIT, run=RUN, gds_digest=GDS):
    archive = root/"tt_submission.zip"
    require(sha256(archive.read_bytes()).hexdigest() == submission, "wrong build")
    reports(root, submission)
    with ZipFile(archive) as z, tempfile.TemporaryDirectory() as tmp:
        def metadata(name):
            return json.loads(z.read("tt_submission/"+name+".json"))
        identity = metadata("commit_id")
        require(identity["commit"] == commit and identity["workflow_url"] == run, "wrong run")
        require(metadata("pdk")["PDK"] == "ihp-sg13cmos5l", "unexpected process")
        require(b"clock_hz: 65000000" in z.read("info.yaml"), "unexpected frequency")
        cfg = metadata("resolved")
        for key, value in {"CLOCK_PERIOD":15.384, "MAX_TRANSITION_CONSTRAINT":.75,
                           "MAX_FANOUT_CONSTRAINT":10, "CLOCK_UNCERTAINTY_CONSTRAINT":.25}.items():
            require(cfg[key] == value, key)
        stats = dict(csv.reader(z.read("tt_submission/stats/metrics.csv").decode().splitlines()))
        worst = timing(stats, root)
        require(z.read(f"src/art/{RELEASE_ART}.gds") == MACRO.read_bytes(), "wrong stencil")
        gds = Path(tmp)/"tile.gds"
        gds.write_bytes(z.read("tt_submission/"+project+".gds"))
        require(sha256(gds.read_bytes()).hexdigest() == gds_digest, "wrong GDS")
        oas = root/"Signum.oas"
        require(z.read("tt_submission/"+project+".oas") == oas.read_bytes(), "wrong OASIS")
        for lib in (gdstk.read_gds(gds), gdstk.read_oas(oas)):
            top, = lib.top_level()
            compare(top)
    inspect(archive)
    return worst


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--require-clean-slew", action="store_true",
                     help="fail on any reported transition violation")
    args = cli.parse_args()
    worst = audit()
    if worst:
        message = f"Open slew violations in the worst corner: {worst}"
        if args.require_clean_slew:
            raise SystemExit(message)
        print("WARNING:", message)

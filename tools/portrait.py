# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Metal geometry checks for the 60 MHz artwork build.

"""Verify the 60 MHz physical experiment and compare the actual Metal2 regions."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
from xml.etree import ElementTree
from zipfile import ZipFile

import gdstk

sys.path.insert(0, "signum/v2")
from release import checks, tests, inspect, require, project, corners
from frozen import RELEASE_ART

ROOT = Path("evidence/60mhz")
ARCHIVE = ROOT / "tt_submission.zip"
SUBMISSION = "b2a52c0ce56bd33358623089c4312ee6bac3688e66cc668497e83a2b83c82b8e"
GDS = "26e10c4c1096e3abec4b3fe7c24befccd3cf51f1d03fddc6dc2ad1fab07a57d9"
COMMIT = "d96cf0b1659e17c1d779c9438d73bd93a662e326"
RUN = "https://github.com/Unlighter/ASIC-/actions/runs/52692654229"
MACRO = Path("site/geometry/portrait.gds")


def compare(top):
    require(top.name == project, "wrong top")
    require(top.bounding_box() == ((0.,0.), (1724.16,710.64)), "unexpected tile")
    ref, = gdstk.read_gds(MACRO).top_level()
    x, y = 773.28, 223.02
    window = gdstk.rectangle((x,y),(x+177.6,y+264.6))
    expected = [p.translate(x,y) for p in ref.get_polygons(layer=10,datatype=0)]
    require(len(expected) == 1837, "empty or changed portrait")
    # Clip to the LEF footprint, then compare the filled regions irrespective
    # of whether the streamer joined the scan lines into larger polygons.
    nearby = []
    for p in top.get_polygons(layer=10,datatype=0):
        (a,b),(u,v) = p.bounding_box()
        if a < x+177.6 and b < y+264.6 and u > x and v > y:
            nearby.append(p)
    actual = gdstk.boolean(nearby,window,"and",precision=.001)
    require(not gdstk.boolean(actual,expected,"xor",precision=.001), "Metal2 mask mismatch")
    print(f"Center Metal2 area {sum(p.area() for p in actual):.4f} µm², XOR empty")


def verify_geometry():
    require(sha256(ARCHIVE.read_bytes()).hexdigest() == SUBMISSION, "wrong build")
    with ZipFile(ARCHIVE) as z, tempfile.TemporaryDirectory() as tmp:
        def metadata(name):
            return json.loads(z.read("tt_submission/"+name+".json"))
        identity = metadata("commit_id")
        require(identity["commit"] == COMMIT and identity["workflow_url"] == RUN, "wrong run")
        require(metadata("pdk")["PDK"] == "ihp-sg13cmos5l", "unexpected process")
        require(metadata("resolved")["CLOCK_PERIOD"] == 16.666, "unexpected period")
        require(b"clock_hz: 60000000" in z.read("info.yaml"), "unexpected clock")
        require(z.read(f"src/art/{RELEASE_ART}.gds") == MACRO.read_bytes(), "wrong stencil")
        stats = dict(csv.reader(z.read("tt_submission/stats/metrics.csv").decode().splitlines()))
        for key in ("klayout__drc_error__count", "design__lvs_error__count",
                    "design__power_grid_violation__count", "route__drc_errors",
                    "route__antenna_violation__count", "design__max_fanout_violation__count",
                    "design__max_slew_violation__count", "design__max_cap_violation__count",
                    "timing__unannotated_net_filtered__count", "design__critical_disconnected_pin__count",
                    "timing__setup_vio__count", "timing__hold_vio__count", "flow__errors__count"):
            require(float(stats[key]) == 0, key)
        require(stats["design__instance__count__macros"] == "5", "expected four SRAMs and art")
        rows = [s for s in (ROOT/"full_disconnected_pins_table.txt").read_text().splitlines() if "│" in s]
        require(stats["design__disconnected_pin__count"] == "1" and len(rows) == 1 and
                "portrait" in rows[0] and "<ANY POWER PIN>" in rows[0], "unexpected pin report")
        print("One pinless instance flagged for absent power pins:", rows[0])
        for corner in corners:
            value = [float(stats[f"timing__{test}__ws__corner:nom_{corner}"])
                     for test in ("setup","hold")]
            require(all(0 < x < 16.666 for x in value), corner+" timing")
            require("VIOLATED" not in (ROOT/f"nom_{corner}-checks.rpt").read_text(), corner)
            print(corner,"setup %+.4f ns, hold %+.4f ns" % tuple(value))
        gds = Path(tmp)/"tile.gds"
        gds.write_bytes(z.read("tt_submission/"+project+".gds"))
        require(sha256(gds.read_bytes()).hexdigest() == GDS, "wrong stream")
        oas = ROOT / "Signum.oas"
        require(z.read("tt_submission/"+project+".oas") == oas.read_bytes(), "changed OASIS")
        for lib in (gdstk.read_gds(gds), gdstk.read_oas(oas)):
            top, = lib.top_level()
            compare(top)
    inspect(ARCHIVE)


def verify_tests():
    digests = {
        "precheck": "3e723a210ba0e2fc857afc30ec0f1111b9480b7d503fcbceaca03ae997df9cf4",
        "gates": "393075ea99f4724cfe9ede818c9d5b5558751a9aad9b8ead0f6deb26d6e72d9b",
    }
    for name, expected in [("precheck",checks),("gates",tests)]:
        path = ROOT/(name+".xml")
        require(sha256(path.read_bytes()).hexdigest() == digests[name], "wrong report "+name)
        xml = ElementTree.parse(path)
        cases = list(xml.iter("testcase"))
        require({c.get("name") for c in cases} == expected and len(cases)==len(expected),name)
        for bad in ("skipped","error","failure"):
            require(not list(xml.iter(bad)), name+" "+bad)
        if name == "gates":
            require(all(float(c.get("sim_time_ns"))>0 for c in cases),"empty gate test")
        print(name,len(cases),"passed")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--geometry-only", action="store_true")
    args = cli.parse_args()
    verify_geometry()
    if not args.geometry_only:
        verify_tests()

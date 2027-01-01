# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Submission archive packaging and provenance checks.

"""Package unedited Tiny Tapeout action outputs or check a previously packed build."""
import argparse
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

sys.path[:0] = ["signum", "tools"]
from frozen import RELEASE_TOP, RELEASE_LANE, RELEASE_PROGRAMS, current_path, released_bytes
from contacts import contacts, interface, require
import gdstk

bundle = Path("evidence/Signum-CMOS5L.zip")
receipt = Path("evidence/receipt.json")
stage = Path("build/submission")
project = RELEASE_TOP
repo = "https://github.com/Unlighter/Signum"
legacy_repo = "https://github.com/Unlighter/ASIC-"
legacy_commit = "595a3053318c2f54e69198871d07fc1ecd84cbb5"
macro = "RM_IHPSG13_1P_256x32_c2_bm_bist"
sources = ["info.yaml", "src/config.json", "src/supply.tcl", f"src/macros/{macro}.v"]
sources += [f"src/{name}.v" for name in ("control","engine","station","primitives","top")]
sources += ["src/flash.v", "src/wire.v"]
original_inputs = sources + [
    ".github/workflows/gds.yaml", "docs/info.md", "test/tb.v", "test/Makefile",
    "test/test.py", f"test/{macro}.v", "test/RM_IHPSG13_1P_core_behavioral_bm_bist.v",
    "boot/slots.py", "tools/host.py", "tools/symbols.py", "tools/recognize.py",
    RELEASE_LANE, "tools/relay.py", RELEASE_PROGRAMS+"v2/links.py", RELEASE_PROGRAMS+"v2/usb_in.py"
]
original_inputs += [RELEASE_PROGRAMS+name for name in (
    "driver.py", "asm.py", "peers.py", "stream.py", "spdif.py", "read_register.py",
    "bus.py", "examples/uart.w", "examples/filter.w", "examples/spi.w",
    "examples/receipt.w", "examples/controller.w", "examples/collect.w",
)]
checks = {"KLayout pin label overlapping drawing", "KLayout SG13CMOS5L DRC",
          "KLayout zero area", "KLayout Checks", "Pin check", "Boundary check",
          "Layer check", "Cell name check", "Analog pin check", "Verilog syntax check"}
station_tests = {"capacity", "isolation", "delegated_boot", "uart_to_spi", "streaming",
         "crc_stream", "continuous_block", "register_read"}


link_tests = {"autonomous","ethernet","transducer","usb_full","usb_low"}
tests = station_tests | link_tests
corners = ("fast_1p32V_m40C","typ_1p20V_25C","slow_1p08V_125C")


def inspect(path, top_name=project):
    with ZipFile(path) as archive, TemporaryDirectory() as tmp:
        stem = "tt_submission/"+top_name
        gds = Path(tmp)/"tile.gds"
        gds.write_bytes(archive.read(stem+".gds"))
        top, = gdstk.read_gds(gds).top_level()
        require(top.name==top_name and top.bounding_box()==((0.,0.),(1724.16,710.64)), "wrong tile")
        grid = archive.read("src/supply.tcl").decode()
        columns = {int(x):rail for rail,x in re.findall(r"^    (VPWR|VGND) (\d+)$",grid,re.M)}
        require(len(columns)==180, "unexpected stripe count")
        contacts(top, columns)
        interface(top, archive.read(stem+".lef").decode(), columns)


def digest(data):
    return sha256(data).hexdigest()


def archive_inputs(identity):
    # Reconstruct just the original release. Fresh builds must match verbatim.
    if identity["commit"] == legacy_commit and identity["repo"] == legacy_repo:
        return original_inputs, released_bytes
    return [current_path(name) for name in original_inputs], lambda name: Path(name).read_bytes()


def reports(files):
    for kind, expected in (("gatelevel_test_results", tests), ("precheck_reports", checks)):
        xml = ElementTree.fromstring(files[kind+"/results.xml"])
        cases = list(xml.iter("testcase"))
        require(not any(list(xml.iter(tag)) for tag in ["skipped","error","failure"]),
                f"unsuccessful {kind}")
        require(len(cases) == len(expected) and {c.get("name") for c in cases} == expected,
                f"incomplete {kind}")
        if kind == "gatelevel_test_results":
            require(all(c.get("classname") == ("links" if c.get("name") in link_tests else
                         "bus" if c.get("name") == "register_read" else "peers")
                        and float(c.get("sim_time_ns")) > 0
                        for c in cases), "empty gate test")
        print(kind, len(cases), "passed")

    def read(name):
        return json.loads(files["tt_submission/"+name+".json"])
    config = read("resolved")
    require(config["CLOCK_PERIOD"] == 20 and config["DESIGN_NAME"] == project,
            "wrong target or period")
    require([Path(f).name for f in config["VERILOG_FILES"]] ==
            [Path(f).name for f in sources[4:]], "wrong synthesis inputs")
    require(read("pdk")["PDK"] == "ihp-sg13cmos5l", "wrong process")
    identity = read("commit_id")
    expected = legacy_repo if identity["commit"] == legacy_commit else repo
    require(identity["repo"] == expected and re.fullmatch(r"[a-f0-9]{40}", identity["commit"])
            and re.fullmatch(re.escape(expected)+r"/actions/runs/[0-9]+", identity["workflow_url"]),
            "wrong project")
    stats = dict(csv.reader(files["tt_submission/stats/metrics.csv"].decode().splitlines()))
    require(int(stats["design__instance__count__macros"]) == 4, "macro count")
    for key in ("klayout__drc_error__count", "design__lvs_error__count",
                "design__power_grid_violation__count", "route__drc_errors",
                "route__antenna_violation__count", "design__max_fanout_violation__count",
                "design__max_slew_violation__count", "design__max_cap_violation__count",
                "timing__unannotated_net_filtered__count", "design__disconnected_pin__count",
                "timing__setup_vio__count", "timing__hold_vio__count", "flow__errors__count"):
        require(float(stats[key]) == 0, f"{key} = {stats[key]}")
    for rail in ("VGND", "VPWR"):
        msg = f"All shapes on net {rail} are connected."
        require(msg in files["reports/irdrop.rpt"].decode(), rail+" disconnected")
    for corner in corners:
        require(b"VIOLATED" not in files[f"reports/nom_{corner}/checks.rpt"], corner+" checks")
        values = [float(stats[f"timing__{mode}__ws__corner:nom_{corner}"])
                  for mode in ("setup","hold")]
        require(all(math.isfinite(v) and v >= 0 for v in values), corner+" negative slack")
        print(corner, "setup %+.4f ns, hold %+.4f ns" % tuple(values))
    return identity


def match_root(files, read):
    for name in sources + ["docs/info.md", "LICENSE"]:
        require(files[name] == read(name), "root input mismatch "+name)
    print("Matched RTL, SRAM declarations, power grid, configuration and pinout")


def pack(submission, precheck, gates, logs):
    with ZipFile(submission) as archive:
        files = {p:archive.read(p) for p in archive.namelist()
                 if p.startswith("tt_submission/") or p in sources or p in ("docs/info.md","LICENSE")}
    inputs, read = archive_inputs(json.loads(files["tt_submission/commit_id.json"]))
    match_root(files, read)
    for path, folder in [(precheck,"precheck_reports"), (gates,"gatelevel_test_results")]:
        with ZipFile(path) as archive:
            files[folder+"/results.xml"] = archive.read("results.xml")
    with ZipFile(logs) as archive:
        report, = [p for p in archive.namelist() if p.endswith("/irdrop.rpt")]
        files["reports/irdrop.rpt"] = archive.read(report)
        sta, = [p for p in archive.namelist() if p.endswith("-openroad-stapostpnr/summary.rpt")]
        for report in ["summary.rpt"] + [f"nom_{corner}/checks.rpt" for corner in corners]:
            files["reports/"+report] = archive.read(sta.removesuffix("summary.rpt")+report)
        metrics, = [p for p in archive.namelist() if p.endswith("/final/metrics.csv")]
        require(archive.read(metrics) == files["tt_submission/stats/metrics.csv"],
                "GDS log metrics differ")
    identity = reports(files)
    # Packaging requires the original commit. Consumers only need the ZIP.
    for name in inputs + ["LICENSE"]:
        original = subprocess.check_output(["git", "show", identity["commit"] + ":" + name])
        require(original == read(name), "build commit mismatch " + name)
    stage.mkdir(exist_ok=True, parents=True)
    temp = stage/bundle.name
    with ZipFile(temp,"w") as archive:
        for name, data in sorted(files.items()):
            archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED, compresslevel=9)
    inspect(temp)
    record = {"upstream":identity, "sha256":digest(temp.read_bytes()),
              "source":{p:digest(read(p)) for p in inputs},
              "files":{p:digest(files[p]) for p in sorted(files)}}
    Path("evidence/Signum.oas").write_bytes(files[f"tt_submission/{project}.oas"])
    bundle.write_bytes(temp.read_bytes())
    receipt.write_text(json.dumps(record,indent=2)+"\n")


def verify():
    record = json.loads(receipt.read_text())
    require(record["sha256"] == digest(bundle.read_bytes()), "archive hash")
    inputs, read = archive_inputs(record["upstream"])
    require(record["source"] == {p:digest(read(p)) for p in inputs},
            "source files changed")
    with ZipFile(bundle) as archive:
        require(len(set(archive.namelist())) == len(archive.namelist()), "duplicate member")
        files = {p:archive.read(p) for p in archive.namelist()}
    require({p:digest(data) for p,data in files.items()} == record["files"], "content hashes")
    require(record["upstream"] == reports(files), "run mismatch")
    match_root(files, read)
    require(files[f"tt_submission/{project}.oas"] == Path("evidence/Signum.oas").read_bytes(),
            "3D viewer layout differs from the submission")
    inspect(bundle)
    print("GDS SHA-256", digest(files[f"tt_submission/{project}.gds"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", nargs=4, metavar=("SUBMISSION","PRECHECK","GATES","LOGS"))
    args = parser.parse_args()
    if args.pack:
        pack(*args.pack)
    verify()

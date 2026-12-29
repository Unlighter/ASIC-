"""Package unedited Weave 2 action outputs or check a previously packed build."""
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

sys.path.insert(0,"weave")
from contacts import contacts, interface, require
from archive import inputs as original, checks, tests as legacy, sources as base_sources

import gdstk

bundle = Path("weave/v2/Weave2-CMOS5L.zip")
receipt = Path("weave/v2/receipt.json")
stage = Path("build/weave-tile")
project = "tt_um_unlighter_weave2"
repo = "https://github.com/Unlighter/ASIC-"
sources = base_sources + ["src/flash.v","src/wire.v"]
inputs = [p for p in original if not p.startswith(".github/")]
inputs += [".github/workflows/weave-v2.yml","boot/slots.py","tools/recognize.py",
           "tools/rivet.py","tools/relay.py"]
inputs += ["weave/v2/"+name for name in (
    "build.py","top.v","station.v","flash.v","wire.v","pins.md","links.py","usb_in.py")]
link_tests = {"autonomous","ethernet","transducer","usb_full","usb_low"}
tests = legacy | link_tests
corners = ("fast_1p32V_m40C","typ_1p20V_25C","slow_1p08V_125C")


def inspect(path):
    with ZipFile(path) as archive, TemporaryDirectory() as tmp:
        stem = "tt_submission/"+project
        gds = Path(tmp)/"tile.gds"
        gds.write_bytes(archive.read(stem+".gds"))
        top, = gdstk.read_gds(gds).top_level()
        require(top.name==project and top.bounding_box()==((0.,0.),(1724.16,710.64)), "wrong tile")
        grid = archive.read("src/supply.tcl").decode()
        columns = {int(x):rail for rail,x in re.findall(r"^    (VPWR|VGND) (\d+)$",grid,re.M)}
        require(len(columns)==180, "unexpected stripe count")
        contacts(top, columns)
        interface(top, archive.read(stem+".lef").decode(), columns)


def digest(data):
    return sha256(data).hexdigest()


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
    require(identity["repo"] == repo and re.fullmatch(r"[a-f0-9]{40}", identity["commit"])
            and re.fullmatch(re.escape(repo)+r"/actions/runs/[0-9]+", identity["workflow_url"]),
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


def rebuild(files):
    subprocess.run([sys.executable, "weave/v2/build.py", "--tile"], check=True)
    for name in sources + ["docs/info.md"]:
        require(files[name] == (stage/name).read_bytes(), "staged input mismatch "+name)
    print("Rebuilt all synthesis inputs, configuration and pin documentation")


def pack(submission, precheck, gates, logs):
    with ZipFile(submission) as archive:
        files = {p:archive.read(p) for p in archive.namelist()
                 if p.startswith("tt_submission/") or p in sources or p in ("docs/info.md","LICENSE")}
    rebuild(files)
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
    temp = stage/bundle.name
    with ZipFile(temp,"w") as archive:
        for name, data in sorted(files.items()):
            archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED, compresslevel=9)
    inspect(temp)
    record = {"upstream":identity, "sha256":digest(temp.read_bytes()),
              "source":{p:digest(Path(p).read_bytes()) for p in inputs},
              "files":{p:digest(files[p]) for p in sorted(files)}}
    bundle.write_bytes(temp.read_bytes())
    receipt.write_text(json.dumps(record,indent=2)+"\n")


def verify(rebuild_inputs=False):
    record = json.loads(receipt.read_text())
    require(record["sha256"] == digest(bundle.read_bytes()), "archive hash")
    require(record["source"] == {p:digest(Path(p).read_bytes()) for p in inputs},
            "source files changed")
    with ZipFile(bundle) as archive:
        require(len(set(archive.namelist())) == len(archive.namelist()), "duplicate member")
        files = {p:archive.read(p) for p in archive.namelist()}
    require({p:digest(data) for p,data in files.items()} == record["files"], "content hashes")
    require(record["upstream"] == reports(files), "run mismatch")
    if rebuild_inputs:
        rebuild(files)
    inspect(bundle)
    print("GDS SHA-256", digest(files[f"tt_submission/{project}.gds"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", action="store_true", help="also regenerate the Tiny Tapeout project")
    parser.add_argument("--pack", nargs=4, metavar=("SUBMISSION","PRECHECK","GATES","LOGS"))
    args = parser.parse_args()
    if args.pack:
        pack(*args.pack)
    verify(args.rebuild)

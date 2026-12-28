"""Package unedited Weave action outputs or check a previously packed build."""
import argparse
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
import sys
from xml.etree import ElementTree
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from contacts import inspect, require

bundle = Path("weave/Weave-CMOS5L.zip")
receipt = Path("weave/receipt.json")
stage = Path("build/weave-tile")
project = "tt_um_unlighter_weave"
repo = "https://github.com/Unlighter/ASIC-"
macro = "RM_IHPSG13_1P_256x32_c2_bm_bist"
sources = ["info.yaml", "src/config.json", "src/supply.tcl", f"src/macros/{macro}.v"]
sources += [f"src/{name}.v" for name in ("control","engine","station","primitives","top")]
inputs = [
    ".github/workflows/weave-tile.yml", "info.yaml", "src/config.json", "src/relay.v",
    "reach/core.v", "reach/pdk.py", "test/tb.v", "test/Makefile", "test/test.py",
    "tools/host.py", "tools/symbols.py",
]
inputs += ["weave/"+name for name in (
    "build.py", "tile.py", "grid.tcl", "grid.py", "engine.v", "top.v", "station.v",
    "control.v", "driver.py", "asm.py", "peers.py", "stream.py", "spdif.py",
    "examples/uart.w", "examples/filter.w", "examples/spi.w", "examples/receipt.w",
    "examples/controller.w", "bus.py", "examples/collect.w", "read_register.py", "info.md",
)]
checks = {"KLayout pin label overlapping drawing", "KLayout SG13CMOS5L DRC",
          "KLayout zero area", "KLayout Checks", "Pin check", "Boundary check",
          "Layer check", "Cell name check", "Analog pin check", "Verilog syntax check"}
tests = {"capacity", "isolation", "delegated_boot", "uart_to_spi", "streaming",
         "crc_stream", "continuous_block", "register_read"}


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
            require(all(c.get("classname") == ("bus" if c.get("name") == "register_read" else "peers")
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
    require(identity["repo"] == repo and identity["workflow_url"].startswith(repo+"/actions/runs/"),
            "wrong project")
    stats = dict(csv.reader(files["tt_submission/stats/metrics.csv"].decode().splitlines()))
    require(int(stats["design__instance__count__macros"]) == 4, "macro count")
    for key in ("klayout__drc_error__count", "design__lvs_error__count",
                "design__power_grid_violation__count", "route__drc_errors",
                "route__antenna_violation__count", "design__max_fanout_violation__count",
                "design__max_slew_violation__count", "design__max_cap_violation__count"):
        require(float(stats[key]) == 0, f"{key} = {stats[key]}")
    for rail in ("VGND", "VPWR"):
        msg = f"All shapes on net {rail} are connected."
        require(msg in files["reports/irdrop.rpt"].decode(), rail+" disconnected")
    for corner in ("fast_1p32V_m40C","typ_1p20V_25C","slow_1p08V_125C"):
        values = [float(stats[f"timing__{mode}__ws__corner:nom_{corner}"])
                  for mode in ("setup","hold")]
        require(all(math.isfinite(v) and v >= 0 for v in values), corner+" negative slack")
        print(corner, "setup %+.4f ns, hold %+.4f ns" % tuple(values))
    return identity


def pack(submission, precheck, gates, logs):
    subprocess.run([sys.executable, "weave/tile.py", "--fast"], check=True)
    with ZipFile(submission) as archive:
        files = {p:archive.read(p) for p in archive.namelist()
                 if p.startswith("tt_submission/") or p in sources or p in ("docs/info.md","LICENSE")}
    for name in sources + ["docs/info.md"]:
        require(files[name] == (stage/name).read_bytes(), "staged input mismatch "+name)
    for path, folder in [(precheck,"precheck_reports"), (gates,"gatelevel_test_results")]:
        with ZipFile(path) as archive:
            files[folder+"/results.xml"] = archive.read("results.xml")
    with ZipFile(logs) as archive:
        report, = [p for p in archive.namelist() if p.endswith("/irdrop.rpt")]
        files["reports/irdrop.rpt"] = archive.read(report)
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


def verify():
    record = json.loads(receipt.read_text())
    require(record["sha256"] == digest(bundle.read_bytes()), "archive hash")
    require(record["source"] == {p:digest(Path(p).read_bytes()) for p in inputs},
            "source files changed")
    with ZipFile(bundle) as archive:
        require(len(set(archive.namelist())) == len(archive.namelist()), "duplicate member")
        files = {p:archive.read(p) for p in archive.namelist()}
    require({p:digest(data) for p,data in files.items()} == record["files"], "content hashes")
    require(record["upstream"] == reports(files), "run mismatch")
    inspect(bundle)
    print("GDS SHA-256", digest(files[f"tt_submission/{project}.gds"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", nargs=4, metavar=("SUBMISSION","PRECHECK","GATES","LOGS"))
    args = parser.parse_args()
    if args.pack:
        pack(*args.pack)
    verify()

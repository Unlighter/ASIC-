"""Audit the source, layout, precheck, gate tests and three post-route corners offline."""
from argparse import ArgumentParser
import csv
import gzip
from hashlib import sha256
import json
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

import gdstk

from accept65 import LIMITS, ZERO, violations
from clean65 import verify_buffers
from qualify import verify_tests
from release import checks, corners, inspect, macro, require, sources

ROOT = Path("evidence/signum65")
ARCHIVE = ROOT/"tt_submission.zip"
TOP = "tt_um_unlighter_signum"
RUN = "https://github.com/Unlighter/Signum/actions/runs/53157859921"
COMMIT = "46fd5279043b873681b698202bb6ca679c4341af"
GDS = "28138362f0a18a701263160894dd3ddee6a353e6a8b94eb0c4a59e78137a47fd"
RECEIPT = "d22d659300343b1bd2672ea6ec6a155f9161db0e0bb3b9c06b6b0421f1aa2d32"


def digest(data):
    return sha256(data).hexdigest()


# Build 28 predates the removal of file banners. Reconstruct its test inputs
# from the two archived banner formats, then require their original SHA-256.
# Never skip a line or an arbitrary comment in the working tree.
GATE_TITLES = {
    ".github/workflows/gds.yaml": "Tiny Tapeout hardening, precheck and gate simulation.",
    "test/Makefile": "Cocotb builds for RTL and the routed netlist.",
    "test/tb.v": "Tiny Tapeout simulation harness.",
    "test/test.py": "Host framing and pin-level exercises.",
    "test/qualification.py": "Pin-level regression for the four stations.",
    "bench/observe.py": "Independent waveform decoders.",
    "bench/formats.py": "Timing programs for the ten wire formats.",
    "bench/modbus.py": "Modbus RTU interoperability over a pseudo-terminal.",
    "signum/peers.py": "External peers for the SPI and station pin tests.",
    "signum/bus.py": "I2C target and register-read integration tests.",
    "signum/v2/links.py": "Flash and symbol-link pin tests."
}


def check_gate_inputs(archive, expected):
    from frozen import template_body

    yaml = archive.read("info.yaml").splitlines(keepends=True)
    verilog = archive.read("src/control.v").splitlines(keepends=True)
    require(expected.keys() == GATE_TITLES.keys(), "changed gate input list")
    for name, title in GATE_TITLES.items():
        current = Path(name).read_bytes()
        body = template_body(name, current)
        if name == "test/tb.v":
            lines = verilog[:4] + [verilog[4].split(b" - ")[0] + b" - " + title.encode() + b"\n",
                                   b" * " + yaml[4][2:], b" */\n", b"\n"]
        else:
            lines = yaml[:3] + [yaml[3].split(b" - ")[0] + b" - " + title.encode() + b"\n"]
            if current != body:
                lines.append(yaml[4])
            lines.append(b"\n")
        require(digest(b"".join(lines) + body) == expected[name], "changed gate input " + name)


def archived_body(name, data):
    # Only the trusted ZIP is shortened. Match every byte of today's input.
    if name == "info.yaml":
        return data.split(b"\n", 4)[4]
    if name == "src/supply.tcl":
        return data.split(b"\n\n", 1)[1]
    if name.endswith(".v") and name.startswith("src/") and not name.startswith("src/macros/"):
        return data.split(b" */\n\n", 1)[1]
    return data


def reports():
    sums = (ROOT/"SHA256SUMS").read_bytes()
    require(digest(sums) == RECEIPT, "changed build receipt")
    names = set()
    for line in sums.decode().splitlines():
        expected, name = line.split()
        require(Path(name).name == name and name not in names, name)
        require(digest((ROOT/name).read_bytes()) == expected, "checksum failed for "+name)
        names.add(name)
    require(names == {p.name for p in ROOT.iterdir() if p.name != "SHA256SUMS"},
            "incomplete manifest")
    origin = json.loads((ROOT/"origin.json").read_bytes())
    require(origin["artifacts"]["tt_submission"]["digest"] == "sha256:"+digest(ARCHIVE.read_bytes()),
            "wrong GitHub archive")
    with ZipFile(ARCHIVE) as archive:
        check_gate_inputs(archive, origin["test_inputs"])
    xml = ElementTree.parse(ROOT/"precheck.xml")
    cases = list(xml.iter("testcase"))
    require(len(cases) == len(checks) and {c.get("name") for c in cases} == checks,
            "incomplete precheck")
    for tag in ("error", "failure", "skipped"):
        require(not list(xml.iter(tag)), "precheck "+tag)
    print(f"{len(cases)} prechecks passed")
    verify_tests(ROOT/"gates.xml")
    return origin


def design(archive, origin):
    def metadata(name):
        return json.loads(archive.read("tt_submission/"+name+".json"))
    identity = metadata("commit_id")
    require(identity == origin["commit_id"] and identity["commit"] == COMMIT
            and identity["workflow_url"] == RUN, "wrong run or commit")
    require(metadata("pdk") == origin["pdk"] and origin["pdk"]["PDK"] == "ihp-sg13cmos5l",
            "wrong PDK")
    for name in sources:
        require(archived_body(name, archive.read(name)) == Path(name).read_bytes(), "changed build input "+name)
    require(b"clock_hz: 65000000" in archive.read("info.yaml"), "clock declaration")
    config = metadata("resolved")
    for key, value in {"DESIGN_NAME": TOP, "CLOCK_PERIOD": 15.384,
                       "MAX_TRANSITION_CONSTRAINT": .75, "MAX_FANOUT_CONSTRAINT": 10,
                       "CLOCK_UNCERTAINTY_CONSTRAINT": .25, "RUN_MCSTA": True,
                       "RUN_SPEF_EXTRACTION": True, "RUN_KLAYOUT_DRC": True}.items():
        require(config[key] == value, key)
    require(set(config["STA_CORNERS"]) == {"nom_"+c for c in corners}, "timing corners")
    require(set(config["MACROS"]) == {macro} and len(config["MACROS"][macro]["instances"]) == 4,
            "expected only the four SRAM instances")
    stem = "tt_submission/"+TOP
    targets = json.loads(archive.read("src/config.json"))["INSERT_ECO_BUFFERS"]
    with (ROOT/"before-slew.csv").open() as f:
        drivers = {row["driver"] for row in csv.DictReader(f)}
    with (ROOT/"intermediate-slew.csv").open() as f:
        drivers.update(row["driver"] for row in csv.DictReader(f))
    require({t["target"] for t in targets} == drivers, "wrong nets for the repair")
    before = gzip.decompress((ROOT/"before.v.gz").read_bytes())
    require(digest(before) == "20b2660d93d869f0c3593b9ec39c6211d8b1a57f783d8b010c53b1652899585f",
            "wrong build #26 netlist")
    verify_buffers(archive.read(stem+".v").decode(), before, targets, [8, 4, 4, 4])
    print("Four non-inverting buffers verified against the netlist from build #26")
    require(digest(archive.read(stem+".gds")) == GDS, "GDS digest")
    oas = ROOT/"Signum.oas"
    require(archive.read(stem+".oas") == oas.read_bytes(), "OASIS differs from archive")
    lib = gdstk.read_oas(oas)
    tile, = lib.top_level()
    require(tile.name == TOP and tile.bounding_box() == ((0.,0.), (1724.16,710.64)), "OASIS tile")
    require(not any("portrait" in c.name.lower() for c in lib.cells), "unexpected artwork")
    print(f"{len(sources)} source files match after removing the archived banners, including the 15.384 ns physical recipe")


def measure(stats):
    require("set_max_transition 0.7500 [current_design]" in (ROOT/"resolved.sdc").read_text().splitlines(),
            "unexpected transition constraint")
    for key in ZERO + ("design__disconnected_pin__count",):
        require(float(stats[key]) == 0, key)
    require(int(stats["design__instance__count__macros"]) == 4, "macro count")
    for corner in corners:
        suffix = "__corner:nom_"+corner
        report = (ROOT/f"nom_{corner}-checks.rpt").read_text().splitlines()
        for kind in LIMITS:
            n = int(stats[f"design__max_{kind}_violation__count"+suffix])
            require(f"max {kind} violation count {n}" in report, f"{corner} {kind}")
    lines, failures = violations(stats)
    print("\n".join(lines))
    return failures


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--strict", action="store_true", help="fail on any electrical violation")
    args = cli.parse_args()
    origin = reports()
    with ZipFile(ARCHIVE) as archive:
        design(archive, origin)
        stats = dict(csv.reader(archive.read("tt_submission/stats/metrics.csv").decode().splitlines()))
    inspect(ARCHIVE, TOP)
    failures = measure(stats)
    if failures:
        msg = "Open limits: "+", ".join(failures)
        if args.strict:
            raise SystemExit(msg)
        print("WARNING:", msg)
    else:
        print("All three corners meet timing and the slew, fanout and capacitance limits.")


if __name__ == "__main__":
    main()

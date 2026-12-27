"""Offline release check. Use an independently trusted Git revision."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree
import json
import math
import re


def verify(data, digest, name):
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"hash mismatch for {name}")


expected_tests = {
    "load_exchange_and_isolation", "live_exchange", "loopback_and_crc",
    "witness_round_trip", "witness_limits", "i2c_fixture",
    "usb_enumeration", "manchester_filter", "autonomous_bridge",
}


def check_log(name, run):
    """Cross-check the compact replay record against the archived CI lines."""
    lines = Path(f"evidence/logs/{name}.txt").read_text().splitlines()
    passed = re.findall(r"\*\* test\.(\w+)\s+PASS\s", "\n".join(lines))
    if (lines[0] != run["url"] or passed != run["passed"] or
            len(passed) != len(expected_tests) or set(passed) != expected_tests or
            not any("TESTS=9 PASS=9 FAIL=0 SKIP=0" in line for line in lines)):
        raise ValueError(f"incomplete {name} replay")
    return lines


expected, filename = Path("evidence/SHA256SUMS").read_text().split()
verify(Path(filename).read_bytes(), expected, filename)
selected = json.loads(Path("evidence/selected.json").read_text())
record = json.loads(Path("evidence/receipt.json").read_text())
sources = {"info.yaml", *(str(p) for p in Path("src").glob("*"))}
if set(record["source"]) != sources:
    raise ValueError("receipt does not cover exactly the design inputs")
if int(Path("evidence/layout-run").read_text()) != selected["run"]:
    raise ValueError("replay selects a different layout")
for path, digest in record["source"].items():
    verify(Path(path).read_bytes(), digest, path)

with ZipFile(filename) as archive:
    if archive.testzip() is not None:
        raise ValueError("damaged archive")

    def read_one(name):
        paths = [p for p in archive.namelist() if p.split("/")[-1] == name]
        if len(paths) != 1:
            raise ValueError(f"expected a single {name}")
        return archive.read(paths[0])

    if json.loads(read_one("receipt.json")) != record:
        raise ValueError("release and archive receipts differ")
    upstream = json.loads(read_one("upstream.json"))
    if (upstream["headSha"] != selected["revision"] or
            upstream["url"] != record["upstream"] or
            upstream["conclusion"] != "success" or
            not upstream["url"].endswith("/" + str(selected["run"]))):
        raise ValueError("inconsistent run identity")
    for key, directory in [("gate", "gatelevel_test_results"), ("precheck", "precheck_reports")]:
        report = ElementTree.fromstring(archive.read(directory + "/results.xml"))
        names = [case.attrib["name"] for case in report.iter("testcase")]
        if not names or names != record[key] or len(names) != len(set(names)):
            raise ValueError(f"test list mismatch in {key}")
        if any(next(report.iter(tag), None) is not None for tag in ("error", "failure", "skipped")):
            raise ValueError(f"unsuccessful test in {key}")
    for name, digest in record["deliverables"].items():
        verify(read_one(name), digest, name)
    verify(read_one("tt_um_unlighter_rivet.gds"), selected["gds_sha256"], "layout")
    replay = json.loads(Path("evidence/replay.json").read_text())
    if (replay["source_run"] != selected["run"] or
            f'/runs/{selected["replay"]}/' not in replay["functional"]["url"] or
            replay["pdk"] != json.loads(read_one("pdk.json"))["PDK_VERSION"]):
        raise ValueError("replay input identity differs from physical release")
    verify(read_one("tt_um_unlighter_rivet.v"), replay["netlist_sha256"], "replay netlist")
    verify(read_one("tt_um_unlighter_rivet.nom.spef"), replay["spef_sha256"], "replay SPEF")
    if set(record["gate"]) != expected_tests or len(record["precheck"]) != 10:
        raise ValueError("incomplete physical verification")
    lines = check_log("functional", replay["functional"])
    for suffix in (".gds", ".v", ".nom.spef"):
        name = "tt_um_unlighter_rivet" + suffix
        if f'{record["deliverables"][name]}  build/artifact/tt_submission/{name}' not in lines:
            raise ValueError(f"functional replay used a different {name}")
    for corner in ("fast", "typ", "slow"):
        sim = replay["timed"][corner]
        lines = check_log(corner, sim)
        required = {
            f'{replay["netlist_sha256"]} asic.v',
            f'{replay["spef_sha256"]} asic.spef',
            f'PDK {replay["pdk"]}',
            f'{sim["sinks"]} delayed input pins, {sim["outputs"]} output nets, '
            f'{sim["arcs"]} annotated cell arcs',
            f'Measured MISO {sim["miso_transitions"]} transitions at '
            f'{sim["min_ns"]:.3f}..{sim["max_ns"]:.3f} ns',
        }
        if (not required.issubset(lines) or sim["miso_transitions"] < 100 or
                sim["sinks"] < 10000 or sim["outputs"] != 24 or sim["arcs"] < 10000 or
                not 0.1 < sim["min_ns"] <= sim["max_ns"] < 12.5):
            raise ValueError(f"incomplete timed replay at {corner}")
        burst = Path(f"evidence/logs/bursts-{corner}.txt").read_text().splitlines()
        expected = {f'{replay["netlist_sha256"]} asic.v', f'{replay["spef_sha256"]} asic.spef',
                    f'PDK {replay["pdk"]}'}
        if (not expected.issubset(burst) or not any("TESTS=2 PASS=2 FAIL=0 SKIP=0" in row for row in burst)
                or not any("usb-fs PASS, 45 rows, 108 request and 135 response clocks, 6 idle" in row for row in burst)
                or not any("rmii PASS, 63 rows, 288 request and 288 response clocks, 48 idle" in row for row in burst)):
            raise ValueError(f"invalid burst replay at {corner}")
        margins = [row.split()[-2:] for row in burst if row.startswith("Internal max/min slacks at 20 ns")]
        if len(margins)!=1 or not all(math.isfinite(float(x)) and float(x)>=0 for x in margins[0]):
            raise ValueError(f"invalid burst clock check at {corner}")
    stats = json.loads(read_one("metrics.json"))
    for name, value in record["physical"].items():
        if stats[name] != value:
            raise ValueError(f"metric mismatch for {name}")
    for name in ["design__max_slew_violation__count", "design__max_fanout_violation__count",
                 "design__max_cap_violation__count", "magic__drc_error__count",
                 "design__lvs_error__count", "route__antenna_violation__count"]:
        if stats[name] != 0:
            raise ValueError(name)
    for mode in ("setup", "hold"):
        for corner in ["slow_1p08V_125C", "typ_1p20V_25C", "fast_1p32V_m40C"]:
            slack = stats[f"timing__{mode}__ws__corner:nom_{corner}"]
            if not math.isfinite(slack) or slack < 0:
                raise ValueError(f"invalid {mode} slack in {corner}")
    print(f"Verified {len(record['precheck'])} precheck and {len(record['gate'])} gate records")
    print(f"Layout SHA-256 {selected['gds_sha256']}")

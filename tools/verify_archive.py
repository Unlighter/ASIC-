"""Offline release check. Use an independently trusted Git revision."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree
import json
import math


def verify(data, digest, name):
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"hash mismatch for {name}")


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
    expected_tests = set(record["gate"]) | {"i2c_fixture"}
    if set(replay["functional"]["passed"]) != expected_tests:
        raise ValueError("incomplete functional replay")
    for corner in ("fast", "typ", "slow"):
        sim = replay["timed"][corner]
        if (set(sim["passed"]) != expected_tests or sim["miso_transitions"] < 100 or
                not 0.1 < sim["min_ns"] <= sim["max_ns"] < 12.5):
            raise ValueError(f"incomplete timed replay at {corner}")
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

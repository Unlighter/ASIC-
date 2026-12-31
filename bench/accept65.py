# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Signoff criteria for 65 MHz routing experiments.

"""Qualify physical-only variants against the fixed 65 MHz signoff conditions."""
import argparse
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from xml.etree import ElementTree
from zipfile import ZipFile

from clock65 import ARCHIVE, SUBMISSION, ROOT, checks, corners, require, verify_tests

REPO = "Unlighter/Signum"
LIMITS = ("slew", "fanout", "cap")
ZERO = ("route__drc_errors", "route__antenna_violation__count", "klayout__drc_error__count",
        "design__lvs_error__count", "design__power_grid_violation__count",
        "design__critical_disconnected_pin__count", "timing__unannotated_net_filtered__count",
        "timing__setup_vio__count", "timing__hold_vio__count", "flow__errors__count")


def signoff(archive):
    """Compare the actual tool inputs and return the original numeric report."""
    require(sha256(ARCHIVE.read_bytes()).hexdigest() == SUBMISSION, "changed reference")
    with ZipFile(ARCHIVE) as ref:
        for name in ref.namelist():
            if (name in ("info.yaml", "tt_submission/pdk.json") or
                    name.startswith("src/") and name.endswith((".v", ".lef", ".gds", ".tcl"))):
                require(archive.read(name) == ref.read(name), "changed "+name)
        key = "tt_submission/resolved.json"
        cfg, base = (json.loads(z.read(key)) for z in (archive, ref))
        for field in ("PDK", "CLOCK_PERIOD", "CLOCK_UNCERTAINTY_CONSTRAINT",
                      "CLOCK_TRANSITION_CONSTRAINT", "MAX_TRANSITION_CONSTRAINT",
                      "MAX_CAPACITANCE_CONSTRAINT", "MAX_FANOUT_CONSTRAINT",
                      "STA_CORNERS", "IO_DELAY_CONSTRAINT", "OUTPUT_CAP_LOAD",
                      "PNR_SDC_FILE", "SIGNOFF_SDC_FILE", "RUN_MCSTA",
                      "RUN_SPEF_EXTRACTION", "RUN_KLAYOUT_DRC"):
            require(cfg[field] == base[field], "changed "+field)
    return dict(csv.reader(archive.read("tt_submission/stats/metrics.csv").decode().splitlines()))


def violations(stats):
    failures = []
    lines = ["| Corner | Setup ns | Hold ns | Slew | Fanout | Capacitance |",
             "|---|---:|---:|---:|---:|---:|"]
    for corner in corners:
        suffix = "__corner:nom_"+corner
        setup, hold = (float(stats["timing__"+t+"__ws"+suffix]) for t in ("setup","hold"))
        counts = [int(stats["design__max_"+t+"_violation__count"+suffix]) for t in LIMITS]
        lines.append(f"| {corner} | {setup:+.6f} | {hold:+.6f} | "
                     + " | ".join(map(str, counts)) + " |")
        if not (0 < setup < 15.384 and 0 < hold < 15.384) or any(counts):
            failures.append(corner)
    for key in (*ZERO, *("design__max_"+t+"_violation__count" for t in LIMITS)):
        if float(stats[key]) != 0:
            failures.append(key)
    return lines, failures


def get_artifact(work, records, name):
    item, = [r for r in records if r["name"] == name]
    path = work/(name+".zip")
    with path.open("wb") as out:
        subprocess.run(["gh", "api", f"repos/{REPO}/actions/artifacts/{int(item['id'])}/zip"],
                       check=True, stdout=out)
    with path.open("rb") as f:
        digest = sha256()
        for chunk in iter(lambda: f.read(2**20), b""):
            digest.update(chunk)
    require("sha256:"+digest.hexdigest() == item["digest"], "wrong artifact "+name)
    return ZipFile(path)


def unique(archive, suffix):
    name, = [p for p in archive.namelist() if p.endswith(suffix)]
    return archive.read(name)


def constraints(data):
    return [s.strip() for s in data.decode().splitlines() if s.strip() and not s.startswith("#")]


def inspect_run(work, run, commit):
    require(re.fullmatch("[0-9a-f]{40}", commit), "invalid source commit")
    source = f"https://github.com/{REPO}/actions/runs/{run}"
    api = f"repos/{REPO}/actions/runs/{run}/artifacts"
    items = json.loads(subprocess.check_output(["gh","api",api]))["artifacts"]
    with get_artifact(work, items, "tt_submission") as z:
        actual = json.loads(z.read("tt_submission/commit_id.json"))
        # Renaming a repository does not rewrite a previously published ZIP.
        legacy = f"https://github.com/Unlighter/ASIC-/actions/runs/{run}"
        require(actual["commit"] == commit and actual["workflow_url"] in (source, legacy),
                "run identity")
        stats = signoff(z)
    lines, failures = violations(stats)
    summary = f"## [65 MHz physical results]({source})\n\n" + "\n".join(lines) + "\n"
    print(summary, flush=True)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a") as f:
            f.write(summary)
    with get_artifact(work, items, "precheck_reports") as z:
        xml = ElementTree.fromstring(unique(z, "results.xml"))
        cases = list(xml.iter("testcase"))
        require(len(cases) == len(checks) and {c.get("name") for c in cases} == checks,
                "precheck cases")
        for tag in ("skipped","error","failure"):
            require(not list(xml.iter(tag)), "precheck "+tag)
    with get_artifact(work, items, "gatelevel_test_results") as z:
        (work/"gates.xml").write_bytes(unique(z, "results.xml"))
        verify_tests(work/"gates.xml")
    with get_artifact(work, items, "GDS_logs") as z:
        for corner in corners:
            prefix = "openroad-stapostpnr/nom_"+corner+"/"
            require(constraints(unique(z, prefix+"resolved.sdc")) ==
                    constraints((ROOT/"resolved.sdc").read_bytes()), "changed SDC "+corner)
            report = unique(z, prefix+"checks.rpt").decode()
            for kind in LIMITS:
                count = int(stats[f"design__max_{kind}_violation__count__corner:nom_{corner}"])
                require(f"max {kind} violation count {count}" in report.splitlines(),
                        "report mismatch "+corner+" "+kind)
            if "(VIOLATED)" in report:
                failures.append(corner+" checks.rpt")
    require(not failures, "unresolved checks: "+", ".join(failures))
    print("65 MHz with zero slew, fanout and capacitance violations in every corner")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=int)
    parser.add_argument("commit")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        inspect_run(Path(tmp), args.run, args.commit)

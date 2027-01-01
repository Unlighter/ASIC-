# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Offline diagrams, simulation and verification data.

"""Bundle the README diagrams, Signum Studio and its archived test results.

Run from the repository root. Only the Python standard library is required.
"""
import argparse
from base64 import b64encode
import csv
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZipInfo

from diagrams import diagrams

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EVIDENCE = ROOT / "evidence"
ASSET = ROOT / "lab/Signum-Map.zip"
OUTPUT = ROOT / "build/map/Signum-Map.html"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_evidence(svg):
    root = EVIDENCE / "signum65"
    receipt = json.loads((root / "origin.json").read_bytes())
    run = receipt["commit_id"]
    require(run["commit"] == "46fd5279043b873681b698202bb6ca679c4341af"
            and run["workflow_url"] == "https://github.com/Unlighter/Signum/actions/runs/53157859921",
            "unexpected build for the map")
    path = root / "tt_submission.zip"
    require("sha256:" + sha256(path.read_bytes()).hexdigest()
            == receipt["artifacts"]["tt_submission"]["digest"], "archive digest")
    hashes = {name: digest for digest, name in
              (row.split() for row in (root / "SHA256SUMS").read_text().splitlines())}
    stats = {}
    for key, count, description in (("precheck", 10, "prechecks"), ("gates", 33, "gate tests")):
        report = root / (key + ".xml")
        require(sha256(report.read_bytes()).hexdigest() == hashes[report.name], report.name)
        xml = ET.parse(report)
        names = [case.attrib["name"] for case in xml.iter("testcase")]
        require(not any(el.tag in ("skipped", "failure", "error") for el in xml.iter()),
                f"{key} contains unsuccessful cases")
        require(len(names) == len(set(names)) == count, f"{key} test inventory")
        require(svg[key].strip() == f"{count}/{count} {description}", f"refresh {key} in README")
        if key == "gates":
            require({"four_uart_channels", "modbus_bad_crc_then_retry"} <= set(names),
                    "missing highlighted gate tests")
        stats[key] = names
    with ZipFile(path) as archive:
        files = archive.read("tt_submission/stats/metrics.csv").decode().splitlines()
        metrics = dict(csv.reader(files))
        require(json.loads(archive.read("tt_submission/commit_id.json")) == run,
                "physical workflow identity")
        build = json.loads(archive.read("tt_submission/resolved.json"))
        require(build["CLOCK_PERIOD"] == 15.384 and build["MAX_TRANSITION_CONSTRAINT"] == 0.75,
                "expected the 65 MHz build with a 750 ps transition limit")
    require("65 MHz" in svg["flow"] and run["commit"][:7] in svg["rtl"], "refresh map revision")
    stats["url"] = run["workflow_url"]
    stats["commit"] = run["commit"]
    stats["timing"] = []
    stats["limits"] = []
    for corner, temp in (("fast_1p32V_m40C", "Fast · −40 °C"),
                         ("typ_1p20V_25C", "Typical · 25 °C"),
                         ("slow_1p08V_125C", "Slow · 125 °C")):
        slacks = [float(metrics[f"timing__{kind}__ws__corner:nom_{corner}"])
                  for kind in ("setup", "hold")]
        require(all(isfinite(v) and v > 0 for v in slacks), "failed timing " + corner)
        stats["timing"].append([temp] + [f"{v:+.3f}" for v in slacks])
        counts = [int(metrics[f"design__max_{kind}_violation__count__corner:nom_{corner}"])
                  for kind in ("slew", "fanout", "cap")]
        require(counts == [0, 0, 0], "electrical checks " + corner)
        stats["limits"].append([temp, *counts])
    require("0 violations" in svg["limits"], "refresh electrical checks")
    require("3/3 corners" in svg["timing"], "refresh timing in SVG")
    stats["layout"] = {}
    for name, metric in (("KLayout DRC", "klayout__drc_error__count"),
                         ("LVS", "design__lvs_error__count"),
                         ("Routing", "route__drc_errors"),
                         ("Antenna", "route__antenna_violation__count"),
                         ("Critical pins", "design__critical_disconnected_pin__count"),
                         ("Power grid", "design__power_grid_violation__count")):
        value = int(metrics[metric])
        require(value == 0, f"{name} reports errors")
        stats["layout"][name] = value
    require("0 errors" in svg["layout"], "refresh layout in SVG")
    return stats


def page(sheets):
    svg = sheets["checks"]
    nodes = {el.attrib["data-node"]: "".join(el.itertext())
             for el in ET.fromstring(svg).iter() if "data-node" in el.attrib}
    reports = read_evidence(nodes)
    data = (ROOT / "examples/signum-bridge.json").read_bytes()
    bridge = json.loads(data)
    require(bridge["hz"] == 50_000_000 and bridge["baud"] == 115200
            and len(bridge["code"]) == 4 and bridge["cycles"] == 27039,
            "review the bridge instructions")
    # Use the same editor and synthesized circuit. Make this project the
    # initial demo so all of the editor's original controls remain available.
    studio = (ROOT / "lab/Signum.html").read_text(encoding="utf8")
    marker = "const DEMOS=["
    require(studio.count(marker) == 1, "studio preset declaration changed")
    uart = json.loads((ROOT / "examples/signum-uart65.json").read_bytes())
    require(uart["hz"] == 65_000_000 and uart["cycles"] == 801, "check the UART demo")
    projects = json.dumps([bridge, uart])[1:-1].replace("<", r"\u003c")
    studio = studio.replace(marker, marker + projects + ",")
    # The map supplies the product header. Keep the editor navigation intact.
    studio = studio.replace("</head>", """<style>
        header .brand {display:none}
        :root {--bg:#0b161e; --card:#152733; --line:#35505f; --muted:#b6cad4;
               --ink:#f5f8fa; --mint:#81efd1; --orange:#ffb66b}
        .primary,.primary:hover {background:var(--mint);border-color:var(--mint)}
        textarea,pre,#presets {background:#0c1923}
        button,select,input {background:#192d3a;border-color:var(--line)}
    </style></head>""")
    templates = "".join(f'<template id="sheet-{key}">{drawing}</template>'
                        for key, drawing in sheets.items())
    template = (HERE / "index.html").read_text(encoding="utf8")
    return (template.replace("<!--MAP-->", templates)
            .replace("/*SCRIPT*/", (HERE / "map.js").read_text(encoding="utf8"))
            .replace("/*REPORTS*/", json.dumps(reports).replace("<", r"\u003c"))
            .replace("/*STUDIO*/", b64encode(studio.encode()).decode())).encode()


def build(check=False):
    sheets = diagrams((ROOT / "README.md").read_text(encoding="utf8"))
    html = page(sheets)
    OUTPUT.parent.mkdir(exist_ok=True, parents=True)
    OUTPUT.write_bytes(html)
    for name, svg in sheets.items():
        (OUTPUT.parent / f"{name}.svg").write_bytes(svg.encode())
    previews = {"chip": ROOT / "docs/signum-map.svg", "checks": ROOT / "docs/signum-checks.svg"}
    files = {OUTPUT.name: html}
    files.update({f"diagrams/{name}.svg": svg.encode() for name, svg in sheets.items()})
    if check:
        for key, preview in previews.items():
            require(preview.read_bytes() == sheets[key].encode(), f"stale {key} SVG")
        with ZipFile(ASSET) as z:
            require(z.namelist() == list(files) and all(z.read(f) == v for f, v in files.items()),
                    "stale map, run python3 tools/map/build.py")
    else:
        for key, preview in previews.items():
            preview.write_bytes(sheets[key].encode())
        # Fixed timestamp and uncompressed member give identical bytes
        # across platforms without depending on a specific zlib build.
        with ZipFile(ASSET, "w") as z:
            for name, data in files.items():
                z.writestr(ZipInfo(name), data)
    print(OUTPUT.name, len(html), "bytes", sha256(html).hexdigest())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true", help="compare with the committed ZIP")
    build(cli.parse_args().check)

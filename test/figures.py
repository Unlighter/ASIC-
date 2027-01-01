# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Check the README plots against the downloadable measurements.

"""Run from the repository root with Python 3.11. No EDA tools required."""
import json
from pathlib import Path
import re
import sys
from xml.etree import ElementTree as ET
from zipfile import ZipFile

sys.path.insert(0, "tools")
from scope import TRACES, VIEWS


def transitions(data):
    """Read the scalar wires in Signum's picosecond VCD exports."""
    assert data.startswith("$timescale 1ps $end")
    names, wires = {}, {}
    for line in data.splitlines():
        if line.startswith("$var "):
            _, kind, width, code, name, _ = line.split()
            assert (kind, width) == ("wire", "1")
            names[code] = name
            wires[name] = []
        elif line.startswith("#"):
            time = int(line[1:])
        elif line.startswith(("0", "1")):
            wires[names[line[1:]]].append((time, int(line[0])))
    return wires


def compare_waves(archive):
    count = 0
    for view, (scope, signals, start, end) in VIEWS.items():
        if view == "uart65":  # Separate RTL screenshot checked by tools/scope.py
            continue
        wires = transitions(archive.read(scope + ".vcd").decode())
        plot = ET.parse(TRACES / (view + ".svg"))
        tracks = plot.findall(".//{*}path[@fill='none']")
        for row, (name, track) in enumerate(zip(signals.split(), tracks, strict=True)):
            # A path starts at the last value at or before the left edge.
            # Each subsequent edge is a horizontal run and a vertical step.
            edges = wires[name]
            initial = max(value for value in edges if value[0] <= start)[1]
            visible = [(start, initial)] + [(t, v) for t, v in edges if start < t < end]
            path = track.get("d")
            assert re.fullmatch(r"M171 [0-9]+(H[0-9.]+V[0-9]+)*H1167", path), view
            points = re.findall(r"[MH]([0-9.]+)[ V]([0-9]+)", path)
            for (x, y), (time, bit) in zip(points, visible, strict=True):
                # Allow two-decimal SVG coordinates and 1 ps timestamp rounding.
                expected = 171 + 996 * (time - start) / (end - start)
                assert abs(float(x) - expected) < .006, (view, name, time)
                assert int(y) == 165 + 52 * row - 24 * bit, (view, name, time)
            count += 1
    print(f"{count} plotted wires agree with the Surfer presets and VCD files")


def compare_margin():
    source = json.loads(Path("evidence/margin.json").read_text())
    plot = ET.parse("docs/uart-margin.svg")
    cells = plot.findall(".//{*}rect[{*}title]")
    assert len(cells) == source["points"]
    for row, (period, bits) in enumerate(zip(source["periods"], source["rows"], strict=True)):
        for col, (skew, bit) in enumerate(zip(source["skew"], bits, strict=True)):
            cell = cells[row * len(bits) + col]
            state = "accepted" if bit == "1" else "rejected"
            assert cell.findtext("{*}title") == f"Period {period}, skew {skew:+d} clocks, {state}"
            assert cell.get("fill") == ("#f58220" if bit == "1" else "#ffffff")
            if period == 40 and skew == 0:
                dot, = plot.findall(".//{*}circle")
                for axis, size in (("x", "width"), ("y", "height")):
                    assert int(dot.get("c" + axis)) == int(cell.get(axis)) + int(cell.get(size)) / 2
    print(f"{len(cells)} UART decisions and the nominal point match the sweep")


if __name__ == "__main__":
    with ZipFile(TRACES / "Signum-traces.zip") as captures:
        compare_waves(captures)
    compare_margin()

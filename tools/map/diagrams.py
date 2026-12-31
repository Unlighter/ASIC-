# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Orthogonal routing for the README diagrams.

"""Route the README's left-to-right Mermaid graphs for the offline viewer.

The README owns every block, arrow and label. The tables below only position
the blocks (left, centre line, width) and set offsets for individual wires
(source port, destination port, optional bend x). All dimensions are in SVG units.
"""
from html import escape
import re

SHEETS = {
    "chip": ("Architecture", {
        "spi": (32, 174, 176), "frame": (268, 174, 190),
        "reply": (550, 70, 198), "miso": (840, 70, 172),
        "flash": (32, 422, 176), "loader": (268, 422, 190),
        "cmd": (550, 344, 208),
        **{k: (840, 190 + 124*i, 172) for i, k in enumerate("abcd")},
        **{"p"+k: (1102, 176 + 124*i, 134) for i, k in enumerate("abcd")},
        "out": (1346, 373, 194),
        "sym": (550, 690, 208), "rx": (840, 682, 172), "evt": (1102, 682, 184),
    }, {
        "frame-reply": (-13, 0, 487), "frame-cmd": (13, -12, 516),
        "loader-cmd": (0, 12, 516),
        **{"cmd-"+k: (s, 0, x) for k, s, x in zip("abcd", [-26,-13,0,13], [779,798,816,797])},
        **{k+"-p"+k: (-14, 0) for k in "abcd"},
        **{k+"-out": (24, s, x) for k, s, x in zip("abcd", [-24,-8,8,24], [1310,1278,1278,1310])},
        "cmd-rx": (26, -12, 779), "sym-rx": (4, 12)
    }),
    "station": ("Inside a station", {
        "host": (28, 110, 184), "prev": (28, 305, 184), "pins": (28, 540, 184),
        "write": (388, 122, 180), "sample": (388, 540, 180),
        "mem": (632, 122, 176), "inbox": (632, 305, 176), "inputs": (632, 488, 176),
        "core": (895, 305, 204), "drive": (1192, 78, 202),
        "math": (1192, 222, 202), "trap": (1192, 374, 202),
        "link": (1192, 526, 202), "pads": (1454, 78, 174),
        "recover": (1454, 374, 174), "peer": (1454, 526, 174),
    }, {
        "host-write": (0, -12), "prev-write": (-20, 12, 352),
        "prev-inputs": (17, -12, 274), "sample-inputs": (0, 12),
        "mem-core": (0, -18), "inputs-core": (0, 18),
        "core-drive": (-24, 0, 1124), "core-math": (-8, 0, 1162),
        "core-trap": (8, 0, 1162), "core-link": (24, 0, 1124),
    }),
    "boot": ("Startup", {
        "reset": (28, 231, 162), "primary": (330, 122, 150),
        "check": (540, 122, 206), "backup": (880, 80, 184),
        "manual": (1200, 68, 204), "upload": (868, 410, 208),
        "launch": (1200, 274, 204), "run": (1532, 274, 170)
    }, {
        "reset-primary": (-14, 0, 226), "reset-upload": (14, 0, 226),
        "check-backup": (-14, 0, 775), "check-launch": (14, 0, 775),
        "backup-manual": (-12, 0), "backup-launch": (12, -19, 1168),
        "upload-launch": (0, 19, 1168),
    }),
    "bridge": ("Serial bridge", {
        "serial": (26, 262, 164), "a": (246, 262, 152), "b": (550, 262, 142),
        "target": (752, 92, 196), "c": (1088, 262, 144),
        "tx": (1374, 126, 174), "d": (1374, 390, 174), "bus": (1612, 390, 198),
    }, {
        "b-target": (-14, 0), "target-c": (0, -14, 1054), "b-c": (14, 14),
        "c-tx": (-14, 0, 1264), "c-d": (14, 0, 1264)
    }),
    "checks": ("Build #23 · 65 MHz", {
        "rtl": (26, 181, 176), "config": (26, 415, 176),
        "sim": (286, 60, 198), "proof": (286, 181, 198), "flow": (286, 400, 198),
        "cases": (580, 60, 204), "net": (580, 218, 204),
        "route": (580, 490, 204), "sta": (580, 710, 204),
        **{k: (890, y, 222) for k, y in (
            ("gates", 125), ("delay", 218), ("buffers", 308),
            ("precheck", 396), ("layout", 490), ("geometry", 584),
            ("timing", 674), ("limits", 780))}
    }, {
        "rtl-sim": (-12, 0), "rtl-flow": (12, -15, 236),
        "config-flow": (0, 15), "flow-net": (-18, 0, 520),
        "flow-route": (0, 0, 550), "flow-sta": (18, 0, 520),
        "net-gates": (-14, 0), "net-buffers": (14, 0),
        "route-precheck": (-18, 0), "route-geometry": (18, 0),
        "sta-timing": (-14, 0), "sta-limits": (14, 0),
    }),
}

NODE = r'([a-z]+)(?:\["([^"]+)"\])?'
EDGE = re.compile(NODE + r' (<?-{2,3}>)(?:\|([^|]+)\|)? ' + NODE)


def read_graph(src):
    labels, edges = {}, []
    for line in src.strip().splitlines():
        match = EDGE.fullmatch(line.strip())
        if not match:
            raise ValueError(f"Expected one left-to-right connection on this line: {line}")
        start, left, arrow, label, end, right = match.groups()
        for key, text in ((start, left), (end, right)):
            if text:
                labels[key] = text.split("<br/>")
        edges.append((start, end, arrow.startswith("<"), label))
    return labels, edges


def render(name, graph):
    title, boxes, ports = SHEETS[name]
    labels, edges = read_graph(graph)
    if labels.keys() != boxes.keys():
        raise ValueError(f"Review {name} positions for {labels.keys() ^ boxes.keys()}")
    width = max(x+w for x,y,w in boxes.values()) + 30
    height = max(y+11*len(labels[key])+16 for key, (x,y,w) in boxes.items()) + 32
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" data-sheet="{name}" '
           f'viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
           'font-family="Arial, Liberation Sans, sans-serif" font-size="17" '
           'text-anchor="middle" fill="#dedede">',
           f'<title>Signum · {title}</title>', '<defs>',
           f'<marker id="{name}-arrow" markerWidth="10" markerHeight="10" refX="9" refY="5" '
           'orient="auto-start-reverse" markerUnits="userSpaceOnUse">'
           '<path d="M0 0L9 5L0 10Z" fill="#c6c9cd"/></marker>', '</defs>',
           '<rect width="100%" height="100%" fill="#0d1117"/>']
    for start, end, both, label in edges:
        x, a, w = boxes[start]
        z, b, _ = boxes[end]
        offset_a, offset_b, *bend = ports.get(start+"-"+end, (0,0))
        x += w + 2
        z -= 2
        a += offset_a
        b += offset_b
        mid = bend[0] if bend else (x+z)//2
        path = f"M{x} {a}"
        if a != b:
            dy = 1 if b > a else -1
            r = min(8, abs(a-b)//2)
            path += (f"H{mid-r}Q{mid} {a} {mid} {a+dy*r}"
                     f"V{b-dy*r}Q{mid} {b} {mid+r} {b}")
        path += f"H{z}"
        arrow = f'url(#{name}-arrow)'
        back = f' marker-start="{arrow}"' if both else ''
        svg.append(f'<path data-from="{start}" data-to="{end}" fill="none" stroke="#c6c9cd" '
                   f'stroke-width="1.25" d="{path}" marker-end="{arrow}"{back}/>')
        if label:
            if a == b:
                cx, cy = (x+z)//2, a
            elif mid-x > z-mid:
                cx, cy = (x+mid)//2, a
            else:
                cx, cy = (mid+z)//2, b
            svg.append(f'<text x="{cx}" y="{cy+5}" font-size="16" stroke="#0d1117" '
                       f'stroke-width="8" paint-order="stroke" stroke-linejoin="round">{escape(label)}</text>')
    for key, (x,y,w) in boxes.items():
        lines = labels[key]
        half = 16 + len(lines)*11
        svg.append(f'<g data-node="{key}"><rect x="{x}" y="{y-half}" width="{w}" height="{2*half}" '
                   'fill="#212121" stroke="#9c9c9c" stroke-width="1.25"/>')
        for i, line in enumerate(lines):
            baseline = y+6+22*i-11*(len(lines)-1)
            svg.append(f'<text x="{x+w//2}" y="{baseline}">{escape(line)}</text>')
        svg.append('</g>')
    return "\n".join([*svg, '</svg>']) + "\n"


def diagrams(readme):
    graphs = re.findall(r"^```mermaid\nflowchart LR\n(.*?)^```", readme, re.S | re.M)
    return {name: render(name, graph) for name, graph in zip(SHEETS, graphs, strict=True)}

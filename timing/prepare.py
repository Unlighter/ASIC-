"""Convert OpenSTA SDF into per-sink wires and an Icarus path-delay SDF.

Use the supplied functional UDPs. Icarus does not implement full timing
checks, conditional annotation or SDF interconnect. Preserve separate
rise and fall times, taking the longest arc over the input conditions.
"""
from collections import defaultdict
import re
from pathlib import Path
import sys

top = "tt_um_unlighter_rivet"
cell_dir = Path(sys.argv[1])
raw = Path("delays.sdf").read_text()
if "(TIMESCALE 1ns)" not in raw or f'(DESIGN "{top}")' not in raw:
    raise ValueError("unexpected design or units")


def pair(values):
    numbers = [float(max(field.split(":"), key=lambda s: float(s or 0)) or 0)
               for field in re.findall(r"\(([-.0-9:]*)\)", values)]
    if len(numbers) not in (1, 2):
        raise ValueError(values)
    return numbers[0], numbers[-1]


wires, pads = {}, {}
for line in raw.splitlines():
    if "(INTERCONNECT " in line:
        _, _, destination, values = line.split(maxsplit=3)
        target = wires if "/" in destination else pads
        assert destination not in target
        target[destination] = pair(values)

declarations = []
pin_count = len(wires)


def insert_wires(match):
    instance, pins = match.groups()

    def connect(term):
        pin, net = term.groups()
        name = instance + "/" + pin
        if name not in wires:
            return term[0]
        rise, fall = wires.pop(name)
        new = f"to_sink_{len(declarations)}"
        declarations.append(f"wire #({rise},{fall}) {new} = {net};")
        return f".{pin}({new})"

    return instance + " (" + re.sub(r"\.(\w+)\(([^)]*)\)", connect, pins) + ");"


netlist = Path("asic.v").read_text()
# Keep the declarations after the original net list and before instances.
start = netlist.index(" sg13cmos5l_")
body = re.sub(r"(\w+) \(([^;]*)\);", insert_wires, netlist[start:])
if wires:
    raise ValueError(f"unused interconnect, e.g. {next(iter(wires))}")
if len(pads) != 24:
    raise ValueError("expected 24 output sinks")
for i, (pad, (rise, fall)) in enumerate(pads.items()):
    local = f"from_cell_{i}"
    assert body.count("("+pad+")") == 1, pad
    body = body.replace("("+pad+")", "("+local+")")
    declarations.extend([f"wire {local};", f"assign #({rise},{fall}) {pad} = {local};"])
Path("timed.v").write_text("`timescale 1ns/1ps\n" + netlist[:start] +
                           "\n".join(declarations) + "\n" + body)

paths = defaultdict(set)
out = ['(DELAYFILE (SDFVERSION "3.0")', f'(DESIGN "{top}") (DIVIDER /) (TIMESCALE 1ns)']
total = 0
for block in raw.split("\n (CELL\n")[1:]:
    cell = re.search(r'CELLTYPE "(\w+)"', block)[1]
    if cell == top:
        continue
    inst = re.search(r'INSTANCE (\w+)\)', block)[1]
    arcs = {}
    for line in block.splitlines():
        if "(IOPATH " in line:
            _, src, dst, values = line.split(maxsplit=3)
            previous = arcs.get((src, dst), (0, 0))
            arcs[src, dst] = tuple(map(max, previous, pair(values)))
    if arcs:
        out.append(f'(CELL (CELLTYPE "{cell}") (INSTANCE {inst}) (DELAY (ABSOLUTE')
        for (src, dst), (rise, fall) in arcs.items():
            paths[cell].add((src, dst))
            out.append(f"(IOPATH {src} {dst} ({rise:.5f}) ({fall:.5f}))")
            total += 1
        out.append(")))")
assert total > 10000 and pin_count > 10000
Path("paths.sdf").write_text("\n".join(out) + ")\n")


def model(match):
    name, body = match.groups()
    # The delayed_* pins normally come from setuphold/recrem checks.
    body = re.sub(r"\bspecify\b.*?\bendspecify\b", "", body, flags=re.S)
    body = re.sub(r"wire delayed_[^;]+;", "", body).replace("delayed_", "")
    if name in paths:
        specs = [f"({a} => {b}) = (0,0);" for a,b in sorted(paths.pop(name))]
        body += "\nspecify\n" + "\n".join(specs) + "\nendspecify\n"
    return f"module {name} {body}\nendmodule"


cells = (cell_dir / "sg13cmos5l_stdcell.v").read_text().replace("1ns/10ps","1ns/1ps")
Path("models.v").write_text(re.sub(r"module (sg13cmos5l_\w+)\s+(.*?)endmodule", model, cells, flags=re.S))
if paths:
    raise ValueError(list(paths))
print(f"{pin_count} delayed input pins, {len(pads)} output nets, {total} annotated cell arcs")

"""Emit a CMOS5L power grid aligned with the individual SRAM columns.

pdngen stops a standard-cell stripe at a macro halo. Connect from both
sides so each supply port is contacted without crossing the LEF obstruction.
Coordinates below are integer nm. Each SRAM can be reflected about X.
"""
from pathlib import Path
import re


def generate(lef, instances):
    def centers(pin):
        section = lef.split("PIN "+pin+"\n")[1].split("END "+pin)[0]
        assert set(re.findall(r"LAYER (\w+)",section)) == {"Metal4"}
        cols = set()
        for rect in re.findall(r"RECT ([0-9. ]+);",section):
            a, _, b, _ = [round(float(v)*1000) for v in rect.split()]
            assert b-a == 2810
            cols.add((a+b)//2)
        return cols

    assert "SIZE 416.64 BY 118.78" in lef
    power = centers("VDD!")
    ground = centers("VSS!")
    array = centers("VDDARRAY!")
    assert len(power)==len(ground)==36 and len(array)==32 and array <= power
    grid, spans = {}, []
    for instance in instances.values():
        assert instance["orientation"] in ("N","FS")
        x,y = (round(c*1000) for c in instance["location"])
        for net,columns in [("VPWR",power),("VGND",ground)]:
            for c in columns:
                assert grid.setdefault(x+c,net) == net
                # VDD and VDDARRAY are separate ports. They share the board
                # rail, but Metal4 is obstructed in the band between them.
                # Touch each port 4 um from its nearest outer edge.
                if net=="VPWR" and c in array:
                    spans.extend([(net,x+c,y-1500,y+4000),
                                  (net,x+c,y+118780-4000,y+118780+1500)])
                else:
                    spans.append((net,x+c,y-1500,y+118780+1500))
    # Fill open regions, leaving all SRAM columns at their exact centers.
    for x in range(9030,1710000,44960):
        if all(abs(col-x)>12000 for col in grid):
            grid[x],grid[x+5620] = "VPWR","VGND"
    xs = sorted(grid)
    assert 2880+1050 <= min(xs) and max(xs)+1050 <= 1721280
    assert min(b-a for a,b in zip(xs,xs[1:])) >= 5000
    lines = Path("weave/grid.tcl").read_text()
    definitions = "\n".join(f"    {net} {x}" for x,net in sorted(grid.items()))
    bridges = "\n".join("    "+" ".join(map(str,s)) for s in sorted(spans))
    return lines.replace("# COLUMNS",definitions).replace("# BRIDGES",bridges)

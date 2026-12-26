"""Reissue each saved input without randomized stalls for the browser."""
from pathlib import Path
import json
from router_vectors import Fixture
from record import records
from structured import programs as structured_programs
from wavecode import library

programs = {p.stem:p.read_text() for p in Path("relay").glob("*.rr")}
programs.update(records())
programs.update(structured_programs())
programs.update(library())
examples = {}
for group in ("receivers","packets","lines","records","structured","writers"):
    part = json.loads(Path(f"build/{group}.json").read_text())
    assert part.keys().isdisjoint(examples)
    examples.update(part)
assert set(examples)==set(programs),set(programs)^set(examples)
with open("build/demos.txt","w") as vectors:
    for key, eg in sorted(examples.items()):
        peer = Fixture(vectors,programs[key],*eg["input"])
        changes = dict(eg["probe"])
        level = 0
        edges = []
        last = -1
        for t in range(eg["ticks"]):
            level = changes.get(t,level)
            flags = 3 + sum(bool(q)<<(2+i) for i,q in enumerate(peer.queues))
            val = peer.tick(probe=level,pins=255,flags=flags)
            if val!=last:
                edges.append([t,val])
                last = val
        assert peer.tx==eg["output"],key
        eg["pads"] = edges
        eg["registers"] = peer.cpu.regs
Path("build/cases.js").write_text("const routeCases = "+json.dumps(examples,sort_keys=True,separators=(",",":"))+";\n")
print(len(examples),"browser fixtures reissued")

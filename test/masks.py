"""Enumerate all 15 choices independently to check the maximal-mask rule."""
from itertools import product
import json
from pathlib import Path
from learn import learn, read
from witness import encode

config = json.loads(Path("examples/fixture.json").read_text())
result = learn([read(t) for t in config["accept"]], [read(t) for t in config["reject"]],
               read(config["reply"]))
assert (result["mask"], result["split"]) == (7, 4)
assert [r["fault"] for r in result["rejections"]] == [2, 3, 4]
assert [r["clock"] for r in result["rejections"]] == [5, 7, 8]

for a, b, c in product(range(16), repeat=3):
    # Each trace begins with the same preamble and ends in a variable nibble.
    possible = {m for m in range(1, 16) if a & m == b & m and c & m != a & m}
    try:
        r = learn([encode([3, a]), encode([3, b])], [encode([3, c])], [0xf000])
    except ValueError:
        assert not possible, (a, b, c)
    else:
        assert r["mask"] in possible and all(m & r["mask"] == m for m in possible)

# Projection makes room for a response even though the original store was full.
r = learn([encode([0, 8]*32), [63]], [], [0xf000])
assert r["words"] == [63, 0xf000] and r["mask"] == 7
for good, reply in [([[0], [1]], []), ([encode([0, 1]*32)], [0xf000])]:
    try:
        learn(good, [], reply)
    except ValueError:
        continue
    raise AssertionError("expected refusal")
print("All 4096 one-symbol training triples agree with brute-force mask selection")

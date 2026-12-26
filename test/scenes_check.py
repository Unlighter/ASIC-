"""The exported host transcript must be loadable with the Python API."""
from pathlib import Path
import json
from host import packet
from scenes import scenes
from witness import encode

frames = json.loads(Path("build/frames.json").read_text())
for (name, _, mask, request, reply, _), trace in zip(scenes(), frames, strict=True):
    prefix = encode(request)
    expected = [packet(32, 0)]
    expected.extend(packet(33, w) for w in prefix + encode(reply))
    expected.extend([packet(36, mask << 12 | len(prefix)), packet(0, 0)])
    assert [line.hex() for line in expected] == trace, name

import burst
pairs = json.loads(Path("build/bursts.json").read_text())
assert len(pairs)==256
for value,(fs, rmii) in enumerate(pairs):
    assert fs == encode(burst.usb(report=value)[1])
    assert rmii == encode(burst.rmii(reply=bytes([value]))[1])
print("512 packet recompilations agree")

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

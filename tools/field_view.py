"""Pack the verified 40 MHz field windows and shortest decoder witnesses."""
import csv
import hashlib
import json
from itertools import groupby
from pathlib import Path

from symbols import NAMES, pair

folder = Path("build/field")
pins = (folder/"pins.raw").read_bytes()
inputs = (folder/"stimulus.raw").read_bytes()
assert len(inputs)==len(pins)
captures = []
for label,a,b,want in json.loads((folder/"windows.json").read_text()):
    samples = ((inputs[i]>>3 & 7) | (pins[i]<<3) for i in range(a,b))
    runs = [[len(list(items)),value] for value,items in groupby(samples)]
    captures.append([label,a,b-a,runs])
with Path("evidence/decoder-edits.csv").open() as f:
    rows = list(csv.reader(f))[1:]
data = dict(captures=captures,rows=rows,rx={k:pair(k)[1] for k in NAMES},
            digest=hashlib.sha256(pins).hexdigest(),clocks=len(pins))
template = Path("lab/field-view.html").read_text()
assert template.count("/*REPLAY*/null")==1
(folder/"Field.html").write_text(template.replace("/*REPLAY*/null",json.dumps(data,separators=(",",":"))))

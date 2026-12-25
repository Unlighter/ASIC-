"""Offline release check. Use an independently trusted Git revision."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import json


def verify(data, digest, name):
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"hash mismatch for {name}")


expected, filename = Path("evidence/SHA256SUMS").read_text().split()
verify(Path(filename).read_bytes(), expected, filename)
selected = json.loads(Path("evidence/selected.json").read_text())
record = json.loads(Path("evidence/receipt.json").read_text())
for path, digest in record["source"].items():
    verify(Path(path).read_bytes(), digest, path)

with ZipFile(filename) as archive:
    if archive.testzip() is not None:
        raise ValueError("damaged archive")

    def read_one(name):
        paths = [p for p in archive.namelist() if p.split("/")[-1] == name]
        if len(paths) != 1:
            raise ValueError(f"expected a single {name}")
        return archive.read(paths[0])

    if json.loads(read_one("receipt.json")) != record:
        raise ValueError("release and archive receipts differ")
    upstream = json.loads(read_one("upstream.json"))
    if (upstream["headSha"] != selected["revision"] or
            upstream["url"] != record["upstream"] or
            upstream["conclusion"] != "success" or
            not upstream["url"].endswith("/" + str(selected["run"]))):
        raise ValueError("inconsistent run identity")
    for name, digest in record["deliverables"].items():
        verify(read_one(name), digest, name)
    verify(read_one("tt_um_unlighter_rivet.gds"), selected["gds_sha256"], "layout")
    stats = json.loads(read_one("metrics.json"))
    for name, value in record["physical"].items():
        if stats[name] != value:
            raise ValueError(f"metric mismatch for {name}")
    for name in ["design__max_slew_violation__count", "design__max_fanout_violation__count",
                 "design__max_cap_violation__count", "magic__drc_error__count",
                 "design__lvs_error__count", "route__antenna_violation__count"]:
        if stats[name] != 0:
            raise ValueError(name)
    for mode in ("setup", "hold"):
        if stats[f"timing__{mode}__ws"] < 0:
            raise ValueError(f"negative {mode} slack")
    print(f"Verified {len(record['precheck'])} precheck and {len(record['gate'])} gate records")
    print(f"Layout SHA-256 {selected['gds_sha256']}")

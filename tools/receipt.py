"""Bind a successful Tiny Tapeout run to the checked out design inputs."""
import hashlib
import json
from pathlib import Path
import shutil
from xml.etree import ElementTree

build = Path("build")
out = build / "evidence"
artifact = build / "tt_submission"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def results(directory):
    paths = list((build / directory).rglob("results.xml"))
    if len(paths) != 1:
        raise ValueError(f"ambiguous report in {directory}")
    root = ElementTree.parse(paths[0])
    cases = list(root.iter("testcase"))
    if not cases or any(list(root.iter(tag)) for tag in ("error", "failure", "skipped")):
        raise ValueError(f"missing or unsuccessful tests in {directory}")
    return [item.attrib["name"] for item in cases]


sources = [Path("info.yaml"), *sorted(Path("src").glob("*"))]
for src in sources:
    if digest(src) != digest(artifact / src):
        raise ValueError(f"upstream artifact does not match {src}")
metrics = sorted((build / "GDS_logs").rglob("final/metrics.json"))
if len(metrics) != 1:
    raise ValueError(f"expected one final metrics file, found {metrics}")
shutil.copyfile(metrics[0], out / "metrics.json")
for path in (build / "GDS_logs").glob("**/*-openroad-stapostpnr/*/violator_list.rpt"):
    print(path.parent.name, path.read_text()[:1200])
    shutil.copyfile(path, out / (path.parent.name + ".violations.rpt"))
stats = json.loads(metrics[0].read_text())
physical = {}
for key, value in sorted(stats.items()):
    if any(s in key for s in ("__ws", "__wns", "__tns", "__violations", "violation__count", "error__count", "instance__area",
                              "instance__count", "design__die__area", "__utilization")):
        if "__corner" not in key or "__ws" in key or "__violations" in key or "violation__count" in key:
            physical[key] = value
files = sorted((artifact / "tt_submission").glob("*"))
if not any(".gds" in p.name for p in files):
    raise ValueError("missing layout")
record = {
    "upstream": json.loads((out / "upstream.json").read_text())["url"],
    "precheck": results("precheck_reports"),
    "gate": results("gatelevel_test_results"),
    "source": {str(p): digest(p) for p in sources},
    "deliverables": {p.name: digest(p) for p in files if p.is_file()},
    "physical": physical,
}
selected = Path("evidence/selected.json")
if selected.exists():
    manifest = json.loads(selected.read_text())
    if record["upstream"].endswith("/" + str(manifest["run"])):
        if record["deliverables"]["tt_um_unlighter_rivet.gds"] != manifest["gds_sha256"]:
            raise ValueError("selected GDS differs from the manifest")
        if json.loads((out / "upstream.json").read_text())["headSha"] != manifest["revision"]:
            raise ValueError("selected revision differs from the manifest")
report = json.dumps(record, indent=2)
print(report)
(out / "receipt.json").write_text(report + "\n")

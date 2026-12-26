"""Replay a downloaded Tiny Tapeout netlist with OpenSTA-derived pin delays."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from xml.etree.ElementTree import parse
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
corner = sys.argv[1]
bursts = os.environ.get("BURSTS") == "1"
library = {"fast": "fast_1p32V_m40C", "typ": "typ_1p20V_25C",
           "slow": "slow_1p08V_125C"}[corner]
folder = ROOT / "build" / "delay" / corner
folder.mkdir(exist_ok=True, parents=True)
os.chdir(folder)
os.environ["PERIOD"] = "20" if bursts else "25"
os.environ["SAMPLES"] = str(folder)
if len(sys.argv) == 3:
    # The same extraction can run before the archive has been packaged.
    submission = ROOT / sys.argv[2]
    for p in [ROOT / "info.yaml", *(ROOT / "src").glob("*")]:
        if p.read_bytes() != (submission / p.relative_to(ROOT)).read_bytes():
            raise ValueError(p)

    def member(name):
        return (submission / "tt_submission" / name).read_bytes()
else:
    subprocess.run([sys.executable, "tools/verify_archive.py"], cwd=ROOT, check=True)
    archive = ZipFile(ROOT / "evidence/Rivet-CMOS5L.zip")

    def member(name):
        return archive.read("tt_submission/tt_submission/" + name)


def save(name, content):
    print(hashlib.sha256(content).hexdigest(), name, flush=True)
    Path(name).write_bytes(content)


for suffix in (".v", ".nom.spef"):
    save("asic" + suffix.replace(".nom", ""), member("tt_um_unlighter_rivet" + suffix))
version = json.loads(member("pdk.json"))["PDK_VERSION"]
if not re.fullmatch("[a-f0-9]{40}", version):
    raise ValueError("unrecognized PDK version")
base = f"https://raw.githubusercontent.com/IHP-GmbH/IHP-Open-PDK/{version}/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell"
print("PDK", version, flush=True)
for name in ("verilog/sg13cmos5l_udp.v", "verilog/sg13cmos5l_stdcell.v",
             f"lib/sg13cmos5l_stdcell_{library}.lib"):
    data = subprocess.check_output(["curl", "-fsSL", "--retry", "4", base + "/" + name])
    save(Path(name).name, data)
os.environ["LIBERTY"] = f"sg13cmos5l_stdcell_{library}.lib"
Path("delays.sdf").unlink(missing_ok=True)
with open("sta.log", "w") as log:
    subprocess.run(["sta", "-no_init", "-exit", ROOT / "timing/extract.tcl"],
                   stdout=log, stderr=subprocess.STDOUT, check=True)
if "Error:" in Path("sta.log").read_text():
    raise ValueError("extraction error, see sta.log")
if bursts:
    paths = re.findall(r"(-?[0-9]+[.][0-9]+)\s+slack \(MET\)",Path("sta.log").read_text())
    if len(paths)<2 or "VIOLATED" in Path("sta.log").read_text():
        raise ValueError("20 ns internal timing check failed")
    print("Internal max/min slacks at 20 ns", *paths)
subprocess.run([sys.executable, ROOT / "timing/prepare.py", folder], check=True)
tb = (ROOT / "test/tb.v").read_text()
monitor = (ROOT / "timing/monitor.vh").read_text()
Path("bench.v").write_text(tb[:tb.index("  // Dump")] + monitor + tb[tb.index("  // Wire up"):])
with open("replay.log", "w") as log:
    run = subprocess.run(["make", "-B", "-f", ROOT / "timing/makefile", f"CELL_DIR={folder}",
                          f"ROOT={ROOT}", "COCOTB_TEST_MODULES="+("bursts" if bursts else "test")], stdout=log, stderr=subprocess.STDOUT)
log = Path("replay.log").read_text()
print(log[-5000:])
run.check_returncode()
if re.search(r"SDF (ERROR|WARNING)|Unable to match|Unable to find|syntax error", log, re.I):
    raise ValueError("incomplete delay annotation")
cases = list(parse("results.xml").iter("testcase"))
if len(cases) != (2 if bursts else 9) or any(c.find(tag) is not None for c in cases for tag in ("failure","skipped","error")):
    raise ValueError("unexpected delay test results")
if "Measured MISO" not in log:
    raise ValueError("no output timing measurement")

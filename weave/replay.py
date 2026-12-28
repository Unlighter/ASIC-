"""Run the I²C recovery test on the routed Weave netlist in Icarus."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from xml.etree import ElementTree
from zipfile import ZipFile

from archive import bundle, digest, project, require, verify


def replay(path):
    work = Path("build/weave-replay").resolve()
    work.mkdir(exist_ok=True, parents=True)
    with ZipFile(path) as archive:
        pdk = json.loads(archive.read("tt_submission/pdk.json"))["PDK_VERSION"]
        period = int(json.loads(archive.read("tt_submission/resolved.json"))["CLOCK_PERIOD"] * 1000)
        (work/"chip.v").write_bytes(archive.read(f"tt_submission/{project}.v"))
    models = []
    for part, sha in [
        ("udp", "5491a3edf7468792b5222e7abe057e0583a407c01b2086d4fd44a55b6cf88055"),
        ("stdcell", "485945f1b167daa68354548f46c95bdbff7d931516fc5b4edd47f2e2cd555735"),
    ]:
        name = f"sg13cmos5l_{part}.v"
        url = (f"https://raw.githubusercontent.com/IHP-GmbH/IHP-Open-PDK/{pdk}/"
               f"ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog/{name}")
        model = work/name
        if not model.exists():
            subprocess.run(["curl","-fsSL","--retry","4",url,"-o",model],check=True)
        require(digest(model.read_bytes()) == sha, "changed cell library")
        if part == "stdcell":
            # Icarus leaves specify timing-check arguments undriven.
            # Follow the functional Relay replay in test/field.py.
            cells = re.sub(r"\bspecify\b.*?\bendspecify\b", "", model.read_text(), flags=re.S)
            model = work/"functional.v"
            model.write_text(re.sub(r"wire delayed_[^;]+;", "", cells).replace("delayed_", ""))
        models.append(model)
    Path("build/reach").mkdir(exist_ok=True)
    subprocess.run([sys.executable,"reach/pdk.py"],check=True)
    models.extend(sorted(Path("build/reach").resolve().glob("RM_*.v")))
    models.append(work/"chip.v")
    tb = Path("test/tb.v").read_text().replace("tt_um_unlighter_rivet",project)
    (work/"tb.v").write_text(tb)
    models.append(work/"tb.v")
    result = work/"results.xml"
    result.unlink(missing_ok=True)
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join([str(Path(p).resolve()) for p in ("weave","tools","test")]
                                       + [env.get("PYTHONPATH","")])
    env["WEAVE_PERIOD_PS"] = str(period)
    subprocess.run(["make","-C",work,"-f",Path("test/Makefile").resolve(),
                    "VERILOG_SOURCES="+" ".join(map(str,models)),
                    "COMPILE_ARGS=-DFUNCTIONAL -DSIM -DGL_TEST -f sim_build/rtl/cmds.f",
                    "COCOTB_TEST_MODULES=bus"],env=env,check=True)
    case, = ElementTree.parse(result).iter("testcase")
    require(case.get("name") == "register_read" and len(case) == 0
            and float(case.get("sim_time_ns")) > 0, "missing I²C replay")


if __name__ == "__main__":
    verify()
    replay(bundle)

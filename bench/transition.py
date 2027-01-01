# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Transition comparisons under a common load constraint.

"""Compare routed portraits with the same OpenSTA version and 750 ps constraint."""
import argparse
from hashlib import sha256
from pathlib import Path
import json
import re
import subprocess
from zipfile import ZipFile

from rig import check
from portrait import ARCHIVE, SUBMISSION
from frozen import RELEASE_ART
from release import corners, project

WORK = Path("build/transition")
SDC = Path("evidence/qualification/portrait.sdc")
STD = "sg13cmos5l_stdcell_"
RAM = "RM_IHPSG13_1P_256x32_c2_bm_bist_"
LIBRARIES = {
    STD+"fast_1p32V_m40C": "af12d75a72d19648fa690027d29843fbae550aa91f4e40dd3339c7116d6e425d",
    STD+"typ_1p20V_25C": "34163f3e7de9f854afac57332ba06f1739b78e7ac35660a8a5ddd39c570124ad",
    STD+"slow_1p08V_125C": "3ee222c580ba33acb2131ac2bf224ff8ee9700751835b73aaec72b670bb31d3c",
    RAM+"fast_1p32V_m55C": "c46525af05ae9c0b99ee9dda0c43a9dffb17b90762e654d635c432d1ad89bb27",
    RAM+"typ_1p20V_25C": "5592828b5fbce6d368f870ce725ebe9e14d980061a535604e8ad9ada68b219c6",
    RAM+"slow_1p08V_125C": "8ab1090ecf527bc71f0c4dc8db05b833e0f9960b4bdb94f3b0351533463b79a2",
}


def library(revision, model, work):
    dst = work / (model + ".lib")
    if not dst.is_file():
        folder = ("ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell" if model.startswith(STD)
                  else "ihp-sg13g2/libs.ref/sg13g2_sram")
        url = f"https://raw.githubusercontent.com/IHP-GmbH/IHP-Open-PDK/{revision}/{folder}/lib/{dst.name}"
        subprocess.run(["curl", "--retry", "3", "-fsSL", url, "-o", dst], check=True)
    check(sha256(dst.read_bytes()).hexdigest() == LIBRARIES[model], dst.name)
    return dst.name


def analyze(corner, revision, already_strict):
    std = library(revision, STD+corner, WORK)
    ram = library(revision, RAM+corner.replace("m40C", "m55C"), WORK)
    script = WORK / (corner+".tcl")
    script.write_text(f"""read_liberty {std}
read_liberty {ram}
read_verilog chip.v
link_design {project}
read_spef chip.nom.spef
read_sdc portrait.sdc
puts {{-- as supplied --}}
report_check_types -max_transition -all_violators -no_line_splits -digits 5
report_worst_slack -digits 6
set_max_transition 0.75 [current_design]
puts {{-- transition 750 ps --}}
report_check_types -max_transition -all_violators -no_line_splits -digits 5
exit
""")
    run = subprocess.run(["sta", "-no_init", "-exit", script.name], cwd=WORK,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=True)
    (WORK/(corner+".log")).write_text(run.stdout)
    check("Error:" not in run.stdout, "STA rejected a command")
    for warning in re.findall(r"^Warning:.*", run.stdout, re.M):
        check(f"{RELEASE_ART} not found" in warning, warning)
    original, strict = run.stdout.split("-- transition 750 ps --")
    check("-- as supplied --" in original, corner)
    before = [s.split() for s in original.splitlines() if s.endswith("(VIOLATED)")]
    violations = [s.split() for s in strict.splitlines() if s.endswith("(VIOLATED)")]
    check(all(row[-4] == "0.75000" for row in violations), corner)
    check(before == (violations if already_strict else []), corner+" starting constraint")
    if not violations:
        check("worst slack" in original, "incomplete timing report")
        print(corner, "as supplied", len(before), "750 ps", 0)
        return 0
    worst = max(violations, key=lambda row: float(row[-3]))
    print(corner, "as supplied", len(before), "750 ps", len(violations), "worst", worst[0], worst[-3], "ns")
    return len(violations)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    build = cli.add_mutually_exclusive_group()
    build.add_argument("--65mhz", dest="faster", action="store_true", help="use 65 MHz layout A")
    build.add_argument("--clean65", action="store_true", help="use 65 MHz build #23")
    args = cli.parse_args()
    if args.clean65:
        from clean65 import ARCHIVE, SUBMISSION
        WORK = Path("build/transition-clean65")
        SDC = ARCHIVE.with_name("resolved.sdc")
        digest = "b1d6c65e7aae5c8fc044e45cf8bb8798500dd294c7108ee2184fa5c24e7e6322"
        expected = {"fast": 0, "typ": 0, "slow": 19}
    elif args.faster:
        from clock65 import ARCHIVE, SUBMISSION
        WORK = Path("build/transition65")
        SDC = ARCHIVE.with_name("resolved.sdc")
        digest = "3c3363751c071b03b5e384a6fdb9b505ab6c38655de26eab3ac17c969dd82621"
        expected = {"fast": 1, "typ": 10, "slow": 55}
    else:
        digest = "f1f99d4251d91594ff1567ea4e9eea7b896fcc6ae583bddb663c13d8a86d38b8"
        expected = {"fast": 3, "typ": 19, "slow": 433}
    check(subprocess.check_output(["sta", "-version"], text=True).strip() == "2.0.17",
          "This comparative experiment uses OpenSTA 2.0.17")
    WORK.mkdir(exist_ok=True, parents=True)
    check(sha256(ARCHIVE.read_bytes()).hexdigest() == SUBMISSION, "wrong archive")
    with ZipFile(ARCHIVE) as z:
        rev = json.loads(z.read("tt_submission/pdk.json"))["PDK_VERSION"]
        for ext in (".v", ".nom.spef"):
            (WORK/("chip"+ext)).write_bytes(z.read("tt_submission/"+project+ext))
    check(sha256(SDC.read_bytes()).hexdigest() == digest, "changed SDC")
    (WORK/"portrait.sdc").write_bytes(SDC.read_bytes())
    for c in corners:
        count = analyze(c, rev, args.faster or args.clean65)
        check(count == expected[c.split("_")[0]], c)

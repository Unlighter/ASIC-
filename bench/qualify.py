# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Pin regression for archived gates.

"""Replay the expanded pin suite on an archived, unmodified gate netlist."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from xml.etree import ElementTree

sys.path[:0] = ["tools", "signum", "signum/v2"]
from formats import FORMATS
from gates import models_for
from portrait import ARCHIVE, SUBMISSION
from frozen import RELEASE_ART
from release import bundle, receipt, require, tests


def expected_cases():
    formats = {"transmitter/encoder=" + name for name in FORMATS}
    extra = {"modbus_register", "modbus_bad_crc_then_retry", "reset_while_driving",
             "interrupted_flash", "retry_after_backpressure", "four_uart_channels",
             "half_word_blocks_group", "receiver_pin_ownership", "grant_revocation",
             "flush_stale_mail"}
    return tests | formats | extra


def verify_tests(path):
    root = ElementTree.parse(path)
    cases = list(root.iter("testcase"))
    expected = expected_cases()
    require(len(cases) == len(expected) == 33, "expected 33 cases")
    names = {c.get("name") for c in cases}
    require(names == expected, f"changed cases {names ^ expected}")
    for tag in ("failure", "error", "skipped"):
        require(not list(root.iter(tag)), f"{tag} in {path}")
    require(all(float(c.get("sim_time_ns", "0")) > 0 for c in cases),
            "every case must advance simulation time")
    print(f"{path} • all {len(cases)} gate tests passed")


def replay(mhz, archive, digest):
    require(sha256(archive.read_bytes()).hexdigest() == digest, "wrong archive")
    work = Path(f"build/qualify/{mhz}").resolve()
    models = models_for(archive, work)
    if RELEASE_ART in (work/"chip.v").read_text():
        # It is intentionally pinless. It has no digital behavior to simulate.
        macro = work/"art.v"
        macro.write_text(f"module {RELEASE_ART}(); endmodule\n")
        models.append(macro)
    models.append(Path("test/tb.v").resolve())
    report = work/"results.xml"
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join([str(Path("bench").resolve()), env.get("PYTHONPATH","")])
    period = 2 * int(500_000 / mhz)
    subprocess.run(["make", "-C", "test", "GATES=yes", "WAVES=0",
                    "VERILOG_SOURCES=" + " ".join(map(str, models)),
                    f"SIM_BUILD={work}/sim", f"COCOTB_RESULTS_FILE={report}",
                    "COCOTB_TEST_MODULES=peers,bus,links,qualification",
                    f"SIGNUM_PERIOD_PS={period}"], env=env, check=True)
    verify_tests(report)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("mhz", type=int, choices=(50, 60), nargs="?")
    mode.add_argument("--reports", action="store_true", help="validate both archived XML reports")
    args = cli.parse_args()
    if args.reports:
        for mhz in (50, 60):
            verify_tests(Path(f"evidence/qualification/{mhz}.xml"))
    elif args.mhz == 50:
        replay(50, bundle, json.loads(receipt.read_text())["sha256"])
    else:
        replay(60, ARCHIVE, SUBMISSION)

# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - SPI stimulus and resolved pin capture.

"""Compile the same SPI replay fixture against the portable chip or the delivered gates."""
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

sys.path[:0] = ["tools", "signum", "signum/v2"]
from asm import assemble
from driver import load
from host import packet


OUT = Path("build/bench")
BASE = "evidence/Signum-CMOS5L.zip"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def compile_chip(gates=False, fixture="signum/v2/replay.v", top="replay"):
    work = OUT / (top + ("-gate" if gates else "-rtl"))
    work.mkdir(exist_ok=True, parents=True)
    if gates:
        from gates import models_for
        digest = json.loads(Path("evidence/receipt.json").read_text())["sha256"]
        check(sha256(Path(BASE).read_bytes()).hexdigest() == digest, "unexpected netlist archive")
        sources = models_for(BASE, work.resolve())
    else:
        subprocess.run([sys.executable, "signum/v2/build.py"], check=True)
        sources = [Path("build/signum") / (n + ".v") for n in
                   ("control", "engine", "station", "flash", "wire", "top", "primitives")]
    subprocess.run(["iverilog", "-g2012", "-DFUNCTIONAL", "-DSIM",
                    *(["-DGL_TEST"] if gates else []), "-s", top,
                    "-o", work / "run", *sources, fixture], check=True)
    return work


def upload(code):
    frames = (packet(*cmd) for i, text in enumerate(code)
              for cmd in load(i, assemble(text)))
    return b"".join(frames) + packet(0x40, (1 << len(code)) - 1)


def replay(work, image, hz, pins):
    (work / "image.txt").write_text(image.hex("\n", 4) + "\n")
    with (work / "stim.txt").open("w") as f:
        print(f"{pins[0]:02x}", file=f)
        for byte in pins:
            print(f"04{byte:02x}", file=f)
    proc = subprocess.run(["vvp", "run", f"+half={5e8 / hz:.6f}"], cwd=work,
                          capture_output=True, text=True, check=True)
    lines = proc.stdout.splitlines()
    out = [int(s, 16) for s in lines if re.fullmatch(r"[0-9a-f]{6}", s)]
    check(len(out) == len(pins) + 1, "short trace or X/Z in output")
    return out


def resolved(word):
    # Pull-ups apply only to released lines. Bits 23:16 are separate UO markers.
    return ((word >> 8) | ~word) & 255


def fingerprint(trace):
    return sha256(b"".join(x.to_bytes(3, "big") for x in trace)).hexdigest()

# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Portable SRAM substitution for the station array.

"""Prepare Signum for portable simulation, formal checks and FPGA synthesis.

Tiny Tapeout compiles src/ directly. Only the SRAM macro and its port buffers
need a substitute when building without the physical cell library.
"""
from pathlib import Path
import shutil

out = Path("build/signum")
out.mkdir(parents=True, exist_ok=True)
for name in ("control", "engine", "station", "flash", "wire", "top"):
    shutil.copyfile(Path("src") / (name + ".v"), out / (name + ".v"))

physical = Path("src/primitives.v").read_text()
alu = physical[physical.index("module signum_register_op"):]
(out / "primitives.v").write_text(Path("test/bank.v").read_text() + "\n" + alu)

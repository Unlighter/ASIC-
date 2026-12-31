# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Lean certificate generator for assembled instructions.

"""Bind the pin-safety theorem to one assembled Signum image."""
from pathlib import Path
import sys
from asm import assemble

rom = assemble(Path(sys.argv[1]).read_text()).words
print(Path("formal/Drain.lean").read_text())
print("namespace Processor\nnoncomputable section")
print("def firmware : List (BitVec 32) := [")
print(",\n".join("  "+", ".join(f"0x{w:08x}" for w in rom[i:i+8])
                  for i in range(0, len(rom), 8)))
print("""]
theorem checked : firmware.all safeWord = true := by native_decide

theorem firmwareSafe (s : State) (us : List Input) (hs : low s)
    (fetch : ∀ u ∈ us, u.truncate 32 ∈ firmware) :
    low (run actual outputs s us).2 ∧
    ∀ v ∈ (run actual outputs s us).1, passive v :=
  imageSafe firmware checked s us hs fetch

#print axioms firmwareSafe
end
end Processor""")

/-
Copyright (c) 2026 Aditya Bhoj
SPDX-License-Identifier: Apache-2.0

Signum - Timing bounds for the UART sample schedule.
-/

import Std

/- Integer sampling model for the 8N1 sweep. Time zero is the start edge.
   A positive skew stretches the start bit only. The ninth sample checks stop.
   This argument uses the observed 60/40 sample schedule as a hypothesis. -/
namespace Aperture

def inside (period skew k : Int) : Prop :=
  skew + (k + 1) * period ≤ 60 + 40*k ∧ 60 + 40*k < skew + (k + 2) * period

def frame (p s : Int) : Prop := ∀ k : Int, 0 ≤ k → k ≤ 8 → inside p s k

-- The opening and closing constraints each vary linearly. Checking the
-- two ends suffices, with equality allowed only at a leading edge.
theorem endpoints (p s : Int) :
    frame p s ↔ 60 - 2*p < s ∧ s ≤ 60 - p ∧ 380 - 10*p < s ∧ s ≤ 380 - 9*p := by
  constructor
  · intro h
    have a := h 0 (by decide) (by decide)
    have b := h 8 (by decide) (by decide)
    simp [inside] at a b
    omega
  · intro h k lo hi
    have cases : k = 0 ∨ k = 1 ∨ k = 2 ∨ k = 3 ∨ k = 4 ∨ k = 5 ∨ k = 6 ∨ k = 7 ∨ k = 8 := by omega
    rcases cases with h0|h1|h2|h3|h4|h5|h6|h7|h8 <;> subst k <;> simp [inside] <;> omega

theorem nominal (s : Int) : frame 40 s ↔ -19 ≤ s ∧ s ≤ 20 := by
  rw [endpoints]
  omega

theorem noSkew (p : Int) : frame p 0 ↔ 39 ≤ p ∧ p ≤ 42 := by
  rw [endpoints]
  omega

#print axioms endpoints
#print axioms nominal
#print axioms noSkew
end Aperture

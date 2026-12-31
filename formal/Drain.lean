/-
Copyright (c) 2026 Aditya Bhoj
SPDX-License-Identifier: Apache-2.0

Signum - Pin-safety certificate for a compiled program.
-/

import Signum

namespace Processor
noncomputable section
set_option maxRecDepth 16384
set_option maxHeartbeats 8000000

-- Stronger than checking OE AND data. Even a released pin must have zero
-- in its data latch. A register-form drive is rejected conservatively.
def safeWord (w : BitVec 32) : Bool :=
  let code := w.extractLsb' 27 5
  if code = 7 then !w.getLsbD 20 && w.truncate 2 == 0
  else if 20 ≤ code ∧ code ≤ 23 then
    w.extractLsb' 16 2 == 0 && w.extractLsb' 20 2 == 0
  else true

def low (s : State) := s.extractLsb' 160 2 = 0
def passive (v : BitVec 139) := v.extractLsb' 63 2 = 0
def actual (s : State) (u : Input) := control s u ++ registers s u

theorem lowOutput (s : State) (u : Input) (h : low s) : passive (outputs s u) := by
  rw [observation]
  unfold passive observe low at *
  bv_decide

theorem lowStep (s : State) (u : Input) (h : low s)
    (hw : safeWord (u.truncate 32)) : low (actual s u) := by
  unfold actual
  rw [controlEq]
  simp only [low, update, localState, safeWord, op, act] at *
  bv_decide

-- Ordering, waits, selected pins, stalls and faults are unrestricted.
-- The premise covers instruction fetch, not SRAM or the host loader.
theorem openDrain (s : State) (us : List Input) (hs : low s)
    (hw : ∀ u ∈ us, safeWord (u.truncate 32)) :
    low (run actual outputs s us).2 ∧
    ∀ v ∈ (run actual outputs s us).1, passive v := by
  induction us generalizing s with
  | nil => simp [run, hs]
  | cons u us ih =>
    have hx := lowStep s u hs (hw u (by simp))
    have tail := ih (actual s u) hx (fun x h => hw x (List.mem_cons_of_mem _ h))
    refine ⟨tail.1, ?_⟩
    intro v hv
    cases List.mem_cons.mp hv with
    | inl eq => exact eq.symm ▸ lowOutput s u hs
    | inr mem => exact tail.2 v mem

theorem imageSafe (rom : List (BitVec 32)) (ok : rom.all safeWord)
    (s : State) (us : List Input) (hs : low s)
    (fetch : ∀ u ∈ us, u.truncate 32 ∈ rom) :
    low (run actual outputs s us).2 ∧
    ∀ v ∈ (run actual outputs s us).1, passive v :=
  openDrain s us hs (fun u h => List.all_eq_true.mp ok _ (fetch u h))

end
end Processor

/-
Copyright (c) 2026 Aditya Bhoj
SPDX-License-Identifier: Apache-2.0

Signum - Serial reference for the two-bit receive CRC.
-/

-- One reflected Ethernet bit. Keep the two serial steps independent of
-- the parallel receive expression and lift their equality to all lists.
def bitStep (x : BitVec 32) (b : Bool) :=
  (x >>> 1) ^^^ (if x.getLsbD 0 == b then 0 else 0xedb88320)

def pairStep (x : BitVec 32) (p : BitVec 2) := parallel (p ++ x)

theorem crcPair (x : BitVec 32) (p : BitVec 2) :
    pairStep x p = bitStep (bitStep x (p.getLsbD 0)) (p.getLsbD 1) := by
  unfold pairStep parallel bitStep
  bv_decide

theorem crcStream (ps : List (BitVec 2)) (x : BitVec 32) :
    ps.foldl pairStep x =
    (ps.flatMap fun p => [p.getLsbD 0,p.getLsbD 1]).foldl bitStep x := by
  induction ps generalizing x with
  | nil => rfl
  | cons p ps ih => simp only [List.foldl_cons,List.flatMap_cons,List.cons_append,
                                List.nil_append,ih,crcPair]

abbrev S := BitVec 111
abbrev U := BitVec 4

def mode (s : S) := s.truncate 4
def word (s : S) := s.extractLsb' 30 32
def checksum (s : S) := s.extractLsb' 62 32
def residue (s : S) := s.extractLsb' 94 8
def engines (s : S) := s.extractLsb' 102 4
def preparing (w : BitVec 32) : Bool :=
  let c := w.extractLsb' 24 4
  w.extractLsb' 30 2 == 0 && decide (1 ≤ c) && decide (c ≤ 4)
def start (s : S) := mode s == 7
def sending (s : S) := start s || s.getLsbD 106

def status (s : S) : BitVec 33 :=
  let m := mode s
  let w := word s
  let frame : BitVec 24 := if start s then (0x40000#20 ++ engines s) else w.extractLsb' 8 24
  frame.extractLsb' 0 16 ++ frame.extractLsb' 16 8 ++ BitVec.ofBool (sending s) ++
    s.extractLsb' 107 4 ++ BitVec.ofBool (m == 2 && w.getLsbD 31) ++
    BitVec.ofBool (decide (m < 2) || decide (m > 6)) ++
    BitVec.ofBool (m == 0 || m == 8 || m == 1) ++ BitVec.ofBool (m != 9)

theorem observable (s : S) : pins s = status s := by
  unfold pins status sending start engines word mode
  bv_decide

-- Specification in bit events. A word can complete only on a falling
-- serial edge. The trailer never contributes to the computed checksum.
def advance (s : S) (u : U) : S :=
  let m := mode s
  let gap := s.extractLsb' 4 6
  let phase := s.extractLsb' 10 2
  let index := s.extractLsb' 12 5
  let count := s.extractLsb' 17 13
  let w := word s
  let c := checksum s
  let r := residue s
  let mask := engines s
  let clk := s.getLsbD 107
  let backup := s.getLsbD 109
  let miso := u.getLsbD 2
  let rejected := sending s && u.getLsbD 3
  let beginRead := !rejected && m == 1 && gap == 63
  let transfer := !rejected && decide (2 ≤ m) && decide (m ≤ 6)
  let edge := transfer && phase == 3
  let sample := edge && !clk && m != 2
  let fall := edge && clk
  let done := fall && index == 31
  let launch := w.extractLsb' 12 20 == 0x40000 && w.extractLsb' 8 4 != 0
  let nextMode : BitVec 4 :=
    if rejected then 8
    else if m == 0 then (if u.getLsbD 1 then 1 else 9)
    else if m == 1 then (if beginRead then 2 else 1)
    else if m == 8 then (if backup then 9 else 1)
    else if m == 7 || m == 9 then 9
    else if !transfer then 8
    else if !done then m
    else if m == 2 then 3
    else if m == 3 then (if w == 0x52560201 then 4 else 8)
    else if m == 4 then (if 2 ≤ w ∧ w ≤ 4096 then 5 else 8)
    else if m == 6 then (if w == c then 7 else 8)
    else if r != 0 then 8
    else if count == 1 then (if launch then 6 else 8)
    else if preparing w then 5 else 8
  let send := done && m == 5 && r == 0 && count != 1 && preparing w
  let newW : BitVec 32 := if beginRead then (if backup then 0x03008000 else 0x03000000)
    else if sample then ((w <<< 1) ||| (BitVec.ofBool miso).zeroExtend 32)
    else if fall && m == 2 then w <<< 1 else w
  let newC : BitVec 32 := if beginRead then 0xffffffff else if sample && m != 6 then
      (c <<< 1) ^^^ (if c.getLsbD 31 == miso then 0 else 0x04c11db7) else c
  let newR : BitVec 8 := if beginRead then 0 else if sample && m == 5 then
      (r <<< 1) ^^^ (if r.getLsbD 7 == miso then 0 else 7) else r
  if u.getLsbD 0 then 0 else
    BitVec.ofBool (if !rejected && m == 0 then u.getLsbD 1 else s.getLsbD 110) ++
    BitVec.ofBool (backup || (!rejected && m == 8)) ++
    BitVec.ofBool (s.getLsbD 108 || (!rejected && m == 8 && backup)) ++
    BitVec.ofBool (!rejected && !beginRead && m != 8 && (clk ^^ edge)) ++
    BitVec.ofBool send ++
    (if done && m == 5 && count == 1 && r == 0 then w.extractLsb' 8 4 else mask) ++
    newR ++ newC ++ newW ++
    (if done && m == 4 then w.truncate 13 else if done && m == 5 then count - 1 else count) ++
    (if beginRead then 0 else if fall then index + 1 else index) ++
    (if beginRead then 0 else if transfer then phase + 1 else phase) ++
    (if !rejected && m == 8 then 0 else if !rejected && m == 1 then gap + 1 else gap) ++
    nextMode

theorem exactStep (s : S) (u : U) : nextD s u = advance s u := by
  unfold nextD advance sending start preparing engines residue checksum word mode
  bv_decide

def safe (s : S) : Prop :=
  (s.getLsbD 106 = true → mode s = 5 ∧ preparing (word s) = true ∧ residue s = 0) ∧
  (mode s = 6 → engines s ≠ 0) ∧
  (mode s = 7 → engines s ≠ 0 ∧ word s = checksum s)

theorem preserves (s : S) (u : U) (h : safe s) : safe (nextD s u) := by
  rw [exactStep]
  unfold safe at *
  unfold advance sending start preparing engines residue checksum word mode at *
  bv_decide

theorem anyTrace (us : List U) : safe (us.foldl nextD 0) := by
  have base : safe 0 := by unfold safe; decide
  suffices ∀ s, safe s → safe (us.foldl nextD s) from this 0 base
  clear base
  induction us with
  | nil => exact fun _ h => h
  | cons u us ih => exact fun s h => ih _ (preserves s u h)

theorem launchSealed (us : List U) (s : S) (h : s = us.foldl nextD 0)
    (commit : (pins s).getLsbD 8 = true) (op : (pins s).extractLsb' 9 8 = 0x40) :
    word s = checksum s ∧ engines s ≠ 0 ∧ (pins s).extractLsb' 17 16 = (engines s).zeroExtend 16 := by
  have inv : safe s := h.symm ▸ anyTrace us
  rw [observable] at commit op ⊢
  clear h
  unfold safe at inv
  unfold status sending start at *
  unfold preparing engines residue checksum word mode at *
  bv_decide

#print axioms launchSealed
#print axioms crcStream
end
end Boot

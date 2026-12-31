/-
Copyright (c) 2026 Aditya Bhoj
SPDX-License-Identifier: Apache-2.0

Signum - Processor transitions and correspondence with extracted RTL.
-/

-- Independent specification of one station's processor. Inputs include
-- arbitrary instruction bits, hazards, debug selection and reset each cycle.
abbrev State := BitVec 199
abbrev Input := BitVec 83

def readByte (s : State) (i : BitVec 3) : BitVec 8 :=
  ((s.truncate 64) >>> (i ++ (0 : BitVec 3))).truncate 8

def op (u : Input) := u.extractLsb' 27 5
def dst (u : Input) := u.extractLsb' 24 3
def pin (u : Input) := ((u.extractLsb' 40 8) >>> dst u).getLsbD 0
def pc (s : State) := s.extractLsb' 165 8
def age (s : State) := s.extractLsb' 173 12
def pause (s : State) := s.extractLsb' 185 12
def launched (s : State) (u : Input) := !s.getLsbD 197 && u.getLsbD 81
def allowed (u : Input) := !u.getLsbD 80 && !u.getLsbD 82
def issue (s : State) (u : Input) :=
  allowed u && s.getLsbD 197 && pause s == 0

def stalled (u : Input) : Bool :=
  let o := op u
  if o = 12 then !u.getLsbD 76 else if o = 13 then !u.getLsbD 77
  else if o = 14 then pin u ^^ u.getLsbD 20 else if o = 28 then !u.getLsbD 78
  else if o = 29 then !u.getLsbD 79 else false

def reason (s : State) (u : Input) : BitVec 8 :=
  if (pc s).zeroExtend 9 ≥ u.extractLsb' 48 9 then 1
  else if op u = 31 then 2 else if op u = 24 then u.truncate 8
  else if op u = 27 then 3 else 128 ||| (op u).zeroExtend 8

def failed (s : State) (u : Input) : Bool :=
  issue s u && (decide ((pc s).zeroExtend 9 ≥ u.extractLsb' 48 9) ||
    op u == 31 || op u == 24 || (op u == 27 && (pin u ^^ u.getLsbD 20)) ||
    (stalled u && decide (age s ≥ u.truncate 12)))

def catches (s : State) (u : Input) : Bool :=
  let v := u.extractLsb' 65 8
  failed s u && !s.getLsbD 198 && v != 255 && decide (v.zeroExtend 9 < u.extractLsb' 48 9)

def running (s : State) (u : Input) : Bool :=
  if !allowed u then false else if !s.getLsbD 197 then u.getLsbD 81
  else if failed s u then catches s u else pause s != 0 || op u != 0

def commit (s : State) (u : Input) : Bool :=
  issue s u && !failed s u && !stalled u && op u != 0

def address (s : State) (u : Input) : BitVec 8 :=
  let o := op u
  let x := readByte s (dst u)
  let b := u.extractLsb' 8 8
  if allowed u && launched s u then u.extractLsb' 57 8
  else if catches s u then u.extractLsb' 65 8
  else if !commit s u then pc s
  else if o = 20 ∨ o = 21 ∨ o = 22 ∨ o = 23 ∨ o = 26 then
    if pin u then u.truncate 8 else b
  else if (o == 8 && (u.getLsbD 20 || x == 0)) || (o == 9 && x != 0) ||
    (o == 10 && x != 1) || (o == 11 && (x >>> (u.extractLsb' 16 3)).getLsbD 0) ||
    o == 25 then b
  else pc s + 1

def timing (s : State) (u : Input) : BitVec 34 :=
  let next := if u.getLsbD 80 then 0 else address s u
  let missed := if issue s u && stalled u && !failed s u then age s + 1 else 0
  let ticks := if !running s u || launched s u then 0
    else if pause s != 0 then pause s - 1
    else if commit s u && op u == 15 then u.truncate 12 else 0
  let trap := if failed s u then catches s u else
    running s u && s.getLsbD 197 && s.getLsbD 198 && !(commit s u && op u == 25)
  BitVec.ofBool trap ++ BitVec.ofBool (running s u) ++ ticks ++ missed ++ next

def act (u : Input) := if pin u then u.extractLsb' 16 4 else u.extractLsb' 20 4

def localState (s : State) (u : Input) : BitVec 29 :=
  let o := op u
  let errors := s.extractLsb' 152 8
  let count := if errors = 255 then errors else errors + 1
  let record := if failed s u then count ++ reason s u ++ pc s else s.extractLsb' 136 24
  let drive := if u.getLsbD 20 then (readByte s (dst u)).truncate 4 else u.truncate 4
  let pads := if o = 7 then drive else if 20 ≤ o ∧ o ≤ 23 then act u else s.extractLsb' 160 4
  let mark := if o = 19 then u.getLsbD 0 else s.getLsbD 164
  let io := if !running s u || failed s u then 0 else if commit s u then
    BitVec.ofBool mark ++ pads else s.extractLsb' 160 5
  if u.getLsbD 80 || launched s u then 0 else io ++ record

def serial (s : State) (u : Input) : BitVec 72 :=
  let o := op u
  let p := s.extractLsb' 64 32
  let c := s.extractLsb' 96 32
  let x := s.extractLsb' 128 8
  let bit := if o = 22 then (act u).getLsbD 0 else pin u
  let feedback := if c.msb ^^ bit then p else 0
  let crc := if o = 17 then c.truncate 24 ++ u.truncate 8
    else if o = 21 ∨ o = 22 then (c <<< 1) ^^^ feedback else c
  let shift := if o = 18 then readByte s (dst u)
    else if o = 21 then x.truncate 7 ++ BitVec.ofBool bit
    else if o = 22 ∨ o = 23 then x <<< 1 else x
  let poly := if o = 16 then p.truncate 24 ++ u.truncate 8 else p
  if u.getLsbD 80 || launched s u then 0 else if commit s u then
    shift ++ crc ++ poly else s.extractLsb' 64 72

def observe (s : State) (u : Input) : BitVec 139 :=
  let fire := fun o => BitVec.ofBool (commit s u && op u == o)
  (s.extractLsb' 96 32) ++ (s.extractLsb' 128 8) ++ (s.extractLsb' 136 24) ++ pc s ++
    (s.extractLsb' 160 4) ++ (s.extractLsb' 164 1) ++
    (s.extractLsb' 197 2) ++ (s.truncate 32) ++ fire 29 ++ fire 28 ++ fire 12 ++ fire 13 ++
    readByte s (u.extractLsb' 73 3) ++ readByte s (dst u) ++ address s u

def writeback (s : State) (u : Input) : BitVec 64 :=
  let o := op u
  let k := u.truncate 8
  let d := dst u
  let x := readByte s d
  let y := readByte s (u.extractLsb' 21 3)
  let a := k.truncate 4
  let sample := if a = 0 then u.extractLsb' 40 8 else if a = 1 then s.extractLsb' 128 8
    else if a = 2 then s.extractLsb' 144 8 else if a = 3 then s.extractLsb' 136 8
    else if a = 4 then s.extractLsb' 152 8 else if a = 5 then (s.extractLsb' 160 4).zeroExtend 8
    else if a = 6 then (s.extractLsb' 198 1).zeroExtend 8
    else if a = 8 then s.extractLsb' 96 8 else if a = 9 then s.extractLsb' 104 8
    else if a = 10 then s.extractLsb' 112 8 else if a = 11 then s.extractLsb' 120 8 else 0
  let bit := ((u.extractLsb' 40 8) >>> (u.truncate 3)).truncate 1
  let data := if o = 1 then k else if o = 2 then x+k else if o = 3 then x ^^^ k
    else if o = 4 then x &&& k else if o = 5 then action a x y
    else if o = 6 then sample else if o = 10 then x-1 else if o = 12 then u.extractLsb' 32 8
    else if o = 30 then x.truncate 7 ++ bit else x
  let offset := d ++ (0 : BitVec 3)
  let r := s.truncate 64
  if u.getLsbD 80 || launched s u then 0 else if commit s u then
    (r &&& ~~~((255 : BitVec 64) <<< offset)) ||| ((data.zeroExtend 64) <<< offset)
  else r

macro "checkEngine" : tactic =>
  `(tactic| (
    simp only [reason, running, catches, commit, failed, issue, stalled, launched,
      allowed, age, pause, act, pin, pc, dst, op, address, readByte, action]
    bv_decide))

theorem observation (s : State) (u : Input) : outputs s u = observe s u := by
  unfold outputs observe
  checkEngine

-- Extracted transitions

def registers (s : State) (u : Input) :=
  byte7 s u ++ byte6 s u ++ byte5 s u ++ byte4 s u ++
  byte3 s u ++ byte2 s u ++ byte1 s u ++ byte0 s u

theorem bytes (x : BitVec 64) :
    x.extractLsb' 56 8 ++ x.extractLsb' 48 8 ++ x.extractLsb' 40 8 ++ x.extractLsb' 32 8 ++
    x.extractLsb' 24 8 ++ x.extractLsb' 16 8 ++ x.extractLsb' 8 8 ++ x.extractLsb' 0 8 = x := by
  bv_decide

theorem registerFile (s : State) (u : Input) : registers s u = writeback s u := by
  simp only [registers, reg7, reg6, reg5, reg4, reg3, reg2, reg1, reg0, bytes]

def control (s : State) (u : Input) := timingD s u ++ localStateD s u ++ serialD s u
def update (s : State) (u : Input) := timing s u ++ localState s u ++ serial s u

theorem controlEq (s : State) (u : Input) : control s u = update s u := by
  simp only [control, update, timingEq, localStateEq, serialEq]

def run (step : State → Input → State) (obs : State → Input → BitVec 139)
    (s : State) : List Input → List (BitVec 139) × State
  | [] => ([],s)
  | u :: us =>
    let rest := run step obs (step s u) us
    (obs s u :: rest.1,rest.2)

private theorem mapPair {A B C : Type} (f : A → B → C) {x x' : A} {y y' : B}
    (h : x = x') (k : y = y') : f x y = f x' y' := by rw [h, k]

theorem trace (s : State) (us : List Input) :
    run (fun a b => control a b ++ registers a b) outputs s us =
    run (fun a b => update a b ++ writeback a b) observe s us := by
  have one : (fun a b => control a b ++ registers a b) =
      (fun a b => update a b ++ writeback a b) :=
    funext fun a => funext fun b =>
      mapPair (fun (x : BitVec 135) (y : BitVec 64) => x ++ y) (controlEq a b) (registerFile a b)
  have out : outputs = observe := funext fun a => funext fun b => observation a b
  exact mapPair (fun step obs => run step obs s us) one out

#print axioms trace
end
end Processor

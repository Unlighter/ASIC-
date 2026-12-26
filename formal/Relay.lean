namespace Gates
set_option maxHeartbeats 24000000
set_option maxRecDepth 8192

-- All sixteen functions, including arbitrary values for synthesis don't-cares.
def action (f : BitVec 4) (x y : BitVec 8) : BitVec 8 :=
  if f = 0 then y else if f = 1 then x+y else if f = 2 then x-y
  else if f = 3 then x ^^^ y else if f = 4 then x &&& y else if f = 5 then x ||| y
  else if f = 6 then x <<< 1 else if f = 7 then x >>> 1
  else if f = 8 then x.rotateLeft 4
  else if f = 9 then (if x < y then 1 else 0)
  else if f = 10 then (if x = y then 1 else 0)
  else if f = 11 then x.rotateLeft 1 else if f = 12 then x.rotateRight 1
  else if f = 13 then (x <<< 1) ^^^ (if x.msb then y else 0)
  else if f = 14 then
    BitVec.ofBool (x.getLsbD 0) ++ BitVec.ofBool (x.getLsbD 1) ++
    BitVec.ofBool (x.getLsbD 2) ++ BitVec.ofBool (x.getLsbD 3) ++
    BitVec.ofBool (x.getLsbD 4) ++ BitVec.ofBool (x.getLsbD 5) ++
    BitVec.ofBool (x.getLsbD 6) ++ BitVec.ofBool (x.getLsbD 7)
  else ~~~x

theorem aluExact (f : BitVec 4) (x y : BitVec 8) (dc : BitVec 32) :
    registerOp f x y dc = action f x y := by
  unfold registerOp action
  bv_decide

-- The two XOR instructions used by bridge.rr, followed by its JNZ.
theorem bridgeRejectsExactly (a b check : BitVec 8) (dc dc' : BitVec 32) :
    takes 0x940b (registerOp 3 (registerOp 3 check a dc) b dc') = 1 ↔
      check ≠ a ^^^ b := by
  simp only [aluExact]
  unfold action takes
  bv_decide

theorem branchTable (i : BitVec 16) (x : BitVec 8) :
    takes i x = 1 ↔
      ((i >>> 12 = 8 ∧ (i.getLsbD 8 ∨ x = 0)) ∨
       (i >>> 12 = 9 ∧ x ≠ 0) ∨ (i >>> 12 = 10 ∧ x-1 ≠ 0) ∨
       (i >>> 12 = 11 ∧ (x >>> ((i >>> 6).truncate 3)).getLsbD 0)) := by
  unfold takes
  bv_decide

theorem maskedWrite (i : BitVec 16) (x : BitVec 8) (p : BitVec 4) :
    pinsD i x p = p ^^^ ((p ^^^ (if i.getLsbD 8 then (i >>> 4).truncate 4
      else x.truncate 4)) &&& i.truncate 4) := by
  unfold pinsD
  bv_decide

theorem routerPriority (r e h : BitVec 1) (i : BitVec 16) :
    launch r e h i = 1 ↔ r = 0 ∧ e = 1 ∧ h = 0 ∧ i >>> 13 = 6 := by
  unfold launch
  bv_decide

theorem queueStall (i : BitVec 16) (ok : BitVec 1) (p : BitVec 5) (q : i >>> 13 = 6) :
    blocks i ok p = ~~~ok := by
  unfold blocks
  bv_decide

theorem waitLevel (i : BitVec 16) (ok : BitVec 1) (p : BitVec 5) (q : i >>> 12 = 14) :
    blocks i ok p = 0 ↔
      ((p.zeroExtend 8) >>> ((i >>> 9).truncate 3)).getLsbD 0 = i.getLsbD 8 := by
  unfold blocks
  bv_decide

theorem validFrame (s : BitVec 11) (last : BitVec 1) (n : BitVec 6) (c : BitVec 8) :
    admitHost s last n c = 1 ↔ s.msb ∧ last = 0 ∧ n = 32 ∧ c = 0 := by
  unfold admitHost
  bv_decide

theorem confinedCommand (t send : BitVec 1) (p : BitVec 32) :
    routeCmd t send p = (if t = 0 then (p >>> 24).truncate 7
      else if send = 1 then 5 else 6) := by
  unfold routeCmd
  bv_decide

theorem noDataLeak (t : BitVec 1) (x : BitVec 8) (p : BitVec 32) :
    routeData t x p = (if t = 1 then x.zeroExtend 16 else (p >>> 8).truncate 16) := by
  unfold routeData
  bv_decide

theorem hostExclusive (r e : BitVec 1) (i : BitVec 16) (p : BitVec 32) :
    routeCmd (launch r e 1 i) (BitVec.ofBool (decide (i >>> 12 = 13))) p =
      (p >>> 24).truncate 7 := by
  unfold routeCmd launch
  bv_decide

theorem modeStep (r issue ok : BitVec 1) (m : BitVec 2) (p : BitVec 32) :
    grantD r issue p ok m = (if r = 1 then (0 : BitVec 2)
      else if issue = 1 ∧ (p >>> 24).truncate 4 = 0 ∧ ok = 1 then (p >>> 8).truncate 2 else m) := by
  unfold grantD
  bv_decide

theorem completeImage (m : BitVec 2) (p : BitVec 32) (s : BitVec 16)
    (req : (p >>> 8).truncate 16 = 3) :
    leaseValid m p s = 1 ↔
      m = 0 ∧ (s >>> 12).truncate 3 = 0 ∧ (s >>> 9).truncate 3 ≠ 1 ∧ s.truncate 7 = 64 := by
  unfold leaseValid
  bv_decide

theorem releaseAlways (m : BitVec 2) (p : BitVec 32) (s : BitVec 16)
    (req : (p >>> 8).truncate 16 = 0) : leaseValid m p s = 1 := by
  unfold leaseValid
  bv_decide

theorem noDirectHandoff (m : BitVec 2) (p : BitVec 32) (s : BitVec 16)
    (occupied : m ≠ 0) (selecting : (p >>> 8).truncate 16 ≠ 0) :
    leaseValid m p s = 0 := by
  unfold leaseValid
  bv_decide

theorem padSafety (en : BitVec 8) (pin rst : BitVec 1) :
    releasePads en pin rst = (if pin = 1 ∧ rst = 0 then en else 0) := by
  unfold releasePads
  bv_decide

#print axioms bridgeRejectsExactly
#print axioms completeImage
end Gates

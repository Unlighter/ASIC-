-- One bit of reflected Ethernet CRC, applied twice in physical wire order.
def bitStep (c : BitVec 32) (b : Bool) : BitVec 32 :=
  (c >>> 1) ^^^ (if c.getLsbD 0 = b then 0 else 0xedb88320)

theorem dibitOrder (c : BitVec 32) (p : BitVec 2) :
    dibit c p = bitStep (bitStep c (p.getLsbD 0)) p.msb := by
  unfold dibit bitStep
  bv_decide

theorem acceptance (bad typed : BitVec 1) (ph : BitVec 2) (bytes pos : BitVec 11)
    (crc : BitVec 32) (field value m : BitVec 16) :
    mayReply bad ph bytes crc typed pos field value m =
      (if bad = 0 ∧ ph = 0 ∧ 72 ≤ bytes ∧ bytes ≤ 1526 ∧ crc = 0xdebb20e3 ∧
          typed = 1 ∧ pos < bytes - 13 ∧ field &&& m = value &&& m then 1 else 0) := by
  unfold mayReply
  bv_decide

theorem idleLaunch (r v prev q pend grant fcs : BitVec 1) (remaining : BitVec 6)
    (phase : BitVec 2) (i len : BitVec 8) :
    startTx r v prev remaining q pend grant 0 phase fcs i len =
      (if r = 0 ∧ v = 0 ∧ prev = 0 ∧ remaining = 1 ∧
          (q = 1 ∨ (pend = 1 ∧ grant = 1)) then 1 else 0) := by
  unfold startTx
  bv_decide

theorem usbTiming (r fs go : BitVec 1) (s n : BitVec 3) (t : BitVec 5) (dc : BitVec 32) :
    wirePhase r fs s go t n dc =
      (if r = 1 then 0
       else if s = 0 then (if go = 0 then t else if fs = 1 then 5 else 23)
       else if t ≠ 0 then t - 1
       else if s = 6 ∧ n ≠ 6 then (if fs = 1 then 7 else 31)
       else if fs = 1 then 3 else 15) := by
  unfold wirePhase
  bv_decide

#print axioms dibitOrder
#print axioms acceptance
#print axioms idleLaunch
#print axioms usbTiming
end Gates

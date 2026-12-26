-- Independent word-level contracts. Every argument is universally quantified.
theorem shifter (f : BitVec 3) (k x y : BitVec 8) :
    nx f k x y = (if f = 0 then k else if f = 4 then y ^^^ k
                  else if f = 5 then x <<< 1 else x) := by
  unfold nx
  bv_decide

theorem accumulator (f : BitVec 3) (k x y s : BitVec 8) (p : BitVec 4) :
    ny f k x y s p =
      (if f = 1 then y ^^^ k else if f = 2 then y + k
       else if f = 3 then y &&& k
       else if f = 5 then (y <<< 1) ^^^ (if x.msb = y.msb then 0 else k)
       else if f = 6 then (y <<< 4) ||| p.zeroExtend 8
       else if f = 7 then s ^^^ k else y) := by
  unfold ny
  bv_decide

theorem usbToken (c : BitVec 5) (b : BitVec 1) :
    crc5 c b = (c >>> 1) ^^^ (if c.getLsbD 0 = b.msb then 0 else 0x14) := by
  unfold crc5
  bv_decide

theorem usbData (c : BitVec 16) (b : BitVec 1) :
    crc16 c b = (c >>> 1) ^^^ (if c.getLsbD 0 = b.msb then 0 else 0xa001) := by
  unfold crc16
  bv_decide

theorem ethernet (c : BitVec 32) (b : BitVec 1) :
    fcs c b = (c >>> 1) ^^^ (if c.getLsbD 0 = b.msb then 0 else 0xedb88320) := by
  unfold fcs
  bv_decide

theorem manchester (r e b : BitVec 1) (t : BitVec 2) :
    lineD r e b t =
      (if r = 1 ∨ e = 0 then 0 else if t < 2 then ~~~b else b) := by
  unfold lineD
  bv_decide

variable (rst : BitVec 1) (se : BitVec 7) (fin ok : BitVec 1)
         (pid : BitVec 8) (expecting stage : BitVec 3) (op : BitVec 2)
         (value : BitVec 8)

theorem addressCommit (old : BitVec 7) :
    addressD rst se fin ok pid expecting stage op value old =
      (if rst = 1 ∨ se ≥ 64 then 0
       else if fin = 1 ∧ ok = 1 ∧ pid = 0xd2 ∧ expecting = 3 ∧ stage = 2 ∧ op = 1
            then value.truncate 7 else old) := by
  unfold addressD
  bv_decide

theorem configurationCommit (old : BitVec 1) :
    configuredD rst se fin ok pid expecting stage op value old =
      (if rst = 1 ∨ se ≥ 64 then 0
       else if fin = 1 ∧ ok = 1 ∧ pid = 0xd2 ∧ expecting = 3 ∧ stage = 2 ∧ op = 2
            then value.truncate 1 else old) := by
  unfold configuredD
  bv_decide

theorem interruptRetry (old : BitVec 1) (dc : BitVec 32) :
    toggleD rst se fin ok pid expecting stage op old dc =
      (if rst = 1 ∨ se ≥ 64 then 0
       else if fin = 1 ∧ ok = 1 ∧ pid = 0xd2 then
         (if expecting = 4 then ~~~old
          else if expecting = 3 ∧ stage = 2 ∧ op = 2 then 0 else old)
       else old) := by
  unfold toggleD
  bv_decide

#print axioms accumulator
#print axioms addressCommit
#print axioms interruptRetry
#print axioms ethernet

-- The receiver decides packet validity at the center of the EOP J.
-- Count includes SYNC, PID and any check bytes.
theorem pidAndResidue (p : BitVec 8) (len : BitVec 4) (t : BitVec 5) (c : BitVec 16) :
    acceptedPID p len t c = 1 ↔
      (p = 0xd2 ∧ len = 2) ∨
      ((p = 0x2d ∨ p = 0x69 ∨ p = 0xe1) ∧ len = 4 ∧ t = 6) ∨
      ((p = 0x4b ∨ p = 0xc3) ∧ len ≥ 4 ∧ len ≤ 12 ∧ c = 0xb001) := by
  unfold acceptedPID
  bv_decide

theorem receiveCommit (r muted active : BitVec 1) (bus prev : BitVec 2)
    (phase : BitVec 4) (se0 : BitVec 2) (bad : BitVec 1) (n ones : BitVec 3)
    (p : BitVec 8) (len : BitVec 4) (t : BitVec 5) (c : BitVec 16) :
    packetD r muted active bus prev phase se0 bad n ones p len t c = 1 ↔
     r = 0 ∧ muted = 0 ∧ active = 1 ∧ phase = 0 ∧ bus = 1 ∧ prev ≤ 1 ∧
     se0 = 2 ∧ bad = 0 ∧ n = 0 ∧ ones ≠ 6 ∧ acceptedPID p len t c = 1 := by
  unfold packetD acceptedPID
  bv_decide

theorem stuffAfterSix (ones : BitVec 3) : stuffBit ones = 1 ↔ ones = 6 := by
  unfold stuffBit
  bv_decide

theorem nrziPolarity (r : BitVec 1) (s : BitVec 3) (timer : BitVec 5)
    (z : BitVec 1) (ones : BitVec 3) (b j : BitVec 1) (dc : BitVec 32) :
    nrziD r s timer z ones b j dc =
      (if r = 1 then 1 else if s = 0 ∨ timer ≠ 0 then j
       else if s = 1 then 0 else if s = 7 then j ||| z
       else if ones = 6 ∨ (s ≠ 6 ∧ b = 0) then ~~~j else j) := by
  unfold nrziD
  bv_decide

theorem frameHit (lock : BitVec 1) (phase n : BitVec 3) (size : BitVec 11)
    (bad : BitVec 1) (check : BitVec 32) (kind : BitVec 1) (mask : BitVec 16)
    (pos : BitVec 11) (seen want : BitVec 16) :
    acceptedFrame lock phase n size bad check kind mask pos seen want = 1 ↔
      lock = 1 ∧ phase = 1 ∧ n = 0 ∧ 72 ≤ size ∧ size ≤ 1526 ∧
      bad = 0 ∧ check = 0xdebb20e3 ∧ kind = 1 ∧
      (mask = 0 ∨ (pos < size - 13 ∧ (seen &&& mask) = (want &&& mask))) := by
  unfold acceptedFrame
  bv_decide

theorem savedByte (r stop swap run : BitVec 1) (pc : BitVec 5)
    (delay : BitVec 12) (fault : BitVec 4) (ins : BitVec 16)
    (y old : BitVec 8) (dc : BitVec 32) :
    savedD r stop swap run pc delay fault ins y old dc =
      (if r = 1 ∨ stop = 1 ∨ swap = 1 then 0
       else if run = 1 ∧ pc ≠ 0 ∧ delay = 0 ∧ fault &&& 7 = 0 ∧
               (ins &&& 0xf100) = 0x9100 then y else old) := by
  unfold savedD
  bv_decide

theorem publishOnlyOnIssue (run : BitVec 1) (pc : BitVec 5) (delay : BitVec 12)
    (fuel ins : BitVec 16) (space : BitVec 1) (depth : BitVec 3) :
    publish run pc delay fuel ins space depth = 1 ↔
      run = 1 ∧ pc ≠ 0 ∧ delay = 0 ∧ fuel ≠ 0 ∧ (ins >>> 12) = 11 ∧
      space = 1 ∧ depth < 4 := by
  unfold publish
  bv_decide

#print axioms receiveCommit
#print axioms nrziPolarity
#print axioms frameHit
#print axioms savedByte
end Gates

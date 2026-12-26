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
end Gates

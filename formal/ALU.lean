/-
Copyright (c) 2026 Aditya Bhoj
SPDX-License-Identifier: Apache-2.0

Signum - Byte ALU reference operations.
-/

-- Independent operations for the eight-bit station ALU.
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

abbrev State := BitVec 120
abbrev Input := BitVec 56

def instruction (s : State) : BitVec 16 := s.extractLsb' 80 16

def readByte (s : State) (i : BitVec 3) : BitVec 8 :=
  ((s.truncate 64) >>> (i ++ (0 : BitVec 3))).truncate 8

def retry (s : State) (u : Input) : Bool :=
  let i := instruction s
  let d := i.extractLsb' 9 3
  let p := (u.extractLsb' 30 5).zeroExtend 8
  if i.extractLsb' 13 3 = 6 then u.getLsbD 52 || u.getLsbD 51 || u.getLsbD 15
  else i.extractLsb' 12 4 == 14 && ((p >>> d).getLsbD 0 ^^ i.getLsbD 8)

def observe (s : State) (u : Input) : BitVec 45 :=
  let i := instruction s
  let op := i.extractLsb' 12 4
  let exe := s.getLsbD 109
  let send := op == 13
  let request := (i.extractLsb' 13 3 == 6) && exe && !u.getLsbD 52 && !u.getLsbD 51
  let pc := s.extractLsb' 110 6
  let delay := s.extractLsb' 96 12
  let status := s.extractLsb' 108 1 ++ BitVec.ofBool exe ++
      BitVec.ofBool (exe && retry s u) ++ BitVec.ofBool (delay != 0) ++ op ++ (0 : BitVec 2) ++ pc
  s.extractLsb' 110 10 ++ status ++ readByte s (u.extractLsb' 53 3) ++
    BitVec.ofBool request ++ i.extractLsb' 8 1 ++ BitVec.ofBool send ++
    readByte s (i.extractLsb' 9 3)

theorem observation (s : State) (u : Input) : outputs s u = observe s u := by
  unfold outputs observe retry readByte instruction
  bv_decide

def retire (s : State) (u : Input) : Bool :=
  !s.getLsbD 108 && s.getLsbD 109 && (s.extractLsb' 96 12 == 0) && !retry s u

def update (s : State) (u : Input) : BitVec 56 :=
  let i := instruction s
  let op := i.extractLsb' 12 4
  let x := readByte s (i.extractLsb' 9 3)
  let pc := s.extractLsb' 110 6
  let ticks := s.extractLsb' 64 16
  let delay := s.extractLsb' 96 12
  let q := s.extractLsb' 116 4
  let branch := (op == 8 && (i.getLsbD 8 || x == 0)) || (op == 9 && x != 0) ||
      (op == 10 && x != 1) || (op == 11 && (x >>> (i.extractLsb' 6 3)).getLsbD 0)
  let mask := i.truncate 4
  let level := if i.getLsbD 8 then i.extractLsb' 4 4 else x.truncate 4
  let write := (q &&& ~~~mask) ||| (level &&& mask)
  let done := retire s u
  let fetch := !s.getLsbD 108 && !s.getLsbD 109 && delay == 0
  let newQ := if done && i == 0 then 0 else if done && op == 7 then write else q
  let newPC := if done then (if branch then i.truncate 6 else pc+1) else pc
  let later := if s.getLsbD 108 then delay else if delay != 0 then delay-1
               else if done && op == 0 then i.truncate 12 else 0
  if u.getLsbD 52 then 0 else
    newQ ++ newPC ++ BitVec.ofBool (fetch || (s.getLsbD 109 && !done)) ++
    BitVec.ofBool (s.getLsbD 108 || (done && i == 0)) ++ later ++
    (if fetch then u.extractLsb' 35 16 else i) ++
    (if s.getLsbD 108 then ticks else ticks+1)

theorem controller (s : State) (u : Input) : control s u = update s u := by
  unfold control update retire retry readByte instruction
  bv_decide

def writeback (s : State) (u : Input) : BitVec 64 :=
  let i := instruction s
  let d := i.extractLsb' 9 3
  let x := readByte s d
  let y := readByte s (i.extractLsb' 5 3)
  let k := i.truncate 8
  let op := i.extractLsb' 12 4
  let port := i.truncate 3
  let p := (u.extractLsb' 30 5).zeroExtend 8
  let sample := if port = 0 then p else if port = 1 then u.extractLsb' 22 8
    else if port = 2 then (u.extractLsb' 16 6).zeroExtend 8
    else if port = 3 then s.extractLsb' 64 8 else if port = 4 then s.extractLsb' 72 8
    else if port = 5 then (s.extractLsb' 116 4).zeroExtend 8 else 0
  let bit := (p >>> port) &&& 1
  let shift := if i.getLsbD 8 then (x >>> 1) ||| (bit <<< 7) else (x <<< 1) ||| bit
  let data := if op = 1 then k else if op = 2 then x+k else if op = 3 then x ^^^ k
    else if op = 4 then x &&& k else if op = 5 then action (i.truncate 4) x y
    else if op = 6 then sample else if op = 10 then x-1 else if op = 12 then u.truncate 8
    else if op = 15 then shift else x
  let offset := d ++ (0 : BitVec 3)
  let r := s.truncate 64
  if u.getLsbD 52 then 0 else if retire s u then
    (r &&& ~~~((255 : BitVec 64) <<< offset)) ||| ((data.zeroExtend 64) <<< offset)
  else r

-- Register lanes
def registers (s : State) (u : Input) :=
  byte7 s u ++ byte6 s u ++ byte5 s u ++ byte4 s u ++
  byte3 s u ++ byte2 s u ++ byte1 s u ++ byte0 s u

theorem bytes (x : BitVec 64) :
    x.extractLsb' 56 8 ++ x.extractLsb' 48 8 ++ x.extractLsb' 40 8 ++ x.extractLsb' 32 8 ++
    x.extractLsb' 24 8 ++ x.extractLsb' 16 8 ++ x.extractLsb' 8 8 ++ x.extractLsb' 0 8 = x := by
  bv_decide

theorem registerFile (s : State) (u : Input) : registers s u = writeback s u := by
  simp only [registers, reg7, reg6, reg5, reg4, reg3, reg2, reg1, reg0, bytes]

def run (step : State → Input → State) (obs : State → Input → BitVec 45)
    (s : State) : List Input → List (BitVec 45) × State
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
      mapPair (fun (x : BitVec 56) (y : BitVec 64) => x ++ y) (controller a b) (registerFile a b)
  have out : outputs = observe := funext fun a => funext fun b => observation a b
  exact mapPair (fun step obs => run step obs s us) one out

#print axioms trace
end
end Processor

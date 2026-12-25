import Std

/- Transaction contracts for two independent four-pin sequencers. -/
namespace Rivet

inductive Event where
  | work | publish | discard | fail
  deriving DecidableEq

def deliver (e : Event) (validated : Bool) (payload : Nat) : Option Nat :=
  if e = .publish ∧ validated then some payload else none

theorem only_valid (e : Event) (v : Bool) (x y : Nat)
    (h : deliver e v x = some y) : e = .publish ∧ v = true ∧ x = y := by
  unfold deliver at h
  split at h
  · rename_i ok
    exact ⟨ok.1, ok.2, Option.some.inj h⟩
  · contradiction

-- Relative to admission there is exactly one producer. Until retirement
-- the host can remove any subset of the previous results.
theorem reserved (used popped : Nat) (room : used < 4) :
    used - popped + 1 ≤ 4 := by omega

def occupancy (n : Nat) (push pop : Bool) :=
  n + (if push then 1 else 0) - (if pop then 1 else 0)

theorem bounded (n : Nat) (push pop : Bool) (cap : n ≤ 4)
    (space : push = true → n < 4) (data : pop = true → 0 < n) :
    occupancy n push pop ≤ 4 ∧
    occupancy n push pop + (if pop then 1 else 0) =
      n + (if push then 1 else 0) := by
  cases push <;> cases pop <;> simp_all [occupancy] <;> omega

-- An armed swap has to see word zero or a stopped engine.
def selectBank (active armed stopped : Bool) (pc : Nat) :=
  if armed = true ∧ (stopped = true ∨ pc = 0) then !active else active

theorem no_midframe_swap (a p : Bool) (pc : Nat) (busy : pc ≠ 0) :
    selectBank a p false pc = a := by simp [selectBank, busy]

theorem exchange (a : Bool) (pc : Nat) :
    selectBank (selectBank a true true pc) true false 0 = a := by
  simp [selectBank]

def pad (od enabled value : Bool) : Bool × Bool :=
  (value && !od, enabled && !(od && value))

theorem wired_low (en d : Bool) :
    pad true en d = (false, en && !d) := by
  cases en <;> cases d <;> rfl

-- At cycle t the predecessor's remaining budget is B-t. A hang is
-- impossible even if every transition is a back edge or an input stall.
def tick (budget : Nat) := budget - 1

def spend (budget : Nat) : Nat → Nat
  | 0 => budget
  | t + 1 => tick (spend budget t)

theorem countdown (b t : Nat) : spend b t = b - t := by
  induction t with
  | zero => simp [spend]
  | succ t ih => rw [spend, tick, ih]; omega

theorem expires (b t : Nat) : spend b t = 0 ↔ b ≤ t := by
  rw [countdown]
  omega

-- A level has to change after at least lo observations, and by hi.
inductive Verdict where
  | advance | stay | abort
  deriving DecidableEq

def window (lo hi age : Nat) (same : Bool) : Verdict :=
  if same then (if age < hi then .stay else .abort)
  else (if lo ≤ age then .advance else .abort)

theorem accept_width (lo hi n : Nat) (reachable : n ≤ hi) :
    window lo hi n false = .advance ↔ lo ≤ n ∧ n ≤ hi := by
  simp [window, reachable]

theorem stays_bounded (lo hi n : Nat) (same : Bool)
    (h : window lo hi n same = .stay) : n + 1 ≤ hi := by
  cases same
  · by_cases e : lo ≤ n <;> simp [window, e] at h
  · by_cases e : n < hi
    · omega
    · simp [window, e] at h

theorem edge_inclusive (lo hi : Nat) (ok : lo ≤ hi) :
    window lo hi hi false = .advance ∧ window lo hi hi true = .abort := by
  simp [window, ok]

end Rivet

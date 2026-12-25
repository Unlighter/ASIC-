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

namespace Rivet

-- A qualifying edge consumes one sample of the next run. The counter
-- measures the remaining observations. Widths supplied here include the edge.
def phase (lo hi n : Nat) : Bool :=
  decide (0 < n ∧ n - 1 ≤ hi ∧ window lo hi (n-1) false = .advance)

theorem run_length (lo hi n : Nat) :
    phase lo hi n = true ↔ lo + 1 ≤ n ∧ n ≤ hi + 1 := by
  by_cases h : lo ≤ n - 1 <;> simp [phase, window, h] <;> omega

def responds : List (Nat × Nat) → List Nat → Bool
  | [], [] => true
  | (l, h) :: ws, n :: ns => phase l h n && responds ws ns
  | _, _ => false

def within : List (Nat × Nat) → List Nat → Prop
  | [], [] => True
  | (l, h) :: ws, n :: ns => (l + 1 ≤ n ∧ n ≤ h + 1) ∧ within ws ns
  | _, _ => False

theorem sequence_exact (ws : List (Nat × Nat)) (ns : List Nat) :
    responds ws ns = true ↔ within ws ns := by
  induction ws generalizing ns with
  | nil => cases ns <;> simp [responds, within]
  | cons w ws ih =>
    obtain ⟨l, h⟩ := w
    cases ns <;> simp [responds, within, run_length, ih]

theorem refuse_outside (ws : List (Nat × Nat)) (ns : List Nat)
    (h : ¬ within ws ns) : responds ws ns = false := by
  cases e : responds ws ns with
  | false => rfl
  | true => exact (h ((sequence_exact ws ns).mp e)).elim

def readWindow (w : Nat) := (w / 32 % 16, w % 32)
def packWindow (level lo hi : Nat) := 57344 + 512 * level + 32 * lo + hi

theorem field_roundtrip (level lo hi : Nat) (a : lo < 16) (b : hi < 32) :
    readWindow (packWindow level lo hi) = (lo, hi) := by
  unfold readWindow packWindow
  apply Prod.ext <;> simp <;> omega

-- Bit 0 leaves first. Model a simultaneous one-bit shift over a wire,
-- independent of the payload at both ends before the first sample.
def shift (s : BitVec 8 × BitVec 8) :=
  (s.1 >>> 1, (s.2 >>> 1) ||| (s.1 <<< 7))

theorem eight_bits (tx rx : BitVec 8) :
    shift (shift (shift (shift (shift (shift (shift (shift (tx, rx)))))))) =
      (0, tx) := by
  simp [shift]
  all_goals bv_decide

-- The receiver branches past publication on a malformed stop sample.
def stopResult (stop : Bool) (payload : Nat) :=
  deliver (if stop then .publish else .fail) stop payload

theorem framing (stop : Bool) (x : Nat) :
    stopResult stop x = if stop then some x else none := by
  cases stop <;> rfl

end Rivet

namespace Witness

def pack (level clocks : Nat) := level * 4096 + (clocks - 1)
def samples (w : Nat) := List.replicate (w % 4096 + 1) (w / 4096)
def render (words : List Nat) := words.flatMap samples

theorem decode (v n : Nat) (positive : 0 < n) (fits : n ≤ 4096) :
    samples (pack v n) = List.replicate n v := by
  unfold samples pack
  have h : (v * 4096 + (n-1)) % 4096 + 1 = n := by omega
  have k : (v * 4096 + (n-1)) / 4096 = v := by omega
  rw [h,k]

theorem append_exact (a b : List Nat) :
    render (a ++ b) = render a ++ render b := by
  simp [render]

private theorem join_runs (v a b : Nat) :
    List.replicate a v ++ List.replicate b v = List.replicate (a+b) v := by
  induction a with
  | zero => simp
  | succ n ih => simp [Nat.succ_add, List.replicate_succ, ih]

theorem split_long (v n : Nat) (h : 0 < n) (fits : n ≤ 4096) :
    render [pack v 4096, pack v n] = List.replicate (4096+n) v := by
  simp only [render, List.flatMap_cons, List.flatMap_nil, List.append_nil,
    decode v n h fits, decode v 4096 (by decide) (by decide)]
  exact join_runs v 4096 n

-- This is the full mask case. No prefix can release a nonempty response.
def answer (request reply observed : List Nat) :=
  if render request = observed then render reply else []

theorem no_partial (q r seen : List Nat)
    (h : seen.length ≠ (render q).length) : answer q r seen = [] := by
  have ne : render q ≠ seen := fun eq => h (congrArg List.length eq.symm)
  simp [answer, ne]

theorem exact_or_silent (q r seen : List Nat) (sent : answer q r seen ≠ []) :
    seen = render q ∧ answer q r seen = render r := by
  unfold answer at *
  split at sent
  · rename_i eq
    simp [eq]
  · contradiction

end Witness

namespace Witness

abbrev Bus := BitVec 4

-- The comparator uses one XOR/AND per bit. The reference specification
-- projects each trace separately onto the pins selected by the host.
theorem pins_agree (x y mask : Bus) :
    ((x ^^^ y) &&& mask) = 0 ↔ (x &&& mask) = (y &&& mask) := by
  bv_decide

def scan (mask : Bus) : List Bus → List Bus → Bool
  | [], [] => true
  | x :: xs, y :: ys =>
      if ((x ^^^ y) &&& mask) = 0 then scan mask xs ys else false
  | _, _ => false

def projected (mask : Bus) (xs : List Bus) := xs.map (fun x => x &&& mask)

theorem scan_iff (mask : Bus) (expected observed : List Bus) :
    scan mask expected observed = true ↔
      projected mask expected = projected mask observed := by
  induction expected generalizing observed with
  | nil => cases observed <;> simp [scan, projected]
  | cons x xs ih =>
    cases observed with
    | nil => simp [scan, projected]
    | cons y ys =>
      rw [scan]
      by_cases equal : x &&& mask = y &&& mask
      · rw [if_pos ((pins_agree x y mask).mpr equal), ih]
        simp [projected, equal]
      · rw [if_neg (mt (pins_agree x y mask).mp equal)]
        simp [projected, equal]

theorem gate_length (m : Bus) (q s : List Bus) (h : scan m q s = true) :
    q.length = s.length := by
  have same := congrArg List.length ((scan_iff m q s).mp h)
  simpa [projected] using same

-- A matching prefix does not relax any requirement on the remaining samples.
theorem drop_prefix (m : Bus) (p q s : List Bus) :
    scan m (p ++ q) (p ++ s) = true ↔ scan m q s = true := by
  rw [scan_iff, scan_iff]
  simp [projected]

#print axioms scan_iff
#print axioms drop_prefix
end Witness

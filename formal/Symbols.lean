import Std
namespace Symbols

-- A codec consumes one input bit and emits zero, one or two bits.
-- An alarm makes the corresponding stream undefined.
abbrev Edge := Nat × Option (List Bool)
abbrev Table := List (Edge × Edge)
abbrev State := Nat × Nat

def one (t : Table) (s : Nat) (x : Bool) : Edge :=
  match t[s]? with
  | none => (0, none)
  | some row => if x then row.2 else row.1

def feed (t : Table) (s : Nat) : List Bool → Option (Nat × List Bool)
  | [] => some (s, [])
  | x :: xs => do
    let (k, value) := one t s x
    let front ← value
    let (last, back) ← feed t k xs
    pure (last, front ++ back)

theorem appendFeed (t : Table) (s k j : Nat) (a b x y : List Bool)
    (ha : feed t s a = some (k,x)) (hb : feed t k b = some (j,y)) :
    feed t s (a ++ b) = some (j,x ++ y) := by
  induction a generalizing s x with
  | nil =>
    simp [feed] at ha
    obtain ⟨rfl,rfl⟩ := ha
    exact hb
  | cons u us ih =>
    cases h₁ : one t s u with
    | mk s' bits =>
      cases bits with
      | none => simp [feed,h₁] at ha
      | some first =>
        cases h₂ : feed t s' us with
        | none => simp [feed,h₁,h₂] at ha
        | some rest =>
          obtain ⟨last,out⟩ := rest
          simp [feed,h₁,h₂] at ha
          obtain ⟨rfl,rfl⟩ := ha
          simp [feed,h₁,ih _ _ h₂,List.append_assoc]

-- The emitter proposes a finite relation. Lean rechecks both branches
-- independently and requires that the initial pair is in the relation.
def step (t d : Table) (rel : List State) (p : State) (x : Bool) : Bool :=
  match one t p.1 x with
  | (_,none) => false
  | (q,some w) =>
    match feed d p.2 w with
    | none => false
    | some (r,v) => v == [x] && rel.contains (q,r)

def valid (t d : Table) (rel : List State) :=
  rel.contains (0,0) && rel.all fun p => step t d rel p false && step t d rel p true

def Roundtrip (t d : Table) :=
  ∀ xs : List Bool, ∃ q r w, feed t 0 xs = some (q,w) ∧ feed d 0 w = some (r,xs)

theorem sound (t d : Table) (rel : List State) (ok : valid t d rel = true) :
    Roundtrip t d := by
  simp [valid] at ok
  suffices h : ∀ xs : List Bool, ∀ i j : Nat, (i,j) ∈ rel →
      ∃ q r w, feed t i xs = some (q,w) ∧ feed d j w = some (r,xs) from
    fun xs => h xs 0 0 ok.1
  intro xs
  induction xs with
  | nil => exact fun i j _ => ⟨i,j,[],rfl,rfl⟩
  | cons x xs ih =>
    intro i j hij
    have good : step t d rel (i,j) x = true := by
      cases x
      · exact (ok.2 i j hij).1
      · exact (ok.2 i j hij).2
    simp only [step] at good
    cases h₁ : one t i x with
    | mk k o =>
      cases o with
      | none => simp [h₁] at good
      | some prefixBits =>
        cases h₂ : feed d j prefixBits with
        | none => simp [h₁,h₂] at good
        | some result =>
          obtain ⟨l,out⟩ := result
          simp [h₁,h₂] at good
          obtain ⟨rfl,next⟩ := good
          obtain ⟨q,r,w,h₃,h₄⟩ := ih k l next
          refine ⟨q,r,prefixBits ++ w, ?_, ?_⟩
          · simp [feed,h₁,h₃]
          · exact appendFeed d j l r prefixBits w [x] xs h₂ h₄

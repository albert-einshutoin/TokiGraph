import Std

-- Ordered, visible attempts for one (validAt, knownAt) snapshot.
-- Qualified roots at depth two are visits without a binding.
inductive Event where
  | miss
  | depth
  | hit (root doc : Nat)
  deriving DecidableEq

inductive Stop where
  | done | edge | depth | result
  deriving DecidableEq

structure Reply where
  used : Nat
  stop : Stop
  paths : List (Nat × Nat)
  deriving DecidableEq

def tick (r : Reply) : Reply := {r with used := r.used + 1}
def keep (a b : Nat) (r : Reply) : Reply :=
  {tick r with paths := (a,b) :: r.paths}

def run : List Event → Nat → Nat → Reply
  | [], _, _ => ⟨0, .done, []⟩
  | _ :: _, 0, _ => ⟨0, .edge, []⟩
  | .depth :: _, _+1, _ => ⟨1, .depth, []⟩
  | .miss :: es, n+1, k => tick (run es n k)
  | .hit _ _ :: _, _+1, 0 => ⟨1, .result, []⟩
  | .hit a b :: es, n+1, k+1 => keep a b (run es n k)

def paths : List Event → List (Nat × Nat)
  | [] => []
  | .hit a b :: es => (a,b) :: paths es
  | _ :: es => paths es

theorem bounded (es : List Event) (n k : Nat) :
    (run es n k).used ≤ n ∧ (run es n k).paths.length ≤ k := by
  induction es generalizing n k with
  | nil => simp [run]
  | cons e es ih =>
    cases n with
    | zero => simp [run]
    | succ n =>
      cases e with
      | depth => simp [run]
      | miss => simpa [run, tick] using ih n k
      | hit a b =>
        cases k with
        | zero => simp [run]
        | succ k => simpa [run, keep, tick] using ih n k

theorem done_iff (es : List Event) (n k : Nat) :
    (run es n k).stop = .done ↔
      es.length ≤ n ∧ Event.depth ∉ es ∧ (paths es).length ≤ k := by
  induction es generalizing n k with
  | nil => simp [run, paths]
  | cons e es ih =>
    cases n with
    | zero => simp [run]
    | succ n =>
      cases e with
      | depth => simp [run]
      | miss => simp [run, tick, paths, ih]
      | hit a b =>
        cases k <;> simp [run, keep, tick, paths, ih]

theorem exact_order (es : List Event) (n k : Nat) (h : (run es n k).stop = .done) :
    (run es n k).used = es.length ∧ (run es n k).paths = paths es := by
  induction es generalizing n k with
  | nil => simp [run, paths]
  | cons e es ih =>
    cases n with
    | zero => simp [run] at h
    | succ n =>
      cases e with
      | depth => simp [run] at h
      | miss => simpa [run, tick, paths] using ih n k (by simpa [run, tick] using h)
      | hit a b =>
        cases k with
        | zero => simp [run] at h
        | succ k =>
          simpa [run, keep, tick, paths] using ih n k (by simpa [run, keep, tick] using h)

-- Even a cut may only shorten the ordered list, never substitute a different proof.
theorem ordered_prefix (es : List Event) (n k : Nat) :
    ∃ rest, (run es n k).paths ++ rest = paths es := by
  induction es generalizing n k with
  | nil => exact ⟨[], rfl⟩
  | cons e es ih =>
    cases n with
    | zero => exact ⟨paths (e :: es), rfl⟩
    | succ n =>
      cases e with
      | depth => exact ⟨paths es, rfl⟩
      | miss => exact ih n k
      | hit a b =>
        cases k with
        | zero => exact ⟨(a,b) :: paths es, rfl⟩
        | succ k =>
          obtain ⟨rest, h⟩ := ih n k
          exact ⟨rest, congrArg (List.cons (a,b)) h⟩

inductive Coverage where
  | complete | partialInput | unknown
  deriving DecidableEq

def report : Coverage → Stop → Coverage
  | .complete, .done => .complete
  | .complete, _ => .partialInput
  | c, _ => c

theorem complete_iff (c : Coverage) (s : Stop) :
    report c s = .complete ↔ c = .complete ∧ s = .done := by
  cases c <;> cases s <;> decide

-- Input order is already edge-ID order. An index maps a source to a stable
-- subsequence. No assumption about hash tables or physical CSR offsets.
structure Row where
  id : Nat
  src : Nat
  dst : Nat
  visible : Bool

def scan (rows : List Row) (src : Nat) :=
  rows.filter (fun e => e.visible && e.src == src)

def index : List Row → Nat → List Row
  | [] => fun _ => []
  | e :: tail =>
    let rest := index tail
    fun src => if e.visible && e.src == src then e :: rest src else rest src

theorem stable_groups (rows : List Row) : index rows = scan rows := by
  induction rows with
  | nil => rfl
  | cons e tail ih =>
    funext src
    simp [index, ih, scan, List.filter_cons]

theorem projected (xs ys : List Row)
    (same : xs.filter Row.visible = ys.filter Row.visible) : index xs = index ys := by
  rw [stable_groups, stable_groups]
  funext src
  have h := congrArg (List.filter (fun e => e.src == src)) same
  simpa [scan, List.filter_filter, Bool.and_comm] using h

-- rootOK and docOK include relation, cycle and both time predicates.
-- Rejected visits stay in the stream. Only eligible parents expand, in LIFO order.
def attempts (group : Nat → List Row) (rootOK docOK : Row → Bool)
    (shallow : Bool) : List Event :=
  let roots := group 0
  let head := roots.map (fun e => if shallow && rootOK e then Event.depth else .miss)
  if shallow then head else head ++ (roots.filter rootOK).reverse.flatMap fun r =>
    (group r.dst).map fun e => if docOK e then Event.hit r.id e.id else .miss

theorem shared_pair (rows : List Row) (a b c d : Row → Bool) (shallow : Bool) (n k : Nat) :
    (run (attempts (index rows) a b shallow) n k,
     run (attempts (index rows) c d shallow) n k) =
    (run (attempts (scan rows) a b shallow) n k,
     run (attempts (scan rows) c d shallow) n k) := by
  rw [stable_groups]

-- The same final counter or path count can occur in both a complete and a cut run.
example : run [.hit 1 2] 1 1 = ⟨1, .done, [(1,2)]⟩ := by decide
example : run [.hit 1 2, .miss] 1 1 = ⟨1, .edge, [(1,2)]⟩ := by decide
example : run [.hit 1 2, .hit 1 3] 2 1 = ⟨2, .result, [(1,2)]⟩ := by decide

#print axioms bounded
#print axioms done_iff
#print axioms exact_order
#print axioms ordered_prefix
#print axioms complete_iff
#print axioms stable_groups
#print axioms projected
#print axioms shared_pair

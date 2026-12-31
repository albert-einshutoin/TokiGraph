import Base

# Rows arrive in edge-id order after validation and projection. 0 is the root.
type Row is Data:
  Edge{idx: U32, src: U32, dst: U32, kind: U32, vf: U32, vt: U32, kf: U32, kt: U32}

type Entry is Data:
  Item{a: U32, b: U32}

type State is Data:
  Acc{fuel: U32, slots: U32, reason: U32, items: List<&2, Entry>}

def accept(root: Bool, shallow: Bool, full: Bool, left: U32, +slots: U32,
           items: List<&2, Entry>, pid: U32, +idx: U32, dst: U32) -> State:
  match root:
    case True{}:
      match shallow:
        case True{}:
          Acc{left, slots, 1, items}
        case False{}:
          Acc{left, slots, 0, Item{idx, dst} <> items}
    case False{}:
      match full:
        case True{}:
          Acc{left, slots, 3, items}
        case False{}:
          Acc{left, (slots - 1 : U32), 0, Item{pid, idx} <> items}

def spend(empty: Bool, ok: Bool, root: Bool, shallow: Bool, fuel: U32,
          +slots: U32, items: List<&2, Entry>, pid: U32, idx: U32, dst: U32) -> State:
  match empty:
    case True{}:
      Acc{0, slots, 2, items}
    case False{}:
      match ok:
        case False{}:
          Acc{(fuel - 1 : U32), slots, 0, items}
        case True{}:
          accept(root, shallow, U32.is_zero(slots), (fuel - 1 : U32), slots, items, pid, idx, dst)

def step(same: Bool, ok: Bool, root: Bool, shallow: Bool, state: State,
         pid: U32, idx: U32, dst: U32) -> State:
  match same:
    case False{}:
      state
    case True{}:
      match state:
        case Acc{+fuel, slots, reason, items}:
          spend(U32.is_zero(fuel), ok, root, shallow, fuel, slots, items, pid, idx, dst)

def running(state: State) -> Bool:
  match state:
    case Acc{fuel, slots, reason, items}:
      U32.is_zero(reason)

def scan(rows: List<&2, Row>, more: Bool, +v: U32, +k: U32, +shallow: Bool, +src: U32,
         +pid: U32, +state: State) -> State:
  match rows:
    case Nil{}:
      state
    case h <> tail:
      match h:
        case Edge{i, s, +d, kind, vf, vt, kf, kt}:
          match more:
            case False{}:
              state
            case True{}:
              +root = U32.is_zero(src)
              rel = U32.is_eq(kind, Bool.to_u32(Bool.not(root)))
              path = Bool.and(U32.is_ne(d, 0), U32.is_ne(d, src))
              valid = Bool.and(U32.is_le(vf, v), U32.is_lt(v, vt))
              known = Bool.and(U32.is_le(kf, k), U32.is_lt(k, kt))
              ok = Bool.and(Bool.and(rel, path), Bool.and(valid, known))
              +next = step(U32.is_eq(s, src), ok, root, shallow, state, pid, i, d)
              scan(tail, running(next), v, k, shallow, src, pid, next)

def docs(todo: List<&2, Entry>, +rows: List<&2, Row>, +v: U32, +k: U32,
         +state: State) -> State:
  match todo:
    case Nil{}:
      state
    case h <> tail:
      match h:
        case Item{pid, src}:
          next = scan(rows, running(state), v, k, False{}, src, pid, state)
          docs(tail, rows, v, k, next)

def finish(roots: State, rows: List<&2, Row>, v: U32, k: U32) -> State:
  match roots:
    case Acc{fuel, cap, reason, todo}:
      docs(todo, rows, v, k, Acc{fuel, cap, reason, Nil{}})

def walk(+rows: List<&2, Row>, +v: U32, +k: U32, depth: U32, visits: U32,
         slots: U32) -> State:
  roots = scan(rows, True{}, v, k, U32.is_eq(depth, 1), 0, 0, Acc{visits, slots, 0, Nil{}})
  finish(roots, rows, v, k)

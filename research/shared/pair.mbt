// One isolated instance. The host checks the bounds before loading visible rows.
let rows : FixedArray[Int] = FixedArray::make(7168, 0)
let todo : FixedArray[Int] = FixedArray::make(1025, 0)
let out : FixedArray[Int] = FixedArray::make(130, 0)

pub fn put(i : Int, value : Int) -> Unit {
  rows[i] = value
}

pub fn read(i : Int) -> Int {
  // The caller can read only the current answer. Valid counts and indices are nonnegative.
  if i < 0 || i >= 2 + 2 * out[1] { return -1 }
  out[i]
}

// Result layout: fuel remaining, path count, pairs of edge indices.
pub fn walk(n : Int, v : Int, k : Int, depth : Int, visits : Int, cap : Int) -> Int {
  let mut top = 1
  todo[0] = -1
  out[0] = visits
  out[1] = 0
  while top > 0 {
    top = top - 1
    let pid = todo[top]
    let src = if pid == -1 { 0 } else { rows[pid * 7 + 1] }
    let want = if pid == -1 { 0 } else { 1 }
    for i in 0..<n {
      let p = i * 7
      if rows[p] != src { continue }
      if out[0] == 0 { return 2 }
      out[0] = out[0] - 1
      let d = rows[p + 1]
      if rows[p + 2] != want || d == 0 || d == src ||
        v < rows[p + 3] || v >= rows[p + 4] ||
        k < rows[p + 5] || k >= rows[p + 6] { continue }
      if pid == -1 {
        if depth == 1 { return 1 }
        todo[top] = i
        top = top + 1
      } else {
        if out[1] == cap { return 3 }
        out[1] = out[1] + 1
        out[2 * out[1]] = pid
        out[2 * out[1] + 1] = i
      }
    }
  }
  0
}

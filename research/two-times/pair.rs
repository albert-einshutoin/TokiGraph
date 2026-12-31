// Offline numeric probe. Only consume frames produced by compare.py.
use std::io::{self, BufRead};
use std::time::Instant;

struct Edge { src: usize, dst: usize, kind: usize, vf: usize, vt: usize, kf: usize, kt: usize }
struct Index { offsets: Vec<usize>, rows: Vec<usize> }

fn build(n: usize, edges: &[Edge]) -> Index {
    let mut offsets = vec![0; n+1];
    for e in edges { offsets[e.src+1] += 1; }
    for i in 0..n { offsets[i+1] += offsets[i]; }
    let mut next = offsets.clone();
    let mut rows = vec![0; edges.len()];
    for (i, e) in edges.iter().enumerate() {
        rows[next[e.src]] = i;
        next[e.src] += 1;
    }
    Index { offsets, rows }
}

struct Query { edges: Vec<Edge>, valid: usize, depth: usize, visits: usize, limit: usize, status: usize }

impl Query {
    fn walk(&self, known: usize, index: Option<&Index>) -> Vec<usize> {
        let mut answer = vec![self.status];
        let mut stack = vec![self.edges.len()];
        let mut left = self.visits;
        while let Some(parent) = stack.pop() {
            let root = parent == self.edges.len();
            let src = if root { 0 } else { self.edges[parent].dst };
            let range = match index {
                Some(ix) => ix.offsets[src]..ix.offsets[src+1],
                None => 0..self.edges.len(),
            };
            for j in range {
                let i = index.map_or(j, |ix| ix.rows[j]);
                let e = &self.edges[i];
                if e.src != src { continue; }
                if left == 0 { answer[0] = answer[0].max(2); return answer; }
                left -= 1;
                if e.kind != usize::from(!root) || e.dst == 0 || e.dst == src
                    || !(e.vf <= self.valid && self.valid < e.vt && e.kf <= known && known < e.kt) { continue; }
                if root {
                    if self.depth == 1 { answer[0] = answer[0].max(1); return answer; }
                    stack.push(i);
                } else {
                    if answer.len() == 1+2*self.limit { answer[0] = answer[0].max(3); return answer; }
                    answer.push(parent);
                    answer.push(i);
                }
            }
        }
        answer
    }
}

fn main() {
    for line in io::stdin().lock().lines() {
        let raw = line.unwrap();
        let mut nums = raw.split_whitespace().map(|v| v.parse::<usize>().unwrap());
        let mut read = || nums.next().unwrap();
        let (m,n,v,a,b) = (read(),read(),read(),read(),read());
        let (depth,visits,limit,status,reps) = (read(),read(),read(),read(),read());
        let edges = (0..m).map(|_| Edge { src:read(),dst:read(),kind:read(),vf:read(),vt:read(),kf:read(),kt:read() }).collect();
        let q = Query {edges, valid:v, depth, visits, limit, status};
        let pair = |ix: Option<&Index>| [q.walk(a,ix),q.walk(b,ix)];
        let expected = pair(None);
        assert_eq!(expected, pair(Some(&build(n,&q.edges))));
        for path in &expected {
            for x in path { print!("{} ", x); }
            println!();
        }
        for round in 0..reps {
            for j in 0..2 {
                let scan = (round+j)%2==0;
                let start = Instant::now();
                if scan {
                    let result = pair(None);
                    let t = start.elapsed().as_nanos();
                    assert_eq!(result,expected);
                    println!("s {}", t);
                } else {
                    let ix = build(n,&q.edges);
                    let mid = Instant::now();
                    let result = pair(Some(&ix));
                    let end = Instant::now();
                    assert_eq!(result,expected);
                    println!("i {} {}", (mid-start).as_nanos(), (end-mid).as_nanos());
                }
            }
        }
    }
}

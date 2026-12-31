// Keep the measured traversal identical to E5. Only change the index lifetime.
#[allow(dead_code)]
mod prior {
    include!("../two-times/pair.rs");

    pub fn measure() {
        for line in io::stdin().lock().lines() {
            let raw = line.unwrap();
            let mut fields = raw.split_whitespace().map(|x| x.parse::<usize>().unwrap());
            let mut read = || fields.next().unwrap();
            let (m,n,v,a,b) = (read(),read(),read(),read(),read());
            let (depth,visits,limit,status,batch) = (read(),read(),read(),read(),read());
            let edges = (0..m).map(|_| Edge { src:read(), dst:read(), kind:read(),
                vf:read(), vt:read(), kf:read(), kt:read() }).collect();
            let q = Query {edges, valid:v, depth, visits, limit, status};
            let pair = |mode| match mode {
                0 => [q.walk(a, None), q.walk(b, None)],
                1 => {
                    let ix = build(n, &q.edges);
                    [q.walk(a, Some(&ix)), q.walk(b, Some(&ix))]
                },
                _ => [a,b].map(|k| q.walk(k, Some(&build(n, &q.edges)))),
            };
            let expected = pair(0);
            for side in &expected {
                for x in side { print!("{} ", x); }
                println!();
            }
            let mut answers = Vec::with_capacity(batch);
            for round in 0..42 {
                for offset in 0..3 {
                    let mode = (round+offset)%3;
                    answers.clear();
                    let start = Instant::now();
                    for _ in 0..batch { answers.push(pair(mode)); }
                    let elapsed = start.elapsed().as_nanos();
                    assert!(answers.iter().all(|x| *x == expected));
                    if round >= 12 { println!("{} {}", mode, elapsed); }
                }
            }
        }
    }
}

fn main() {
    prior::measure()
}

// Offline numeric probe. Only consume frames produced by compare.py.
import Dispatch

struct Edge {
    let src, dst, kind, vf, vt, kf, kt: Int
}

struct Index {
    let offsets, rows: [Int]

    init(_ n: Int, _ edges: [Edge]) {
        var starts = Array(repeating: 0, count: n+1)
        for e in edges { starts[e.src+1] += 1 }
        for i in 0..<n { starts[i+1] += starts[i] }
        offsets = starts
        var order = Array(repeating: 0, count: edges.count)
        for (i, e) in edges.enumerated() {
            order[starts[e.src]] = i
            starts[e.src] += 1
        }
        rows = order
    }
}

struct Query {
    let edges: [Edge]
    let valid, depth, visits, limit, status: Int

    func walk(_ known: Int, _ index: Index?) -> [Int] {
        var answer = [status], stack = [edges.count]
        var left = visits
        while let parent = stack.popLast() {
            let root = parent == edges.count
            let src = root ? 0 : edges[parent].dst
            let range = index.map { $0.offsets[src]..<$0.offsets[src+1] } ?? edges.indices
            for j in range {
                let i = index?.rows[j] ?? j
                let e = edges[i]
                guard e.src == src else { continue }
                guard left > 0 else { answer[0] = max(status, 2); return answer }
                left -= 1
                guard e.kind == (root ? 0 : 1), e.dst != 0, e.dst != src,
                      e.vf <= valid, valid < e.vt, e.kf <= known, known < e.kt else { continue }
                if root {
                    guard depth == 2 else { answer[0] = max(status, 1); return answer }
                    stack.append(i)
                } else {
                    guard answer.count < 1+2*limit else { answer[0] = max(status, 3); return answer }
                    answer.append(parent)
                    answer.append(i)
                }
            }
        }
        return answer
    }
}

func now() -> UInt64 { DispatchTime.now().uptimeNanoseconds }

while let line = readLine() {
    let fields = line.split(separator: " ").map { Int($0)! }
    let m = fields[0], n = fields[1], a = fields[3], b = fields[4]
    let edges = (0..<m).map { i in
        let p = 10 + i*7
        return Edge(src: fields[p], dst: fields[p+1], kind: fields[p+2], vf: fields[p+3],
                    vt: fields[p+4], kf: fields[p+5], kt: fields[p+6])
    }
    let q = Query(edges: edges, valid: fields[2], depth: fields[5], visits: fields[6],
                  limit: fields[7], status: fields[8])
    func pair(_ index: Index?) -> [[Int]] { [q.walk(a,index), q.walk(b,index)] }
    let expected = pair(nil)
    precondition(expected == pair(Index(n,edges)))
    for path in expected { print(path.map(String.init).joined(separator: " ")) }
    for round in 0..<fields[9] {
        for j in 0..<2 {
            let scan = (round+j)%2 == 0
            let start = now()
            if scan {
                let result = pair(nil)
                let end = now()
                precondition(result == expected)
                print("s", end-start)
            } else {
                let index = Index(n,edges)
                let mid = now()
                let result = pair(index)
                let end = now()
                precondition(result == expected)
                print("i", mid-start, end-mid)
            }
        }
    }
}

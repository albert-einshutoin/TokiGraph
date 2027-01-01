// E15. Bounded, typed comparison with two independently validated calls.
import Foundation

private typealias Q = EvidenceQuery
private let then = "2026-12-23T06:00:00Z"
private let later = "2026-12-23T06:04:00Z"
private let snapshot = Q.Snapshot(scopeRef: "s", workId: "work", revision: "r",
                                  sourceRevision: "v", accessRevision: "g", startId: "R")

private func make(_ size: Int) -> Q.Input {
    var edges = [Q.Edge(id: "p", source: "R", target: "T", relation: "thread",
                        evidenceRef: "p", visible: true, validFrom: then, knownFrom: then)]
    for i in 1..<size {
        let paired = size > 2 && i <= 120
        edges.append(Q.Edge(id: "e\(i)", source: i <= 120 ? "T" : "X", target: "d\((i-1)/2)",
                            relation: "document", evidenceRef: "v\(i)", visible: true, validFrom: then,
                            knownFrom: paired && i % 2 == 1 ? then : later,
                            knownTo: paired && i % 2 == 1 ? later : nil))
    }
    return Q.Input(pattern: "request_documents", startId: "R", sourceRevision: "v", validAt: then,
                   knownAt: then, coverage: "complete", maxDepth: 2, maxEdges: 1024, limit: 64, edges: edges)
}

private func separate(_ input: Q.Input) throws -> Q.Changes {
    var other = input
    other.knownAt = later
    try snapshot.validate()
    try snapshot.check(snapshot)
    func request(_ value: Q.Input) throws -> [Q.Binding] {
        try Q.validateInput(value)
        let out = try Q.evaluate(value)
        try out.validate()
        guard out.coverage == "complete" else { throw ProductFailure.uncertain }
        return out.bindings
    }
    let left = try request(input)
    let right = try request(other)
    let result = Q.Changes(removed: left.filter { !right.contains($0) },
                           added: right.filter { !left.contains($0) })
    try snapshot.check(snapshot)
    return result
}

@main
enum Delta {
    static func main() throws {
        var result = [String: [[Double]]]()
        for size in [2, 128, 1024] {
            let input = make(size)
            let expected = try separate(input)
            precondition(expected.affectedTargets.count == (size == 2 ? 1 : 60))
            var samples = [[Double](), [Double]()]
            for run in 0..<33 {
                for method in [run % 2, 1 - run % 2] {
                    let start = DispatchTime.now().uptimeNanoseconds
                    let actual = try method == 0 ? separate(input) :
                        Q.changes(input, validAt: then, knownAt: later, snapshot: snapshot) { snapshot }
                    let elapsed = Double(DispatchTime.now().uptimeNanoseconds - start) / 1e6
                    precondition(actual == expected)
                    if run >= 3 { samples[method].append(elapsed) }
                }
            }
            result[String(size)] = samples
        }
        try FileHandle.standardOutput.write(contentsOf: JSONEncoder().encode(result))
    }
}

// E15 research driver only. Input is the synthetic graph made by routes.py.
import Foundation

private typealias Q = EvidenceQuery

@main
enum Routes {
    static func main() throws {
        let data = FileHandle.standardInput.readDataToEndOfFile()
        var header = try JSONDecoder().decode(Q.Input.self, from: data)
        try Q.validateInput(header)
        let rows = header.edges
        header.edges = []
        let times = [header.validAt, header.knownAt]
        var results: [[[[String]]]] = []
        for root in 0..<8 {
            header.startId = String(root)
            for reverse in [false, true] {
                let stamp = Q.Snapshot(scopeRef: "s", workId: "w", revision: "r",
                                       sourceRevision: header.sourceRevision,
                                       accessRevision: reverse ? "in" : "out", startId: header.startId)
                let idx = try Q.PathIndex(header, edges: rows, direction: reverse ? .reverse : .forward,
                                          snapshot: stamp) { stamp }
                for valid in times {
                    for known in times {
                        for depth in 1...4 {
                            let paths = try idx.paths(validAt: valid, knownAt: known, maxDepth: depth,
                                                      maxVisits: 100, limit: 8) { stamp }
                            results.append(paths.map { [$0.nodes, $0.edgeIds, $0.evidenceRefs] })
                        }
                    }
                }
            }
        }
        try FileHandle.standardOutput.write(contentsOf: JSONEncoder().encode(results))
    }
}

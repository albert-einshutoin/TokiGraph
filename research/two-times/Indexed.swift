// E15. Same logical rows as scale.py. Compare a single authorized root per immutable projection.
import Foundation
import Darwin

private typealias Q = EvidenceQuery
private let t = "2027-01-01T00:00:00Z"
private let n = 100_000

private func elapsed(_ started: UInt64) -> Double {
    Double(DispatchTime.now().uptimeNanoseconds - started) / 1e6
}

private func rows(hub: Bool) -> [Q.Edge] {
    var edges = [Q.Edge]()
    edges.reserveCapacity(n * 10)
    for i in 0..<(n * 10) {
        let root = i < n ? i : (i - n) / 9
        let thread = n + (hub && root % 10 == 0 ? 0 : root)
        edges.append(Q.Edge(id: String(i + 1_000_000), source: String(i < n ? root : thread),
                            target: String(i < n ? thread : i + n), relation: i < n ? "thread" : "document",
                            evidenceRef: String(i), visible: true, validFrom: t, knownFrom: t))
    }
    return edges
}

@main
enum Indexed {
    static func main() throws {
        let mode = CommandLine.arguments[1]
        precondition(["normal", "hub"].contains(mode))
        let hub = mode == "hub"
        let phase = CommandLine.arguments[2]
        precondition(["initial", "rebuild", "reverse"].contains(phase))
        let reverse = phase == "reverse"
        let updated = phase == "rebuild"
        let later = "2027-01-01T00:01:00Z"
        let request = hub ? "0" : "1"
        let document = hub ? "200000" : "200009"
        let root = reverse ? document : request
        let header = Q.Input(pattern: "request_documents", startId: root, sourceRevision: updated ? "s2" : "s",
                             validAt: t, knownAt: updated ? later : t, coverage: "complete", maxDepth: 2,
                             maxEdges: 1024, limit: 20, edges: [])
        let stamp = Q.Snapshot(scopeRef: "scope", workId: "w", revision: "v", sourceRevision: header.sourceRevision,
                               accessRevision: phase, startId: root)
        let start = DispatchTime.now().uptimeNanoseconds
        var edges = rows(hub: hub)
        if updated {
            for i in 100_000..<101_000 {
                var correction = edges[i]
                edges[i].knownTo = later
                correction.id = String(i + 1_900_000)
                correction.evidenceRef = String(i + 900_000)
                correction.knownFrom = later
                edges.append(correction)
            }
            for i in 110_000..<120_000 { edges[i].visible = false }
        }
        let gen = elapsed(start)
        let build = DispatchTime.now().uptimeNanoseconds
        let index = try Q.PathIndex(header, edges: edges, direction: reverse ? .reverse : .forward,
                                    snapshot: stamp) { stamp }
        let duration = elapsed(build)
        if reverse {
            var samples: [Double] = []
            for run in -3..<30 {
                let began = DispatchTime.now().uptimeNanoseconds
                let result = try index.paths(to: request, validAt: t, knownAt: t, maxDepth: 2,
                                             maxVisits: 1024, limit: 1) { stamp }
                let elapsedMS = elapsed(began)
                precondition(result.count == 1 && result[0].nodes == [document, hub ? "100000" : "100001", request])
                precondition(result[0].evidenceRefs == [hub ? "100000" : "100009", request])
                if run >= 0 { samples.append(elapsedMS) }
            }
            try report(mode, phase, gen, duration, samples, [], false)
            return
        }
        let expected = try index.documents(header) { stamp }
        precondition(expected.coverage == (hub ? "partial" : "complete"))
        precondition(expected.reason == (hub ? "result_limit" : nil))
        precondition(expected.bindings.count == (hub ? 20 : 9))
        var samples: [Double] = []
        for iteration in -2..<30 {
            let began = DispatchTime.now().uptimeNanoseconds
            let output = try index.documents(header) { stamp }
            let took = elapsed(began)
            precondition(output == expected)
            if iteration >= 0 { samples.append(took) }
        }
        let prefix = expected.bindings.map { b in
            [Int(b.edgeIds[0])! - 1_000_000, Int(b.edgeIds[1])! - 1_000_000,
             Int(b.targetId)!, Int(b.evidenceRefs[0])!, Int(b.evidenceRefs[1])!]
        }
        for b in expected.bindings {
            let route = try index.paths(to: b.targetId, validAt: t, knownAt: header.knownAt,
                                        maxDepth: 4, maxVisits: 10_000, limit: 1) { stamp }
            precondition(route.count == 1 && route[0].edgeIds == b.edgeIds &&
                         route[0].evidenceRefs == b.evidenceRefs)
        }
        try report(mode, phase, gen, duration, samples, prefix, expected.coverage != "complete")
    }

    static func report(_ mode: String, _ phase: String, _ gen: Double, _ duration: Double,
                       _ samples: [Double], _ prefix: [[Int]], _ partial: Bool) throws {
        var usage = rusage()
        precondition(getrusage(RUSAGE_SELF, &usage) == 0)
        let result: [String: Any] = ["distribution": mode, "generate_ms": gen, "build_ms": duration,
                                     "max_rss_bytes": usage.ru_maxrss, "prefix": prefix,
                                     "samples": samples, "p95": samples.sorted()[28],
                                     "phase": phase, "partial": partial]
        let data = try JSONSerialization.data(withJSONObject: result, options: [.sortedKeys])
        try FileHandle.standardOutput.write(contentsOf: data)
    }
}

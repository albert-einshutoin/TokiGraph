// Synthetic policy comparison. The cause-only rule is an adaptation, not a run of haro.
import Foundation

private typealias Q = EvidenceQuery
private let early = "2026-12-31T14:58:00Z"
private let valid = "2026-12-31T15:00:00Z"
private let known = "2026-12-31T15:04:00Z"
private let first = Q.Occurrence(causeId: "C", versionId: "1", occurrenceId: "A")
private let recurrence = Q.Occurrence(causeId: "C", versionId: "1", occurrenceId: "B")
private let alternatives = [first, recurrence,
                            Q.Occurrence(causeId: "C", versionId: "2", occurrenceId: "A"),
                            Q.Occurrence(causeId: "D", versionId: "1", occurrenceId: "A")]

private func snapshot(_ grant: String = "g1", _ revision: String = "s1") -> Q.Snapshot {
    Q.Snapshot(scopeRef: "scope", workId: "work", revision: "r", sourceRevision: revision,
               accessRevision: grant, startId: "R")
}

private func edge(_ id: String, _ from: String, _ to: String, visible: Bool = true) -> Q.Edge {
    Q.Edge(id: id, source: from, target: to, relation: from == "R" ? "thread" : "document",
           evidenceRef: "ref-" + id, visible: visible, validFrom: early, knownFrom: early)
}

private struct Score: Encodable {
    var over = 0, under = 0, falseRepeat = 0, missedRepeat = 0

    mutating func add(_ count: Int, expected: Int) {
        if count > expected { over += 1 }
        if count < expected { under += 1 }
        if count > 1 && expected == 1 { falseRepeat += 1 }
        if count == 1 && expected > 1 { missedRepeat += 1 }
    }
}

@main
enum RecurrenceComparison {
    static func main() throws {
        var paths = Score(), causes = Score(), grouped = Score()
        var pairs = 0, repeats = 0, held = 0, pathsChecked = 0
        for parents in 1...2 {
            for docs in 1...2 {
                for extra in alternatives {
                    // Independently enumerate valid and observation cuts, then revoke the extra edge.
                    for mask in 0..<8 {
                        let inTime = mask & 1 != 0, observed = mask & 2 != 0, allowed = mask & 4 != 0
                        let included = inTime && observed && allowed
                        let expected = included && extra == recurrence ? 2 : 1
                        var edges = (1...parents).map { edge("p\($0)", "R", "T") }
                        edges += (1...docs).map { edge("d\($0)", "T", "M\($0)") }
                        var later = edge("later", "T", "M3", visible: allowed)
                        later.validFrom = valid
                        later.knownFrom = known
                        edges.append(later)
                        let map = ["d1": first, "d2": first, "later": extra]
                        var q = Q.Input(pattern: "request_documents", startId: "R", sourceRevision: "s1",
                                        validAt: inTime ? valid : early, knownAt: observed ? known : early,
                                        coverage: "complete", maxDepth: 2, maxEdges: parents * (docs + 1 + (allowed ? 1 : 0)),
                                        limit: parents * (docs + (included ? 1 : 0)), edges: edges)
                        try Q.validateInput(q)
                        let v1 = try Q.evaluate(q)
                        try v1.validate()
                        try Q.verify(v1, for: q)
                        precondition(v1.coverage == "complete" && v1.bindings.count == q.limit)
                        // All policies count only C, version 1. The caller already knows the assignments.
                        let hits = v1.bindings.filter {
                            let id = map[$0.edgeIds[1]]!
                            return id.causeId == "C" && id.versionId == "1"
                        }
                        paths.add(hits.count, expected: expected)
                        causes.add(hits.isEmpty ? 0 : 1, expected: expected)
                        let result = try Q.occurrences(q, byDocumentEdge: map, snapshot: snapshot()) { snapshot() }
                        let count = result.keys.filter { $0.causeId == "C" && $0.versionId == "1" }.count
                        grouped.add(count, expected: expected)
                        precondition(count == expected && result.count == (included && extra != first ? 2 : 1))
                        precondition(result == Dictionary(grouping: v1.bindings) { map[$0.edgeIds[1]]! })
                        pathsChecked += v1.bindings.count
                        if expected > 1 { repeats += 1 }

                        // A hidden parent with a visible child, plus a hidden child of a visible parent.
                        q.edges += [edge("h", "R", "H", visible: false), edge("orphan", "H", "secret"),
                                    edge("hidden", "T", "secret", visible: false)]
                        let alternate = try Q.occurrences(q, byDocumentEdge: map, snapshot: snapshot()) { snapshot() }
                        let hiddenV1 = try Q.evaluate(q)
                        precondition(result == alternate && v1 == hiddenV1)
                        pairs += 1

                        for fault in 0..<5 {
                            var bad = q, ids = map, reads = 0
                            if fault == 0 { bad.coverage = "unknown" }
                            if fault == 1 { bad.maxEdges -= 1 }
                            if fault == 2 { ids["d1"] = nil }
                            do {
                                _ = try Q.occurrences(bad, byDocumentEdge: ids, snapshot: snapshot()) {
                                    reads += 1
                                    if reads == 2 && fault == 3 { return snapshot("regranted") }
                                    if reads == 2 && fault == 4 { return snapshot("g1", "s2") }
                                    return snapshot()
                                }
                                preconditionFailure("returned a count from an incomplete or changed scope")
                            } catch let error as ProductFailure {
                                precondition(error == (fault == 3 ? .denied : fault == 4 ? .stale : .uncertain))
                                held += 1
                            }
                        }
                    }
                }
            }
        }
        precondition(pairs == 128 && repeats == 4 && held == pairs * 5)
        struct Results: Encodable {
            let cases, repeats, pathsChecked, hiddenPairs, held: Int
            let paths, causes, grouped: Score
        }
        let out = Results(cases: pairs, repeats: repeats, pathsChecked: pathsChecked,
                          hiddenPairs: pairs, held: held, paths: paths, causes: causes, grouped: grouped)
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        try FileHandle.standardOutput.write(contentsOf: encoder.encode(out))
    }
}

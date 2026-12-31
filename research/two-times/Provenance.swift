// Synthetic comparison. Only the two TokiGraph columns execute product code.
// The other columns model limited retention/selection rules, never an agent's verdict.
import Foundation

private typealias Q = EvidenceQuery
private typealias Version = Q.ArtifactVersion

private func artifact(_ id: String, _ version: String, _ owner: String, _ done: Int) -> Version {
    Version(artifactId: id, versionId: version, producerId: owner, completedOrder: done)
}

private let a = artifact("A", "v2", "fix-A", 3)
private let b = artifact("B", "v1", "fix-B", 5)
private let report = artifact("verification.md", "rev1", "check", 8)
private let authority = Q.Snapshot(scopeRef: "s", workId: "job", revision: "r1",
                                   sourceRevision: "s1", accessRevision: "g1", startId: "R")

private struct Trial {
    var used = [a, b]
    var required = [a, b]
    var started = 6
    var selected = report
    var snapshot = authority
    var lineage = "L"
    var captured = true
    var complete = true
    var active = true
    var reportAvailable = true
    var amendedPrompt = false
    var metadata = true
    var adopted = false
    var merged = true

    var recorded: Q.Provenance? {
        guard captured else { return nil }
        return Q.Provenance(snapshot: authority, lineageId: "L", inputs: used,
                            startedOrder: started, report: report)
    }

    var current: Q.Provenance? {
        guard complete && active && reportAvailable else { return nil }
        return Q.Provenance(snapshot: snapshot, lineageId: lineage, inputs: required,
                            startedOrder: started, report: selected)
    }

    // Noodle: the other stage fields are fixed. Status is ignored for definition matching.
    // Model an active amendment followed by recovery of a merging stage.
    var retainedAndMerged: Bool {
        let proposed = ["fix", amendedPrompt ? "new-check" : "check", "publish"]
        guard active, proposed.contains("check"), metadata, !adopted else { return false }
        return merged
    }

    // TAKT-inspired reader plus a caller comparing original producer order. The same
    // parent workflow may have a later completion than either child. Do not use it.
    var fixedAndOrdered: Bool {
        guard captured, reportAvailable, lineage == "L", selected == report else { return false }
        return !required.isEmpty && required.allSatisfy { $0.completedOrder < started }
    }

    func candidate() throws -> Bool {
        let t = "2026-12-31T06:00:00Z"
        let parent = Q.Edge(id: "p", source: "R", target: "T", relation: "thread", evidenceRef: "plan",
                            visible: true, validFrom: t, knownFrom: t)
        let child = Q.Edge(id: "c", source: "T", target: selected.artifactId, relation: "document",
                           evidenceRef: selected.versionId, visible: true, validFrom: t, knownFrom: t)
        let input = Q.Input(pattern: "request_documents", startId: snapshot.startId,
                            sourceRevision: snapshot.sourceRevision, validAt: t, knownAt: t,
                            coverage: complete ? "complete" : "unknown", maxDepth: 2, maxEdges: 2,
                            limit: 1, edges: reportAvailable ? [parent, child] : [parent])
        try Q.validateInput(input)
        let out = try Q.evaluate(input)
        try out.validate()
        try Q.verify(out, for: input)
        return out.coverage == "complete" && out.bindings.count == 1
    }

    func check() throws -> String {
        do {
            try Q.verifyProvenance(recorded, current: current)
            return "matched"
        } catch let error as ProductFailure {
            return error.rawValue
        }
    }
}

@main
enum Comparison {
    static func main() throws {
        var rows: [[String: String]] = []
        func run(_ name: String, _ expected: String, _ change: (inout Trial) -> Void) throws {
            var test = Trial()
            change(&test)
            let candidate = try test.candidate()
            let actual = try test.check()
            precondition(actual == expected, name)
            // Every policy receives the same scope-limited v1 candidate and completeness.
            rows.append(["case": name, "expected": expected, "candidate": String(candidate),
                         "plan": String(candidate && test.retainedAndMerged),
                         "order": String(candidate && test.fixedAndOrdered), "provenance": actual])
        }
        try run("clean", "matched") { _ in }
        try run("parallel-out-of-order", "matched") { $0.used.reverse() }
        try run("two-outputs-one-fix", "matched") {
            $0.used = [a, artifact("B", "v1", "fix-A", 3)]
            $0.required = $0.used
        }
        try run("no-merge-metadata", "matched") { $0.metadata = false }
        try run("live-session", "matched") { $0.adopted = true }
        try run("branch-pending", "matched") { $0.merged = false }
        try run("previous-verification", "stale") {
            $0.required[0] = artifact("A", "v3", "fix-again", 10)
        }
        try run("started-during-fix", "stale") { $0.started = 4 }
        try run("same-order", "stale") { $0.started = 5 }
        try run("parallel-missing", "stale") { $0.used = [a] }
        try run("parallel-extra", "stale") { $0.required = [b] }
        try run("same-name-other-version", "stale") { $0.used[0] = artifact("A", "v1", "fix-A", 3) }
        try run("same-version-other-origin", "stale") { $0.used[0] = artifact("A", "v2", "old-A", 3) }
        try run("same-report-name", "stale") { $0.selected = artifact("verification.md", "rev2", "check", 8) }
        try run("reissued-attempt", "stale") { $0.selected = artifact("verification.md", "rev1", "again", 8) }
        try run("replaced-plan", "stale") { $0.amendedPrompt = true; $0.lineage = "L2" }
        try run("revoked-regranted", "denied") {
            $0.snapshot = Q.Snapshot(scopeRef: "s", workId: "job", revision: "r1",
                                     sourceRevision: "s1", accessRevision: "g3", startId: "R")
        }
        try run("different-source", "stale") {
            $0.snapshot = Q.Snapshot(scopeRef: "s", workId: "job", revision: "r1",
                                     sourceRevision: "s2", accessRevision: "g1", startId: "R")
        }
        try run("cancelled", "uncertain") { $0.active = false }
        try run("legacy-without-record", "uncertain") { $0.captured = false }
        try run("incomplete-range", "uncertain") { $0.complete = false }
        try run("missing-report", "uncertain") { $0.reportAvailable = false }
        try run("conflicting-inputs", "invalid") { $0.used = [a, a, b] }
        try run("self-certification", "invalid") {
            $0.used[0] = artifact("A", "v2", "check", 3)
        }

        // Independent finite oracle: two distinct producers, all pairs of completion
        // positions, all start positions, four independent changes. Order comes from
        // the host ledger; the v1 timestamps remain equal throughout.
        var states = 0
        var good = 0
        for x in 1...5 {
            for y in 1...5 where x != y {
                for start in 1...6 {
                    for mask in 0..<16 {
                        var t = Trial()
                        t.started = start
                        t.used = [artifact("A", "v2", "fix-A", x), artifact("B", "v1", "fix-B", y)]
                        t.required = t.used.reversed()
                        if mask & 1 != 0 { t.required[1] = artifact("A", "v3", "fix-A", x) }
                        if mask & 2 != 0 { t.used.removeLast() }
                        if mask & 4 != 0 { t.lineage = "other" }
                        if mask & 8 != 0 {
                            t.snapshot = Q.Snapshot(scopeRef: "s", workId: "job", revision: "r1",
                                                    sourceRevision: "s1", accessRevision: "g3", startId: "R")
                        }
                        let ok = mask == 0 && start > max(x, y)
                        let result = try t.check()
                        precondition((result == "matched") == ok)
                        states += 1
                        if ok { good += 1 }
                    }
                }
            }
        }
        let data = try JSONSerialization.data(withJSONObject: ["cases": rows, "states": states,
                                                               "eligible": good], options: [.sortedKeys])
        try FileHandle.standardOutput.write(contentsOf: data)
    }
}

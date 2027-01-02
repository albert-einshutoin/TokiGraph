import XCTest
@testable import TokiGraph

final class OccurrenceTests: XCTestCase {
    private typealias Q = EvidenceQuery
    private let first = Q.Occurrence(causeId: "c", versionId: "1", occurrenceId: "a")
    private let next = Q.Occurrence(causeId: "c", versionId: "1", occurrenceId: "b")
    private let start = "2026-12-31T14:58:00Z"
    private let cut = "2026-12-31T15:04:00Z"

    private func snapshot(_ access: String = "g1", source: String = "s", root: String = "R") -> Q.Snapshot {
        Q.Snapshot(scopeRef: "scope", workId: "job", revision: "r",
                   sourceRevision: source, accessRevision: access, startId: root)
    }

    private func input() -> Q.Input {
        let parent = Q.Edge(id: "p", source: "R", target: "T", relation: "thread",
                            evidenceRef: "thread", visible: true, validFrom: start, knownFrom: start)
        let docs = ["a", "b", "c"].map {
            Q.Edge(id: $0, source: "T", target: "report", relation: "document",
                   evidenceRef: "ref-" + $0, visible: true, validFrom: start, knownFrom: start)
        }
        return Q.Input(pattern: "request_documents", startId: "R", sourceRevision: "s",
                       validAt: start, knownAt: start, coverage: "complete", maxDepth: 2,
                       maxEdges: 4, limit: 3, edges: [parent] + docs)
    }

    private func group(_ input: Q.Input, _ ids: [String: Q.Occurrence]) throws -> [Q.Occurrence: [Q.Binding]] {
        try Q.occurrences(input, byDocumentEdge: ids, snapshot: snapshot(), currentSnapshot: { self.snapshot() })
    }

    func testRepeatedObservationsRetainAllPathsAndLaterCorrectionReplacesOnlyItsOwnEvidence() throws {
        var q = input()
        q.edges[2].knownTo = cut
        q.edges[3].knownFrom = cut
        let earlier = try group(q, ["a": first, "b": first])
        XCTAssertEqual(earlier.count, 1)
        XCTAssertEqual(earlier[first]?.map(\.evidenceRefs), [["thread", "ref-a"], ["thread", "ref-b"]])
        q.knownAt = cut
        let later = try group(q, ["a": first, "c": next])
        XCTAssertEqual(later.count, 2)
        XCTAssertEqual(later[first]?.map(\.edgeIds), [["p", "a"]])
        XCTAssertEqual(later[next]?.map(\.edgeIds), [["p", "c"]])
        q.edges[3].validTo = cut
        q.validAt = cut
        XCTAssertEqual(try group(q, ["a": first]).count, 1)
    }

    func testRevocationOverridesTraversalAndAssignmentFailures() {
        let valid = ["a": first, "b": first, "c": next]
        let bad = Q.Occurrence(causeId: "", versionId: "1", occurrenceId: "a")
        var partial = input()
        partial.limit = 1
        for (q, ids) in [(partial, valid), (input(), [:]), (input(), ["a": bad, "b": first, "c": next])] {
            var reads = 0
            XCTAssertThrowsError(try Q.occurrences(q, byDocumentEdge: ids, snapshot: snapshot()) {
                reads += 1
                return self.snapshot(reads == 1 ? "g1" : "revoked")
            }) { XCTAssertEqual($0 as? ProductFailure, .denied) }
            XCTAssertEqual(reads, 2)
        }
    }

    func testContextUsesOnlyActiveVisiblePathsInsteadOfAllSuppliedEdges() throws {
        var q = input()
        q.edges[2].knownFrom = cut
        q.edges[3].visible = false
        q.edges.append(Q.Edge(id: "x", source: "elsewhere", target: "doc", relation: "document",
                              evidenceRef: "unrelated", visible: true, validFrom: start, knownFrom: start))
        q.edges.append(Q.Edge(id: "y", source: "R", target: "private", relation: "thread",
                              evidenceRef: "hidden-parent", visible: false, validFrom: start, knownFrom: start))
        q.edges.append(Q.Edge(id: "z", source: "private", target: "doc", relation: "document",
                              evidenceRef: "hidden-doc", visible: true, validFrom: start, knownFrom: start))
        q.maxEdges = 7
        let output = try Q.evaluate(q)
        XCTAssertEqual(q.edges.count, 7)
        XCTAssertEqual(output.coverage, "complete")
        XCTAssertEqual(output.bindings.count, 1)
        XCTAssertEqual(output.bindings[0].edgeIds, ["p", "a"])
        XCTAssertEqual(output.bindings[0].evidenceRefs, ["thread", "ref-a"])
        XCTAssertEqual(Set(output.bindings.flatMap(\.edgeIds)), ["p", "a"])
    }

    func testIdenticalOccurrenceNamesInOtherCausesOrVersionsStaySeparate() throws {
        let v2 = Q.Occurrence(causeId: "c", versionId: "2", occurrenceId: "a")
        let other = Q.Occurrence(causeId: "d", versionId: "1", occurrenceId: "a")
        let groups = try group(input(), ["a": first, "b": v2, "c": other])
        XCTAssertEqual(Set(groups.keys), [first, v2, other])
    }

    func testHiddenEdgesDoNotConsumeVisitsOrRequireAssignments() throws {
        var q = input()
        q.maxEdges = 2
        q.edges[1].visible = false
        q.edges[2].visible = false
        let secret = Q.Occurrence(causeId: "invalid value", versionId: "1", occurrenceId: "x")
        let publicOnly = try group(q, ["a": secret, "c": first])
        q.edges.removeSubrange(1...2)
        XCTAssertEqual(try group(q, ["c": first]), publicOnly)
        q.edges[0].visible = false
        XCTAssertTrue(try group(q, [:]).isEmpty)
    }

    func testPartialUnassignedOrInvalidEvidenceCannotReturnCounts() {
        let ids = ["a": first, "b": first, "c": next]
        for change: (inout Q.Input) -> Void in [
            { $0.coverage = "unknown" }, { $0.coverage = "partial" }, { $0.limit = 1 },
            { $0.maxDepth = 1 }, { $0.maxEdges = 3 }
        ] {
            var q = input()
            change(&q)
            XCTAssertThrowsError(try group(q, ids)) { XCTAssertEqual($0 as? ProductFailure, .uncertain) }
        }
        XCTAssertThrowsError(try group(input(), ["a": first, "b": first])) {
            XCTAssertEqual($0 as? ProductFailure, .uncertain)
        }
        let bad = Q.Occurrence(causeId: "c", versionId: "", occurrenceId: "a")
        XCTAssertThrowsError(try group(input(), ["a": first, "b": first, "c": bad])) {
            XCTAssertEqual($0 as? ProductFailure, .invalid)
        }
    }

    func testRejectMismatchedProjectionAndRecheckAfterRegrantOrRevisionChange() {
        let ids = ["a": first, "b": first, "c": next]
        for (changed, failure) in [(snapshot("g3"), ProductFailure.denied),
                                   (snapshot(source: "s2"), .stale), (snapshot(root: "X"), .denied)] {
            for changeAt in 1...2 {
                var reads = 0
                XCTAssertThrowsError(try Q.occurrences(input(), byDocumentEdge: ids, snapshot: snapshot()) {
                    reads += 1
                    return reads == changeAt ? changed : self.snapshot()
                }) { XCTAssertEqual($0 as? ProductFailure, failure) }
                XCTAssertEqual(reads, changeAt)
            }
        }
        var q = input()
        q.startId = "X"
        XCTAssertThrowsError(try group(q, ids)) { XCTAssertEqual($0 as? ProductFailure, .denied) }
        q = input()
        q.sourceRevision = "s2"
        XCTAssertThrowsError(try group(q, ids)) { XCTAssertEqual($0 as? ProductFailure, .stale) }
    }

    func testUnreadableSnapshotDoesNotReturnResultsAndFreshProjectionCanResume() throws {
        var q = input()
        q.edges[3].visible = false
        q.sourceRevision = "s2"
        let fresh = snapshot("g3", source: "s2")
        let ids = ["a": first, "b": first]
        var reads = 0
        XCTAssertThrowsError(try Q.occurrences(q, byDocumentEdge: ids, snapshot: fresh) {
            reads += 1
            guard reads == 1 else { throw ProductFailure.unavailable }
            return fresh
        }) { XCTAssertEqual($0 as? ProductFailure, .unavailable) }
        let result = try Q.occurrences(q, byDocumentEdge: ids, snapshot: fresh) { fresh }
        XCTAssertEqual(result.count, 1)
        XCTAssertEqual(result[first]?.count, 2)
    }
}

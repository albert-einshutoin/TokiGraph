import XCTest
@testable import TokiGraph

final class TemporalIndexTests: XCTestCase {
    private typealias Q = EvidenceQuery
    private let early = "2026-12-23T05:58:00Z"
    private let now = "2026-12-23T06:00:00Z"
    private let cut = "2026-12-23T06:04:00Z"

    private func edge(_ id: String, _ from: String, _ to: String,
                      hidden: Bool = false, doc: Bool = false) -> Q.Edge {
        Q.Edge(id: id, source: from, target: to, relation: doc ? "document" : "thread",
               evidenceRef: "ref-" + id, visible: !hidden, validFrom: early, knownFrom: early)
    }

    private func snap(_ root: String = "R", grant: String = "g", revision: String = "v") -> Q.Snapshot {
        Q.Snapshot(scopeRef: "s", workId: "work", revision: "r", sourceRevision: revision,
                   accessRevision: grant, startId: root)
    }

    private func header(_ root: String = "R") -> Q.Input {
        Q.Input(pattern: "request_documents", startId: root, sourceRevision: "v", validAt: now,
                knownAt: now, coverage: "complete", maxDepth: 2, maxEdges: 64, limit: 20, edges: [])
    }

    private func index(_ rows: [Q.Edge], root: String = "R", reverse: Bool = false) throws -> Q.PathIndex {
        try Q.PathIndex(header(root), edges: rows, direction: reverse ? .reverse : .forward,
                        snapshot: snap(root)) { self.snap(root) }
    }

    private func fails<T>(_ error: ProductFailure, _ action: @autoclosure () throws -> T,
                          file: StaticString = #filePath, line: UInt = #line) {
        XCTAssertThrowsError(try action(), file: file, line: line) {
            XCTAssertEqual($0 as? ProductFailure, error, file: file, line: line)
        }
    }

    func testHistoryRestoresCorrectionAtTheObservationCutAndExpiryAtTheValidCut() throws {
        var input = header()
        var old = edge("old", "T", "quote", doc: true)
        var new = edge("new", "T", "quote", doc: true)
        old.knownTo = cut
        new.knownFrom = cut
        new.validTo = cut
        input.edges = [edge("p", "R", "T"), old, new, edge("x", "T", "private", hidden: true, doc: true)]
        let changed = try Q.changes(input, validAt: now, knownAt: cut, snapshot: snap()) { self.snap() }
        XCTAssertEqual(changed.removed.map(\.edgeIds), [["p", "old"]])
        XCTAssertEqual(changed.added.map(\.evidenceRefs), [["ref-p", "ref-new"]])
        XCTAssertEqual(changed.affectedTargets, ["quote"])
        input.knownAt = cut
        let inverse = try Q.changes(input, validAt: now, knownAt: now, snapshot: snap()) { self.snap() }
        XCTAssertEqual(inverse.added, changed.removed)
        XCTAssertEqual(inverse.removed, changed.added)
        let expiry = try Q.changes(input, validAt: cut, knownAt: cut, snapshot: snap()) { self.snap() }
        XCTAssertEqual(expiry.removed, changed.added)
        XCTAssertTrue(expiry.added.isEmpty)
        fails(.invalid, try Q.changes(input, validAt: "bad", knownAt: now, snapshot: snap()) { self.snap() })
    }

    func testPartialResponseOnEitherSideNeverClaimsLossAndRegrantBlocksDiff() {
        var input = header()
        var late = edge("b", "T", "late", doc: true)
        late.knownFrom = cut
        input.edges = [edge("p", "R", "T"), edge("a", "T", "doc", doc: true), late]
        input.limit = 1
        fails(.uncertain, try Q.changes(input, validAt: now, knownAt: cut, snapshot: snap()) { self.snap() })
        input.knownAt = cut
        fails(.uncertain, try Q.changes(input, validAt: now, knownAt: now, snapshot: snap()) { self.snap() })
        input.limit = 2
        var reads = 0
        fails(.denied, try Q.changes(input, validAt: now, knownAt: now, snapshot: snap()) {
            reads += 1
            return self.snap(grant: reads == 1 ? "g" : "regrant")
        })
        input.coverage = "unknown"
        fails(.uncertain, try Q.changes(input, validAt: now, knownAt: now, snapshot: snap()) { self.snap() })
    }

    func testIndexedDocumentsMatchAllV1OrdersBudgetsAndTimes() throws {
        var delayed = edge("late", "R", "T")
        delayed.knownFrom = cut
        let rows = [delayed, edge("p", "R", "T"), edge("q", "R", "U"), edge("c", "T", "same", doc: true),
                    edge("a", "U", "same", doc: true), edge("b", "T", "other", doc: true),
                    edge("x", "T", "secret", hidden: true, doc: true), edge("r", "T", "R", doc: true)]
        let stored = try index(rows.reversed())
        for k in [now, cut] {
            for budget in 1...11 {
                for limit in 1...6 {
                    var input = header()
                    input.maxEdges = budget
                    input.limit = limit
                    input.knownAt = k
                    let result = try stored.documents(input) { self.snap() }
                    input.edges = rows
                    XCTAssertEqual(result, try Q.evaluate(input))
                }
            }
        }
    }

    func testShortestWitnessIsDeterministicAndHasDirectionalEvidence() throws {
        var late = edge("short", "R", "D", doc: true)
        late.knownFrom = cut
        let rows = [edge("z", "R", "T"), edge("a", "R", "A"), edge("b", "A", "B"),
                    edge("c", "T", "B"), edge("cycle", "B", "R"), edge("d", "B", "D", doc: true),
                    edge("hidden", "R", "D", hidden: true), late]
        let idx = try index(rows)
        func path(_ target: String?, depth: Int = 4, visits: Int = 8, limit: Int = 10,
                  after: Bool = false) throws -> [Q.PathIndex.Path] {
            try idx.paths(to: target, validAt: now, knownAt: after ? cut : now,
                          maxDepth: depth, maxVisits: visits, limit: limit) { self.snap() }
        }
        XCTAssertEqual(try path("D").first?.edgeIds, ["a", "b", "d"])
        XCTAssertEqual(try path(nil).map(\.nodes), [["R", "A"], ["R", "T"], ["R", "A", "B"], ["R", "A", "B", "D"]])
        XCTAssertEqual(try path("D", visits: 2, after: true).first?.edgeIds, ["short"])
        XCTAssertTrue(try path("D", depth: 2).isEmpty)
        XCTAssertEqual(try path("R").first?.edgeIds, [])
        fails(.limit, try path("D", visits: 1, after: true))
        fails(.limit, try path(nil, limit: 3))
        fails(.limit, try path(nil, depth: 5))
        fails(.limit, try path(nil, visits: 10_001))
        let inverse = try index(rows.reversed(), root: "D", reverse: true)
        let witness = try inverse.paths(to: "R", validAt: now, knownAt: now, maxDepth: 4,
                                        maxVisits: 10, limit: 1) { self.snap("D") }
        XCTAssertEqual(witness.first?.nodes, ["D", "B", "A", "R"])
        XCTAssertEqual(witness.first?.evidenceRefs, ["ref-d", "ref-b", "ref-a"])
        fails(.unsupported, try inverse.documents(header("D")) { self.snap("D") })
    }

    func testStaleCachedProjectionAndAuthorityChangesAreRejected() throws {
        let rows = [edge("a", "R", "T"), edge("b", "T", "D", doc: true)]
        let idx = try index(rows)
        fails(.denied, try idx.documents(header("X")) { self.snap() })
        fails(.stale, try idx.documents(header()) { self.snap(revision: "s2") })
        for count in 1...2 {
            var reads = 0
            func current() -> Q.Snapshot {
                reads += 1
                return snap(grant: reads == count ? "other" : "g")
            }
            fails(.denied, try idx.paths(to: "D", validAt: now, knownAt: now,
                                        maxDepth: 2, maxVisits: 2, limit: 1, currentSnapshot: current))
            reads = 0
            fails(.denied, try idx.documents(header(), currentSnapshot: current))
            reads = 0
            fails(.denied, try Q.PathIndex(header(), edges: rows, direction: .forward, snapshot: snap(),
                                          currentSnapshot: current))
        }
        var fresh = header()
        fresh.sourceRevision = "s2"
        let next = snap(grant: "regrant", revision: "s2")
        let rebuilt = try Q.PathIndex(fresh, edges: [rows[0]], direction: .forward,
                                      snapshot: next) { next }
        XCTAssertTrue(try rebuilt.documents(fresh) { next }.bindings.isEmpty)
        fails(.unavailable, try idx.documents(header()) { throw ProductFailure.unavailable })
    }

    func testMalformedOrIncompleteProjectionNeverBuilds() {
        var e = edge("e", "A", "T", hidden: true)
        fails(.invalid, try index([e, e]))
        e.knownTo = early
        fails(.invalid, try index([e]))
        var q = header()
        q.coverage = "partial"
        fails(.uncertain, try Q.PathIndex(q, edges: [], direction: .forward, snapshot: snap()) { self.snap() })
        q = header()
        q.sourceRevision = "other"
        fails(.stale, try Q.PathIndex(q, edges: [], direction: .forward, snapshot: snap()) { self.snap() })
    }

    func testRevocationAlsoSuppressesThePreviousTraversalFailure() throws {
        var reads = 0
        func revoke() -> Q.Snapshot {
            reads += 1
            return snap(grant: reads == 1 ? "g" : "changed")
        }
        var q = header()
        q.edges = [edge("p", "R", "T"), edge("d", "T", "D", doc: true)]
        q.maxEdges = 1
        let idx = try index(q.edges)
        fails(.denied, try idx.paths(to: "D", validAt: now, knownAt: now, maxDepth: 2,
                                    maxVisits: 1, limit: 1, currentSnapshot: revoke))
        reads = 0
        fails(.denied, try Q.changes(q, validAt: now, knownAt: cut, snapshot: snap(), currentSnapshot: revoke))
    }
}

import XCTest
@testable import TokiGraph

final class EvidencePairTests: XCTestCase {
    private typealias Q = EvidenceQuery
    private let at = "2026-12-23T06:00:00Z"
    private let cut = "2026-12-23T06:04:00Z"

    private func edge(_ id: String, _ source: String, _ target: String) -> Q.Edge {
        Q.Edge(id: id, source: source, target: target, relation: source == "R" ? "thread" : "document",
               evidenceRef: "ref-\(id)", visible: true, validFrom: at, knownFrom: at)
    }

    private func input(_ edges: [Q.Edge]) -> Q.Input {
        Q.Input(pattern: "request_documents", startId: "R", sourceRevision: "r1", validAt: at,
                knownAt: at, coverage: "complete", maxDepth: 2, maxEdges: 1024, limit: 64, edges: edges)
    }

    private let fixed = Q.Snapshot(scopeRef: "s", workId: "w", revision: "r",
                                   sourceRevision: "r1", accessRevision: "acl1", startId: "R")

    private func collectFixed(_ q: Q.Input, visibleEdges: [Q.Edge], maxPages: Int, maxVisits: Int,
                              query: (Q.Input) throws -> Q.Output) throws -> [Q.Binding] {
        try Q.collect(q, visibleEdges: visibleEdges, maxPages: maxPages, maxVisits: maxVisits,
                      snapshot: fixed, currentSnapshot: { fixed }, query: query)
    }

    func testCollectBindsAuthorizedRootBeforeAnyExchange() throws {
        var header = input([])
        XCTAssertNotEqual(fixed.workId, header.startId)
        var calls = 0
        func collectFor(_ root: String) throws -> [Q.Binding] {
            header.startId = root
            var parent = edge("p", "R", "T")
            parent.source = root
            return try collectFixed(header, visibleEdges: [parent, edge("c", "T", "D")],
                                    maxPages: 1, maxVisits: 2) { page in
                calls += 1
                return try Q.evaluate(page)
            }
        }
        for other in ["B", "r", fixed.workId] {
            XCTAssertThrowsError(try collectFor(other)) {
                XCTAssertEqual($0 as? ProductFailure, .denied)
            }
        }
        XCTAssertEqual(calls, 0)
        XCTAssertEqual(try collectFor("R").map(\.targetId), ["D"])
        XCTAssertEqual(calls, 1)
    }

    func testSnapshotChangeBeforeEachPageAndBeforeReturn() throws {
        var q = input([])
        q.limit = 1
        let rows = [edge("a", "R", "T"), edge("b", "T", "D"), edge("c", "T", "E")]
        let changes: [(Q.Snapshot, ProductFailure)] = [
            (.init(scopeRef: "other", workId: "w", revision: "r", sourceRevision: "r1", accessRevision: "acl1", startId: "R"), .denied),
            (.init(scopeRef: "s", workId: "w", revision: "r", sourceRevision: "r1", accessRevision: "acl1", startId: "B"), .denied),
            (.init(scopeRef: "s", workId: "w", revision: "r", sourceRevision: "r1", accessRevision: "acl1", startId: ""), .invalid),
            (.init(scopeRef: "s", workId: "other", revision: "r", sourceRevision: "r1", accessRevision: "acl1", startId: "R"), .denied),
            (.init(scopeRef: "s", workId: "w", revision: "r", sourceRevision: "r1", accessRevision: "acl3", startId: "R"), .denied),
            (.init(scopeRef: "s", workId: "w", revision: "r2", sourceRevision: "r1", accessRevision: "acl1", startId: "R"), .stale),
            (.init(scopeRef: "s", workId: "w", revision: "r", sourceRevision: "r2", accessRevision: "acl1", startId: "R"), .stale),
            (.init(scopeRef: "s", workId: "w", revision: "r", sourceRevision: "r1", accessRevision: "", startId: "R"), .invalid)
        ]
        for (changed, failure) in changes {
            for after in 0...2 {
                var calls = 0
                XCTAssertThrowsError(try Q.collect(q, visibleEdges: rows, maxPages: 2, maxVisits: 4,
                    snapshot: fixed, currentSnapshot: { calls == after ? changed : self.fixed }) { page in
                        calls += 1
                        return try Q.evaluate(page)
                    }) { XCTAssertEqual($0 as? ProductFailure, failure) }
                XCTAssertEqual(calls, after)
            }
        }
    }

    func testSnapshotReadFailureOrUnboundSourceStopsCollection() throws {
        var q = input([])
        var checks = 0
        func read() throws -> Q.Snapshot {
            checks += 1
            if checks == 2 { throw ProductFailure.unavailable }
            return fixed
        }
        XCTAssertThrowsError(try Q.collect(q, visibleEdges: [], maxPages: 1, maxVisits: 1,
            snapshot: fixed, currentSnapshot: read, query: Q.evaluate)) {
            XCTAssertEqual($0 as? ProductFailure, .unavailable)
        }
        XCTAssertEqual(checks, 2)
        q.sourceRevision = "other"
        XCTAssertThrowsError(try Q.collect(q, visibleEdges: [], maxPages: 1, maxVisits: 1,
            snapshot: fixed, currentSnapshot: read, query: Q.evaluate)) {
            XCTAssertEqual($0 as? ProductFailure, .stale)
        }
        XCTAssertEqual(checks, 2)
    }

    func testCollectBeyondOneFrameAndPreflight() throws {
        let rows = [edge("root", "R", "A")] + (0..<1024).map { edge("d\($0)", "A", "D") }
        XCTAssertThrowsError(try Q.validateInput(input(rows)))
        XCTAssertEqual(try Q.evaluate(input(Array(rows.prefix(1024)))).reason, "result_limit")
        var calls = 0
        func run(_ pages: Int, _ visits: Int) throws -> [Q.Binding] {
            try collectFixed(input([]), visibleEdges: rows, maxPages: pages, maxVisits: visits) { q in
                calls += 1
                return try ProductPort<Q>().call(q, context: ProductContext(
                    requestId: "p\(calls)", scopeRef: "s", workId: "w", revision: "r"))
            }
        }
        XCTAssertThrowsError(try run(15, 1040))
        XCTAssertThrowsError(try run(16, 1039))
        XCTAssertEqual(calls, 0)
        let found = try run(16, 1040)
        XCTAssertEqual(calls, 16)
        XCTAssertEqual(found.map { $0.edgeIds[1] }, rows.dropFirst().map(\.id).sorted())
        XCTAssertEqual(found.map { $0.evidenceRefs[1] }, found.map { "ref-" + $0.edgeIds[1] })
    }

    func testCollectOrderWithParallelParentsAndTimeBoundaries() throws {
        var rows = [edge("a", "R", "A"), edge("b", "R", "T"), edge("c", "R", "A"),
                    edge("d", "A", "D"), edge("e", "A", "D"), edge("f", "T", "D"),
                    edge("g", "A", "R"), edge("h", "A", "A"), edge("i", "R", "R")]
        rows[3].knownFrom = cut
        rows[5].validTo = cut
        for now in [at, cut] {
            var header = input([])
            header.knownAt = now
            header.validAt = now
            var full = header
            full.edges = rows
            let reference = try Q.evaluate(full)
            for width in [2, 3, 8, 1024] {
                for limit in [1, 2, 64] {
                    header.maxEdges = width
                    header.limit = limit
                    let result = try collectFixed(header, visibleEdges: rows.reversed(), maxPages: 16,
                                               maxVisits: 32, query: Q.evaluate)
                    XCTAssertEqual(result, reference.bindings)
                }
            }
        }
    }

    func testCollectRejectsUntrustedRangeAndInterruptedReplies() throws {
        var header = input([])
        header.limit = 1
        let rows = [edge("a", "R", "A"), edge("b", "A", "D"), edge("c", "A", "E")]
        var invalid = edge("z", "unused", "F")
        invalid.validTo = at
        var hidden = invalid
        hidden.validTo = nil
        hidden.visible = false
        for extra in [invalid, hidden, rows[0]] {
            XCTAssertThrowsError(try collectFixed(header, visibleEdges: rows + [extra], maxPages: 2,
                                               maxVisits: 4) { _ in XCTFail(); throw ProductFailure.invalid })
        }
        for status in ["unknown", "partial"] {
            var q = header
            q.coverage = status
            XCTAssertThrowsError(try collectFixed(q, visibleEdges: rows, maxPages: 2,
                                               maxVisits: 4, query: Q.evaluate))
        }
        for failure in [ProductFailure.stale, .denied, .unavailable] {
            var calls = 0
            XCTAssertThrowsError(try collectFixed(header, visibleEdges: rows, maxPages: 2, maxVisits: 4) { q in
                calls += 1
                var output = try Q.evaluate(q)
                if calls == 2 {
                    if failure == .stale { output.sourceRevision = "other" }
                    else if failure == .denied { output.bindings = [] }
                    else { throw failure }
                }
                return output
            }) { XCTAssertEqual($0 as? ProductFailure, failure) }
            XCTAssertEqual(calls, 2)
        }
        XCTAssertEqual(try collectFixed(header, visibleEdges: [], maxPages: 1,
                                     maxVisits: 1, query: Q.evaluate), [])
    }

    func testCoversChecksRequiredTargetsInsteadOfPathCount() throws {
        let required = ["A", "B"]
        var q = input([edge("p", "R", "T"), edge("a", "T", "A")])
        XCTAssertFalse(try Q.covers(q, required: required))
        q.edges += [edge("b", "T", "A"), edge("c", "T", "C"), edge("d", "unrelated", "B")]
        XCTAssertFalse(try Q.covers(q, required: required))
        XCTAssertFalse(try Q.covers(q, required: ["T"]))
        XCTAssertFalse(try Q.covers(q, required: ["ref-a"]))
        q.edges.append(edge("e", "T", "B"))
        XCTAssertTrue(try Q.covers(q, required: required.reversed()))
        q.edges.reverse()
        XCTAssertTrue(try Q.covers(q, required: ["B"]))
        XCTAssertFalse(try Q.covers(q, required: ["b"]))
    }

    func testCoversRequiresCurrentVisibleParentsAndDocumentsAtBothTimes() throws {
        let required = ["A", "B"]
        let rows = [edge("p", "R", "T"), edge("a", "T", "A"),
                    edge("q", "R", "U"), edge("b", "U", "B")]
        for i in [2, 3] {
            var q = input(rows)
            q.edges[i].visible = false
            XCTAssertFalse(try Q.covers(q, required: required))
            XCTAssertTrue(try Q.covers(q, required: ["A"]))
            q.edges.remove(at: i)
            XCTAssertFalse(try Q.covers(q, required: required))

            for (from, to, instant) in [(\Q.Edge.validFrom, \Q.Edge.validTo, \Q.Input.validAt),
                                        (\Q.Edge.knownFrom, \Q.Edge.knownTo, \Q.Input.knownAt)] {
                q = input(rows)
                q.edges[i][keyPath: from] = cut
                XCTAssertFalse(try Q.covers(q, required: required))
                q[keyPath: instant] = cut
                XCTAssertTrue(try Q.covers(q, required: required))

                q = input(rows)
                q.edges[i][keyPath: to] = cut
                XCTAssertTrue(try Q.covers(q, required: required))
                q[keyPath: instant] = cut
                XCTAssertFalse(try Q.covers(q, required: required))
            }
        }
    }

    func testCoversRejectsIncompleteSearchEvenWhenThePrefixContainsAllRequirements() throws {
        let required = ["A", "B"]
        var q = input([edge("p", "R", "T"), edge("a", "T", "A"), edge("b", "T", "B")])
        q.limit = 2
        q.maxEdges = 3
        XCTAssertTrue(try Q.covers(q, required: required))
        q.edges.append(edge("z", "T", "extra"))
        XCTAssertFalse(try Q.covers(q, required: required))
        q.maxEdges = 4
        XCTAssertFalse(try Q.covers(q, required: required))
        q.edges[3].visible = false
        q.maxEdges = 3
        XCTAssertTrue(try Q.covers(q, required: required))
        for status in ["partial", "unknown"] {
            q.coverage = status
            XCTAssertFalse(try Q.covers(q, required: required))
        }
        q.coverage = "complete"
        q.maxDepth = 1
        XCTAssertFalse(try Q.covers(q, required: required))
    }

    func testCoversValidatesRequirementsAndHistoryBeforeAnswering() throws {
        var q = input([])
        for ids in [[], ["A", "A"], [""], ["bad id"], [String(repeating: "x", count: 257)]] {
            XCTAssertThrowsError(try Q.covers(q, required: ids)) { XCTAssertEqual($0 as? ProductFailure, .invalid) }
        }
        let ids = (0..<1025).map { "d\($0)" }
        XCTAssertThrowsError(try Q.covers(q, required: ids)) { XCTAssertEqual($0 as? ProductFailure, .limit) }
        q.edges = [edge("p", "R", "T")] + ids.prefix(64).map { edge($0, "T", $0) }
        XCTAssertTrue(try Q.covers(q, required: Array(ids.prefix(64))))
        XCTAssertFalse(try Q.covers(q, required: Array(ids.prefix(65))))
        XCTAssertFalse(try Q.covers(q, required: Array(ids.prefix(1024))))
        q.coverage = "unknown"
        q.edges.append(q.edges[0])
        XCTAssertThrowsError(try Q.covers(q, required: ["absent"])) { XCTAssertEqual($0 as? ProductFailure, .invalid) }
        q.edges.removeLast()
        q.knownAt = "bad"
        XCTAssertThrowsError(try Q.covers(q, required: ["absent"])) { XCTAssertEqual($0 as? ProductFailure, .invalid) }
    }

    func testCurrentRevisionRequiresFreshSourcesAndCompleteVisibleEvidence() throws {
        let ids = ["A", "B"]
        let saved = input([edge("p", "R", "T"), edge("a", "T", "A"), edge("b", "T", "B")])
        XCTAssertTrue(try Q.covers(saved, required: ids))
        XCTAssertFalse(try Q.covers(saved, required: ids, currentRevision: "r2"))
        XCTAssertFalse(try Q.covers(saved, required: ids, currentRevision: "R1"))

        var current = saved
        current.sourceRevision = "r2"
        current.edges[2].evidenceRef = "replacement"
        XCTAssertFalse(try Q.covers(current, required: ids, currentRevision: "r1"))
        XCTAssertTrue(try Q.covers(current, required: ids, currentRevision: "r2"))
        XCTAssertFalse(try Q.covers(current, required: ["A", "C"], currentRevision: "r2"))
        current.coverage = "unknown"
        XCTAssertFalse(try Q.covers(current, required: ids, currentRevision: "r2"))
        current.coverage = "complete"
        current.edges[2].visible = false
        XCTAssertFalse(try Q.covers(current, required: ids, currentRevision: "r2"))
    }

    func testCurrentRevisionDoesNotAuthorizeReusingSavedProofsOrAccess() throws {
        let saved = input([edge("p", "R", "T"), edge("a", "T", "A")])
        let reply = try Q.evaluate(saved)
        var fresh = saved
        fresh.edges[1].evidenceRef = "different"
        // The host mistakenly reused the same source revision. Check the actual reply too.
        XCTAssertTrue(try Q.covers(fresh, required: ["A"], currentRevision: fixed.sourceRevision))
        XCTAssertThrowsError(try Q.verify(reply, for: fresh)) {
            XCTAssertEqual($0 as? ProductFailure, .denied)
        }
        let regrant = Q.Snapshot(scopeRef: "s", workId: "w", revision: "r",
                                 sourceRevision: "r1", accessRevision: "acl2", startId: "R")
        XCTAssertThrowsError(try fixed.check(regrant)) {
            XCTAssertEqual($0 as? ProductFailure, .denied)
        }
    }

    func testCurrentRevisionValidatesBothVersionsAndRejectsMalformedStaleInputs() throws {
        var q = input([edge("p", "R", "T"), edge("a", "T", "A")])
        for revision in ["", "r 2", "版", String(repeating: "r", count: 257)] {
            XCTAssertThrowsError(try Q.covers(q, required: ["A"], currentRevision: revision)) {
                XCTAssertEqual($0 as? ProductFailure, .invalid)
            }
        }
        let longest = String(repeating: "r", count: 256)
        q.sourceRevision = longest
        XCTAssertTrue(try Q.covers(q, required: ["A"], currentRevision: longest))
        XCTAssertThrowsError(try Q.covers(q, required: [], currentRevision: "r2")) {
            XCTAssertEqual($0 as? ProductFailure, .invalid)
        }
        q.sourceRevision = ""
        XCTAssertThrowsError(try Q.covers(q, required: ["A"], currentRevision: "r2")) {
            XCTAssertEqual($0 as? ProductFailure, .invalid)
        }
        q.sourceRevision = "r1"
        q.edges.append(q.edges[0])
        XCTAssertThrowsError(try Q.covers(q, required: ["A"], currentRevision: "r2")) {
            XCTAssertEqual($0 as? ProductFailure, .invalid)
        }
    }

    func testConformanceInBothPositions() throws {
        struct Fixture: Decodable {
            let name: String
            let input: Q.Input
            let output: Q.Output?
            let error: ProductFailure?
        }
        let root = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
            .deletingLastPathComponent().deletingLastPathComponent()
        let data = try Data(contentsOf: root.appendingPathComponent("contracts/v1/cases.json"))
        for f in try JSONDecoder().decode([Fixture].self, from: data) {
            if let error = f.error {
                XCTAssertThrowsError(try Q.evaluatePair(f.input, knownAt: cut), f.name) {
                    XCTAssertEqual($0 as? ProductFailure, error)
                }
            } else {
                let (a, b) = try Q.evaluatePair(f.input, knownAt: f.input.knownAt)
                XCTAssertEqual(a, f.output, f.name)
                XCTAssertEqual(b, f.output, f.name)
            }
        }
    }

    func testHalfOpenCorrectionAndCallerOrder() throws {
        var old = edge("b", "T", "D"), new = edge("c", "T", "D")
        old.knownTo = cut
        new.knownFrom = cut
        var expired = edge("d", "T", "other")
        expired.validFrom = "2026-12-23T05:58:00Z"
        expired.validTo = at
        var q = input([new, expired, old, edge("a", "R", "T")])
        q.maxEdges = 4
        q.limit = 1
        let (a, b) = try Q.evaluatePair(q, knownAt: cut)
        XCTAssertEqual(a.bindings.map(\.evidenceRefs), [["ref-a", "ref-b"]])
        XCTAssertEqual(b.bindings.map(\.evidenceRefs), [["ref-a", "ref-c"]])
        XCTAssertEqual([a.coverage, b.coverage], ["complete", "complete"])
        q.knownAt = cut
        let reversed = try Q.evaluatePair(q, knownAt: at)
        XCTAssertEqual(reversed.0, b)
        XCTAssertEqual(reversed.1, a)
    }

    func testIndependentBudgetsAndProjection() throws {
        var late = edge("b", "R", "B"), hidden = edge("0", "R", "H")
        late.knownFrom = cut
        hidden.visible = false
        var q = input([edge("d", "B", "D"), late, edge("c", "A", "D"), edge("a", "R", "A")])
        q.maxEdges = 3
        let (first, second) = try Q.evaluatePair(q, knownAt: cut)
        XCTAssertEqual(first.coverage, "complete")
        XCTAssertEqual(first.bindings.map(\.edgeIds), [["a", "c"]])
        XCTAssertEqual(second.reason, "edge_limit")
        XCTAssertEqual(second.bindings.map(\.edgeIds), [["b", "d"]])
        q.edges.append(hidden)
        let projected = try Q.evaluatePair(q, knownAt: cut)
        XCTAssertEqual(projected.0, first)
        XCTAssertEqual(projected.1, second)
        q.maxEdges = 4
        q.limit = 1
        let capped = try Q.evaluatePair(q, knownAt: cut)
        XCTAssertEqual(capped.0, first)
        XCTAssertEqual(capped.1.reason, "result_limit")
        q.limit = 2
        XCTAssertEqual(try Q.evaluatePair(q, knownAt: cut).1.bindings.map(\.edgeIds), [["b", "d"], ["a", "c"]])
        q.maxDepth = 1
        XCTAssertEqual(try Q.evaluatePair(q, knownAt: cut).1.reason, "depth")
        for status in ["partial", "unknown"] {
            q.coverage = status
            let (a, b) = try Q.evaluatePair(q, knownAt: cut)
            for output in [a, b] {
                XCTAssertEqual(output.coverage, status)
                XCTAssertEqual(output.reason, "source_incomplete")
            }
        }
    }

    func testChildObservedBeforeParentAndSimultaneousProofs() throws {
        var parent = edge("a", "R", "T"), hiddenParent = edge("0", "R", "H")
        parent.knownFrom = cut
        hiddenParent.visible = false
        var hiddenChild = edge("1", "T", "hidden")
        hiddenChild.visible = false
        // Both proofs are known before the visible thread. Neither supersedes the other.
        let visible = [edge("y", "T", "D"), edge("z", "H", "orphan"), parent, edge("x", "T", "D")]
        for edges in [visible, [hiddenParent, hiddenChild] + visible.reversed()] {
            var q = input(edges)
            q.maxEdges = 3
            let (early, late) = try Q.evaluatePair(q, knownAt: cut)
            XCTAssertEqual(early, try Q.evaluate(q))
            XCTAssertTrue(early.bindings.isEmpty)
            XCTAssertEqual(early.coverage, "complete")
            q.knownAt = cut
            XCTAssertEqual(late, try Q.evaluate(q))
            XCTAssertEqual(late.bindings.map(\.evidenceRefs), [["ref-a", "ref-x"], ["ref-a", "ref-y"]])
            XCTAssertEqual(late.coverage, "complete")

            q.maxEdges = 2
            let (limited, previous) = try Q.evaluatePair(q, knownAt: at)
            XCTAssertEqual(limited.bindings, Array(late.bindings.prefix(1)))
            XCTAssertEqual(limited.coverage, "partial")
            XCTAssertEqual(limited.reason, "edge_limit")
            XCTAssertEqual(previous, early)
        }
    }

    func testRootBudgetAndUnmatchedChildren() throws {
        let root = edge("a", "R", "T")
        var rejected = edge("b", "T", "D")
        rejected.relation = "thread"
        var q = input([rejected, root])
        q.maxEdges = 1
        XCTAssertEqual(try Q.evaluate(q).reason, "edge_limit")
        q.edges[0].visible = false
        XCTAssertEqual(try Q.evaluate(q).coverage, "complete")

        q.edges.append(edge("c", "R", "U"))
        q.maxEdges = 2
        XCTAssertEqual(try Q.evaluate(q).coverage, "complete")
        q.maxEdges = 1
        XCTAssertEqual(try Q.evaluate(q).reason, "edge_limit")
        q.maxDepth = 1
        XCTAssertEqual(try Q.evaluate(q).reason, "depth")
        var unreachable = edge("z", "X", "Y")
        unreachable.validTo = at
        q.edges.append(unreachable)
        XCTAssertThrowsError(try Q.evaluate(q)) {
            XCTAssertEqual($0 as? ProductFailure, .invalid)
        }
    }

    func testParallelParentsReuseChildrenInSourceOrder() throws {
        var late = edge("c", "R", "T")
        late.knownFrom = cut
        var q = input([edge("y", "T", "D"), late, edge("a", "R", "T"), edge("x", "T", "D")])
        q.maxEdges = 6
        let (before, after) = try Q.evaluatePair(q, knownAt: cut)
        XCTAssertEqual(before.bindings.map(\.edgeIds), [["a", "x"], ["a", "y"]])
        XCTAssertEqual(after.bindings.map(\.edgeIds), [["c", "x"], ["c", "y"], ["a", "x"], ["a", "y"]])
        XCTAssertEqual(after.coverage, "complete")
        q.maxEdges = 5
        let limited = try Q.evaluatePair(q, knownAt: cut).1
        XCTAssertEqual(limited.reason, "edge_limit")
        XCTAssertEqual(limited.bindings, Array(after.bindings.prefix(3)))
    }

    func testExchangeCannotSubstituteTheOtherInstantOrChangeProofs() throws {
        var late = edge("c", "T", "D")
        late.knownFrom = cut
        var q = input([edge("a", "R", "T"), edge("b", "T", "D"), late])
        let (first, second) = try Q.evaluatePair(q, knownAt: cut)
        q.knownAt = cut
        let context = ProductContext(requestId: "q", scopeRef: "s", workId: "w", revision: "r")
        let honest = ProductPort<Q>(exchange: { Product.respond($0) })
        XCTAssertEqual(try honest.call(q, context: context), second)
        var reordered = second, wrongRef = second, truncated = second
        reordered.bindings.reverse()
        wrongRef.bindings[0].evidenceRefs[1] = "other"
        truncated.coverage = "partial"
        truncated.reason = "edge_limit"
        for changed in [first, reordered, wrongRef, truncated] {
            let raw = try ProductWire.encode(ProductWire.Response(schema: Q.schema, requestId: "q",
                scopeRef: "s", workId: "w", expectedRevision: "r", output: changed, error: nil))
            let port = ProductPort<Q>(exchange: { _ in raw })
            XCTAssertThrowsError(try port.call(q, context: context)) {
                XCTAssertEqual($0 as? ProductFailure, .denied)
            }
        }
    }

    func testRejectsInvalidSnapshotOrTimeBeforeReturningEitherResult() {
        func reject(_ q: Q.Input, second: String, code: ProductFailure = .invalid) {
            XCTAssertThrowsError(try Q.evaluatePair(q, knownAt: second)) {
                XCTAssertEqual($0 as? ProductFailure, code)
            }
        }
        let bad = "2026-02-30T06:00:00Z"
        reject(input([]), second: bad)
        var q = input([])
        q.knownAt = bad
        reject(q, second: at)
        var invalid = edge("e", "R", "A")
        invalid.visible = false
        invalid.evidenceRef = ""
        reject(input([invalid]), second: cut)
        reject(input(Array(repeating: invalid, count: 1025)), second: cut, code: .limit)
        q = input([])
        q.limit = 0
        reject(q, second: cut)
    }
}

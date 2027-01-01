import XCTest
@testable import TokiGraph

final class DecisionImpactTests: XCTestCase {
    private typealias Q = EvidenceQuery
    private typealias Key = Q.DecisionVersion
    private typealias Row = Q.DecisionRecord
    private let a = Key(id: "A", version: "1")
    private let a2 = Key(id: "A", version: "2")
    private let b = Key(id: "B", version: "1")
    private let c = Key(id: "C", version: "1")
    private let d = Key(id: "D", version: "1")

    private func row(_ key: Key, replaces: [Key] = [], uses: [Key] = [], visible: Bool = true) -> Row {
        Row(key: key, supersedes: replaces, dependsOn: uses, visible: visible)
    }

    private func snapshot(_ source: String = "r", grant: String = "g") -> Q.Snapshot {
        Q.Snapshot(scopeRef: "s", workId: "w", revision: "work-1", sourceRevision: source,
                   accessRevision: grant, startId: "A")
    }

    private func impact(_ rows: [Row], root: Key? = nil, budget: Int = 8, complete: Bool = true,
                        source: String = "r", current: (() throws -> Q.Snapshot)? = nil) throws -> Q.DecisionImpact {
        try Q.decisionImpact(of: root ?? a, in: rows, sourceRevision: source, complete: complete,
                             maxEdges: budget, snapshot: snapshot(), currentSnapshot: current ?? { self.snapshot() })
    }

    private func rejects(_ reason: ProductFailure, _ call: @autoclosure () throws -> Q.DecisionImpact,
                         file: StaticString = #filePath, line: UInt = #line) {
        XCTAssertThrowsError(try call(), file: file, line: line) {
            XCTAssertEqual($0 as? ProductFailure, reason, file: file, line: line)
        }
    }

    func testForkKeepsBothHeadsUntilExplicitJoin() throws {
        let fork = [row(a), row(a2, replaces: [a]), row(b, replaces: [a]), row(c, replaces: [a2])]
        let result = try impact(fork)
        XCTAssertEqual(result.replacements, [b, c])
        XCTAssertEqual(result.affected, [])
        XCTAssertNil(result.soleUnaffectedReplacement)
        XCTAssertEqual(try impact(fork.reversed()), result)
        XCTAssertEqual(try impact(fork, root: a2).replacements, [c])
        XCTAssertEqual(try impact(fork + [row(d, replaces: [c, b])]).soleUnaffectedReplacement, d)
    }

    func testUniqueReplacementCanStillDependOnTheRetiredVersion() throws {
        let rows = [row(a), row(a2, uses: [a]), row(b, replaces: [a], uses: [a2])]
        let result = try impact(rows)
        XCTAssertEqual(result.replacements, [b])
        XCTAssertEqual(result.affected, [a2, b])
        XCTAssertNil(result.soleUnaffectedReplacement)
        XCTAssertNil(try impact(rows + [row(c, replaces: [a])]).soleUnaffectedReplacement)
        XCTAssertNil(try impact([row(a)]).soleUnaffectedReplacement)
    }

    func testOnlyExactTransitiveDependentsAreAffected() throws {
        let rows = [row(a), row(a2, replaces: [a]), row(b, uses: [a]),
                    row(c, uses: [a, b]), row(d, uses: [a2])]
        XCTAssertEqual(try impact(rows), .init(replacements: [a2], affected: [b, c]))
        XCTAssertEqual(try impact(rows, root: a2), .init(replacements: [], affected: [d]))
        XCTAssertEqual(try impact([row(a), row(b, replaces: [a], uses: [a])]),
                       .init(replacements: [b], affected: [b]))
    }

    func testMissingAndHiddenAncestryCannotResolveOneSideOfAFork() throws {
        let records = [row(a), row(b, replaces: [a]), row(c, replaces: [a, a2])]
        rejects(.uncertain, try impact(records))
        rejects(.uncertain, try impact(records + [row(a2, visible: false)]))
        rejects(.uncertain, try impact([row(a2)]))
        rejects(.uncertain, try impact([row(a, visible: false)]))
        rejects(.uncertain, try impact([row(a), row(b, uses: [a, d])]))
        rejects(.uncertain, try impact([row(a)], complete: false))
    }

    func testRelatedCyclesStopTraversalWithoutPoisoningUnrelatedComponents() throws {
        rejects(.uncertain, try impact([row(a, replaces: [a])]))
        rejects(.uncertain, try impact([row(a, uses: [b]), row(b, uses: [a])]))
        rejects(.uncertain, try impact([row(a), row(b, replaces: [a], uses: [c]), row(c, replaces: [b])]))
        let isolated = [row(a), row(b, replaces: [a])]
        XCTAssertEqual(try impact(isolated + [row(c, uses: [c]), row(d, replaces: [a2])]), try impact(isolated))
    }

    func testVisibleEdgeBudgetAndUntrustedInputBounds() throws {
        let rows = [row(a), row(b, replaces: [a]), row(c, uses: [a])]
        let hidden = row(d, replaces: [a], uses: [b], visible: false)
        XCTAssertEqual(try impact(rows + [hidden], budget: 2), try impact(rows, budget: 2))
        rejects(.limit, try impact(rows, budget: 1))
        rejects(.limit, try impact(rows, budget: 0))
        rejects(.limit, try impact(rows, budget: 4097))
        rejects(.limit, try impact(Array(repeating: row(a), count: 1025)))
        rejects(.limit, try impact([row(a, uses: Array(repeating: b, count: 4097))]))
        rejects(.invalid, try impact([row(a), row(a)]))
        rejects(.invalid, try impact([row(a), row(b, uses: [a, a])]))
        rejects(.invalid, try impact([row(a), row(b, replaces: [Key(id: "A", version: "")])]))
    }

    func testCurrentAuthorityIsCheckedOnSuccessAndFailure() throws {
        rejects(.denied, try impact([row(b)], root: b))
        rejects(.stale, try impact([row(a)], source: "changed"))
        rejects(.stale, try impact([row(a)], current: { self.snapshot("next") }))
        for rows in [[row(a)], [row(a), row(b, uses: [a]), row(c, uses: [a])]] {
            var reads = 0
            rejects(.denied, try impact(rows, budget: 1, current: {
                reads += 1
                return self.snapshot(grant: reads == 1 ? "g" : "regranted")
            }))
            XCTAssertEqual(reads, 2)
        }
    }

    func testLongChainEndsAtTheLastExplicitLink() throws {
        var rows = [row(a)]
        for i in 2...1024 {
            rows.append(row(Key(id: "A", version: String(i)), replaces: [rows[i - 2].key]))
        }
        XCTAssertEqual(try impact(rows.reversed(), budget: 1023).replacements, [rows[1023].key])
        rejects(.limit, try impact(rows, budget: 1022))
    }
}

import XCTest
@testable import TokiGraph

final class ProvenanceTests: XCTestCase {
    private typealias Q = EvidenceQuery
    private typealias Version = Q.ArtifactVersion
    private let a = Version(artifactId: "A", versionId: "a2", producerId: "fixA", completedOrder: 3)
    private let b = Version(artifactId: "B", versionId: "b1", producerId: "fixB", completedOrder: 5)

    private func record(_ inputs: [Version], start: Int = 6, finish: Int = 7,
                        lineage: String = "run", root: String = "R", access: String = "grant1",
                        report: String = "v1", verifier: String = "verify",
                        scope: String = "s", work: String = "w", source: String = "src") -> Q.Provenance {
        let snapshot = Q.Snapshot(scopeRef: scope, workId: work, revision: "r", sourceRevision: source,
                                  accessRevision: access, startId: root)
        return Q.Provenance(snapshot: snapshot, lineageId: lineage, inputs: inputs, startedOrder: start,
                            report: Version(artifactId: "report", versionId: report,
                                            producerId: verifier, completedOrder: finish))
    }

    private func rejects(_ old: Q.Provenance?, _ live: Q.Provenance?, _ failure: ProductFailure,
                         file: StaticString = #filePath, line: UInt = #line) {
        XCTAssertThrowsError(try Q.verifyProvenance(old, current: live), file: file, line: line) {
            XCTAssertEqual($0 as? ProductFailure, failure, file: file, line: line)
        }
    }

    func testEveryParallelInputMustFinishBeforeTheActualVerificationStarts() throws {
        let checked = record([a, b])
        try Q.verifyProvenance(checked, current: record([b, a]))
        for start in 1...5 {
            let overlapping = record([a, b], start: start)
            rejects(overlapping, overlapping, .stale)
        }
        rejects(record([a]), checked, .stale)
        rejects(checked, record([a]), .stale)
        rejects(checked, record([a, b], start: 7, finish: 8), .stale)
        let second = Version(artifactId: "C", versionId: "c1", producerId: "fixA", completedOrder: 3)
        try Q.verifyProvenance(record([a, second]), current: record([second, a]))
    }

    func testVersionsAttemptsAndAuthorityCannotBeSubstituted() {
        let old = record([a])
        for changed in [
            Version(artifactId: "A", versionId: "a3", producerId: "fixA", completedOrder: 3),
            Version(artifactId: "A", versionId: "a2", producerId: "retry", completedOrder: 3),
            Version(artifactId: "other", versionId: "a2", producerId: "fixA", completedOrder: 3),
            Version(artifactId: "A", versionId: "a2", producerId: "fixA", completedOrder: 4)
        ] {
            rejects(old, record([changed]), .stale)
        }
        rejects(old, record([a], report: "v2"), .stale)
        rejects(old, record([a], verifier: "newAttempt"), .stale)
        rejects(old, record([a], lineage: "restarted"), .stale)
        rejects(old, record([a], access: "regranted"), .denied)
        rejects(old, record([a], root: "other"), .denied)
    }

    func testRegrantNeedsFreshVerificationOfAllCurrentVersions() throws {
        let prior = record([a, b])
        let corrected = Version(artifactId: "B", versionId: "b2", producerId: "retryB", completedOrder: 9)
        let fresh = record([a, corrected], start: 10, finish: 11, access: "grant3",
                           report: "v2", verifier: "recheck")
        rejects(prior, fresh, .denied)
        // A wrapper finishing later cannot repair an earlier verification start.
        rejects(record([a, corrected], start: 6, finish: 11, access: "grant3",
                       report: "v2", verifier: "recheck"), fresh, .stale)
        try Q.verifyProvenance(fresh, current: fresh)
    }

    func testAuthorizedSnapshotRejectsMatchingForeignWorkAndChecksAuthorityOnReturn() throws {
        let valid = record([a, b])
        try Q.verifyProvenance(valid, current: valid, snapshot: valid.snapshot) { valid.snapshot }
        let foreign = [record([a, b], root: "other"), record([a, b], work: "other"),
                       record([a, b], scope: "other"), record([a, b], source: "other")]
        for (index, wrong) in foreign.enumerated() {
            // Pairwise comparison alone cannot bind two matching records to the requested work.
            try Q.verifyProvenance(wrong, current: wrong)
            XCTAssertThrowsError(try Q.verifyProvenance(wrong, current: wrong, snapshot: valid.snapshot) {
                valid.snapshot
            }) { XCTAssertEqual($0 as? ProductFailure, index == 3 ? .stale : .denied) }
        }
        for readsBeforeChange in [1, 2] {
            var reads = 0
            XCTAssertThrowsError(try Q.verifyProvenance(valid, current: valid, snapshot: valid.snapshot) {
                reads += 1
                return reads == readsBeforeChange ? self.record([self.a], access: "regranted").snapshot : valid.snapshot
            }) { XCTAssertEqual($0 as? ProductFailure, .denied) }
            XCTAssertEqual(reads, readsBeforeChange)
        }
        var reads = 0
        XCTAssertThrowsError(try Q.verifyProvenance(nil, current: valid, snapshot: valid.snapshot) {
            reads += 1
            return reads == 1 ? valid.snapshot : self.record([self.a], access: "regranted").snapshot
        }) { XCTAssertEqual($0 as? ProductFailure, .denied) }
        XCTAssertEqual(reads, 2)
    }

    func testAuthorizedProvenanceRequiresEveryCurrentInputAndVersion() throws {
        let original = record([a, b])
        for current in [record([a]), record([a, b], report: "new"), record([a, b], start: 7, finish: 8)] {
            XCTAssertThrowsError(try Q.verifyProvenance(original, current: current, snapshot: original.snapshot) {
                original.snapshot
            }) { XCTAssertEqual($0 as? ProductFailure, .stale) }
        }
        XCTAssertThrowsError(try Q.verifyProvenance(original, current: nil, snapshot: original.snapshot) {
            original.snapshot
        }) { XCTAssertEqual($0 as? ProductFailure, .uncertain) }
        XCTAssertThrowsError(try Q.verifyProvenance(original, current: original, snapshot: original.snapshot) {
            throw ProductFailure.unavailable
        }) { XCTAssertEqual($0 as? ProductFailure, .unavailable) }
    }

    func testIncompleteMalformedAndUnboundedEvidenceCannotQualify() throws {
        let old = record([a])
        rejects(nil, old, .uncertain)
        rejects(old, nil, .uncertain)
        rejects(record([]), old, .uncertain)
        rejects(old, record([a, a]), .invalid)
        rejects(record([a], start: 0), old, .invalid)
        rejects(record([a], finish: 6), old, .invalid)
        rejects(record([a], verifier: a.producerId), old, .invalid)
        rejects(record([a], lineage: ""), old, .invalid)
        rejects(old, record([a], report: "bad id"), .invalid)
        rejects(record([a, Version(artifactId: "C", versionId: "c", producerId: "fixA",
                                    completedOrder: 4)]), old, .invalid)
        let rows = (0..<1024).map {
            Version(artifactId: "a\($0)", versionId: "v", producerId: "oneRun", completedOrder: 1)
        }
        try Q.verifyProvenance(record(rows), current: record(rows.reversed()))
        rejects(old, record(rows + [a]), .limit)
    }
}

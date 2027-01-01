// Local synthetic graphs from compare_decisions.py only. Not a product wire format.
import Foundation

@main
struct DecisionProbe {
    typealias Q = EvidenceQuery
    static func main() throws {
        let keys = ["A1", "A2", "B1", "C1"].map {
            Q.DecisionVersion(id: String($0.prefix(1)), version: String($0.suffix(1)))
        }
        let snapshot = Q.Snapshot(scopeRef: "s", workId: "w", revision: "1",
                                  sourceRevision: "r", accessRevision: "a", startId: "A")
        while let line = readLine() {
            let edges = try JSONDecoder().decode([[Int]].self, from: Data(line.utf8))
            guard edges.count <= 6, edges.allSatisfy({
                $0.count == 3 && keys.indices.contains($0[0]) && keys.indices.contains($0[1])
                    && (1...2).contains($0[2])
            }) else { throw ProductFailure.invalid }
            let records = keys.indices.map { i in
                let parents = edges.filter { $0[1] == i }
                return Q.DecisionRecord(key: keys[i],
                    supersedes: parents.filter { $0[2] == 1 }.map { keys[$0[0]] },
                    dependsOn: parents.filter { $0[2] == 2 }.map { keys[$0[0]] }, visible: true)
            }
            do {
                let result = try Q.decisionImpact(of: keys[0], in: records, sourceRevision: "r",
                    complete: true, maxEdges: 6, snapshot: snapshot) { snapshot }
                let candidate = result.soleUnaffectedReplacement.map { [$0] } ?? []
                let answer = [result.replacements, result.affected, candidate].map { $0.map { $0.id + $0.version } }
                print(String(decoding: try JSONEncoder().encode(answer), as: UTF8.self))
            } catch ProductFailure.uncertain {
                print("null")
            }
        }
    }
}

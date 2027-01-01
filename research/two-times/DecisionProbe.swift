// Local synthetic graphs from compare_decisions.py only. Not a product wire format.
import Foundation

@main
struct DecisionProbe {
    typealias Q = EvidenceQuery
    struct Projection: Decodable {
        let edges: [[Int]]
        let order: [Int]
    }

    static func main() throws {
        let keys = ["A1", "A2", "B1", "C1"].map {
            Q.DecisionVersion(id: String($0.prefix(1)), version: String($0.suffix(1)))
        }
        let snapshot = Q.Snapshot(scopeRef: "s", workId: "w", revision: "1",
                                  sourceRevision: "r", accessRevision: "a", startId: "A")
        let collection = Q.Snapshot(scopeRef: "s", workId: "w", revision: "1",
                                    sourceRevision: "r", accessRevision: "a", startId: "collection")
        while let line = readLine() {
            let data = Data(line.utf8)
            let projection: Projection
            if line.first == "{" {
                projection = try JSONDecoder().decode(Projection.self, from: data)
            } else {
                projection = Projection(edges: try JSONDecoder().decode([[Int]].self, from: data),
                                        order: Array(keys.indices))
            }
            let edges = projection.edges
            guard projection.order.count == keys.count,
                  Set(projection.order) == Set(keys.indices) else { throw ProductFailure.invalid }
            guard edges.count <= 6, edges.allSatisfy({
                $0.count == 3 && keys.indices.contains($0[0]) && keys.indices.contains($0[1])
                    && (1...2).contains($0[2])
            }) else { throw ProductFailure.invalid }
            let records = projection.order.map { i in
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
            var batches: [[String]] = []
            for mask in 0..<(1 << keys.count) {
                let invalid = Set(keys.indices.filter { mask & (1 << $0) != 0 }.map { keys[$0] })
                let held = try Q.decisionRechecks(in: records, invalid: invalid, sourceRevision: "r",
                    complete: true, maxEdges: 6, snapshot: collection) { collection }
                batches.append(held.map { $0.id + $0.version }.sorted())
            }
            print(String(decoding: try JSONEncoder().encode(batches), as: UTF8.self))
        }
    }
}

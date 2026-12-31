import Foundation
import XCTest
import TokiGraph

final class ContractTests: XCTestCase {
    private let root = URL(fileURLWithPath: #filePath)
        .deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()

    func testPublicAPI() throws {
        let data = try Data(contentsOf: root.appendingPathComponent("contracts/v1/cases.json"))
        let cases = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [[String: Any]])
        XCTAssertFalse(cases.isEmpty)
        for (index, sample) in cases.enumerated() {
            let name = try XCTUnwrap(sample["name"] as? String)
            let ids: [String: Any] = [
                "schema": "graph/query/v1", "requestId": name, "scopeRef": "scope", "workId": "work"
            ]
            var request = ids
            request["revision"] = "v1"
            request["input"] = try XCTUnwrap(sample["input"])
            if index == 0 {
                let example = try Data(contentsOf: root.appendingPathComponent("examples/request.jsonl"))
                XCTAssertEqual(try JSONSerialization.jsonObject(with: example) as? NSDictionary,
                               request as NSDictionary)
            }
            var expected = ids
            expected["expectedRevision"] = "v1"
            if let code = sample["error"] as? String {
                expected["error"] = ["code": code, "reason": code]
            } else {
                expected["output"] = try XCTUnwrap(sample["output"])
            }
            let reply = Product.respond(try JSONSerialization.data(withJSONObject: request))
            XCTAssertEqual(try JSONSerialization.jsonObject(with: reply) as? NSDictionary,
                           expected as NSDictionary, name)
        }
    }
}

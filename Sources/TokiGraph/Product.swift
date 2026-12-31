import Foundation

public enum Product {
    public static let maxBytes = ProductWire.maxBytes

    public static func respond(_ request: Data) -> Data {
        do {
            return try ProductWire.respond(EvidenceQuery.self, to: request)
        } catch ProductFailure.limit {
            return Data(#"{"transportError":"limit"}"#.utf8)
        } catch {
            return Data(#"{"transportError":"invalid"}"#.utf8)
        }
    }
}

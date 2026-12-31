// Research only. One serial process per mode. All engines cross the same real exchange port.
import Foundation

typealias Q = EvidenceQuery

@main
enum Boundary {
    // The compiler probe records the local visit count once per walk, outside v1.
    nonisolated(unsafe) static var visits = 0

    static func main() throws {
        let mode = CommandLine.arguments[1]
        while let line = readLine() {
            try autoreleasepool {
                let bytes = Data(line.utf8)
                if mode == "cli" {
                    try emit(Product.respond(bytes))
                    return
                }
                if mode == "gate" {
                    let r = try ProductWire.decode(ProductWire.Request<Q.Input>.self, from: bytes)
                    try ProductWire.require(r.schema == Q.schema)
                    let context = ProductContext(requestId: r.requestId, scopeRef: r.scopeRef,
                                                 workId: r.workId, revision: r.revision)
                    let port = ProductPort<Q>(exchange: { _ in
                        // The driver sends the same original, validated bytes to every worker.
                        try emit(Data("go".utf8))
                        guard let reply = readLine() else { throw ProductFailure.unavailable }
                        return Data(reply.utf8)
                    })
                    _ = try port.call(r.input, context: context)
                    try emit(Data("ok".utf8))
                    return
                }
                precondition(mode == "worker")
                let r = try JSONDecoder().decode(ProductWire.Request<Q.Input>.self, from: bytes)
                let start = DispatchTime.now().uptimeNanoseconds
                let result = try Q.evaluate(r.input)
                let elapsed = DispatchTime.now().uptimeNanoseconds - start
                let reply = ProductWire.Response(schema: r.schema, requestId: r.requestId,
                    scopeRef: r.scopeRef, workId: r.workId, expectedRevision: r.revision, output: result, error: nil)
                var data = Data("\(elapsed) \(visits) ".utf8)
                data.append(try ProductWire.encode(reply))
                try emit(data)
            }
        }
    }

    static func emit(_ data: Data) throws {
        var line = data
        line.append(10)
        try FileHandle.standardOutput.write(contentsOf: line)
    }
}

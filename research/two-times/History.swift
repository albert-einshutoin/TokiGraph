// Local serial benchmark driver. Chunks are fixture storage, never a new wire operation.
import Foundation

private typealias Q = EvidenceQuery

@main
enum History {
    nonisolated(unsafe) static var ns: [String: UInt64] = [:]

    static func timed<T>(_ phase: String, _ body: () throws -> T) rethrows -> T {
        let start = DispatchTime.now().uptimeNanoseconds
        defer { ns[phase, default: 0] += DispatchTime.now().uptimeNanoseconds - start }
        return try body()
    }

    static func emit(_ data: Data) throws {
        var bytes = data
        bytes.append(10)
        try FileHandle.standardOutput.write(contentsOf: bytes)
    }

    static func read() throws -> Data {
        guard let line = readLine() else { throw ProductFailure.unavailable }
        return Data(line.utf8)
    }

    nonisolated(unsafe) static var serial = 0

    static func run(_ command: String) throws {
        serial += 1
        ns = [:]
        let parts = command.split(separator: " ")
        let watch = parts.first == "watch"
        guard parts.count == (watch ? 8 : 2), let n = Int(parts[1]), (1...16).contains(n) else {
            throw ProductFailure.invalid
        }
        var rows: [Q.Edge] = []
        var header: Q.Input?
        for _ in 0..<n {
            try emit(Data("next".utf8))
            let chunk = try read()
            var q = try timed("decode") { try ProductWire.decode(Q.Input.self, from: chunk) }
            try timed("input") { try q.validate() }
            rows.append(contentsOf: q.edges)
            q.edges = []
            try ProductWire.require(header == nil || header == q)
            header = q
        }
        guard var base = header else { throw ProductFailure.invalid }
        func snapshot(_ values: [String]) throws -> Q.Snapshot {
            guard values.count == 6 else { throw ProductFailure.invalid }
            return Q.Snapshot(scopeRef: values[0], workId: values[1], revision: values[2],
                              sourceRevision: values[3], accessRevision: values[4], startId: values[5])
        }
        // Only the static E11 fixtures are preauthorized as a whole. Watch uses independent input.
        let pinned = try snapshot(watch ? parts.dropFirst(2).map(String.init)
                                  : ["s", "w", "r", base.sourceRevision, "fixed", base.startId])
        func current() throws -> Q.Snapshot {
            if !watch { return pinned } // E11 fixtures have immutable authority.
            try emit(Data("current".utf8))
            let reply = try read()
            if reply == Data("offline".utf8) { throw ProductFailure.unavailable }
            return try snapshot(ProductWire.decode([String].self, from: reply))
        }
        let port = ProductPort<Q>(exchange: { data in
            try timed("exchange") {
                try emit(data)
                return try read()
            }
        })
        var pages = 0
        func call(_ input: Q.Input) throws -> Q.Output {
            pages += 1
            return try timed("port") {
                try port.call(input, context: ProductContext(
                    requestId: "count-\(serial)-p\(pages)", scopeRef: pinned.scopeRef,
                    workId: pinned.workId, revision: pinned.revision))
            }
        }
        let bindings: [Q.Binding]
        if parts[0] == "single" {
            if rows.count > 1024 { base.coverage = "partial" }
            base.edges = Array(rows.prefix(1024))
            let answer = try call(base)
            ns["complete"] = answer.coverage == "complete" ? 1 : 0
            bindings = answer.bindings
        } else {
            try ProductWire.require(watch || parts[0] == "pages")
            bindings = try timed("collection") {
                try Q.collect(base, visibleEdges: rows, maxPages: 256, maxVisits: 32768,
                              snapshot: pinned, currentSnapshot: current, query: call)
            }
            if watch { return try emit(ProductWire.encode(bindings)) }
            ns["complete"] = 1
        }
        ns["returned"] = UInt64(bindings.count)
        ns["pages"] = UInt64(pages)
        try emit(try ProductWire.encode(ns))
    }

    static func main() throws {
        while let line = readLine() {
            do { try autoreleasepool { try run(line) } }
            catch let error as ProductFailure { try emit(Data("error \(error.rawValue)".utf8)) }
        }
    }
}

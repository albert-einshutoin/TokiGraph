// Research only. One typed snapshot, never a cache of earlier replies.
import Foundation

typealias Q = EvidenceQuery
typealias Request = ProductWire.Request<Q.Input>
typealias Reply = ProductWire.Response<Q.Output>

// Mock of an authenticated host read, not a credential carried on the wire.
struct Stamp: Equatable {
    var scope, work, revision, source: String
    var epoch: Int
    init(_ r: Request) {
        scope = r.scopeRef
        work = r.workId
        revision = r.revision
        source = r.input.sourceRevision
        epoch = 1
    }

    func check(_ current: Stamp) throws {
        guard [current.scope, current.work, current.revision, current.source].allSatisfy(ProductWire.identifier),
              self == current else { throw ProductFailure.denied }
    }
}

func typed(_ q: Q.Input, _ second: String, _ shared: Bool) throws -> [Q.Output] {
    if shared {
        let pair = try Q.evaluatePair(q, knownAt: second)
        return [pair.0, pair.1]
    }
    var other = q
    other.knownAt = second
    return try [q, other].map {
        try Q.validateInput($0)
        let output = try Q.evaluate($0)
        try output.validate()
        return output
    }
}

func context(_ r: Request) -> ProductContext {
    ProductContext(requestId: r.requestId, scopeRef: r.scopeRef, workId: r.workId, revision: r.revision)
}

// The two reference frames come from the synthetic generator, not from an untrusted caller.
func bounded(_ requests: [Request], shared: Bool, host: (Int) -> Stamp) throws -> [Q.Output] {
    let stamp = Stamp(requests[0])
    try stamp.check(host(0))
    for r in requests {
        try context(r).validate()
        try ProductWire.require(r.schema == Q.schema)
        try stamp.check(Stamp(r))
        _ = try ProductWire.encode(r)
    }
    try stamp.check(host(1))
    let outputs = try typed(requests[0].input, requests[1].input.knownAt, shared)
    try stamp.check(host(2))
    for (r, output) in zip(requests, outputs) {
        _ = try ProductWire.encode(Reply(schema: r.schema, requestId: r.requestId,
            scopeRef: r.scopeRef, workId: r.workId, expectedRevision: r.revision, output: output, error: nil))
    }
    try stamp.check(host(3))
    return outputs
}

func rejectChanges(_ requests: [Request], _ s: Stamp) throws {
    var changes: [Stamp] = []
    for key in [\Stamp.scope, \Stamp.work, \Stamp.revision, \Stamp.source] {
        var changed = s
        changed[keyPath: key] += "2"
        changes.append(changed)
    }
    var revoked = s
    revoked.epoch += 1
    changes.append(revoked)
    for at in 0...3 {
        for change in changes {
            do {
                _ = try bounded(requests, shared: true) { $0 == at ? change : s }
                fatalError("returned a stale pair")
            } catch ProductFailure.denied {}
        }
    }
    print("guard", changes.count * 4)
}

@main
struct Measure {
    static func main() throws {
        var checked = false
        let exchange = ProductPort<Q>(exchange: { Product.respond($0) })
        let methods = ["two", "one", "bounded_two", "bounded_one", "api", "exchange"]
        while let line = readLine(), let first = readLine(), let second = readLine() {
            let frames = [Data(first.utf8), Data(second.utf8)]
            let requests = try frames.map { try ProductWire.decode(Request.self, from: $0) }
            let r = requests[0], t = requests[1]
            let stamp = Stamp(r)
            var copied = r.input
            copied.knownAt = t.input.knownAt
            precondition(copied == t.input && stamp == Stamp(t))
            if let error = ProductFailure(rawValue: line) {
                do {
                    _ = try Q.evaluatePair(r.input, knownAt: t.input.knownAt)
                    fatalError("accepted invalid input")
                } catch let actual as ProductFailure { precondition(error == actual) }
                print("reject", line)
                continue
            }
            if !checked {
                try rejectChanges(requests, stamp)
                checked = true
            }
            let expected = try requests.map { try Q.evaluate($0.input) }
            let rounds = Int(line)!
            for i in 0..<max(1, rounds) {
                for j in methods.indices {
                    let method = methods[(i + j) % methods.count]
                    let start = DispatchTime.now().uptimeNanoseconds
                    let outputs: [Q.Output]
                    let elapsed: UInt64
                    switch method {
                    case "api":
                        let data = frames.map(Product.respond)
                        elapsed = DispatchTime.now().uptimeNanoseconds - start
                        outputs = try data.enumerated().map { j, data in
                            let reply = try ProductWire.decode(Reply.self, from: data)
                            precondition(reply.error == nil && reply.schema == Q.schema
                                && reply.requestId == requests[j].requestId && reply.scopeRef == stamp.scope
                                && reply.workId == stamp.work && reply.expectedRevision == stamp.revision)
                            return reply.output!
                        }
                    case "exchange":
                        outputs = try requests.map { try exchange.call($0.input, context: context($0)) }
                        elapsed = DispatchTime.now().uptimeNanoseconds - start
                    case "bounded_one", "bounded_two":
                        outputs = try bounded(requests, shared: method == "bounded_one") { _ in stamp }
                        elapsed = DispatchTime.now().uptimeNanoseconds - start
                    default:
                        outputs = try typed(r.input, t.input.knownAt, method == "one")
                        elapsed = DispatchTime.now().uptimeNanoseconds - start
                    }
                    precondition(outputs == expected)
                    if i >= 3 { print(method, elapsed) }
                }
            }
            print("ok")
        }
    }
}
